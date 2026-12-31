# Project name used for resource naming
project_name = "currdevagents"

# Your Google Cloud project id.
#
# REPLACE_ME is refused by a validation block in variables.tf, so `terraform
# plan -var-file=vars/env.tfvars` stops here rather than planning against
# whatever project the string happens to name. Until #19 picks a deploy
# target, an unreplaced value must not be plannable: this file used to carry
# the scaffolded `notion-agents-502317`, which has the exact shape of a real
# project id and would have applied against it (#67).
project_id = "REPLACE_ME"

# The Google Cloud region you will use to deploy the infrastructure
region = "us-east1"

# Firestore database already exists in this project
create_firestore_database = false
