"""Security contract for the scaffolded ADK compatibility agent."""

from app.adapter import LessonEngineAdapter
from app.agent import root_agent


def test_outer_agent_has_no_engine_execution_tools() -> None:
    assert root_agent.tools == []


def test_runtime_adapter_exposes_only_lesson_scoped_execution() -> None:
    assert not hasattr(LessonEngineAdapter, "run_sequence")
    assert not hasattr(LessonEngineAdapter, "run_unit")
