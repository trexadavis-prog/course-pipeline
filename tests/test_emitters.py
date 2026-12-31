"""Emitter seam: the interface, the fake, and the one shipped implementation."""

from __future__ import annotations

import ast
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fakes import FakeEmitter, SharePointEmitter

from lesson_engine import config as config_module
from lesson_engine.config import load_config
from lesson_engine.emitters import (
    STATUS_DRY_RUN,
    STATUS_EMITTED,
    EmitRequest,
    Emitter,
    build_emitter,
    emitter_class,
)
from lesson_engine.emitters.notion import NotionEmitter
from lesson_engine.errors import ConfigError, EmitError
from lesson_engine.sentinels import SentinelBlock

BLOCKS = {
    "final_lesson": SentinelBlock("final_lesson", "lesson", "Para one.\n\nPara two.", "blk-9"),
    "delivery_summary": SentinelBlock("delivery_summary", "text", "Ready to ship."),
}


def request(**overrides) -> EmitRequest:
    data = {
        "run_id": "run-1",
        "lesson": {
            "unit": "unit-1",
            "lesson_id": "u01-l01",
            "phase": "core",
            "lesson_type": "concept",
        },
        "blocks": BLOCKS,
        "dry_run": True,
    }
    data.update(overrides)
    return EmitRequest(**data)


def test_both_emitters_satisfy_the_interface():
    assert isinstance(FakeEmitter(), Emitter)
    assert isinstance(NotionEmitter(), Emitter)


def test_fake_emitter_records_the_request():
    emitter = FakeEmitter()
    result = emitter.emit_lesson(request())

    assert result.status == STATUS_DRY_RUN
    assert result.emitter == "fake"
    assert emitter.requests[0].blocks == BLOCKS


def test_fake_emitter_reports_delivery_when_not_a_dry_run():
    result = FakeEmitter().emit_lesson(request(dry_run=False))
    assert result.status == STATUS_EMITTED
    assert result.delivered


def test_notion_dry_run_builds_a_payload_without_network():
    result = NotionEmitter(dry_run=True).emit_lesson(request())

    assert result.status == STATUS_DRY_RUN
    assert result.target_ref is None
    assert "no Notion token configured; dry run only" in result.warnings

    children = result.payload["children"]
    assert children[0]["type"] == "paragraph"
    assert "unit-1" in children[0]["paragraph"]["rich_text"][0]["text"]["content"]
    headings = [
        c["heading_2"]["rich_text"][0]["text"]["content"]
        for c in children
        if c["type"] == "heading_2"
    ]
    assert headings == ["Delivery Summary", "Final Lesson  [blk-9]"]


def test_notion_titles_the_page_from_the_lesson():
    payload = NotionEmitter().build_payload(
        request(lesson={"lesson_id": "u01-l01", "title": "How plants make food"})
    )
    assert payload["properties"]["title"]["title"][0]["text"]["content"] == "How plants make food"


def test_notion_includes_the_parent_when_configured():
    payload = NotionEmitter(parent_page_id="page-123").build_payload(request())
    assert payload["parent"] == {"type": "page_id", "page_id": "page-123"}


def test_notion_truncates_over_long_runs():
    long_block = {"final_lesson": SentinelBlock("final_lesson", "lesson", "x" * 5000)}
    payload = NotionEmitter().build_payload(request(blocks=long_block))
    text = payload["children"][-1]["paragraph"]["rich_text"][0]["text"]["content"]
    assert len(text) == 2000


def test_live_notion_emit_without_credentials_is_refused():
    with pytest.raises(ConfigError, match="NOTION_API_TOKEN"):
        NotionEmitter(dry_run=False).emit_lesson(request(dry_run=False))

    with pytest.raises(ConfigError, match="NOTION_PARENT_PAGE_ID"):
        NotionEmitter(token="secret", dry_run=False).emit_lesson(request(dry_run=False))


def test_live_notion_emit_refuses_a_source_read_more_than_60_minutes_ago():
    now = datetime(2026, 9, 3, 13, 1, tzinfo=UTC)
    emitter = NotionEmitter(
        token="secret",
        parent_page_id="page-123",
        dry_run=False,
        clock=lambda: now,
    )
    old = request(
        dry_run=False,
        metadata={"source_read_at": "2026-09-03T12:00:00Z"},
    )

    with pytest.raises(EmitError, match="within 60 minutes"):
        emitter.emit_lesson(old)


def test_notion_source_read_at_exactly_60_minutes_is_still_fresh():
    now = datetime(2026, 9, 3, 13, 0, tzinfo=UTC)
    emitter = NotionEmitter(clock=lambda: now)

    emitter._require_fresh_source(request(metadata={"source_read_at": "2026-09-03T12:00:00Z"}))


def test_build_emitter_resolves_names():
    config = load_config({})
    assert isinstance(build_emitter("notion", config), NotionEmitter)
    with pytest.raises(EmitError, match="unknown emitter"):
        build_emitter("sharepoint", config)


def test_the_test_double_is_not_selectable_from_the_package():
    """The fake lives in tests/, so no configuration can reach it."""
    with pytest.raises(EmitError, match="unknown emitter"):
        build_emitter("fake", load_config({}))


def test_engine_emits_the_final_lesson_through_the_seam(job_dict, engine_factory):
    from lesson_engine.job import JobFile

    job = JobFile.from_dict(job_dict)
    # the engine calls whatever satisfies the seam, config notwithstanding
    emitter = FakeEmitter()

    result = engine_factory(job, emitter=emitter).start(job)

    assert result.status == "complete"
    assert len(emitter.requests) == 1
    emitted = emitter.requests[0]
    assert emitted.dry_run is True
    assert emitted.lesson["lesson_id"] == job.lesson.lesson_id
    # the emit sees every sentinel the run accumulated, resolved by name
    assert {"lms_lesson_page", "lms_record_manifest", "delivery_manifest"} <= set(emitted.blocks)
    assert emitted.metadata["spec_stamp"]["commit_sha"].startswith("localtree-")
    assert emitted.metadata["source_read_at"].endswith("Z")


#: The only lines outside ``emitters/`` allowed to name today's destination.
#:
#: Two are documentation and one is a configured default; none of them couples
#: code to Notion. Matching is on the exact stripped line, so rewording one means
#: re-approving it here -- which is the point: the guard should notice any edit to
#: a line that mentions the destination, and only a human should wave it through.
NOTION_ALLOWED_LINES = {
    "cli.py": {
        "no API spend: the run produces a full run directory and a dry-run Notion emit.",
        'parser.add_argument("--emitter", help="emitter name (default: notion)")',
    },
    "config.py": {
        # today's default destination: a configuration choice, not an assumption
        'return str(self.get("default_emitter", "notion"))',
    },
    "job.py": {
        'PATH_NOTION: Literal["notion"] = "notion"',
        'VALID_PATHS: tuple[Literal["notion", "builder"], ...] = (PATH_NOTION, PATH_BUILDER)',
        '#: Execution surface: ``"notion"`` (legacy local/Notion emitter + notifier)',
        'path: Literal["notion", "builder"] = PATH_NOTION',
        'raw_path = data.get("path", PATH_NOTION)',
        'raise JobFileError("options.path must be either \'notion\' or \'builder\'")',
        'path: Literal["notion", "builder"] = raw_path',
    },
}


def _modules_outside_the_emitters(repo_root) -> list[tuple[str, Path]]:
    """Every shipped module the guard covers, labelled as it is allow-listed.

    Scanning the whole package rather than a hand-kept list is deliberate: an
    enumerated list is how ``cli.py`` and ``config.py`` went unchecked in the
    first place, and a module added tomorrow would go unchecked the same way.
    """
    src = repo_root / "src" / "lesson_engine"
    found = []
    for path in sorted(src.rglob("*.py")):
        if "emitters" in path.relative_to(src).parts:
            continue
        found.append(("/".join(path.relative_to(src).parts), path))
    return found


def test_notion_assumptions_do_not_leak_outside_the_emitter(repo_root):
    """A future SharePoint emitter must drop in without touching these modules.

    ``cli.py`` and ``config.py`` are in scope too. The CLI may *say* "notion" in
    help text and the config may default to it, but neither may import it, branch
    on it, or name its credentials.
    """
    modules = _modules_outside_the_emitters(repo_root)
    assert {"cli.py", "config.py"} <= {label for label, _ in modules}

    offenders: list[str] = []
    matched: dict[str, set[str]] = {}
    for label, path in modules:
        allowed = NOTION_ALLOWED_LINES.get(label, set())
        for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if "notion" not in line.lower():
                continue
            if line.strip() in allowed:
                matched.setdefault(label, set()).add(line.strip())
                continue
            offenders.append(f"{label}:{lineno}: {line.strip()}")

    assert offenders == [], "these lines name today's destination outside emitters/: " + " | ".join(
        offenders
    )

    # A stale entry silently widens the guard, so hold the allow-list exact.
    stale = {
        f"{label}: {line}"
        for label, lines in NOTION_ALLOWED_LINES.items()
        for line in lines - matched.get(label, set())
    }
    assert stale == set(), f"allow-list entries no longer present in the source: {stale}"


def test_the_shared_config_table_names_no_destination(repo_root):
    """Credentials for a destination belong to that destination."""
    assert "notion_token" not in config_module.ENV_KEYS
    assert "notion_parent_page_id" not in config_module.ENV_KEYS
    assert not any("NOTION" in name for name in config_module.ENV_KEYS.values())
    assert NotionEmitter.config_keys == {
        "notion_token": "NOTION_API_TOKEN",
        "notion_parent_page_id": "NOTION_PARENT_PAGE_ID",
    }


def test_a_new_destination_declares_and_uses_its_own_keys(tmp_path):
    """The whole point: SharePoint arrives without one line of config.py.

    ``SharePointEmitter`` lives in ``tests/fakes.py`` and the shared table has
    never heard of it, yet its credentials resolve from the environment by the
    same rules Notion's do.
    """
    for key, env_name in SharePointEmitter.config_keys.items():
        assert key not in config_module.ENV_KEYS
        assert env_name not in config_module.ENV_KEYS.values()

    env = {
        "SHAREPOINT_SITE_URL": "https://example.invalid/sites/curriculum",
        "SHAREPOINT_CLIENT_SECRET": "s3cret",
    }
    config = load_config({}, cwd=tmp_path, env=env)
    # unknown to the shared table...
    assert config.get("sharepoint_site_url") is None
    # ...and resolved once the emitter declares it
    emitter = SharePointEmitter.from_config(config.with_keys(SharePointEmitter.config_keys))

    assert isinstance(emitter, Emitter)
    assert emitter.site_url == "https://example.invalid/sites/curriculum"
    assert emitter.client_secret == "s3cret"

    result = emitter.emit_lesson(request())
    assert result.emitter == "sharepoint"
    assert result.status == STATUS_DRY_RUN


def test_build_emitter_resolves_the_selected_emitters_keys(tmp_path):
    """End to end through the seam: environment -> declaration -> emitter."""
    config = load_config(
        {},
        cwd=tmp_path,
        env={"NOTION_API_TOKEN": "tok-abc", "NOTION_PARENT_PAGE_ID": "page-9"},
    )
    # the plain config never saw them; build_emitter collects what the class asks for
    assert config.get("notion_token") is None

    emitter = build_emitter("notion", config)
    assert emitter.token == "tok-abc"
    assert emitter.parent_page_id == "page-9"


def test_build_emitter_resolves_nothing_a_destination_did_not_ask_for(tmp_path):
    """One emitter's keys stay out of another's config view."""
    config = load_config({}, cwd=tmp_path, env={"SHAREPOINT_CLIENT_SECRET": "not-yours"})
    resolved = config.with_keys(emitter_class("notion").config_keys)
    assert resolved.get("sharepoint_client_secret") is None


def test_the_package_ships_exactly_one_emitter_implementation(repo_root):
    """The interface may have many implementers; the package must ship one."""
    src = repo_root / "src" / "lesson_engine"
    implementations = []
    for path in sorted(src.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if not isinstance(node, ast.ClassDef):
                continue
            bases = {b.id for b in node.bases if isinstance(b, ast.Name)}
            if "Protocol" in bases:
                continue  # the interface itself, not an implementation
            if any(
                isinstance(child, ast.FunctionDef) and child.name == "emit_lesson"
                for child in node.body
            ):
                implementations.append(f"{path.name}:{node.name}")

    assert implementations == ["notion.py:NotionEmitter"]
