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

# The three deploy targets. vars/env.tfvars ships `your-*-project-id`
# placeholders, and the validations below are what stop a plan from being read
# against them. Same guard as single-project/variables.tf, for the same reason
# (#67): a placeholder nothing refuses is only a placeholder to whoever wrote
# it.
variable "prod_project_id" {
  type        = string
  description = "**Production** Google Cloud Project ID for resource deployment."

  validation {
    # Inlined rather than pulled from a local: referencing anything but the
    # variable itself in a validation condition needs Terraform 1.9, and
    # providers.tf declares >= 1.0.0.
    condition = !contains(
      [
        "REPLACE_ME",
        "your-project-id",
        "your-production-project-id",
        "your-staging-project-id",
        "your-cicd-project-id",
      ],
      var.prod_project_id
    )
    error_message = "prod_project_id is still the checked-in placeholder. Set it to the real Google Cloud project id in vars/env.tfvars before planning; see deployment/README.md."
  }

  # Shape, not existence: a typo here is otherwise reported by the API on the
  # first call, well after the plan has been read and trusted.
  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{4,28}[a-z0-9]$", var.prod_project_id))
    error_message = "prod_project_id is not a Google Cloud project id: 6-30 characters, lowercase letters, digits and hyphens, starting with a letter and not ending with a hyphen."
  }
}

variable "staging_project_id" {
  type        = string
  description = "**Staging** Google Cloud Project ID for resource deployment."

  validation {
    # Inlined rather than pulled from a local: referencing anything but the
    # variable itself in a validation condition needs Terraform 1.9, and
    # providers.tf declares >= 1.0.0.
    condition = !contains(
      [
        "REPLACE_ME",
        "your-project-id",
        "your-production-project-id",
        "your-staging-project-id",
        "your-cicd-project-id",
      ],
      var.staging_project_id
    )
    error_message = "staging_project_id is still the checked-in placeholder. Set it to the real Google Cloud project id in vars/env.tfvars before planning; see deployment/README.md."
  }

  # Shape, not existence: a typo here is otherwise reported by the API on the
  # first call, well after the plan has been read and trusted.
  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{4,28}[a-z0-9]$", var.staging_project_id))
    error_message = "staging_project_id is not a Google Cloud project id: 6-30 characters, lowercase letters, digits and hyphens, starting with a letter and not ending with a hyphen."
  }
}

variable "cicd_runner_project_id" {
  type        = string
  description = "Google Cloud Project ID where CI/CD pipelines will execute."

  validation {
    # Inlined rather than pulled from a local: referencing anything but the
    # variable itself in a validation condition needs Terraform 1.9, and
    # providers.tf declares >= 1.0.0.
    condition = !contains(
      [
        "REPLACE_ME",
        "your-project-id",
        "your-production-project-id",
        "your-staging-project-id",
        "your-cicd-project-id",
      ],
      var.cicd_runner_project_id
    )
    error_message = "cicd_runner_project_id is still the checked-in placeholder. Set it to the real Google Cloud project id in vars/env.tfvars before planning; see deployment/README.md."
  }

  # Shape, not existence: a typo here is otherwise reported by the API on the
  # first call, well after the plan has been read and trusted.
  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{4,28}[a-z0-9]$", var.cicd_runner_project_id))
    error_message = "cicd_runner_project_id is not a Google Cloud project id: 6-30 characters, lowercase letters, digits and hyphens, starting with a letter and not ending with a hyphen."
  }
}

variable "region" {
  type        = string
  description = "Google Cloud region for resource deployment."
  default     = "us-east1"
}

variable "host_connection_name" {
  description = "Name of the host connection to create in Cloud Build"
  type        = string
  default     = "currdevagents-github-connection"
}

variable "repository_name" {
  description = "Name of the repository you'd like to connect to Cloud Build"
  type        = string
}

# ---------------------------------------------------------------------------
# Two identities, two role sets. The runtime identity (app SA, one per
# environment) is what the lesson engine runs as. The deployment identity
# (CI/CD runner SA) is what GitHub Actions authenticates as through Workload
# Identity Federation. Neither list contains a role the other needs.
# deployment/README.md holds the full permission matrix.
# ---------------------------------------------------------------------------

variable "app_sa_roles" {
  description = "Project-wide roles for the runtime service account in each deploy project. Storage and secret access are resource-scoped in storage.tf and durable_state.tf; do not add roles/storage.admin here."
  type        = list(string)
  default = [
    # Call Gemini on Vertex AI.
    "roles/aiplatform.user",
    # Logs and traces from the running container.
    "roles/logging.logWriter",
    "roles/cloudtrace.agent",
    # Commitment ledger in Firestore (no collection-scoped role exists).
    "roles/datastore.user",
    # API calls are billed to the runtime project.
    "roles/serviceusage.serviceUsageConsumer",
  ]
}

# Roles for the CI/CD runner inside the CI/CD project itself. With GitHub
# Actions and Workload Identity Federation nothing is built or stored in this
# project: the runner only mints tokens here (granted on the service account in
# iam.tf) and uses the project as its quota project. The template's
# storage.admin, artifactregistry.writer and cloudbuild.builds.builder grants
# served a Cloud Build trigger variant this repository does not use.
variable "cicd_roles" {
  description = "Project-wide roles for the CI/CD runner service account in the CI/CD project."
  type        = list(string)
  default = [
    "roles/serviceusage.serviceUsageConsumer",
  ]
}

# Roles for the CI/CD runner in each deploy project (staging, prod).
variable "cicd_sa_deployment_required_roles" {
  description = "Roles for the CI/CD runner service account in the staging and prod projects."
  type        = list(string)
  default = [
    # Deploy the reasoning engine so that it runs as the environment's app SA.
    "roles/iam.serviceAccountUser",
    # Create and update the reasoning engine.
    "roles/aiplatform.user",
    # `agents-cli deploy` stages the source archive in a bucket it creates in
    # the target project, and the staging workflow copies load-test reports to
    # the logs bucket. Bucket creation has no bucket-scoped equivalent, so this
    # is the one broad storage grant left, and it sits on the deployment
    # identity, not the runtime. Narrow it to bucket-scoped objectUser once the
    # staging bucket is pre-created and the deploy is pointed at it.
    "roles/storage.admin",
  ]
}

variable "repository_owner" {
  description = "Owner of the Git repository - username or organization"
  type        = string
}

variable "create_repository" {
  description = "Flag indicating whether to create a new Git repository"
  type        = bool
  default     = false
}

# ---------------------------------------------------------------------------
# Lesson engine configuration (config.py ENV_KEYS names). Published to GitHub
# Actions variables so the deploy workflows carry exactly these values.
# ---------------------------------------------------------------------------
variable "lesson_engine_gemini_model" {
  type        = string
  description = "LESSON_ENGINE_GEMINI_MODEL: primary generation model. Confirm availability in Model Garden before a real run."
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
  description = "Create the (default) Firestore database in each deploy project. Set false when the projects already have one."
  default     = true
}

variable "firestore_location" {
  type        = string
  description = "Firestore location id. Defaults to var.region."
  default     = null
}

# Secret ids (never values) the runtime may read in each deploy project.
# Secrets are created outside Terraform. Example: ["notion-api-token",
# "notion-parent-page-id"].
variable "runtime_secret_ids" {
  type        = list(string)
  description = "Secret Manager secret ids the runtime service account may access in each deploy project."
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
