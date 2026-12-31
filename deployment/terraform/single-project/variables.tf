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

variable "project_name" {
  type        = string
  description = "Project name used as a base for resource naming"
  default     = "currdevagents"
}

# The deploy target. No project has been chosen yet (#19), so the checked-in
# value is a placeholder and the validation below is what keeps it from being
# planned or applied.
#
# The file used to carry `notion-agents-502317` -- a scaffolded default with
# the exact shape of a real project id (#67). A placeholder nothing refuses is
# only a placeholder to whoever wrote it: to the next person running the
# documented `terraform plan -var-file=vars/env.tfvars`, it is a project id,
# and an apply would land on whatever project that string names. A comment
# cannot stop that; a validation block can.
variable "project_id" {
  type        = string
  description = "Google Cloud Project ID for resource deployment. The checked-in value is a refused placeholder until a deploy target is chosen (#19)."

  validation {
    # Inlined rather than pulled from a local: referencing anything but the
    # variable itself in a validation condition needs Terraform 1.9, and
    # providers.tf declares >= 1.0.0.
    condition = !contains(
      [
        "REPLACE_ME",
        "your-project-id",
        "your-google-cloud-project-id",
      ],
      var.project_id
    )
    error_message = "project_id is still the checked-in placeholder. Set it to the real Google Cloud project id in vars/env.tfvars before planning; see deployment/README.md."
  }

  # Shape, not existence: a typo here is otherwise reported by the API on the
  # first call, well after the plan has been read and trusted.
  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{4,28}[a-z0-9]$", var.project_id))
    error_message = "project_id is not a Google Cloud project id: 6-30 characters, lowercase letters, digits and hyphens, starting with a letter and not ending with a hyphen."
  }
}

# Decided 18 Sep 2026 (#19), and deliberately not a free variable any more.
# This region places the service, the run bucket and -- through
# var.firestore_location -- the Firestore commitment ledger. A Firestore
# database's location is fixed when it is created, so changing this default
# after the first apply means migrating the ledger, not editing a file.
#
# This is NOT the region the models are called in. That is gcp_region /
# GOOGLE_CLOUD_LOCATION, which is "global" and stays changeable. See
# docs/gcp-gemini-pilot.md section 1a.
variable "region" {
  type        = string
  description = "Google Cloud region for resource deployment. Fixed at us-east1 by decision #19; see docs/gcp-gemini-pilot.md section 1a before changing."
  default     = "us-east1"
}

variable "telemetry_logs_filter" {
  type        = string
  description = "Log Sink filter for capturing telemetry data. Captures logs with the `traceloop.association.properties.log_type` attribute set to `tracing`."
  default     = "labels.service_name=\"currdevagents\" labels.type=\"agent_telemetry\""
}

# ---------------------------------------------------------------------------
# Runtime identity: the service account the lesson engine runs as.
#
# Every role here is project-wide, so the list holds only roles that have no
# bucket- or secret-scoped equivalent. Storage and Secret Manager access are
# granted per resource in storage.tf and durable_state.tf instead. See
# deployment/README.md for the full permission matrix.
# ---------------------------------------------------------------------------
variable "app_sa_roles" {
  description = "Project-wide roles for the application (runtime) service account. Storage and secret access are resource-scoped elsewhere; do not add roles/storage.admin here."
  type        = list(string)
  default = [
    # Call Gemini on Vertex AI (the only way the engine reaches a model).
    "roles/aiplatform.user",
    # Write structured logs and traces from the running container.
    "roles/logging.logWriter",
    "roles/cloudtrace.agent",
    # Commitment ledger: Firestore documents in the collection named by
    # LESSON_ENGINE_FIRESTORE_COLLECTION. There is no collection-scoped IAM
    # role, so this is the narrowest grant Firestore offers.
    "roles/datastore.user",
    # Agent Runtime bills API calls to the runtime project.
    "roles/serviceusage.serviceUsageConsumer",
  ]
}

# The Vertex AI service identity is created by Google when the API is enabled
# and already holds the reasoning-engine service-agent role. The template it
# was generated from granted it every runtime role, storage.admin included.
# It only needs to read the staged source archive at deploy time, so the
# additive grant is read-only. If a deploy fails with a storage permission
# error, the fix is a bucket-scoped objectViewer on the staging bucket the
# deploy names, never storage.admin.
variable "vertex_service_identity_roles" {
  description = "Additive project-wide roles for the Vertex AI service identity (read-only storage for the deploy's staged source)."
  type        = list(string)
  default = [
    "roles/storage.objectViewer",
  ]
}

# ---------------------------------------------------------------------------
# Lesson engine configuration carried into the container.
# Names match src/lesson_engine/config.py ENV_KEYS exactly and are passed by
# the deploy workflows through --update-env-vars. The setup wizard that also
# wrote them has been retired; its replacement is specced in #64.
# ---------------------------------------------------------------------------
variable "lesson_engine_gemini_model" {
  type        = string
  description = "LESSON_ENGINE_GEMINI_MODEL: primary generation model (docs/model-routing-policy.md). Confirm availability in Model Garden before a real run."
  default     = "gemini-3.8-flash"
}

variable "lesson_engine_gemini_thinking_level" {
  type        = string
  description = "LESSON_ENGINE_GEMINI_THINKING_LEVEL for the generation model."
  default     = "high"
}

variable "lesson_engine_firestore_collection" {
  type        = string
  description = "LESSON_ENGINE_FIRESTORE_COLLECTION: Firestore collection holding the commitment ledger."
  default     = "lesson_commitments"
}

variable "lesson_engine_call_cap" {
  type        = number
  description = "LESSON_ENGINE_CALL_CAP: per-lesson cap on every model call (agents and eval-gate judges). Reaching it stops the run and escalates. Re-sized 19 Sep 2026 (ADR 0008): a clean lesson spends 11, and the legitimate worst case is 43 -- every stage taking both repair retries, plus Agent 2 and Agent 4 each sent back twice by their eval gate -- so the cap is 45. The old 60 was set for a pipeline with two critics and two whole-lesson gates and could no longer be reached."
  default     = 45
}

variable "create_firestore_database" {
  type        = bool
  description = "Create the project's (default) Firestore database in Native mode. Set false when the project already has one."
  default     = true
}

variable "firestore_location" {
  type        = string
  description = "Firestore location id. Defaults to var.region. Firestore accepts regional ids such as us-east1 and multi-region ids such as nam5."
  default     = null
}

# Secret Manager secrets the runtime may read, by secret id (not value). The
# secrets themselves are created outside Terraform so no secret value ever
# enters state, a plan, or this repository. Example: ["notion-api-token",
# "notion-parent-page-id"]. An empty list grants nothing.
variable "runtime_secret_ids" {
  type        = list(string)
  description = "Secret Manager secret ids the runtime service account may access (roles/secretmanager.secretAccessor, per secret)."
  default     = []
}

# Destination credentials injected into the container as environment
# variables, declared as `ENV_VAR = secret id`. The values never enter
# Terraform: the platform resolves each reference at container start, so no
# secret reaches state, a plan, or this repository, and the engine needs no
# Secret Manager client of its own.
#
# The secrets themselves are created outside Terraform. Every id used here is
# granted accessor on the runtime identity automatically (see
# local.runtime_accessible_secret_ids) -- injecting a secret the runtime
# cannot read is a deploy that fails at start-up.
#
# Example:
#   runtime_secret_env = {
#     TEAMS_WEBHOOK_URL    = "teams-webhook-url"
#     NOTION_API_TOKEN     = "notion-api-token"
#     NOTION_PARENT_PAGE_ID = "notion-parent-page-id"
#   }
variable "runtime_secret_env" {
  type        = map(string)
  description = "Environment variable name -> Secret Manager secret id, injected into the deployed container by reference."
  default     = {}
}
