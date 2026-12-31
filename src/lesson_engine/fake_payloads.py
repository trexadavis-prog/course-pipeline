"""What the fake agent puts inside each sentinel block (2027-28 workflow & Dec 17 template).

Split out of :mod:`lesson_engine.generators` so that editing a fake lesson's words
never touches the file that holds the live Vertex adapters. This module is the
mock run mode's content, nothing else: it composes payloads, and it neither
spawns anything nor decides whether a stage runs.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Callable, Mapping, Sequence
from typing import Any, Protocol, runtime_checkable

from .sentinels import SentinelBlock, SentinelSpec


@runtime_checkable
class PayloadRequest(Protocol):
    """Structural request view consumed by :class:`FakePayloads`."""

    @property
    def step_id(self) -> str: ...

    @property
    def inputs(self) -> Mapping[str, SentinelBlock]: ...

    @property
    def context(self) -> Mapping[str, Any]: ...

    @property
    def fingerprint(self) -> str: ...


_FAKE_TERMS = (
    "photosynthesis",
    "chloroplast",
    "stomata",
    "transpiration",
    "respiration",
    "glucose",
    "chlorophyll",
    "xylem",
    "phloem",
    "membrane",
    "catalyst",
    "equilibrium",
)

_DEFAULT_BREAKS: tuple[str, str] = ("BREAK-1", "BREAK-2")
_ASSIGNMENT_LESSONS = (4, 8)
_OBJECTIVE_RE = re.compile(r"(?m)^\s*([123])\.\s+(.+?)\s*$")
_VIDEO_SEG_RE = re.compile(
    r"(?im)^[ \t]*#{1,4}[ \t]*\**(?:Research[ \t]+)?(?:Video|Segment|Learn It)[ \t]*#?(\d+)\b[^\n]*$"
)
_RR_HEADING_RE = re.compile(r"(?im)^[ \t]*#{1,4}[ \t]*\**Reason\s*(?:&|and)\s*Relate\b")

_DEFAULT_OBJECTIVES = (
    "Explain how flowing water erodes rock and carries sediment downstream.",
    "Compare steep mountain channels with wide floodplain valleys.",
    "Trace how deposited sediment builds fertile deltas where rivers slow.",
)


def _norm_phase(phase: Any) -> str:
    p = str(phase or "").strip()
    return p if p in ("1", "2", "3") else "2"


def _selected_option_ids(block: SentinelBlock | None) -> tuple[str, ...]:
    if block is None:
        return ()
    try:
        data = json.loads(block.payload)
    except json.JSONDecodeError:
        return ()
    if not isinstance(data, Mapping):
        return ()
    return tuple(
        str(option["id"])
        for option in data.get("options") or ()
        if isinstance(option, Mapping) and option.get("id")
    )


def _module_breaks(inputs: Mapping[str, SentinelBlock]) -> tuple[str, ...]:
    approved = _selected_option_ids(inputs.get("breaks_selected"))
    if approved:
        return approved
    return _DEFAULT_BREAKS


def _extract_objectives(script_block: SentinelBlock | None) -> list[str]:
    if script_block is not None:
        found: dict[str, str] = {}
        for m in _OBJECTIVE_RE.finditer(script_block.payload):
            num = m.group(1)
            if num not in found:
                found[num] = " ".join(m.group(2).split())
            if len(found) == 3:
                return [found["1"], found["2"], found["3"]]
    return list(_DEFAULT_OBJECTIVES)


# --------------------------------------------------------------------------
# Stage 0: Course Map
# --------------------------------------------------------------------------
def _course_map(request: PayloadRequest) -> str:
    ctx = request.context
    title = str(ctx.get("title") or "Earth Systems and Landforms")
    lines = [
        f"# Course Map — {title}",
        "",
        "## Course Overview",
        "",
        "- **Anchoring Question:** How do natural forces shape landscapes and communities over time?",
        "- **Big Ideas:** Flowing water, rock layers, weather patterns, and human stewardship.",
        "- **Pacing & Assessment Overview:** Four 8-lesson units (32 lessons total) with formative checks and unit projects.",
        "- **Cross-Curricular Connections:** Earth science observation paired with geographical map reading.",
        "",
    ]
    for u in range(1, 5):
        lines += [
            f"## Unit {u}: Investigating System {u}",
            "",
            f"- **Essential Question:** What drives change across Unit {u} landscapes?",
            f"- **Role in Course Arc:** Builds directly on prior observations to deepen causal reasoning in Unit {u}.",
            "- **Know-Do-Become:** Understand key processes, model landforms, and practice patient observation.",
            f"- **End-of-Unit Assessment Direction:** Unit {u} synthesis project milestone and concept check.",
            "",
        ]
        for l_idx in range(1, 9):
            lines += [
                f"### Unit {u} / Lesson {l_idx}: Exploring Process {u}.{l_idx}",
                "",
                f"- **Learning Objective:** Explain mechanism {u}.{l_idx} using observable evidence from water and rock.",
                f"- **Core Content:** Guided investigation of process {u}.{l_idx} across landforms.",
                f"- **Essential Vocabulary:** landform_{u}_{l_idx}, process_{u}_{l_idx}",
                f"- **Core Assessment Target:** Identify cause and effect in mechanism {u}.{l_idx}.",
                "",
            ]
    return "\n".join(lines).rstrip() + "\n"


# --------------------------------------------------------------------------
# Stage 1.1: Learn It Script & Option Banks
# --------------------------------------------------------------------------
def _gospel_bridge_options(
    lesson_id: str, phase: str = "", breaks: Sequence[str] = ()
) -> list[dict[str, Any]]:
    return [
        {
            "id": "A",
            "title": "Steadiness under pressure",
            "text": (
                f"Option A for {lesson_id} connects the science to steadiness under pressure. "
                "The disciples kept rowing through the storm long before the calm arrived. "
                "A learner who keeps working when the answer is unclear is doing the same thing."
            ),
        },
        {
            "id": "B",
            "title": "Small things done well",
            "text": (
                f"Option B for {lesson_id} connects the science to small things done faithfully. "
                "By small and simple things are great things brought to pass in every field. "
                "Careful measurement is a small thing that carries the whole experiment."
            ),
        },
        {
            "id": "C",
            "title": "Seeing what is really there",
            "text": (
                f"Option C for {lesson_id} connects the science to honest observation of the world. "
                "The glass through which we see darkly clears a little with every honest look. "
                "Recording what happened rather than what was hoped is an act of integrity."
            ),
        },
    ]


def _break_proposals(
    lesson_id: str, phase: str = "", breaks: Sequence[str] = ()
) -> list[dict[str, Any]]:
    return [
        {
            "id": f"BREAK-{number}",
            "after_segment": number,
            "manifest": {
                "activity": (
                    f"Break {number} for {lesson_id} pauses the recording so the learner can "
                    f"{activity} before the next segment begins."
                ),
                "materials": materials,
                "minutes": 3 + number,
            },
        }
        for number, activity, materials in (
            (1, "sketch what they just heard in their notebook", ["notebook", "pencil"]),
            (2, "predict what the next demonstration will show", ["prediction card"]),
            (3, "explain the main idea aloud to someone nearby", []),
        )
    ]


def _learn_it_script(lesson_id: str, phase: str = "", breaks: Sequence[str] = ()) -> str:
    o1, o2, o3 = _DEFAULT_OBJECTIVES
    return (
        "# Introduction\n\n"
        "- Learning Objectives\n"
        "  **Learning Objectives:**\n\n"
        f"  1. {o1}\n"
        f"  2. {o2}\n"
        f"  3. {o3}\n\n"
        "  **Faith Connection:** Steady daily faithfulness shapes character just as steady water shapes stone.\n\n"
        "# Research\n\n"
        "## Learn It #1\n\n"
        "**Link:** https://youtu.be/dQw4w9WgXcQ\n\n"
        "**Transcript:**\n\n"
        f"Look closely at this stream channel for lesson {lesson_id}. When rain falls on a steep hillside, "
        "flowing water gathers speed and loosens tiny grains of rock through **erosion**.\n\n"
        "Each grain of **sediment** tumbles forward in the current, bumping smooth pebbles along the streambed "
        "as gravity pulls the water downhill.\n\n"
        "⏸️ BREAK 1: Check It\n\n"
        "## Learn It #2\n\n"
        "**Link:** https://youtu.be/abc123XYZ00\n\n"
        "**Transcript:**\n\n"
        "High in the mountains, a fast stream cuts a narrow V-shaped canyon straight into solid bedrock.\n\n"
        "Farther downstream, the slope flattens out, so the river winds across a broad floodplain valley "
        "and sorts heavier gravel from finer sand.\n\n"
        "⏸️ BREAK 2: Apply It\n\n"
        "## Learn It #3\n\n"
        "**Link:** https://vimeo.com/123456789\n\n"
        "**Transcript:**\n\n"
        "Where the river finally meets a calm lake or ocean, the current slows down and drops its load.\n\n"
        "Layer upon layer of fine silt settles out to build a fan-shaped **delta** rich with nutrients.\n\n"
        "⏸️ BREAK 3: Optional Extension\n\n"
        "## Learn It #4\n\n"
        "**Link:** https://vimeo.com/987654321\n\n"
        "**Transcript:**\n\n"
        "From mountain **erosion** to drifting **sediment** and a growing **delta**, one continuous path of "
        "moving water reshapes the land step by step.\n"
    )


# --------------------------------------------------------------------------
# Stage 1.2: Reason & Relate + Faith Hooks
# --------------------------------------------------------------------------
_BRIDGE_INSTRUCTIONS_BOILERPLATE = (
    "Weave faith connections throughout the lesson as appropriate (the Faith Hook’s "
    "recommended block is one helpful option). Use the Apply It activities to build "
    "understanding of the principle and strengthen students' relationship with Christ. "
    "Leading with the Spirit, invite active group discussion and bear your own witness "
    "of Gospel truth."
)


def _selected_bridge_statement(inputs: Mapping[str, SentinelBlock]) -> str:
    block = inputs.get("gospel_bridge_selected")
    if block is not None:
        try:
            data = json.loads(block.payload)
        except ValueError:
            data = None
        if isinstance(data, Mapping):
            for option in data.get("options") or ():
                if isinstance(option, Mapping):
                    text = str(option.get("text") or "").strip()
                    if text:
                        return text
    return "Consistent daily care shapes rock and character alike."


def _reason_relate_module(request: PayloadRequest) -> str:
    bridge = _selected_bridge_statement(request.inputs)
    return (
        "# Reason & Relate\n\n"
        "<toggle>\n"
        "Bridge\n\n"
        f"**Bridge Statement:** {bridge}\n\n"
        f"**Instructions:** {_BRIDGE_INSTRUCTIONS_BOILERPLATE}\n"
        "</toggle>\n\n"
        "<toggle>\n"
        "Learn It\n\n"
        "**Audience:** Student\n\n"
        "**Link:** https://youtu.be/rrLessonVid1\n\n"
        "**Transcript:**\n\n"
        "Think back to the steady process you observed in Research.\n\n"
        f"{bridge}\n\n"
        'In 2 Nephi 28:30, Nephi teaches that the Lord gives "line upon line, precept upon precept."\n\n'
        'Elder Dieter F. Uchtdorf reminded us, "Patience means active waiting and enduring."\n\n'
        "Pause for a moment and consider when small, faithful effort helped you grow.\n\n"
        "Open your notebook and record one quiet step you want to practice this week.\n"
        "</toggle>\n\n"
        "<toggle>\n"
        "Apply It\n\n"
        "**DISCUSSION**\n\n"
        "**Block Title:** Steadiness in Daily Practice\n\n"
        '**Expand Learning:** In 2 Nephi 28:30, Nephi teaches that God gives truth '
        '"line upon line, precept upon precept, here a little and there a little." '
        "When have you noticed small, steady effort helping you understand something hard?\n\n"
        "**Follow-up:** What helps you keep going before you can see the finished result?\n\n"
        "**Possible Answers & Instructions:** Listen for everyday examples of patience and "
        "avoid claiming that physical science proves spiritual doctrine.\n\n"
        "**ACTIVITY**\n\n"
        "**Audience:** Teacher\n\n"
        "**Block Title:** Building Line Upon Line\n\n"
        "**Title:** Line Upon Line Sorting\n\n"
        "**Instructions:** Read 2 Nephi 28:30 aloud and invite learners to sort three daily "
        "habits by how each builds spiritual steadiness over time.\n\n"
        "**Link:** https://www.churchofjesuschrist.org/study/scriptures/bofm/2-ne/28?lang=eng&id=p30#p30\n\n"
        "**Teacher Notes:** Keep the comparison grounded in Nephi's words.\n\n"
        "**Online Accommodations:** Invite learners to post their sorted order in the chat.\n\n"
        "**ACTIVITY**\n\n"
        "**Audience:** Student\n\n"
        "**Block Title:** Building Line Upon Line\n\n"
        "**Title:** Line Upon Line Sorting\n\n"
        "**Instructions:** Read 2 Nephi 28:30 and put three daily habits in order of how "
        "you can practice them one step at a time.\n\n"
        "**Link:** https://www.churchofjesuschrist.org/study/scriptures/bofm/2-ne/28?lang=eng&id=p30#p30\n\n"
        "**NOTEBOOK**\n\n"
        "**Block Title:** Quiet Observation\n\n"
        '**Prompt:** Elder Dieter F. Uchtdorf taught in "Of Things That Matter Most" '
        '(Oct. 2010) that "patience means active waiting and enduring." '
        "What is one small, faithful step you choose to take this week, and how will you begin?\n"
        "</toggle>\n"
    )


def _faith_hooks(lesson_id: str, phase: str = "", breaks: Sequence[str] = ()) -> str:
    return (
        "<toggle>\n"
        "Check It\n\n"
        "**FAITH HOOK**\n\n"
        "**Prompt:** As you saw in Learn It 1, steady forces reshape a landscape "
        "gradually; how can small daily choices shape who you are becoming?\n"
        "</toggle>\n\n"
        "<toggle>\n"
        "Apply It\n\n"
        "**FAITH HOOK**\n\n"
        "**Prompt:** How does the pattern in Learn It 2 connect to receiving truth "
        "line upon line when an answer takes time?\n\n"
        "**Recommended Block:** DISCUSSION: Steadiness in Daily Practice\n"
        "</toggle>\n"
    )


def _reason_relate_sources(request: PayloadRequest) -> str:
    return json.dumps(
        {
            "version": 1,
            "sources": [
                {
                    "id": "S1",
                    "type": "SCRIPTURE",
                    "reference": "2 Nephi 28:30",
                    "url": "https://www.churchofjesuschrist.org/study/scriptures/bofm/2-ne/28?lang=eng&id=p30#p30",
                },
                {
                    "id": "S2",
                    "type": "QUOTE",
                    "reference": "Dieter F. Uchtdorf, Of Things That Matter Most, Oct. 2010",
                    "url": "https://www.churchofjesuschrist.org/study/general-conference/2010/10/of-things-that-matter-most?lang=eng",
                },
                {
                    "id": "S3",
                    "type": "VIDEO",
                    "title": "Patterns of Light: Spirit of Revelation",
                    "url": "https://media2.ldscdn.org/assets/youth/patterns-of-light-spirit-of-revelation-1080p-eng.mp4",
                },
            ],
        },
        indent=2,
    )


def _reason_relate_teacher_script(
    lesson_id: str, phase: str = "", breaks: Sequence[str] = ()
) -> str:
    return (
        "## Reason & Relate — Recommended Teacher Script\n\n"
        "Think back to the steady mechanism you explored in Research.\n\n"
        'In 2 Nephi 28:30, Nephi teaches that God gives truth "line upon line, precept upon precept."\n\n'
        'Elder Dieter F. Uchtdorf taught, "Patience means active waiting and enduring."\n\n'
        "*[Pause for quiet reflection.]*\n\n"
        "Record one small step you want to practice this week.\n"
    )


# --------------------------------------------------------------------------
# Stage 2: Production Handoff (`props_page`, `scripts_page`, manifest)
# --------------------------------------------------------------------------
def _props_page(request: PayloadRequest) -> str:
    lesson_id = str(request.context.get("lesson_id") or "u01-l01")
    return (
        f"# Production Props & Pre-Filming Materials — {lesson_id}\n\n"
        "## On-Camera Props\n\n"
        "- **Clear glass cylinder** — Video #1 stream sediment demonstration\n"
        "- **Sandstone pebble tray** — Video #2 channel carving demonstration\n\n"
        "## Pre-Filming Materials List\n\n"
        "- 1 pitcher of tap water — Video #1\n"
        "- ½ cup coarse river sand — Video #2\n\n"
        "## On-Camera Printables\n\n"
        "- None required on camera for this lesson.\n"
    )


def _scripts_page(request: PayloadRequest) -> str:
    breaks = _module_breaks(request.inputs)
    seg_count = 4 if len(breaks) >= 3 else 3
    base_segments = [
        (
            "When rain falls on a steep hillside, flowing water gathers speed and loosens "
            "tiny grains of rock through **erosion**.\n\n"
            "Each grain of **sediment** tumbles forward in the current as gravity pulls the water downhill."
        ),
        (
            "High in the mountains, a fast stream cuts a narrow V-shaped canyon straight into bedrock.\n\n"
            "Farther downstream, the slope flattens out so the river winds across a wide floodplain valley."
        ),
        (
            "Where the river meets a calm bay, the current slows down and drops its load.\n\n"
            "Layer upon layer of fine silt settles out to build a fan-shaped **delta**."
        ),
        (
            "From mountain **erosion** to drifting **sediment** and a growing **delta**, moving water "
            "connects every landform in the watershed."
        ),
    ]
    out = ["# Teleprompter Scripts", ""]
    for idx in range(seg_count):
        out += [
            f"## Video #{idx + 1}",
            "",
            base_segments[idx],
            "",
        ]
    out += [
        "## Reason & Relate — Recommended Teacher Script",
        "",
        "Think back to the steady mechanism you explored in Research.",
        "",
        'In 2 Nephi 28:30, Nephi teaches that God gives truth "line upon line, precept upon precept."',
        "",
    ]
    return "\n".join(out).rstrip() + "\n"


def _production_handoff_manifest(request: PayloadRequest) -> str:
    breaks = _module_breaks(request.inputs)
    seg_count = 4 if len(breaks) >= 3 else 3
    return json.dumps(
        {
            "version": 1,
            "lesson_id": request.context.get("lesson_id", "u01-l01"),
            "approved_breaks": len(breaks),
            "recorded_segments": seg_count,
            "reason_and_relate_included": True,
            "prop_count": 2,
            "media_count": 0,
            "materials_list_count": 2,
            "printables_required": False,
            "media_links_verified": True,
            "upstream_conflicts": [],
            "props_page_link": "local://props_page",
            "scripts_page_link": "local://scripts_page",
            "Ready for Agent 3 · Skill 3.1": "Yes",
        },
        indent=2,
    )


# --------------------------------------------------------------------------
# Stage 3.1 (`apply_it_option_bank`) & Stage 3.2 (`research_modules_final`, `materials_module`)
# --------------------------------------------------------------------------
def _merged_three_learn_its(scripts_block: SentinelBlock | None) -> list[str]:
    if scripts_block is not None:
        rr = _RR_HEADING_RE.search(scripts_block.payload)
        head = scripts_block.payload[: rr.start()] if rr else scripts_block.payload
        matches = list(_VIDEO_SEG_RE.finditer(head))
        if matches:
            segs: list[str] = []
            for idx, m in enumerate(matches):
                end = matches[idx + 1].start() if idx + 1 < len(matches) else len(head)
                chunk = re.sub(r"\[[^\]\n]+\]", "", head[m.end() : end]).strip()
                chunk = re.sub(r"\n{3,}", "\n\n", chunk)
                segs.append(chunk)
            if len(segs) == 4:
                return [f"{segs[0]}\n\n{segs[1]}", segs[2], segs[3]]
            if len(segs) >= 3:
                return segs[:3]
    return [
        "When rain falls on a steep hillside, flowing water loosens tiny grains of rock through **erosion**.",
        "High in the mountains, a fast stream cuts a narrow canyon before winding across a wide floodplain valley.",
        "Where the river slows at a calm bay, settling **sediment** builds a fertile **delta**.",
    ]


def _project_shell_markdown() -> str:
    return (
        "- Project\n"
        "  **Title:** Watershed Landform Model\n\n"
        "  **Instructions:** https://resources.example.org/projects/u1-step-guide\n\n"
        "  **Instructions richtext:** Shape the next section of your watershed model to show where fast water erodes and slow water deposits.\n\n"
        "  **Workbook:** https://resources.example.org/projects/u1-workbook.pdf\n\n"
        "  **Printable:** https://resources.example.org/projects/u1-printable.pdf\n\n"
        "  **Project Overview:** https://resources.example.org/projects/u1-overview.mp4\n"
    )


def _vocabulary_markdown() -> str:
    return (
        "**VOCABULARY**\n\n"
        "- Vocabulary List\n"
        "  <u>**Objective 1 Terms**</u>\n\n"
        "  - **erosion** — wearing away rock and soil by moving water\n"
        "  - **sediment** — small bits of rock and mineral carried by currents\n\n"
        "  <u>**Objective 2 Terms**</u>\n\n"
        "  - **floodplain** — flat valley floor shaped by winding river channels\n\n"
        "  <u>**Objective 3 Terms**</u>\n\n"
        "  - **delta** — fan-shaped landform built where river water slows and drops silt"
    )


def _apply_it_option_bank_payload(request: PayloadRequest) -> str:
    phase = _norm_phase(request.context.get("phase"))
    objs = _extract_objectives(request.inputs.get("learn_it_script"))
    learn_its = _merged_three_learn_its(request.inputs.get("scripts_page"))

    act_labels_apply = ("(Movement)", "(Participation)") if phase == "1" else ("(Experiment)", "(Build)")
    act_labels_review = ("(Movement)", "(Participation)") if phase == "1" else ("(Competition)", "(Bring Back)")

    # Every option carries unique sentences so RejectedContentLeakGate never sees
    # unselected option sentences inside Stage 3.2, Stage 4, or Stage 5 outputs.
    options: list[dict[str, Any]] = [
        {
            "id": "CI-KC-A",
            "module": "Check It",
            "break_id": "BREAK-1",
            "category": "KNOWLEDGE CHECK",
            "letter": "A",
            "rank": 1,
            "body": (
                "**KNOWLEDGE CHECK**\n\n"
                "**Review Question:** What happens to loose pebbles when swift hillside runoff sweeps over them?\n\n"
                "**Possible Answers:** Swift runoff lifts loose pebbles and tumbles them downslope."
            ),
        },
        {
            "id": "CI-KC-B",
            "module": "Check It",
            "break_id": "BREAK-1",
            "category": "KNOWLEDGE CHECK",
            "letter": "B",
            "rank": 2,
            "body": (
                "**KNOWLEDGE CHECK**\n\n"
                "**Review Question:** How does gravity help a raindrop carve a tiny groove in bare soil?\n\n"
                "**Possible Answers:** Gravity pulls the raindrop downhill so its motion scrapes soil grains loose."
            ),
        },
        {
            "id": "CI-NB-A",
            "module": "Check It",
            "break_id": "BREAK-1",
            "category": "NOTEBOOK",
            "letter": "A",
            "rank": 1,
            "body": (
                "**NOTEBOOK**\n\n"
                "**Prompt:** Draw a raindrop landing on a steep ridge and add arrows showing which way loose sand travels."
            ),
        },
        {
            "id": "CI-NB-B",
            "module": "Check It",
            "break_id": "BREAK-1",
            "category": "NOTEBOOK",
            "letter": "B",
            "rank": 2,
            "body": (
                "**NOTEBOOK**\n\n"
                "**Prompt:** Write one sentence explaining why muddy puddle water turns clear after sitting overnight."
            ),
        },
        # Apply It (13 options)
        {
            "id": "AI-KC-A",
            "module": "Apply It",
            "break_id": "BREAK-2",
            "category": "KNOWLEDGE CHECK",
            "letter": "A",
            "rank": 1,
            "body": (
                "**KNOWLEDGE CHECK**\n\n"
                "**Review Question:** Why does a mountain gorge look narrow while a lowland river valley spreads wide?\n\n"
                "**Possible Answers:** Steep slopes drive downward cutting whereas gentle slopes let water meander sideways."
            ),
        },
        {
            "id": "AI-KC-B",
            "module": "Apply It",
            "break_id": "BREAK-2",
            "category": "KNOWLEDGE CHECK",
            "letter": "B",
            "rank": 2,
            "body": (
                "**KNOWLEDGE CHECK**\n\n"
                "**Review Question:** Which size of rock particle settles first when a fast river enters a gentle bend?\n\n"
                "**Possible Answers:** Heavy cobbles drop out first while lighter silt drifts farther downstream."
            ),
        },
        {
            "id": "AI-DI-A",
            "module": "Apply It",
            "break_id": "BREAK-2",
            "category": "DISCUSSION",
            "letter": "A",
            "rank": 1,
            "body": (
                "**DISCUSSION**\n\n"
                "**Expand Learning:** If a town builds houses right beside a winding riverbank, what problem could arise after ten rainy springs?\n\n"
                "**Follow-up:** Who should pay to protect roads near a shifting river bend?\n\n"
                "**Possible Answers & Instructions:** Listen for ideas about eroding outer banks and weighing safety costs fairly."
            ),
        },
        {
            "id": "AI-DI-B",
            "module": "Apply It",
            "break_id": "BREAK-2",
            "category": "DISCUSSION",
            "letter": "B",
            "rank": 2,
            "body": (
                "**DISCUSSION**\n\n"
                "**Expand Learning:** Why might farmers prize land on a floodplain even though high water visits it in spring?\n\n"
                "**Follow-up:** How could a family garden gain from fresh silt without losing seedlings?\n\n"
                "**Possible Answers & Instructions:** Highlight the tradeoff between nutrient-rich soil and seasonal flooding."
            ),
        },
        {
            "id": "AI-AC-A",
            "module": "Apply It",
            "break_id": "BREAK-2",
            "category": "ACTIVITY",
            "letter": "A",
            "rank": 1,
            "body": (
                f"**ACTIVITY {act_labels_apply[0]}**\n\n"
                "**Title:** Slope Speed Pour\n\n"
                "**Instructions:** Prop one baking pan at a steep tilt and a second pan nearly flat, then trickle water down damp cornmeal.\n\n"
                "**Link:** https://resources.example.org/handouts/slope-pour.pdf\n\n"
                "**Teacher Notes:** Set a towel beneath the lower edge before pouring.\n\n"
                "**Answer Key:** The steeper pan carves a deeper, straighter trench.\n\n"
                "**Online Accommodations:** Tilt a hardcover book on camera and trace the path dry rice takes at two angles."
            ),
        },
        {
            "id": "AI-AC-B",
            "module": "Apply It",
            "break_id": "BREAK-2",
            "category": "ACTIVITY",
            "letter": "B",
            "rank": 2,
            "body": (
                f"**ACTIVITY {act_labels_apply[1]}**\n\n"
                "**Title:** Valley Profile Fold\n\n"
                "**Instructions:** Crease cardstock into a sharp mountain V-canyon and a wide U-floodplain, then label where currents rush or slow.\n\n"
                "**Link:** https://resources.example.org/handouts/valley-fold.pdf\n\n"
                "**Teacher Notes:** Check that labels match slope steepness.\n\n"
                "**Answer Key:** Fast water sits in the narrow crease; slow water sits on the flat strip.\n\n"
                "**Online Accommodations:** Hold your folded valley card toward the webcam and point to the slower zone."
            ),
        },
        {
            "id": "AI-EX-1",
            "module": "Apply It",
            "break_id": "BREAK-2",
            "category": "EXPLORE",
            "rank": 1,
            "body": (
                "**VIDEO**\n\n"
                "**Block Title:** Flume Lab Timelapse\n\n"
                "**Instructions:** Watch how a laboratory flume forms river bends in thirty seconds.\n\n"
                "**Link:** https://youtu.be/flumeLabVid1"
            ),
        },
        {
            "id": "AI-EX-2",
            "module": "Apply It",
            "break_id": "BREAK-2",
            "category": "EXPLORE",
            "rank": 2,
            "body": (
                "**EXPLORE LINK**\n\n"
                "**Block Title:** Live Streamflow Map\n\n"
                "**Instructions:** Find one river gauge near your region and read today's water height.\n\n"
                "**Link:** https://waterdata.usgs.gov/nwis"
            ),
        },
        {
            "id": "AI-EX-3",
            "module": "Apply It",
            "break_id": "BREAK-2",
            "category": "EXPLORE",
            "rank": 3,
            "body": (
                "**EXPLORE LINK**\n\n"
                "**Block Title:** River Delta From Orbit\n\n"
                "**Instructions:** Trace the branching channels where muddy water meets ocean waves.\n\n"
                "**Link:** https://earthobservatory.nasa.gov/features"
            ),
        },
        {
            "id": "AI-EX-4",
            "module": "Apply It",
            "break_id": "BREAK-2",
            "category": "EXPLORE",
            "rank": 4,
            "body": (
                "**EXPLORE**\n\n"
                "**Block Title:** Comparing Two Valleys\n\n"
                "**Instructions:** Notice the sheer canyon walls carved by steep desert rapids.\n\n"
                "**Link:** https://www.nps.gov/grca/index.htm\n\n"
                "**Instructions 2:** Contrast those cliffs with the broad meadow meanders in a flat valley.\n\n"
                "**Link 2:** https://www.nps.gov/yell/index.htm"
            ),
        },
        {
            "id": "AI-LF-1",
            "module": "Apply It",
            "break_id": "BREAK-2",
            "category": "LOOK FOR",
            "rank": 1,
            "body": (
                "**LOOK FOR**\n\n"
                "**Prompt:** [To be added by instructor]\n\n"
                "**Images:**\n\n"
                "**Image Key:**"
            ),
        },
        {
            "id": "AI-NB-A",
            "module": "Apply It",
            "break_id": "BREAK-2",
            "category": "NOTEBOOK",
            "letter": "A",
            "rank": 1,
            "body": (
                "**NOTEBOOK**\n\n"
                "**Prompt:** Sketch side-by-side cross-sections of a mountain canyon and a lowland floodplain."
            ),
        },
        {
            "id": "AI-NB-B",
            "module": "Apply It",
            "break_id": "BREAK-2",
            "category": "NOTEBOOK",
            "letter": "B",
            "rank": 2,
            "body": (
                "**NOTEBOOK**\n\n"
                "**Prompt:** Describe one clue on a hiking trail that reveals rainwater flowed there last week."
            ),
        },
    ]

    if phase == "1":
        keywords = ("1. Erosion", "2. Valleys", "3. Deltas")
        verbs = (
            ("Hop in place like tumbling pebbles", "Clap softly as pebbles settle"),
            ("Stretch arms narrow for a canyon", "Spread arms wide for a valley"),
            ("Tip hands forward like a river mouth", "Stack palms to build delta layers"),
        )
        for obj_idx, (kw, pair_prompts) in enumerate(zip(keywords, verbs, strict=True), start=1):
            for l_idx, letter in enumerate(("A", "B")):
                options.append(
                    {
                        "id": f"RI-O{obj_idx}-{letter}",
                        "module": "Review It",
                        "category": "ACTIVITY",
                        "letter": letter,
                        "rank": l_idx + 1,
                        "body": (
                            f"**ACTIVITY {act_labels_review[l_idx]}**\n\n"
                            f"**Block Title:** {kw}\n\n"
                            f"**Title:** Objective {obj_idx} Motion {letter}\n\n"
                            f"**Instructions:** {pair_prompts[l_idx]} while naming what the water does in step {obj_idx}.\n\n"
                            f"**Link:** https://resources.example.org/handouts/p1-obj{obj_idx}-{letter.lower()}.pdf\n\n"
                            f"**Teacher Notes:** Keep movements brisk for Objective {obj_idx} option {letter}.\n\n"
                            f"**Answer Key:** Learner names the water action for {kw}.\n\n"
                            f"**Online Accommodations:** Show the hand motion for {kw} in front of your camera."
                        ),
                    }
                )
    else:
        options.extend(
            [
                {
                    "id": "RI-AC-A",
                    "module": "Review It",
                    "category": "ACTIVITY",
                    "letter": "A",
                    "rank": 1,
                    "body": (
                        f"**ACTIVITY {act_labels_review[0]}**\n\n"
                        "**Title:** Watershed Relay Challenge\n\n"
                        "**Instructions:** Order four clue cards from mountain headwaters to coastal delta faster than the timer.\n\n"
                        "**Link:** https://resources.example.org/handouts/watershed-relay.pdf\n\n"
                        "**Teacher Notes:** Verify causal explanations before awarding points.\n\n"
                        "**Answer Key:** Headwaters erosion -> canyon cut -> floodplain bend -> coastal delta.\n\n"
                        "**Online Accommodations:** Type the four-card sequence into chat before the thirty-second bell."
                    ),
                },
                {
                    "id": "RI-AC-B",
                    "module": "Review It",
                    "category": "ACTIVITY",
                    "letter": "B",
                    "rank": 2,
                    "body": (
                        f"**ACTIVITY {act_labels_review[1]}**\n\n"
                        "**Title:** Backyard Drainage Scout\n\n"
                        "**Instructions:** Inspect a downspout or sidewalk edge outside and report where grit piles up.\n\n"
                        "**Link:** https://resources.example.org/handouts/drainage-scout.pdf\n\n"
                        "**Teacher Notes:** Remind learners to stay on safe paths.\n\n"
                        "**Answer Key:** Grit collects where runoff slows at flat corners.\n\n"
                        "**Online Accommodations:** Sketch a window-view gutter spout and hold your drawing up to camera."
                    ),
                },
            ]
        )

    obj_lines = "\n".join(f"{i}. {text}" for i, text in enumerate(objs, start=1))
    payload = {
        "version": 1,
        "learn_it_segments": learn_its,
        "faith_hooks": {
            "Check It": (
                "**FAITH HOOK**\n\n"
                "**Prompt:** How do small, faithful daily choices shape your life over time?"
            ),
            "Apply It": (
                "**FAITH HOOK**\n\n"
                "**Prompt:** What helps you trust steady growth when progress feels gradual?\n\n"
                "**Recommended Block:** DISCUSSION: Steadiness in Daily Practice"
            ),
        },
        "explore_toggle": "- **Explore**",
        "review_it": {
            "learning_objectives": f"**LEARNING OBJECTIVES**\n\n**Learning Objectives:**\n\n{obj_lines}",
            "vocabulary": _vocabulary_markdown(),
        },
        "project_shell": _project_shell_markdown(),
        "options": options,
    }
    return json.dumps(payload, indent=2)


def _research_modules_final(request: PayloadRequest) -> str:
    phase = _norm_phase(request.context.get("phase"))
    objs = _extract_objectives(request.inputs.get("learn_it_script"))
    obj_lines = "\n".join(f"  {i}. {text}" for i, text in enumerate(objs, start=1))
    sel_blk = request.inputs.get("apply_it_options_selected")
    sel_ids = set(_selected_option_ids(sel_blk))
    include_look_for = sel_blk is None or "AI-LF-1" in sel_ids
    look_for_lines = (
        [
            "  **LOOK FOR**",
            "",
            "  **Prompt:** [To be added by instructor]",
            "",
            "  **Images:**",
            "",
            "  **Image Key:**",
            "",
        ]
        if include_look_for
        else []
    )

    review_activities: list[str] = []
    if phase == "1":
        for idx, kw in enumerate(("1. Erosion", "2. Valleys", "3. Deltas"), start=1):
            review_activities += [
                "  **ACTIVITY**",
                "",
                "  **Audience:** Teacher",
                "",
                f"  **Block Title:** {kw}",
                "",
                f"  **Title:** Objective {idx} Landform Action",
                "",
                f"  **Instructions:** Lead learners in modeling {kw} with hand motions and naming how water moves.",
                "",
                f"  **Link:** https://resources.example.org/handouts/review-obj-{idx}.pdf",
                "",
                f"  **Teacher Notes:** Confirm every child connects the motion to Objective {idx}.",
                "",
                f"  **Answer Key:** Learner accurately demonstrates and states {kw}.",
                "",
                f"  **Online Accommodations:** Learners perform the {kw} gesture clearly on webcam.",
                "",
                "  **ACTIVITY**",
                "",
                "  **Audience:** Student",
                "",
                f"  **Block Title:** {kw}",
                "",
                f"  **Title:** Objective {idx} Landform Action",
                "",
                f"  **Instructions:** Show the hand motion for {kw} and say out loud what the moving water does.",
                "",
                f"  **Link:** https://resources.example.org/handouts/review-obj-{idx}.pdf",
                "",
                f"  **Answer Key:** Learner accurately demonstrates and states {kw}.",
                "",
            ]
    else:
        review_activities += [
            "  **ACTIVITY**",
            "",
            "  **Audience:** Teacher",
            "",
            "  **Title:** Watershed Sequence Sort",
            "",
            "  **Instructions:** Invite learners to arrange three landform cards from steep ridge to river mouth.",
            "",
            "  **Link:** https://resources.example.org/handouts/watershed-sort.pdf",
            "",
            "  **Teacher Notes:** Ask learners why water slows at the final card.",
            "",
            "  **Answer Key:** Mountain channel -> floodplain valley -> coastal delta.",
            "",
            "  **Online Accommodations:** Learners number the three landform stages in the chat box.",
            "",
            "  **ACTIVITY**",
            "",
            "  **Audience:** Student",
            "",
            "  **Title:** Watershed Sequence Sort",
            "",
            "  **Instructions:** Arrange the three landform cards from steep ridge to river mouth and explain why silt drops last.",
            "",
            "  **Link:** https://resources.example.org/handouts/watershed-sort.pdf",
            "",
            "  **Answer Key:** Mountain channel -> floodplain valley -> coastal delta.",
            "",
        ]

    lines = [
        "- Check It",
        "  **FAITH HOOK**",
        "",
        "  **Prompt:** Consider how steady, patient effort shapes both landscapes and daily habits.",
        "",
        "  **KNOWLEDGE CHECK**",
        "",
        "  **Review Question:** What happens to rock fragments when fast water flows down a slope?",
        "",
        "  **Possible Answers:** Moving water loosens rock fragments and carries sediment downstream.",
        "",
        "  **NOTEBOOK**",
        "",
        "  **Prompt:** Write one sentence describing how rain moves sand down a hillside.",
        "",
        "- Apply It",
        "  **FAITH HOOK**",
        "",
        "  **Prompt:** How does patient step-by-step progress mirror the way rivers shape wide valleys?",
        "",
        "  **Recommended Block:** *DISCUSSION: Steadiness in Daily Practice*",
        "",
        "  **KNOWLEDGE CHECK**",
        "",
        "  **Review Question:** How does river slope affect the shape of a valley?",
        "",
        "  **Possible Answers:** Steep slopes cut narrow canyons while gentler slopes form wide floodplains.",
        "",
        "  **DISCUSSION**",
        "",
        "  **Expand Learning:** Why do communities study river bends before building bridges or farms nearby?",
        "",
        "  **Follow-up:** What clues show where a river slows down?",
        "",
        "  **Possible Answers & Instructions:** Listen for erosion on fast banks and sediment settling in calm bends.",
        "",
        "  **ACTIVITY**",
        "",
        "  **Audience:** Teacher",
        "",
        "  **Title:** Landform Sketch",
        "",
        "  **Instructions:** Guide the group through building a three-zone clay watershed showing ridge, valley, and delta.",
        "",
        "  **Link:** https://resources.example.org/handouts/landform-sketch.pdf",
        "",
        "  **Teacher Notes:** Keep water pours gentle so clay channels stay visible.",
        "",
        "  **Answer Key:** Check that each layer sits in causal order.",
        "",
        "  **Online Accommodations:** Learners hold their sketch up to the webcam.",
        "",
        "  **ACTIVITY**",
        "",
        "  **Audience:** Student",
        "",
        "  **Title:** Landform Sketch",
        "",
        "  **Instructions:** Shape three colors of clay into a steep ridge, a flat valley, and a river delta, then trace the water path.",
        "",
        "  **Link:** https://resources.example.org/handouts/landform-sketch.pdf",
        "",
        "  **Answer Key:** Check that each layer sits in causal order.",
        "",
        "  - **Explore**",
        "    **VIDEO**",
        "",
        "    **Block Title:** Stream Table Demonstration",
        "",
        "    **Instructions:** Watch how flowing water carves bends and builds a fan.",
        "",
        "    **Link:** https://youtu.be/streamDemo01",
        "",
        "    **EXPLORE LINK**",
        "",
        "    **Block Title:** Watershed Gauge Explorer",
        "",
        "    **Instructions:** Check how river speed changes after rainfall.",
        "",
        "    **Link:** https://www.usgs.gov/water",
        "",
        *look_for_lines,
        "  **NOTEBOOK**",
        "",
        "  **Prompt:** Record one difference between a steep mountain stream and a wide valley river.",
        "",
        "- Review It",
        "  **LEARNING OBJECTIVES**",
        "",
        "  **Learning Objectives:**",
        "",
        obj_lines,
        "",
        *review_activities,
        "  **VOCABULARY**",
        "",
        "    - Vocabulary List",
        "      <u>**Objective 1 Terms**</u>",
        "",
        "      - **erosion** — wearing away rock by moving water",
        "      - **sediment** — rock particles carried downstream",
        "",
        "      <u>**Objective 2 Terms**</u>",
        "",
        "      - **floodplain** — flat valley floor shaped by winding rivers",
        "",
        "      <u>**Objective 3 Terms**</u>",
        "",
        "      - **delta** — fan-shaped landform built where currents slow",
        "",
    ]
    return "\n".join(lines)


def _materials_module(request: PayloadRequest) -> str:
    return (
        "- Materials\n"
        "  **Instructions:** *Every lesson requires basic supplies such as paper and pencils. "
        "The following are additional materials used in activities for this lesson. "
        "Your final customized lesson may reduce the supplies needed.*\n\n"
        "  **Apply It Supplies:**\n\n"
        "  - Modeling clay in three colors — Landform Sketch activity (Apply It)\n"
        "  - Small pouring cup of water — Landform Sketch activity (Apply It)\n\n"
        "  **Printables:**\n\n"
        "  - Landform zone mat showing mountain channel, floodplain, and delta for the Landform Sketch activity.\n"
    )


# --------------------------------------------------------------------------
# Stage 4: Lesson Quiz Bank (Phase 2 = 10 items, Phase 3 = 16 items; Phase 1 = none)
# --------------------------------------------------------------------------
_QUIZ_COUNTS: dict[str, dict[str, int]] = {
    "1": {},
    "2": {
        "True / False": 2,
        "Multiple Choice": 3,
        "Matching": 3,
        "Sequencing": 2,
    },
    "3": {
        "True / False": 4,
        "Multiple Choice": 4,
        "Matching": 4,
        "Sequencing": 4,
    },
}
_QUIZ_TYPE_ORDER = (
    "True / False",
    "Multiple Choice",
    "Matching",
    "Sequencing",
)
_QUIZ_MC_OPTIONS = ("a ruler", "a graduated cylinder", "a kitchen scale", "a wall clock")
_QUIZ_MC_READS = (
    "reads length along a straight edge",
    "reads the level of a liquid against marked lines",
    "reads how much matter an object holds",
    "reads how long a stage lasted",
)
_QUIZ_MATCH = (
    ("Ruler", "length"),
    ("Scale", "mass"),
    ("Clock", "time"),
    ("Thermometer", "temperature"),
)
_QUIZ_STEPS = (
    "The sun warms the puddle",
    "The vapor rises into the air",
    "The water cools near the top",
    "The droplets fall as rain",
)


def _quiz_item(kind: str, number: int, rank: int, phase: str) -> dict[str, Any]:
    item: dict[str, Any] = {"id": f"Q{number}", "number": number, "type": kind, "band": "Research"}
    if kind == "True / False":
        if rank == 1:
            item["body"] = (
                f"{number}. Segment 1 showed the measured value rising.\n"
                "**Answer:** True\n"
                "**Explanation:** The reading climbed each time the heat stayed on, which "
                "is what the segment set out to show."
            )
        elif rank % 2 == 0:
            item["body"] = (
                f"{number}. Cooling the container caused the liquid level in trial {rank} to boil.\n"
                "**Answer:** False\n"
                f"**Explanation:** Removing heat lowered thermal motion in trial {rank}, so the "
                "liquid cooled instead of boiling."
            )
        else:
            item["body"] = (
                f"{number}. Trial {rank} demonstrated that steady heating increases particle motion.\n"
                "**Answer:** True\n"
                f"**Explanation:** Adding thermal energy in trial {rank} sped the particles up "
                "and raised the measured temperature."
            )
        return item
    if kind == "Multiple Choice":
        correct = rank % len(_QUIZ_MC_OPTIONS)
        letter = "abcd"[correct]
        scenario = phase != "1" and rank <= 2
        if scenario and rank == 1:
            opening = (
                f"{number}. A learner at home wants to measure how much juice is in a jar. "
                "Which tool fits?"
            )
        elif scenario:
            opening = (
                f"{number}. A baker needs to weigh flour on a countertop before mixing dough. "
                "Which instrument should they choose?"
            )
        else:
            opening = f"{number}. Which tool measures property {rank} in the investigation?"
        lines = [opening]
        lines += [f"   {'abcd'[i]}) {text}" for i, text in enumerate(_QUIZ_MC_OPTIONS)]
        lines += [
            f"**Answer:** {letter}) {_QUIZ_MC_OPTIONS[correct]}",
            f"**Explanation:** That tool {_QUIZ_MC_READS[correct]}, and the reading is "
            f"the quantity item {number} asks to measure.",
        ]
        item["body"] = "\n".join(lines)
        if scenario:
            item["scenario"] = True
        return item
    if kind == "Matching":
        lines = [f"{number}. Match each tool in set {rank} to what it measures."]
        lines += [f"- {left} -> ?" for left, _ in _QUIZ_MATCH]
        lines += [
            "**Choices:** " + " · ".join(right for _, right in _QUIZ_MATCH),
            "**Answer:** " + "; ".join(f"{left} -> {right}" for left, right in _QUIZ_MATCH),
            f"**Explanation:** Each instrument in set {rank} reads one physical property, "
            "matching every tool to the quantity it measures.",
        ]
        item["body"] = "\n".join(lines)
        return item
    shown = list(_QUIZ_STEPS[2:]) + list(_QUIZ_STEPS[:2])
    lines = [f"{number}. Put these water-cycle steps from example {rank} in causal order."]
    lines += [f"- {step}" for step in shown]
    lines += [
        "**Answer:** " + " -> ".join(_QUIZ_STEPS),
        f"**Explanation:** Solar heating in example {rank} starts evaporation before vapor "
        "rises, cools into droplets, and falls as rain.",
    ]
    item["body"] = "\n".join(lines)
    return item


def _lesson_quiz_bank(
    lesson_id: str, phase: str, breaks: Sequence[str] = ()
) -> list[dict[str, Any]]:
    counts = _QUIZ_COUNTS.get(str(phase), _QUIZ_COUNTS["2"])
    items: list[dict[str, Any]] = []
    number = 0
    for kind in _QUIZ_TYPE_ORDER:
        for rank in range(1, counts.get(kind, 0) + 1):
            number += 1
            items.append(_quiz_item(kind, number, rank, str(phase)))
    return items


_lesson_quiz_options = _lesson_quiz_bank


def _quiz_bank_extras(
    lesson_id: str, phase: str, breaks: Sequence[str] = ()
) -> dict[str, Any]:
    return {
        "band_heading": "### Research",
        "section_headings": [
            f"### {kind}"
            for kind in _QUIZ_TYPE_ORDER
            if _QUIZ_COUNTS.get(str(phase), _QUIZ_COUNTS["2"]).get(kind, 0) > 0
        ],
    }


# --------------------------------------------------------------------------
# Stage 5: LMS Lesson Page & Manifest
# --------------------------------------------------------------------------
def _video_urls(inputs: Mapping[str, SentinelBlock]) -> list[str]:
    block = inputs.get("video_links")
    if block is None:
        return []
    try:
        decoded = json.loads(block.payload)
    except ValueError:
        return []
    if not isinstance(decoded, Mapping):
        return []
    urls: list[str] = []
    for entry in decoded.get("links") or ():
        if isinstance(entry, Mapping):
            url = str(entry.get("url") or "").strip()
            if url:
                urls.append(url)
    return urls


def _video_lines(inputs: Mapping[str, SentinelBlock]) -> list[str]:
    """Compatibility helper returning delivered video links."""
    block = inputs.get("video_links")
    if block is None:
        return []
    try:
        decoded = json.loads(block.payload)
    except ValueError:
        return []
    if not isinstance(decoded, Mapping):
        return []
    out: list[str] = []
    for idx, entry in enumerate(decoded.get("links") or (), start=1):
        if isinstance(entry, Mapping):
            url = str(entry.get("url") or "").strip()
            if url:
                label = str(entry.get("video") or idx).strip()
                out += [f"Video {label}: {url}", ""]
    return out


def _selected_quiz_items(inputs: Mapping[str, SentinelBlock]) -> list[Mapping[str, Any]]:
    block = inputs.get("lesson_quiz_selected")
    if block is None:
        return []
    try:
        decoded = json.loads(block.payload)
    except ValueError:
        return []
    if not isinstance(decoded, Mapping):
        return []
    return [o for o in decoded.get("options") or () if isinstance(o, Mapping)]


def _quiz_module(request: PayloadRequest, title: str, phase: str) -> list[str]:
    norm_p = _norm_phase(phase)
    if norm_p == "1":
        return []
    ctx = request.context
    subj = str(ctx.get("subject") or "SCI")
    unit_num = int(ctx.get("unit_number") or 1)
    lesson_num = int(ctx.get("lesson_number") or 1)
    short_title = " ".join(title.split()[:2]) or "Lesson"

    lines = [
        "- Lesson Quiz",
        f"  **Title:** {subj} P{norm_p} U{unit_num} L{lesson_num} {short_title}",
        "",
        f"  **Blueprint:** Lesson Quiz - Phase {norm_p}",
        "",
        "  **Status:** draft",
        "",
        "  **Fresh questions:** yes",
        "",
        "  **Max Attempts:** 3",
        "",
        "  ### Research",
        "",
    ]
    items = _selected_quiz_items(request.inputs)
    by_type: dict[str, list[Mapping[str, Any]]] = {}
    for item in items:
        qtype = str(item.get("type") or "Multiple Choice")
        by_type.setdefault(qtype, []).append(item)
    if not by_type and items:
        by_type["Multiple Choice"] = list(items)
    elif not by_type:
        by_type["True / False"] = [
            {
                "body": (
                    "1. Flowing water carries loose sediment downstream.\n"
                    "**Answer:** True\n"
                    "**Explanation:** Moving water lifts and transports rock particles."
                )
            }
        ]

    for qtype, group in by_type.items():
        lines += [f"  ### {qtype}", ""]
        for item in group:
            body = str(item.get("body") or "").strip()
            if body:
                lines += [f"  {ln}" for ln in body.splitlines()]
                lines.append("")
    return lines


def _review_quiz_nested_lines(request: PayloadRequest, title: str, phase: str) -> list[str]:
    norm_p = _norm_phase(phase)
    if norm_p == "1":
        return []
    ctx = request.context
    subj = str(ctx.get("subject") or "SCI")
    unit_num = int(ctx.get("unit_number") or 1)
    lesson_num = int(ctx.get("lesson_number") or 1)
    short_title = " ".join(title.split()[:2]) or "Lesson"
    items = _selected_quiz_items(request.inputs)

    lines = [
        "  - **Review Quiz**",
        "    **Block Title:** Review Quiz",
        "",
        f"    **Title:** {subj} P{norm_p} U{unit_num} L{lesson_num} {short_title} — Mini Quiz",
        "",
        "    **Status:** draft",
        "",
        "    **Shuffle questions:** no",
        "",
        "    **Max attempts:** unlimited",
        "",
        "    **Reveal Answers:** after each question",
        "",
        "    **Instructions:** This is an optional practice quiz to help you review. It has no effect on your grade.",
        "",
    ]
    for obj_idx in range(1, 4):
        src = items[(obj_idx - 1) % len(items)] if items else None
        qtype = str(src.get("type") or "True / False") if src else "True / False"
        raw_body = (
            str(src.get("body") or "").strip()
            if src
            else (
                "1. Flowing water carries loose sediment downstream.\n"
                "**Answer:** True\n"
                "**Explanation:** Moving water lifts and transports rock particles."
            )
        )
        body_lines = raw_body.splitlines()
        first = re.sub(r"^\s*\d+\.\s*", "", body_lines[0]) if body_lines else "Water shapes rock."
        lines += [
            f"    ### {qtype}",
            "",
            f"    1. OBJECTIVE {obj_idx} — {first}",
        ]
        for extra in body_lines[1:]:
            lines.append(f"      {extra}")
        lines.append("")
    return lines


def _split_research_modules(research_text: str) -> tuple[str, str, str]:
    """Split `research_modules_final` into `(check_it, apply_it, review_it)` bodies."""
    ci_m = re.search(r"(?m)^-\s+Check It\s*$", research_text)
    ai_m = re.search(r"(?m)^-\s+Apply It\s*$", research_text)
    ri_m = re.search(r"(?m)^-\s+Review It\s*$", research_text)
    if ci_m and ai_m and ri_m:
        return (
            research_text[ci_m.start() : ai_m.start()].rstrip(),
            research_text[ai_m.start() : ri_m.start()].rstrip(),
            research_text[ri_m.start() :].rstrip(),
        )
    # Fallback when a caller passed custom text in a test
    cleaned = "\n".join(
        f"  {ln}" if ln.strip() else ""
        for ln in research_text.splitlines()
        if not ln.startswith("# ")
    )
    return (
        f"- Check It\n{cleaned}",
        "- Apply It\n  **NOTEBOOK**\n\n  **Prompt:** Summarize what you observed.",
        "- Review It\n  **LEARNING OBJECTIVES**\n\n  **Learning Objectives:**\n\n"
        + "\n".join(f"  {i}. {o}" for i, o in enumerate(_DEFAULT_OBJECTIVES, start=1))
        + "\n\n  "
        + _vocabulary_markdown().replace("\n", "\n  "),
    )


def _format_reason_and_relate_section(rr_block: SentinelBlock | None, rr_url: str) -> list[str]:
    if rr_block is None:
        bridge = "Steady daily faithfulness shapes character just as steady water shapes stone."
    else:
        bm = re.search(r"\*\*Bridge Statement:\*\*\s*(.+)", rr_block.payload)
        bridge = bm.group(1).strip() if bm else "Steady daily faithfulness shapes character."

    return [
        "# Reason & Relate",
        "",
        "- Bridge",
        f"  **Bridge Statement:** {bridge}",
        "",
        f"  **Instructions:** {_BRIDGE_INSTRUCTIONS_BOILERPLATE}",
        "",
        "- Learn It",
        "  **Audience:** Student",
        "",
        f"  **Link:** {rr_url}",
        "",
        "  **Transcript:**",
        "",
        "  Think back to the steady process you observed in Research.",
        "",
        f"  {bridge}",
        "",
        '  In 2 Nephi 28:30, Nephi teaches that the Lord gives "line upon line, precept upon precept."',
        "",
        "- Apply It",
        "  **DISCUSSION**",
        "",
        "  **Block Title:** Steadiness in Daily Practice",
        "",
        '  **Expand Learning:** In 2 Nephi 28:30, Nephi teaches that God gives truth "line upon line, precept upon precept." When has steady effort helped you learn something difficult?',
        "",
        "  **Follow-up:** What helps you stay patient before seeing the finished result?",
        "",
        "  **Possible Answers & Instructions:** Listen for everyday examples of faithful persistence.",
        "",
        "  **NOTEBOOK**",
        "",
        "  **Block Title:** Quiet Observation",
        "",
        '  **Prompt:** Elder Dieter F. Uchtdorf taught that "patience means active waiting and enduring." Write one small step you choose to practice this week.',
        "",
    ]


def _assignment_module(request: PayloadRequest, lesson_number: int | None) -> list[str]:
    if lesson_number is None:
        return []
    unit_lesson = ((int(lesson_number) - 1) % 8) + 1
    if unit_lesson not in _ASSIGNMENT_LESSONS:
        return []
    ctx = request.context
    phase = _norm_phase(ctx.get("phase"))
    subj = str(ctx.get("subject") or "SCI")
    unit_num = ctx.get("unit_number") or 1
    title_str = (
        "Submit Your Mid-Project Work" if unit_lesson == 4 else "Submit Your End-of-Project Work"
    )
    key = f"{subj}_P{phase}_U{unit_num}_L{unit_lesson}"
    return [
        "- Assignment",
        f"  **Title:** {title_str}",
        "",
        f"  **Key:** {key}",
        "",
        "  **Instructions:** Upload your project work following the requirements in the project instructions. Your work will be reviewed before the next session.",
        "",
        "  **Points:** 100",
        "",
        "  **Submit:** file, text, video, link",
        "",
        f"  **Grade Levels:** Phase {phase}",
        "",
    ]


def _lesson_game_module(request: PayloadRequest, title: str, phase: str) -> list[str]:
    norm_p = _norm_phase(phase)
    ctx = request.context
    subj = str(ctx.get("subject") or "SCI")
    unit_num = int(ctx.get("unit_number") or 1)
    lesson_num = int(ctx.get("lesson_number") or 1)
    short_title = " ".join(title.split()[:2]) or "Lesson"

    lines = [
        "- Lesson Game",
        f"  **Title:** {subj} P{norm_p} U{unit_num} L{lesson_num} {short_title} — Game",
        "",
        f"  **Blueprint:** Lesson Game - Phase {norm_p}",
        "",
        "  **Status:** published",
        "",
        "  **Multiplayer:** yes",
        "",
    ]
    if norm_p == "1":
        lines += [
            "  ### True / False",
            "",
            "  1. Fast water can loosen tiny bits of rock and soil.",
            "    **Answer:** True",
            "",
            "    **Explanation:** Moving water erodes rock and carries sediment downhill.",
            "",
            "  2. Rivers drop their sediment where the water speeds up on a steep cliff.",
            "    **Answer:** False",
            "",
            "    **Explanation:** Rivers drop sediment to build deltas where the current slows down.",
            "",
            "  ### Multiple Choice",
            "",
            "  1. Where does a fast mountain stream cut a narrow canyon?",
            "    a) On a steep rocky slope",
            "",
            "    b) At the bottom of a calm pond",
            "",
            "    c) Inside a dry desert cave",
            "",
            "    d) High in the clouds",
            "",
            "    **Answer:** a) On a steep rocky slope",
            "",
            "    **Explanation:** Steep slopes make water rush downward and carve narrow channels.",
            "",
            "  2. Which force carries sediment downstream?",
            "    a) Flowing water",
            "",
            "    b) Moonlight",
            "",
            "    c) Quiet shade",
            "",
            "    d) Morning frost",
            "",
            "    **Answer:** a) Flowing water",
            "",
            "    **Explanation:** Flowing water lifts loose grains and moves them along the river.",
            "",
        ]
    return lines


def _lms_lesson_page(request: PayloadRequest) -> str:
    ctx = request.context
    lesson_id = str(ctx.get("lesson_id") or "u01-l01")
    title = str(ctx.get("title") or "How Water Shapes the Land")
    phase = _norm_phase(ctx.get("phase"))
    subj = str(ctx.get("subject") or "SCI")
    unit_num = int(ctx.get("unit_number") or 1)
    raw_lnum = ctx.get("lesson_number")
    if raw_lnum is None:
        m = re.search(r"l0*(\d+)", lesson_id, re.IGNORECASE)
        lesson_num = int(m.group(1)) if m else 1
    else:
        lesson_num = max(1, min(32, int(raw_lnum)))

    slug = f"{subj.lower()}-p{phase}-u{unit_num}-l{lesson_num}"
    objs = _extract_objectives(request.inputs.get("learn_it_script"))
    learn_its = _merged_three_learn_its(request.inputs.get("scripts_page"))

    # If a reviewer edited learn_it_script with custom spoken lines not in scripts_page,
    # preserve custom lines cleanly inside Learn It 1 so edit-preservation tests see them.
    script_blk = request.inputs.get("learn_it_script")
    if script_blk is not None and "# Introduction" not in script_blk.payload:
        custom_clean = "\n".join(
            ln
            for ln in script_blk.payload.splitlines()
            if ln.strip()
            and not ln.lstrip().startswith("#")
            and "⏸️" not in ln
            and "BREAK" not in ln.upper()
        ).strip()
        if custom_clean:
            learn_its[0] = f"{learn_its[0]}\n\n{custom_clean}"

    urls = _video_urls(request.inputs)
    v1 = urls[0] if len(urls) >= 1 else f"https://mock.invalid/video/{lesson_id}/video-1.mp4"
    v2 = urls[1] if len(urls) >= 2 else "https://youtu.be/abc123XYZ00"
    v3 = urls[2] if len(urls) >= 3 else "https://vimeo.com/123456789"
    v_rr = urls[3] if len(urls) >= 4 else "https://youtu.be/rrLessonVid1"

    mat_blk = request.inputs.get("materials_module")
    materials_text = mat_blk.payload.rstrip() if mat_blk is not None else _materials_module(request).rstrip()
    if not materials_text.lstrip().startswith("- Materials"):
        materials_text = "- Materials\n" + "\n".join(
            f"  {ln}" if ln.strip() else "" for ln in materials_text.splitlines()
        )

    res_blk = request.inputs.get("research_modules_final")
    res_text = res_blk.payload if res_blk is not None else _research_modules_final(request)
    check_it_text, apply_it_text, review_it_text = _split_research_modules(res_text)

    out: list[str] = [
        f"# {title}",
        "",
        "**Course:** Earth and Physical Science",
        "",
        f"**Course Slug:** {subj.lower()}-course-{phase}",
        "",
        f"**Unit {unit_num}:** Water and Landforms",
        "",
        f"**Lesson {lesson_num}:** {title}",
        "",
        f"**Lesson Slug:** {slug}",
        "",
        "**Subtitle:** Explore how flowing water erodes rock, carves valleys, and builds deltas.",
        "",
        "### Lesson Description",
        "",
        "Flowing water reshapes hillsides, channels, and coastlines step by step as rain and streams loosen rock, transport sediment downstream, and deposit fertile layers where currents slow.",
        "",
        "# Introduction",
        "",
        "- Learning Objectives",
        "  **Learning Objectives:**",
        "",
        *[f"  {i}. {o}" for i, o in enumerate(objs, start=1)],
        "",
        "  **Faith Connection:** Steady daily faithfulness shapes character just as steady water shapes stone.",
        "",
        materials_text,
        "",
        "# Research",
        "",
        "- Learn It",
        f"  **Link:** {v1}",
        "",
        "  **Transcript:**",
        "",
        *[f"  {ln}" if ln.strip() else "" for ln in learn_its[0].splitlines()],
        "",
        check_it_text,
        "",
        "- Learn It",
        f"  **Link:** {v2}",
        "",
        "  **Transcript:**",
        "",
        *[f"  {ln}" if ln.strip() else "" for ln in learn_its[1].splitlines()],
        "",
        apply_it_text,
        "",
        "- Learn It",
        f"  **Link:** {v3}",
        "",
        "  **Transcript:**",
        "",
        *[f"  {ln}" if ln.strip() else "" for ln in learn_its[2].splitlines()],
        "",
        review_it_text,
        "",
        *_review_quiz_nested_lines(request, title, phase),
        *_format_reason_and_relate_section(request.inputs.get("reason_and_relate"), v_rr),
        "# Record",
        "",
        _project_shell_markdown().rstrip(),
        "",
        *_assignment_module(request, raw_lnum if raw_lnum is not None else lesson_num),
        *_quiz_module(request, title, phase),
        *_lesson_game_module(request, title, phase),
    ]
    # Collapse runs of 3+ blank lines to a single blank line
    rendered = re.sub(r"\n{3,}", "\n\n", "\n".join(out)).rstrip() + "\n"
    return rendered


def _lms_record_manifest(request: PayloadRequest) -> str:
    preserved_keys = (
        "learn_it_script",
        "reason_and_relate",
        "faith_hooks",
        "research_modules_final",
        "materials_module",
    )
    return json.dumps(
        {
            "version": 1,
            "stage": request.step_id,
            "lesson_id": request.context.get("lesson_id"),
            "preserved": [name for name in preserved_keys if name in request.inputs],
            "video_links": len(_video_urls(request.inputs)),
            "quiz_items": [
                str(item.get("id") or "") for item in _selected_quiz_items(request.inputs)
            ],
        },
        indent=2,
    )


_BankBuilder = Callable[[str, str, Sequence[str]], list[dict[str, Any]]]

_OPTION_BANKS: dict[str, _BankBuilder] = {
    "gospel_bridge_options": _gospel_bridge_options,
    "break_proposals": _break_proposals,
    "lesson_quiz_bank": _lesson_quiz_bank,
    "lesson_quiz_options": _lesson_quiz_options,
}

_BANK_EXTRAS: dict[str, Callable[[str, str, Sequence[str]], dict[str, Any]]] = {
    "lesson_quiz_bank": _quiz_bank_extras,
    "lesson_quiz_options": _quiz_bank_extras,
}

_WRITTEN_BLOCKS: dict[str, Callable[[str, str, Sequence[str]], str]] = {
    "learn_it_script": _learn_it_script,
    "faith_hooks": _faith_hooks,
    "reason_relate_teacher_script": _reason_relate_teacher_script,
}

_ASSEMBLED_BLOCKS: dict[str, Callable[[PayloadRequest], str]] = {
    "course_map": _course_map,
    "reason_and_relate": _reason_relate_module,
    "reason_relate_module": _reason_relate_module,
    "reason_relate_sources": _reason_relate_sources,
    "props_page": _props_page,
    "scripts_page": _scripts_page,
    "production_handoff_manifest": _production_handoff_manifest,
    "apply_it_option_bank": _apply_it_option_bank_payload,
    "research_modules_final": _research_modules_final,
    "materials_module": _materials_module,
    "lms_lesson_page": _lms_lesson_page,
    "lms_record_manifest": _lms_record_manifest,
}


class FakePayloads:
    """Deterministic payload composer for :class:`~lesson_engine.generators.FakeGenerator`."""

    def __init__(self) -> None:
        self._claimed: dict[str, tuple[str, ...]] = {}
        self._claim_cursor: int | None = None

    def _claim_terms(self, key: str, count: int, seed: bytes) -> tuple[str, ...]:
        cached = self._claimed.get(key)
        if cached is not None:
            return cached
        if self._claim_cursor is None:
            self._claim_cursor = seed[1] % len(_FAKE_TERMS)
        terms = tuple(
            _FAKE_TERMS[(self._claim_cursor + offset) % len(_FAKE_TERMS)] for offset in range(count)
        )
        self._claim_cursor += count
        self._claimed[key] = terms
        return terms

    def payload(self, spec: SentinelSpec, request: PayloadRequest) -> str:
        seed = hashlib.sha256(f"{request.fingerprint}:{spec.name}".encode()).digest()
        lesson_id = str(request.context.get("lesson_id") or "lesson")

        if spec.commitment_type:
            key = f"{request.step_id}:{spec.name}"
            return "\n".join(self._claim_terms(key, 2 + seed[0] % 2, seed))

        assembled = _ASSEMBLED_BLOCKS.get(spec.name)
        if assembled is not None:
            return assembled(request)

        phase = str(request.context.get("phase") or "")
        breaks = _module_breaks(request.inputs)
        bank = _OPTION_BANKS.get(spec.name)
        if bank is not None and spec.type == "json":
            payload: dict[str, Any] = {"version": 1, "options": bank(lesson_id, phase, breaks)}
            extras = _BANK_EXTRAS.get(spec.name)
            if extras is not None:
                payload.update(extras(lesson_id, phase, breaks))
            return json.dumps(payload, indent=2)

        written = _WRITTEN_BLOCKS.get(spec.name)
        if written is not None:
            return written(lesson_id, phase, breaks)

        if spec.type == "json":
            return json.dumps(
                {
                    "version": 1,
                    "stage": request.step_id,
                    "sentinel": spec.name,
                    "lesson_id": lesson_id,
                    "items": [],
                },
                indent=2,
            )

        return "\n".join(
            [
                f"## [fake:{request.step_id}] {spec.name} for {lesson_id}",
                "",
                f"- generated deterministically from fingerprint {request.fingerprint[:12]}",
                f"- {spec.description or 'no description declared in the registry'}",
            ]
        )


__all__ = ["FakePayloads", "PayloadRequest", "_quiz_module", "_selected_quiz_items", "_video_lines"]
