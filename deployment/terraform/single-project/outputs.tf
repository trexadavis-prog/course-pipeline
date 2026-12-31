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

output "app_service_account_email" {
  description = "Application service account email"
  value       = google_service_account.app_sa.email
}

output "logs_bucket_name" {
  description = "Logs storage bucket name"
  value       = google_storage_bucket.logs_data_bucket.name
}

output "runs_bucket_name" {
  description = "Dedicated run-artifact bucket (LESSON_ENGINE_RUNS_BUCKET)"
  value       = google_storage_bucket.runs_bucket.name
}

# The exact --update-env-vars payload the deploy command must carry so the
# deployed engine matches this plan. Terraform ignores deployment_spec drift
# after creation, so the deploy is what keeps these current.
output "lesson_engine_env" {
  description = "Lesson engine environment (config.py ENV_KEYS names) for agents-cli deploy --update-env-vars"
  value = {
    LESSON_ENGINE_RUNS_BUCKET           = google_storage_bucket.runs_bucket.name
    LESSON_ENGINE_LEDGER_BACKEND        = "firestore"
    LESSON_ENGINE_FIRESTORE_COLLECTION  = var.lesson_engine_firestore_collection
    LESSON_ENGINE_FIRESTORE_PROJECT     = var.project_id
    LESSON_ENGINE_GEMINI_MODEL          = var.lesson_engine_gemini_model
    LESSON_ENGINE_GEMINI_THINKING_LEVEL = var.lesson_engine_gemini_thinking_level
    LESSON_ENGINE_CALL_CAP              = tostring(var.lesson_engine_call_cap)
  }
}

# The matching --secrets payload. Kept separate from lesson_engine_env
# because the two travel differently: env values are plaintext flags,
# credentials are references the platform resolves. Only ids appear here, so
# the output is safe to print.
output "lesson_engine_secret_env" {
  description = "Destination credentials for agents-cli deploy --secrets (ENV=SECRET_ID, values never shown)"
  value       = var.runtime_secret_env
}
