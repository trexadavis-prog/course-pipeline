"""Lesson-authoring pipeline engine.

Public surface: the job file (entry contract), the step registry, the generic
step runner, the orchestrator, and the four seams -- model, gate, emitter, and
human approval -- each with exactly one reference implementation today.
"""

from .config import EngineConfig, load_config
from .engine import Engine, RunResult
from .job import JobFile, LessonIdentity, RunOptions, SourceBundle
from .ledger import (
    Commitment,
    LedgerReader,
    LedgerReaderProtocol,
    LedgerWriter,
    LedgerWriterProtocol,
)
from .registry import Pipeline, StepDefinition, StepRegistry
from .runner import StageOutcome, StepRunner
from .runstore import RunRecord, RunStore
from .sentinels import (
    SentinelBlock,
    SentinelContract,
    SentinelSpec,
    parse_sentinel_blocks,
    parse_with_contract,
    render_sentinel_block,
)

__version__ = "0.1.0"

__all__ = [
    "Commitment",
    "Engine",
    "EngineConfig",
    "JobFile",
    "LedgerReader",
    "LedgerReaderProtocol",
    "LedgerWriter",
    "LedgerWriterProtocol",
    "LessonIdentity",
    "Pipeline",
    "RunOptions",
    "RunRecord",
    "RunResult",
    "RunStore",
    "SentinelBlock",
    "SentinelContract",
    "SentinelSpec",
    "SourceBundle",
    "StageOutcome",
    "StepDefinition",
    "StepRegistry",
    "StepRunner",
    "__version__",
    "load_config",
    "parse_sentinel_blocks",
    "parse_with_contract",
    "render_sentinel_block",
]
