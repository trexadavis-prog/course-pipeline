"""Gate protocol, the gate suite, and checkpoints.

The suite holds the cross-cutting gates only. The stage-shaped gates written
against the retired outline/draft/adapt/... stage set were removed when the
Step 0-5 workflow (ID Guide 5f53efdb) replaced that process; a Step 0-5 stage
that needs a structural gate gets one written against its own governing spec page.
"""

from functools import partial

from .apply_it import CLEANUP_GATE_ID as APPLY_IT_CLEANUP_GATE_ID
from .apply_it import GATE_ID as APPLY_IT_GATE_ID
from .apply_it import ApplyItCleanupGate, ApplyItOptionBankGate
from .break_markers import GATE_ID as BREAK_MARKER_GATE_ID
from .break_markers import BreakMarkerFidelityGate
from .caps import GATE_ID as HARD_CAPS_GATE_ID
from .caps import HardCapGate
from .catalog import GATE_ID as CATALOG_GATE_ID
from .catalog import BlockTypeCatalogGate
from .checkpoint import (
    CheckpointGate,
    CheckpointOutcome,
)
from .configs import GateConfig, GateConfigError, load_gate_config
from .delivery import (
    ISOLATION_GATE_ID,
    MARKDOWN_GATE_ID,
    SELF_CHECK_GATE_ID,
    MarkdownRenderGate,
    SelfCheckGate,
    StageIsolationGate,
)
from .id_feedback import GATE_ID as ID_FEEDBACK_GATE_ID
from .id_feedback import IDFeedbackGate
from .lesson_quiz import FORMAT_GATE_ID as LESSON_QUIZ_FORMAT_GATE_ID
from .lesson_quiz import GATE_ID as LESSON_QUIZ_GATE_ID
from .lesson_quiz import LessonQuizDistributionGate, LessonQuizFormatGate
from .links import GATE_ID as LINKS_GATE_ID
from .links import WELLFORMED_GATE_ID as LINK_WELLFORMED_GATE_ID
from .links import ExpiringLinkGate, MalformedLinkGate
from .lms_record import MODULE_GATE_ID as LMS_RECORD_MODULE_GATE_ID
from .lms_record import PAGE_GATE_ID as LMS_RECORD_PAGE_GATE_ID
from .lms_record import LmsRecordModuleGate, LmsRecordPageGate
from .preflight import (
    CONTRACT_GATE_ID,
    ENTRY_GATE_ID,
    LEDGER_GATE_ID,
    PREFLIGHT_GATE_IDS,
    SPEC_GATE_ID,
    InputContractGate,
    LedgerReachableGate,
    SpecPresenceGate,
    StageEntryGate,
    entry_table,
)
from .protocol import (
    SEVERITY_ERROR,
    SEVERITY_WARNING,
    Gate,
    GateContext,
    GateFinding,
    GateRegistry,
    GateRound,
    GateRunOutcome,
    GateVerdict,
    resolve_phase,
    run_gates,
)
from .reason_relate import GATE_ID as REASON_RELATE_GATE_ID
from .reason_relate import ReasonRelateGate
from .rejected_leak import GATE_ID as REJECTED_LEAK_GATE_ID
from .rejected_leak import RejectedContentLeakGate
from .structural import GATE_ID as STRUCTURAL_GATE_ID
from .structural import StructuralSentinelGate

__all__ = [
    "APPLY_IT_CLEANUP_GATE_ID",
    "APPLY_IT_GATE_ID",
    "BREAK_MARKER_GATE_ID",
    "CATALOG_GATE_ID",
    "CONTRACT_GATE_ID",
    "ENTRY_GATE_ID",
    "HARD_CAPS_GATE_ID",
    "ID_FEEDBACK_GATE_ID",
    "ISOLATION_GATE_ID",
    "LEDGER_GATE_ID",
    "LESSON_QUIZ_FORMAT_GATE_ID",
    "LESSON_QUIZ_GATE_ID",
    "LINKS_GATE_ID",
    "LINK_WELLFORMED_GATE_ID",
    "LMS_RECORD_MODULE_GATE_ID",
    "LMS_RECORD_PAGE_GATE_ID",
    "MARKDOWN_GATE_ID",
    "PREFLIGHT_GATE_IDS",
    "REASON_RELATE_GATE_ID",
    "REJECTED_LEAK_GATE_ID",
    "SELF_CHECK_GATE_ID",
    "SEVERITY_ERROR",
    "SEVERITY_WARNING",
    "SPEC_GATE_ID",
    "STRUCTURAL_GATE_ID",
    "ApplyItCleanupGate",
    "ApplyItOptionBankGate",
    "BlockTypeCatalogGate",
    "BreakMarkerFidelityGate",
    "CheckpointGate",
    "CheckpointOutcome",
    "ExpiringLinkGate",
    "Gate",
    "GateConfig",
    "GateConfigError",
    "GateContext",
    "GateFinding",
    "GateRegistry",
    "GateRound",
    "GateRunOutcome",
    "GateVerdict",
    "HardCapGate",
    "IDFeedbackGate",
    "InputContractGate",
    "LedgerReachableGate",
    "LessonQuizDistributionGate",
    "LessonQuizFormatGate",
    "LmsRecordModuleGate",
    "LmsRecordPageGate",
    "MalformedLinkGate",
    "MarkdownRenderGate",
    "ReasonRelateGate",
    "RejectedContentLeakGate",
    "SelfCheckGate",
    "SpecPresenceGate",
    "StageEntryGate",
    "StageIsolationGate",
    "StructuralSentinelGate",
    "default_gate_registry",
    "entry_table",
    "load_gate_config",
    "resolve_phase",
    "run_gates",
]

#: Every gate a registry row's `gate_set` may name, mapped to its factory.
#:
#: The pre-flight gates are deliberately absent: their construction needs a
#: per-run value, which a zero-argument factory cannot supply, and they run
#: before the model call rather than as part of a stage's post-flight set. They
#: are owned by `lesson_engine.ladder`, which matches CLAUDE.md's flow -- they
#: are a distinct box in the diagram, not members of the stage's gate set.
SUITE_FACTORIES = {
    STRUCTURAL_GATE_ID: StructuralSentinelGate,
    HARD_CAPS_GATE_ID: HardCapGate,
    SELF_CHECK_GATE_ID: SelfCheckGate,
    MARKDOWN_GATE_ID: MarkdownRenderGate,
    CATALOG_GATE_ID: BlockTypeCatalogGate,
    ISOLATION_GATE_ID: StageIsolationGate,
    ID_FEEDBACK_GATE_ID: IDFeedbackGate,
    LINKS_GATE_ID: ExpiringLinkGate,
    # The other half of a link check: an expiring address stops resolving
    # later, a malformed one never resolved. The judge cannot fetch, so
    # whatever the text settles on its own is settled here (#62).
    LINK_WELLFORMED_GATE_ID: MalformedLinkGate,
    # Step 0-5 human-in-the-loop: rejected options never flow downstream.
    REJECTED_LEAK_GATE_ID: RejectedContentLeakGate,
    # Agent 1: break markers survive unchanged, and Stage 1.2's Reason & Relate
    # toggles, curated sources, and Research FAITH HOOK blocks match the template.
    BREAK_MARKER_GATE_ID: BreakMarkerFidelityGate,
    REASON_RELATE_GATE_ID: ReasonRelateGate,
    # Agent 3: the Teacher option bank as the Apply It page counts and formats
    # it, and the Skill 3.2 cleanup the page calls a required deliverable.
    APPLY_IT_GATE_ID: ApplyItOptionBankGate,
    APPLY_IT_CLEANUP_GATE_ID: ApplyItCleanupGate,
    # Agent 4: the quiz bank counted against the phase table, and the
    # format rules the page says fail the LMS import.
    LESSON_QUIZ_GATE_ID: LessonQuizDistributionGate,
    LESSON_QUIZ_FORMAT_GATE_ID: LessonQuizFormatGate,
    # Agent 5: the LMS write boundary -- the page's shape, and the rules
    # inside each module the importer consumes.
    LMS_RECORD_PAGE_GATE_ID: LmsRecordPageGate,
    LMS_RECORD_MODULE_GATE_ID: LmsRecordModuleGate,
}


def default_gate_registry(*, config: GateConfig | None = None) -> GateRegistry:
    """The shipped registry: the full gate suite.

    A. shipped this with exactly one reference gate and said the suite "plugs
    in by registering more ids here; nothing else in the engine changes".
    That is what this is -- more ids, same protocol, same registry.
    """
    registry = GateRegistry()
    for gate_id, factory in SUITE_FACTORIES.items():
        if gate_id == STRUCTURAL_GATE_ID:
            registry.register(gate_id, factory)
            continue
        # partial, not a lambda with a default argument: same eager binding of
        # `factory`, but the resulting callable keeps a type the checker can read.
        registry.register(gate_id, partial(factory, config=config))
    return registry
