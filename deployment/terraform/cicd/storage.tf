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
  region = var.region
  user_project_override = true
}

# Telemetry: OpenTelemetry completion uploads and load-test reports.
resource "google_storage_bucket" "logs_data_bucket" {
  for_each                    = toset(local.all_project_ids)
  name                        = "${each.value}-${var.project_name}-logs"
  location                    = var.region
  project                     = each.value
  uniform_bucket_level_access = true
  force_destroy               = true

  depends_on = [resource.google_project_service.cicd_services, resource.google_project_service.deploy_project_services]
}

# Run artifacts (ADR 0003), one dedicated bucket per deploy project. It is
# deliberately not the logs bucket: LESSON_ENGINE_RUNS_BUCKET names this bucket
# and nothing else. Versioned, never force-destroyed; it is the durable record
# of every run, approval, and model call.
resource "google_storage_bucket" "runs_bucket" {
  for_each                    = local.deploy_project_ids
  name                        = "${each.value}-${var.project_name}-runs"
  location                    = var.region
  project                     = each.value
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"

  versioning {
    enabled = true
  }

  depends_on = [resource.google_project_service.deploy_project_services]
}

# Bucket-scoped object access for each environment's runtime identity.
# roles/storage.objectUser: object read/write/list on this bucket only.
resource "google_storage_bucket_iam_member" "app_sa_runs_bucket" {
  for_each = local.deploy_project_ids

  bucket = google_storage_bucket.runs_bucket[each.key].name
  role   = "roles/storage.objectUser"
  member = "serviceAccount:${google_service_account.app_sa[each.key].email}"
}

# The telemetry completion hook writes JSONL under gs://<logs>/completions.
resource "google_storage_bucket_iam_member" "app_sa_logs_bucket" {
  for_each = local.deploy_project_ids

  bucket = google_storage_bucket.logs_data_bucket[each.value].name
  role   = "roles/storage.objectUser"
  member = "serviceAccount:${google_service_account.app_sa[each.key].email}"
}
