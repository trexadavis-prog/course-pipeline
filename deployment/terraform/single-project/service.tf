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

locals {
  dummy_source_b64 = trimspace(file("${path.module}/../shared/dummy_source.b64"))
}

resource "google_vertex_ai_reasoning_engine" "app" {
  display_name = var.project_name
  description  = "Agent deployed via Terraform"
  region       = var.region
  project      = var.project_id

  spec {
    agent_framework = "google-adk"
    service_account = google_service_account.app_sa.email

    deployment_spec {
      min_instances         = 1
      max_instances         = 10
      container_concurrency = 9

      resource_limits = {
        cpu    = "4"
        memory = "8Gi"
      }

      env {
        name  = "LOGS_BUCKET_NAME"
        value = google_storage_bucket.logs_data_bucket.name
      }

      # Lesson engine configuration (src/lesson_engine/config.py ENV_KEYS).
      # Terraform sets these at creation; because deployment_spec drift is
      # ignored below, the deploy workflow carries the same keys through
      # --update-env-vars (see output lesson_engine_env / GitHub variables).
      env {
        name  = "LESSON_ENGINE_RUNS_BUCKET"
        value = google_storage_bucket.runs_bucket.name
      }

      env {
        name  = "LESSON_ENGINE_LEDGER_BACKEND"
        value = "firestore"
      }

      env {
        name  = "LESSON_ENGINE_FIRESTORE_COLLECTION"
        value = var.lesson_engine_firestore_collection
      }

      env {
        name  = "LESSON_ENGINE_FIRESTORE_PROJECT"
        value = var.project_id
      }

      env {
        name  = "LESSON_ENGINE_GEMINI_MODEL"
        value = var.lesson_engine_gemini_model
      }

      env {
        name  = "LESSON_ENGINE_GEMINI_THINKING_LEVEL"
        value = var.lesson_engine_gemini_thinking_level
      }

      env {
        name  = "LESSON_ENGINE_CALL_CAP"
        value = tostring(var.lesson_engine_call_cap)
      }

      # Destination credentials (notifier.py CONFIG_KEYS, Emitter.config_keys).
      # By reference, never by value: `env` above would put the secret in
      # Terraform state. Empty by default, so a tree configured without a
      # notification destination injects nothing -- and the Agent Runtime
      # adapter then refuses to start a non-mock run (#58).
      dynamic "secret_env" {
        for_each = var.runtime_secret_env

        content {
          name = secret_env.key

          secret_ref {
            secret  = secret_env.value
            version = "latest"
          }
        }
      }

      # GOOGLE_CLOUD_PROJECT is reserved by Agent Runtime (the platform injects
      # it) and rejected in deployment_spec.env; GOOGLE_CLOUD_LOCATION is allowed.
      env {
        name  = "GOOGLE_CLOUD_LOCATION"
        value = "global"
      }

      env {
        name  = "GOOGLE_GENAI_USE_VERTEXAI"
        value = "True"
      }

      env {
        name  = "OTEL_SERVICE_NAME"
        value = "currdevagents"
      }

      env {
        name  = "OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT"
        value = "NO_CONTENT"
      }

      env {
        name  = "ADK_CAPTURE_MESSAGE_CONTENT_IN_SPANS"
        value = "false"
      }

      env {
        name  = "OTEL_SEMCONV_STABILITY_OPT_IN"
        value = "gen_ai_latest_experimental"
      }

      env {
        name  = "OTEL_INSTRUMENTATION_GENAI_UPLOAD_FORMAT"
        value = "jsonl"
      }

      env {
        name  = "OTEL_INSTRUMENTATION_GENAI_COMPLETION_HOOK"
        value = "upload"
      }

      env {
        name  = "OTEL_INSTRUMENTATION_GENAI_UPLOAD_BASE_PATH"
        value = "gs://${google_storage_bucket.logs_data_bucket.name}/completions"
      }

      env {
        name  = "GOOGLE_CLOUD_AGENT_ENGINE_ENABLE_TELEMETRY"
        value = "true"
      }
    }

    source_code_spec {
      inline_source {
        source_archive = local.dummy_source_b64
      }
      image_spec {}
    }
  }

  # Terraform creates the resource with a placeholder source build; CI/CD
  # overwrites the same source_code_spec with the real code. The deploy writes
  # source_code_spec, so the placeholder must use it too — a container_spec
  # placeholder would be left alongside it and Agent Engine rejects the update.
  # Ignore the spec and deployment_spec so Terraform never reverts the deployed agent.
  lifecycle {
    ignore_changes = [
      spec[0].container_spec,
      spec[0].source_code_spec,
      spec[0].deployment_spec,
    ]
  }

  # Make dependencies conditional to avoid errors.
  depends_on = [google_project_service.services]
}
