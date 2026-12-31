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

provider "google" {
  project               = var.project_id
  region                = var.region
  user_project_override = true
}

# Telemetry: OpenTelemetry completion uploads and load-test reports.
resource "google_storage_bucket" "logs_data_bucket" {
  name                        = "${var.project_id}-${var.project_name}-logs"
  location                    = var.region
  project                     = var.project_id
  uniform_bucket_level_access = true

  depends_on = [resource.google_project_service.services]
}

# Run artifacts (ADR 0003). One dedicated bucket, distinct from the telemetry
# bucket on purpose: LESSON_ENGINE_RUNS_BUCKET must name this bucket and no
# other. Versioning keeps every write of run.json and every approval decision
# recoverable; there is no force_destroy because these are the durable record
# of what the engine did.
resource "google_storage_bucket" "runs_bucket" {
  name                        = "${var.project_id}-${var.project_name}-runs"
  location                    = var.region
  project                     = var.project_id
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"

  versioning {
    enabled = true
  }

  depends_on = [resource.google_project_service.services]
}

# Bucket-scoped access for the runtime identity. roles/storage.objectUser is
# object read/write/list on this bucket only: no bucket creation, no IAM
# changes, no access to any other bucket in the project.
resource "google_storage_bucket_iam_member" "app_sa_runs_bucket" {
  bucket = google_storage_bucket.runs_bucket.name
  role   = "roles/storage.objectUser"
  member = "serviceAccount:${google_service_account.app_sa.email}"
}

# The telemetry completion hook writes JSONL under gs://<logs>/completions.
resource "google_storage_bucket_iam_member" "app_sa_logs_bucket" {
  bucket = google_storage_bucket.logs_data_bucket.name
  role   = "roles/storage.objectUser"
  member = "serviceAccount:${google_service_account.app_sa.email}"
}
