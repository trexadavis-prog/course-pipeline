"""The page a reviewer reads: one human node rendered as plain HTML.

Thin on purpose. It renders a :class:`~lesson_engine.review.packet.ReviewPacket`
into a single self-contained file with no stylesheet, script or network call,
so it opens from a run directory, an email attachment or a shared drive
without anything being deployed (#53 keeps deployment a separate decision).

It shows what the ticket asks a reviewer to have in front of them:

* the agent's output beside the inputs it was given -- the blocks named in
  the stage's ``input_contract``, so a claim can be checked against its source
  rather than trusted;
* the eval gate's verdict per criterion, with the judge's quoted evidence and
  the rule it was judged against, next to the output it judged -- and, at the
  gate over the finished lesson, next to the sign-offs that gate contradicts,
  because a reviewer asked to look again at approved work needs to see who
  approved it;
* each option bank with the count the node requires, so a choice is made
  against the real bound;
* exactly the verdicts this node offers, and who may give them;
* every earlier visit to this node, so a re-run is read next to what sent it
  back.

The page only reads. Submitting goes through :class:`ReviewDesk`, which is
what keeps the engine the single writer.
"""

from __future__ import annotations

from collections.abc import Iterable
from html import escape
from pathlib import Path

from .packet import Evidence, OptionBank, ReviewBlock, ReviewPacket, SignOff

STYLE = """
:root { color-scheme: light dark; }
body { font: 15px/1.55 system-ui, sans-serif; margin: 0 auto; max-width: 62rem; padding: 2rem 1.25rem 5rem; }
h1 { font-size: 1.5rem; margin: 0 0 .25rem; }
h2 { font-size: 1.05rem; margin: 2rem 0 .5rem; text-transform: uppercase; letter-spacing: .06em; opacity: .7; }
h3 { font-size: .95rem; margin: 1.25rem 0 .35rem; }
.sub { opacity: .65; margin: 0 0 1.5rem; }
pre { background: rgba(127,127,127,.12); padding: .75rem; border-radius: .4rem; overflow-x: auto; white-space: pre-wrap; }
table { border-collapse: collapse; width: 100%; }
td, th { border-bottom: 1px solid rgba(127,127,127,.3); padding: .4rem .5rem; text-align: left; vertical-align: top; }
.cols { display: grid; grid-template-columns: 1fr 1fr; gap: 1.25rem; }
@media (max-width: 52rem) { .cols { grid-template-columns: 1fr; } }
.tag { display: inline-block; border: 1px solid rgba(127,127,127,.5); border-radius: 1rem; padding: .05rem .6rem; font-size: .8rem; }
.pass { color: #1a7f37; } .fail { color: #b3261e; }
blockquote { border-left: 3px solid rgba(127,127,127,.4); margin: .4rem 0; padding-left: .75rem; opacity: .85; }
"""


def _e(value: object) -> str:
    return escape(str(value if value is not None else ""), quote=False)


def _block_html(block: ReviewBlock) -> str:
    mark = ' <span class="tag">edited by a human</span>' if block.edited else ""
    origin = f"from {_e(block.produced_by)}" if block.produced_by else "&nbsp;"
    return (
        f"<h3>{_e(block.name)} <span class='tag'>{_e(block.type)}</span>{mark}</h3>"
        f"<p class='sub'>{origin}</p>"
        f"<pre>{_e(block.payload)}</pre>"
    )


def _blocks_html(blocks: Iterable[ReviewBlock], empty: str) -> str:
    rendered = "".join(_block_html(block) for block in blocks)
    return rendered or f"<p class='sub'>{_e(empty)}</p>"


def _evidence_html(finding: Evidence) -> str:
    state = "pass" if finding.passed else "fail"
    word = "PASS" if finding.passed else "FAIL"
    source = ""
    if finding.source_quote:
        where = finding.source_file + (
            f" &sect; {_e(finding.source_section)}" if finding.source_section else ""
        )
        source = (
            f"<blockquote>{_e(finding.source_quote)}"
            f"<br><span class='sub'>{_e(where)}</span></blockquote>"
        )
    # Only a whole-lesson finding carries an owner, and only a failing one
    # needs an address. A passing criterion with a routing label beside it
    # would read as if something were owed.
    owner = ""
    if finding.owner and not finding.passed:
        step = f" &rarr; {_e(finding.owner_step_id)}" if finding.owner_step_id else ""
        owner = f"<div class='sub'>owner: <code>{_e(finding.owner)}</code>{step}</div>"
    return (
        f"<tr><td><span class='{state}'>{word}</span></td>"
        f"<td><strong>{_e(finding.criterion_id)}</strong> {_e(finding.title)}"
        f"<div>{_e(finding.rule)}</div>{source}{owner}</td>"
        f"<td>{_e(finding.reason)}"
        + (f"<blockquote>{_e(finding.evidence)}</blockquote>" if finding.evidence else "")
        + "</td></tr>"
    )


def _sign_off_html(signed: tuple[SignOff, ...]) -> str:
    """The decisions this gate's verdict stands beside."""
    if not signed:
        return ""
    rows = "".join(
        f"<tr><td>{_e(s.label)}</td><td>{_e(s.status)}</td>"
        f"<td>{_e(s.reviewer)}{(' (' + _e(s.role) + ')') if s.role else ''}</td>"
        f"<td>{_e(s.at)}</td><td>{_e(s.notes)}</td></tr>"
        for s in signed
    )
    return (
        "<h2>Already approved by</h2>"
        "<p>This lesson cleared these decisions before the gate ran. The gate does "
        "not undo them and it will not send an agent back on its own; what happens "
        "next is yours to decide.</p>"
        f"<table><tr><th>node</th><th>outcome</th><th>who</th><th>when</th><th>note</th></tr>{rows}</table>"
    )


def _bank_html(bank: OptionBank) -> str:
    rows = "".join(
        f"<tr><td>{_e(option.get('id'))}</td><td>{_e(option.get('title') or option.get('label') or '')}</td>"
        f"<td>{_e(option.get('summary') or option.get('text') or '')}</td></tr>"
        for option in bank.options
    )
    return (
        f"<h3>{_e(bank.target)} <span class='tag'>keep {_e(bank.bound)}</span></h3>"
        f"<p class='sub'>chosen from {_e(bank.source)}</p>"
        f"<table><tr><th>id</th><th>option</th><th>detail</th></tr>{rows}</table>"
    )


def render(packet: ReviewPacket) -> str:
    """The whole page, as one string of HTML."""
    lesson = " &middot; ".join(
        f"{_e(k)} {_e(v)}" for k, v in sorted(packet.lesson.items()) if v not in (None, "")
    )
    seats = ", ".join(_e(seat) for seat in packet.seats) or "nobody is seated here"
    verdicts = "".join(f"<li><code>{_e(v)}</code></li>" for v in packet.verdicts)

    gate = ""
    if packet.gate:
        state = "passed" if packet.gate.passed else "did not pass"
        rows = "".join(_evidence_html(f) for f in packet.gate.findings)
        if packet.gate.whole_scope:
            owners = ", ".join(_e(step) for step in packet.gate.owners)
            # A whole-lesson gate judges no one step, so saying "judging <step>"
            # would name the wrong thing. What matters instead is that a FAIL
            # holds delivery, and which agents the findings belong to.
            where = (
                f"read the finished {_e(packet.gate.scope)} across every agent that built it. "
                + (
                    "A lesson that does not pass here does not go out."
                    if not packet.gate.passed
                    else ""
                )
                + (f" The findings belong to {owners}." if owners else "")
            )
        else:
            where = f"judging {_e(packet.gate.judged_step_id)}."
        gate = (
            f"<h2>The judge's verdict</h2>"
            f"<p>{_e(packet.gate.label)} {state} on attempt {packet.gate.attempt}, "
            f"{where}</p>"
            + (
                f"<table><tr><th></th><th>criterion</th><th>what the judge saw</th></tr>{rows}</table>"
                if rows
                else "<p class='sub'>The judge recorded no per-criterion findings.</p>"
            )
        )

    banks = ""
    if packet.banks:
        banks = "<h2>Choose from the bank</h2>" + "".join(_bank_html(b) for b in packet.banks)

    history = ""
    if packet.history:
        rows = "".join(
            f"<tr><td>{visit.attempt}</td><td>{_e(visit.at)}</td><td>{_e(visit.status)}</td>"
            f"<td>{_e(visit.reviewer)}</td><td>{_e(visit.notes)}</td></tr>"
            for visit in packet.history
        )
        history = (
            "<h2>Earlier decisions at this node</h2>"
            f"<table><tr><th>#</th><th>when</th><th>outcome</th><th>who</th><th>note</th></tr>{rows}</table>"
        )

    defects = ""
    if packet.offers("send_back") and packet.defect_categories:
        rows = "".join(
            f"<tr><td><code>{_e(name)}</code></td><td>{_e(owner)}</td></tr>"
            for name, owner in sorted(packet.defect_categories.items())
        )
        defects = (
            "<h2>Sending it back</h2>"
            "<p>Name the defect category. Only the skill that owns it runs again; "
            "your note is quoted to it word for word.</p>"
            f"<table><tr><th>category</th><th>re-runs</th></tr>{rows}</table>"
        )

    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{_e(packet.label)} &mdash; {_e(packet.run_id)}</title>
<style>{STYLE}</style></head><body>
<h1>{_e(packet.label)}</h1>
<p class="sub">{lesson or "this run"} &middot; attempt {packet.attempt} &middot;
reviewing {_e(packet.reviewed_step_id or "nothing upstream")}
{("(skill " + _e(packet.skill_version) + ")") if packet.skill_version else ""}<br>
Seats: {seats}. Lane {_e(packet.lane)}, run {_e(packet.run_id)}.</p>

<h2>What you may do here</h2>
<ul>{verdicts}</ul>

{gate}
{_sign_off_html(packet.sign_offs)}

<h2>The output under review</h2>
<div class="cols">
<div><h3 class="sub">What the agent produced</h3>{_blocks_html(packet.outputs, "This node has no stage output on file yet.")}</div>
<div><h3 class="sub">What it was given</h3>{_blocks_html(packet.inputs, "This stage read no upstream blocks.")}</div>
</div>

{banks}
{defects}
{history}
</body></html>
"""


def write(packet: ReviewPacket, path: str | Path | None = None) -> Path:
    """Render the page into the run directory (``review/<node>-<attempt>.html``)."""
    target = (
        Path(path)
        if path
        else Path(packet.run_dir) / "review" / f"{packet.checkpoint}-{packet.attempt}.html"
    )
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(render(packet), encoding="utf-8")
    return target


__all__ = ["STYLE", "render", "write"]
