"""Local LLM-as-judge for `custom_response_quality` (see eval_config.yaml)."""

import os
import threading
import time

from google import genai
from google.genai import types
from pydantic import BaseModel

_local = threading.local()


class _Verdict(BaseModel):
    score: int  # 1-5
    explanation: str


def _client() -> genai.Client:
    """One client per grading thread."""
    client = getattr(_local, "client", None)
    if client is None:
        project = os.getenv("GOOGLE_CLOUD_PROJECT") or os.getenv("GCP_PROJECT")
        region = os.getenv("GOOGLE_CLOUD_LOCATION") or os.getenv("AGENT_RUNTIME_REGION")
        if not project or not region:
            raise RuntimeError(
                "The LLM judge needs GOOGLE_CLOUD_PROJECT and GOOGLE_CLOUD_LOCATION; "
                "no project is assumed. A mocked run must not be graded as a real one."
            )
        try:
            client = _local.client = genai.Client(vertexai=True, project=project, location=region)
        except Exception:
            client = _local.client = genai.Client()
    return client


def evaluate(instance):
    reference = instance.get("reference")
    rubric = (
        "Grade the agent's final response on a 1-5 scale (1 poor, 5 excellent) for "
        "accuracy, relevance, and clarity."
    )
    if reference:
        rubric += (
            " The response should agree with the expected answer below; penalize "
            "factual disagreement with it."
        )
    prompt = (
        f"You are an expert QA evaluator for an enterprise AI assistant. {rubric}\n"
        f"User Prompt: {instance.get('prompt', '')}\n"
        f"Final Response: {instance.get('response', '')}\n"
    )
    if reference:
        prompt += f"Expected Answer (ground truth): {reference}\n"
    prompt += f"Full Agent Trace: {instance.get('agent_data', '')}\n"

    judge_model = (
        os.getenv("CURRDEV_EVAL_JUDGE_MODEL")
        or os.getenv("LESSON_ENGINE_GEMINI_MODEL")
        or "gemini-3.8-flash"
    )

    last_error = None
    for attempt in range(4):
        try:
            response = _client().models.generate_content(
                model=judge_model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    temperature=0,  # deterministic grading
                    response_mime_type="application/json",
                    response_schema=_Verdict,  # guaranteed schema-valid JSON
                ),
            )
            verdict = response.parsed
            if verdict is None:
                return {"score": 0, "explanation": response.text or ""}
            return {"score": max(1, min(5, verdict.score)), "explanation": verdict.explanation}
        except Exception as exc:
            last_error = exc
            if "429" in str(exc) or "RESOURCE_EXHAUSTED" in str(exc):
                time.sleep(3 * (attempt + 1))
                continue
            raise

    return {"score": 0, "explanation": f"Evaluation error: {last_error}"}
