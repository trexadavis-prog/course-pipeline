# ruff: noqa
"""Legacy personal GCP prototype packaging stub for ``lesson-engine``.

IMPORTANT:
- Production targets **AWS** and invokes ``lesson_engine.Engine`` directly.
- This file exists solely as a compatibility shim for an early personal GCP
  Agent Runtime prototype. It declares a descriptive ADK stub with ``tools=[]``
  and **zero authority to execute the engine, call stages, or write data**.
- ``lesson-engine`` is a deterministic Python pipeline where code owns 100% of
  orchestration, validation, retries, ledger writes, and routing. See
  ``docs/architecture-overview.md`` for the canonical architecture.
"""
# Copyright 2026 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     https://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

from google.adk.agents import Agent
from google.adk.apps import App
from google.adk.models import Gemini
from google.genai import types

import os
from dotenv import load_dotenv

load_dotenv()

# The descriptive compatibility stub uses the engine's primary model unless a
# deliberate override is set; one configuration scheme, one default.
MODEL = (
    os.getenv("CURRDEV_ADK_MODEL")
    or os.getenv("LESSON_ENGINE_GEMINI_MODEL")
    or "gemini-3.8-flash"
)


root_agent = Agent(
    name="lesson_engine",
    model=Gemini(
        model=MODEL,
        retry_options=types.HttpRetryOptions(attempts=3),
    ),
    instruction=(
        "This legacy GCP prototype compatibility stub describes the deterministic "
        "lesson-engine Python pipeline. Production targets AWS and runs "
        "lesson_engine.Engine directly. Lesson execution is available only through "
        "the deterministic lesson-jobs request interface (the container's "
        "/lesson-jobs route); this stub has tools=[] and zero authority to run "
        "the engine or write data."
    ),
    tools=[],
)

app = App(
    root_agent=root_agent,
    name="app",
)
