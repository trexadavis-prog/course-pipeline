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

# Commitment ledger and emitter secrets (ADR 0003).

# Firestore Native mode, (default) database. The engine's Firestore ledger
# writes documents under LESSON_ENGINE_FIRESTORE_COLLECTION; the unique
# constraint on (unit, commitment_type, value) is enforced by the ledger's
# transactional writer, not by the database. ABANDON means `terraform destroy`
# leaves the ledger in place: losing it would let a trashed duplicate be tied
# back to, which is the failure the ledger exists to prevent.
resource "google_firestore_database" "ledger" {
  count = var.create_firestore_database ? 1 : 0

  project         = var.project_id
  name            = "(default)"
  location_id     = coalesce(var.firestore_location, var.region)
  type            = "FIRESTORE_NATIVE"
  deletion_policy = "ABANDON"

  depends_on = [resource.google_project_service.services]
}

# Per-secret accessor grants. Terraform never creates the secrets or sees
# their values; it only lets the runtime identity read the ones listed by id
# and the ones injected by reference in var.runtime_secret_env.
# No project-wide Secret Manager role is granted.
resource "google_secret_manager_secret_iam_member" "app_sa_secret_accessor" {
  for_each = local.runtime_accessible_secret_ids

  project   = var.project_id
  secret_id = each.value
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.app_sa.email}"

  depends_on = [resource.google_project_service.services]
}

# Accessor is granted for every secret the runtime is asked to read: the ids
# listed outright, plus the ids behind the injected environment variables.
locals {
  runtime_accessible_secret_ids = toset(concat(
    var.runtime_secret_ids,
    values(var.runtime_secret_env),
  ))
}
