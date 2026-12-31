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

# Commitment ledger and emitter secrets (ADR 0003), per deploy project.

# Firestore Native mode, (default) database. ABANDON on destroy: the ledger is
# the record that stops a trashed duplicate from being tied back to, so
# Terraform never deletes it.
resource "google_firestore_database" "ledger" {
  for_each = var.create_firestore_database ? local.deploy_project_ids : {}

  project         = each.value
  name            = "(default)"
  location_id     = coalesce(var.firestore_location, var.region)
  type            = "FIRESTORE_NATIVE"
  deletion_policy = "ABANDON"

  depends_on = [resource.google_project_service.deploy_project_services]
}

# Per-secret accessor grants for each environment's runtime identity.
# Terraform never creates the secrets or reads their values.
resource "google_secret_manager_secret_iam_member" "app_sa_secret_accessor" {
  for_each = {
    for pair in setproduct(
      keys(local.deploy_project_ids),
      tolist(local.runtime_accessible_secret_ids),
    ) :
    "${pair[0]}-${pair[1]}" => {
      env       = pair[0]
      secret_id = pair[1]
    }
  }

  project   = local.deploy_project_ids[each.value.env]
  secret_id = each.value.secret_id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.app_sa[each.value.env].email}"

  depends_on = [resource.google_project_service.deploy_project_services]
}

# Accessor is granted for every secret the runtime is asked to read: the ids
# listed outright, plus the ids behind the injected environment variables.
locals {
  runtime_accessible_secret_ids = toset(concat(
    var.runtime_secret_ids,
    values(var.runtime_secret_env),
  ))
}
