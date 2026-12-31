"""CLI entry point.

One command runs a single lesson end to end from a job file::

    python -m lesson_engine --job examples/job.sample.yaml

With the default ``--model mock`` there is no network access, no credential, and
no API spend: the run produces a full run directory and a dry-run Notion emit.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from .approvals import FileApprovalProvider
from .config import EngineConfig, load_config
from .engine import RUN_REJECTED, Engine, RunResult, build_ledger_writer
from .errors import ConfigError, EngineError
from .job import JobFile
from .registry import StepRegistry
from .review import ReviewDesk, Reviewer, ReviewPacket, ReviewPageDelivery, Submission, page
from .runstore import STATUS_COMPLETE, STATUS_FAILED, STATUS_HALTED, RunStore
from .unit_pass import (
    UNIT_GATE_ID,
    declared_commitment_types,
    lesson_from_store,
    run_unit_pass,
)

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_FAILED = 2
EXIT_HALTED = 3
EXIT_REJECTED = 4

_EXIT_FOR_STATUS: dict[str, int] = {
    STATUS_COMPLETE: EXIT_OK,
    STATUS_FAILED: EXIT_FAILED,
    STATUS_HALTED: EXIT_HALTED,
    RUN_REJECTED: EXIT_REJECTED,
}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="lesson-engine",
        description="Run one lesson through the authoring pipeline from a job file.",
    )
    parser.add_argument("--job", help="path to the job file (YAML or JSON)")
    parser.add_argument(
        "--model",
        choices=("mock", "real"),
        help=(
            "which agents run the stages: mock spawns the deterministic "
            "FakeGenerator (default, offline and free); real calls Gemini 3.8 Flash through "
            "Google Vertex AI using Application Default Credentials"
        ),
    )
    parser.add_argument(
        "--spec-source",
        help="spec source: local:./specs, ./specs, or github:owner/repo@tag",
    )
    parser.add_argument("--emitter", help="emitter name (default: notion)")
    emit_group = parser.add_mutually_exclusive_group()
    emit_group.add_argument(
        "--dry-run-emit",
        dest="dry_run_emit",
        action="store_true",
        default=None,
        help="build the emit payload without delivering it (default)",
    )
    emit_group.add_argument(
        "--live-emit",
        dest="dry_run_emit",
        action="store_false",
        help="actually deliver the lesson to the emitter's destination",
    )
    parser.add_argument("--resume-run", help="resume an existing run by run_id")
    parser.add_argument("--run-id", help="use a specific run_id for a new run")
    parser.add_argument(
        "--registry", default="registry", help="registry directory (default: registry)"
    )
    parser.add_argument(
        "--structure-schema",
        help=(
            "path to the committed course-structure schema; when set, artifact "
            "placement is validated against it before any emit and a "
            "wrong-place emission fails the run"
        ),
    )
    parser.add_argument("--runs-root", help="where run directories are written (default: runs)")
    parser.add_argument(
        "--ledger",
        help=(
            "path to the SQLite ledger (default: .engine/ledger.sqlite3), or "
            ":run: to keep the ledger inside this run's own directory so a rerun "
            "starts empty and is thrown away with the run dir"
        ),
    )
    parser.add_argument(
        "--call-cap",
        type=int,
        help=(
            "how many model calls one lesson may spend before the run stops and "
            "escalates (default: uncapped, or LESSON_ENGINE_CALL_CAP / `call_cap` "
            "in engine.config.yaml). Reaching it stops the lesson; it never "
            "degrades to a cheaper path"
        ),
    )
    parser.add_argument("--json", action="store_true", help="print the result as JSON")
    review = parser.add_argument_group(
        "human review",
        "Open the node a run is waiting at, and submit the verdict made there.",
    )
    review.add_argument(
        "--review",
        metavar="RUN_ID",
        help=(
            "show the human node this run is waiting at: the output beside its "
            "inputs, the judge's evidence, the option banks and the verdicts "
            "allowed here. Writes review/<node>-<attempt>.html in the run directory"
        ),
    )
    review.add_argument(
        "--review-node",
        metavar="STEP_ID",
        help="review a specific human node instead of the one the run waits at",
    )
    review.add_argument(
        "--review-submit",
        metavar="FILE",
        help=(
            "submit a verdict for --review from a JSON file "
            '({"verdict", "role", "name", "reason", "defect", "selections", "edits"}). '
            "The edit is stored before anything acts on it, then the engine "
            "carries the run on and records the correction pair itself"
        ),
    )
    unit = parser.add_argument_group(
        "the unit pass",
        "The one check that reads more than one lesson. Run it once the unit's "
        "last lesson has passed EVAL GATE ALL.",
    )
    unit.add_argument(
        "--unit-pass",
        nargs="+",
        metavar="RUN_ID",
        help=(
            "check the finished lessons of one unit against the commitment "
            "ledger: no lesson holds a term or source another lesson owns, and "
            "no two lessons hold the same one under two spellings. Give every "
            "run in the unit; the pass refuses a partial unit"
        ),
    )
    parser.add_argument(
        "--no-gate-suite",
        dest="gate_suite",
        action="store_false",
        help=(
            "run stages with the engine's reference runner instead of the full "
            "failure ladder (no repair retries, no escalation)"
        ),
    )
    parser.set_defaults(gate_suite=True)
    return parser


def _unit_pass(args: argparse.Namespace, config: EngineConfig) -> int:
    """Run the unit gate over the finished runs named on the command line.

    Read-only. It opens the ledger to look rows up and writes nothing to it:
    a pass that could write would be a pass that could settle its own finding.
    """
    registry = StepRegistry.load(args.registry)
    registry.validate()
    definition = registry.quality_checks.get(UNIT_GATE_ID)
    if definition is None:
        print(
            f"error: no {UNIT_GATE_ID} defined under {args.registry}/quality_checks",
            file=sys.stderr,
        )
        return EXIT_ERROR

    stores = [RunStore.open(config.runs_root, run_id) for run_id in args.unit_pass]
    blocks = declared_commitment_types(registry)
    lessons = [lesson_from_store(store, blocks) for store in stores]
    writer = build_ledger_writer(
        config,
        run_id="unit-pass",
        run_dir=Path(stores[0].path),
        ledger_path=Path(args.ledger) if args.ledger else None,
    )
    try:
        report = run_unit_pass(
            definition,
            lessons,
            writer.reader,
            defect_owners=registry.defect_owners,
            declared=blocks,
        )
    finally:
        writer.close()

    target = Path(config.runs_root) / "unit_pass" / f"{report.unit or 'unit'}.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(report.to_dict(), indent=2) + "\n", encoding="utf-8")

    if args.json:
        print(json.dumps(report.to_dict(), indent=2))
    else:
        state = "passed" if report.passed else "did not pass"
        print(f"unit {report.unit}: {state} ({len(report.lessons)} lessons)")
        for finding in report.findings:
            mark = "PASS" if finding.get("passed") else "FAIL"
            print(f"  [{mark}] {finding.get('criterion_id')} {finding.get('title')}")
            if not finding.get("passed"):
                print(f"         owner: {finding.get('owner')} -> {finding.get('owner_step_id')}")
                for line in str(finding.get("evidence") or "").splitlines():
                    print(f"         {line}")
        print(f"  written to {target}")
    return EXIT_OK if report.passed else EXIT_FAILED


def _print_summary(result: RunResult) -> None:
    print(f"run {result.run_id}: {result.status}")
    print(f"  run dir: {result.run_dir}")
    for stage in result.stages:
        mark = "ok  " if stage["passed"] else "FAIL"
        print(
            "  [{mark}] {slug:<12} sentinels={sent} committed={new} already={old}".format(
                mark=mark,
                slug=stage["step_id"],
                sent=",".join(stage["sentinels"]) or "-",
                new=stage.get("committed", 0),
                old=stage.get("already_committed", 0),
            )
        )
    for checkpoint in result.checkpoints:
        detail = ""
        decision = checkpoint.get("decision")
        if decision:
            detail = f" by {decision['actor']}"
            if decision.get("target_stage"):
                detail += f" -> {decision['target_stage']}"
        print(f"  [gate] {checkpoint['checkpoint']}: {checkpoint['status']}{detail}")
    if result.review:
        print(f"  review page: {result.review.get('page')}")
        if result.review.get("page_uri"):
            print(f"  durable copy: {result.review['page_uri']}")
        told = "posted" if result.review.get("delivered") else "recorded, not posted"
        print(f"  reviewer notified via {result.review.get('notifier')}: {told}")
    for attempt in result.quality_checks:
        findings = attempt.get("findings") or []
        passed = sum(1 for f in findings if f.get("passed"))
        verdict = "passed" if attempt.get("passed") else "FAILED"
        failed = [f["criterion_id"] for f in findings if not f.get("passed")]
        print(
            f"  [check] {attempt['quality_check']}: {verdict} {passed}/{len(findings)} criteria "
            f"(attempt {attempt.get('attempt')})"
            + (f" failed={','.join(failed)}" if failed else "")
        )
    if result.skill_versions:
        # every artifact records the skill version it was produced under
        versions = ", ".join(
            f"{step}={version}" for step, version in sorted(result.skill_versions.items())
        )
        print(f"  [skills] {versions}")
    if result.trajectories:
        by_kind: dict[str, int] = {}
        for row in result.trajectories:
            by_kind[row["kind"]] = by_kind.get(row["kind"], 0) + 1
        detail = ", ".join(f"{kind}={n}" for kind, n in sorted(by_kind.items()))
        print(f"  [trajectory] {len(result.trajectories)} records ({detail})")
    if result.emit is not None:
        print(
            f"  [emit] {result.emit.emitter}: {result.emit.status}"
            + (f" -> {result.emit.target_ref}" if result.emit.target_ref else "")
        )
    if result.message:
        print(f"  note: {result.message}")


def _print_packet(packet: ReviewPacket, page_path: Path) -> None:
    print(f"{packet.label} -- attempt {packet.attempt} of run {packet.run_id}")
    print(
        f"  reviewing: {packet.reviewed_step_id or '(nothing upstream)'}"
        + (f" (skill {packet.skill_version})" if packet.skill_version else "")
    )
    print(f"  seats:     {', '.join(str(seat) for seat in packet.seats) or '(nobody)'}")
    print(f"  you may:   {', '.join(packet.verdicts)}")
    for block in packet.outputs:
        mark = " [edited by a human]" if block.edited else ""
        print(f"  [out] {block.name} ({block.type}, {len(block.payload)} chars){mark}")
    for block in packet.inputs:
        print(f"  [in ] {block.name} ({block.type}, from {block.produced_by or '?'})")
    for bank in packet.banks:
        print(
            f"  [bank] {bank.target} from {bank.source}: keep {bank.bound} of {list(bank.option_ids)}"
        )
    if packet.gate:
        state = "passed" if packet.gate.passed else "FAILED"
        print(f"  [eval] {packet.gate.label}: {state} (attempt {packet.gate.attempt})")
        for finding in packet.gate.failures:
            print(f"         - {finding.criterion_id} {finding.title}: {finding.reason}")
    for visit in packet.history:
        print(
            f"  [past] attempt {visit.attempt} {visit.status} by {visit.reviewer or '?'}: {visit.notes}"
        )
    print(f"  page:      {page_path}")


def _review(args: argparse.Namespace, config: EngineConfig) -> int:
    """Show a human node, and submit the verdict given there."""
    engine = Engine.build(
        JobFile.from_dict(RunStore.open(config.runs_root, args.review).record.job),
        config=config,
        registry_path=args.registry,
        runs_root=config.runs_root,
        structure=args.structure_schema,
        gate_suite=args.gate_suite,
        # A real person is deciding, so the engine reads the decision the desk
        # wrote -- never the mock auto-approver a mocked run would otherwise get.
        approvals=lambda store: FileApprovalProvider(store.path),
        # The next node the resume halts at is delivered like the first was.
        review_delivery=ReviewPageDelivery.from_config(config),
    )
    desk = ReviewDesk(config.runs_root, engine.registry, advancer=engine)

    if not args.review_submit:
        packet = desk.packet(args.review, node=args.review_node)
        if args.json:
            print(json.dumps(packet.to_dict(), indent=2))
            return EXIT_OK
        _print_packet(packet, page.write(packet))
        return EXIT_OK

    raw = json.loads(Path(args.review_submit).read_text(encoding="utf-8"))
    submission = Submission(
        verdict=str(raw["verdict"]),
        reviewer=Reviewer(role=raw.get("role"), name=raw.get("name")),
        reason=str(raw.get("reason") or ""),
        defect=raw.get("defect"),
        selections=raw.get("selections") or {},
        edits=raw.get("edits") or {},
        reopen_script=bool(raw.get("reopen_script", False)),
    )
    outcome = desk.decide(args.review, submission, node=args.review_node)
    written = outcome.submitted
    print(f"{written.packet.label}: {submission.verdict} by {submission.reviewer.actor}")
    print(f"  review kept: {written.review_path}")
    for edit in written.edits:
        print(f"  edited {edit.block}: {len(edit.before)} -> {len(edit.after)} chars")
    if outcome.result is not None:
        _print_summary(outcome.result)
    if outcome.next_packet is not None:
        print()
        _print_packet(outcome.next_packet, page.write(outcome.next_packet))
    return _EXIT_FOR_STATUS.get(getattr(outcome.result, "status", ""), EXIT_OK)


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if args.review:
        # The reviewer's resume must run against the same ledger the run has
        # been claiming commitments in, so --ledger is honoured here too.
        overrides = {
            key: value
            for key, value in (("runs_root", args.runs_root), ("ledger_path", args.ledger))
            if value
        }
        try:
            return _review(args, load_config(overrides))
        except (EngineError, OSError, KeyError, ValueError) as exc:
            print(f"error: {exc}", file=sys.stderr)
            return EXIT_ERROR

    if args.unit_pass:
        overrides = {
            key: value
            for key, value in (("runs_root", args.runs_root), ("ledger_path", args.ledger))
            if value
        }
        try:
            return _unit_pass(args, load_config(overrides))
        except (EngineError, OSError, KeyError, ValueError) as exc:
            print(f"error: {exc}", file=sys.stderr)
            return EXIT_ERROR

    if not args.job and not args.resume_run:
        print("error: one of --job or --resume-run is required", file=sys.stderr)
        return EXIT_ERROR

    overrides = {}
    if args.runs_root:
        overrides["runs_root"] = args.runs_root
    if args.ledger:
        overrides["ledger_path"] = args.ledger
    if args.call_cap is not None:
        overrides["call_cap"] = args.call_cap
    try:
        config = load_config(overrides)
        cap = config.call_cap  # read here so a bad value stops before any spend
    except ConfigError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_ERROR
    if cap is not None and not args.json:
        print(f"per-lesson model-call cap: {cap}")

    try:
        if args.resume_run:
            # The stored job is the source of truth on resume; CLI flags may still
            # override the run options (e.g. resume with a live emit).
            stored = RunStore.open(config.runs_root, args.resume_run)
            job = JobFile.from_dict(stored.record.job).with_options(
                model=args.model,
                spec_source=args.spec_source,
                emitter=args.emitter,
                dry_run_emit=args.dry_run_emit,
            )
        else:
            job = JobFile.from_file(args.job).with_options(
                model=args.model,
                spec_source=args.spec_source,
                emitter=args.emitter,
                dry_run_emit=args.dry_run_emit,
            )

        engine = Engine.build(
            job,
            config=config,
            registry_path=args.registry,
            runs_root=config.runs_root,
            structure=args.structure_schema,
            gate_suite=args.gate_suite,
            # A halt at a human node writes the review page into the run and
            # posts its location to Teams when TEAMS_WEBHOOK_URL is set; with
            # no webhook the page is still written and the run says so.
            review_delivery=ReviewPageDelivery.from_config(config),
        )
        result = (
            engine.resume(args.resume_run)
            if args.resume_run
            else engine.start(job, run_id=args.run_id)
        )
    except EngineError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_ERROR

    if args.json:
        print(json.dumps(result.to_dict(), indent=2))
    else:
        _print_summary(result)

    return _EXIT_FOR_STATUS.get(result.status, EXIT_ERROR)


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
