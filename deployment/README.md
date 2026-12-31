# Deployment: Agent Runtime, IAM, and the review procedure

This directory holds the Terraform for the lesson engine on Google Cloud
Agent Runtime. Two trees exist:

| Tree | Use |
| --- | --- |
| `terraform/single-project/` | One project. Manual deploys with `agents-cli deploy`. |
| `terraform/cicd/` | CI/CD project plus staging and prod. GitHub Actions deploys through Workload Identity Federation (WIF). |

Both trees create the same shape of durable state and grant the same,
resource-scoped permissions. Nothing in this directory is applied
automatically. **No `terraform apply`, `agents-cli deploy`, or other GCP
mutation happens without the user's explicit approval**, and production is
deployed only by a manually dispatched workflow behind a protected GitHub
environment.

## What the engine needs at runtime

There are **two categories**, and the difference is deliberate.

**The engine's own settings** are the names in `src/lesson_engine/config.py`
`ENV_KEYS`. They are plain values — a bucket name, a model id, a cap — and
they travel as environment variables: a Terraform `env` block at creation,
`agents-cli deploy --update-env-vars` on every deploy after that.

**Destination credentials** are declared by the module that owns the
destination, never by `config.py`: `notifier.py` `CONFIG_KEYS` for the
notification webhook, `Emitter.config_keys` for each emitter.
`EngineConfig.with_keys` resolves them by the same precedence. This is what
lets a new destination land without editing the shared config table — but it
also means `ENV_KEYS` is *not* the full list of what the container reads, and
reading it as though it were is how `TEAMS_WEBHOOK_URL` ended up set by
nothing (#58). Credentials travel as secret **references**
(`deployment_spec.secret_env`, `agents-cli deploy --secrets`), so no value
enters Terraform state, a plan, a workflow log, or this repository, and the
container never calls Secret Manager itself.

`tests/test_deployment_config_surface.py` walks both tables and fails if a
name the code reads is missing from `.env.example` or from this file.

The setup wizard that used to write these has been retired; its replacement is
specced in #64. Until it exists, the values are set by Terraform and by the
deploy workflows, and there is no scripted path for a first-time local setup.

**When it is built, it must read the deploy project from
`terraform/*/vars/env.tfvars` rather than prompting for one of its own** (#67).
Two places to type a project id is two places for them to disagree, and the
one Terraform reads is the one that gets mutated.

### Engine settings — environment variables

| Variable | Source of the value | Purpose |
| --- | --- | --- |
| `GOOGLE_CLOUD_PROJECT` | Injected by Agent Runtime (never set in a deployment spec) | Vertex AI project |
| `GOOGLE_CLOUD_LOCATION` | Terraform env block / deploy flag | Vertex AI location |
| `LESSON_ENGINE_RUNS_BUCKET` | Dedicated runs bucket created by Terraform | Run artifacts, approvals, model-call telemetry (ADR 0003) |
| `LESSON_ENGINE_LEDGER_BACKEND` | `firestore` on Agent Runtime | Commitment ledger backend |
| `LESSON_ENGINE_FIRESTORE_PROJECT` | Defaults to the runtime project | Ledger project |
| `LESSON_ENGINE_FIRESTORE_COLLECTION` | Terraform variable | Ledger collection |
| `LESSON_ENGINE_GEMINI_MODEL` | Terraform variable | The generation model, the only one the engine calls (ADR 0009) |
| `LESSON_ENGINE_GEMINI_THINKING_LEVEL` | Terraform variable | Generation model reasoning level |
| `LESSON_ENGINE_CALL_CAP` | Terraform variable (45, re-sized 19 Sep 2026) | Per-lesson cap on every model call; reaching it stops the run and escalates |

### Destination credentials — secret references

Set one `runtime_secret_env` entry per credential, `ENV_VAR = secret id`. That
one entry drives all three places the id is needed: the accessor grant on the
runtime identity, the `secret_env` block Terraform creates the engine with,
and the `<ENV_VAR>_SECRET_ID` GitHub Actions variable the deploy workflows
pass through `--secrets`. The secrets themselves are created outside
Terraform, so no value ever enters state or a plan.

| Variable | Declared by | Required | Purpose |
| --- | --- | --- | --- |
| `TEAMS_WEBHOOK_URL` | `notifier.py` `CONFIG_KEYS` | **Yes, for any non-mock run** | The only way an escalation or a review page leaves the process. Unset, `TeamsNotifier` records every message with `delivered: false` and pages nobody, so a run halts for a human who was never called. `LessonEngineAdapter` refuses to start a non-mock run without it, and both deploy workflows fail before deploying if `TEAMS_WEBHOOK_URL_SECRET_ID` is empty. |
| `NOTION_API_TOKEN`, `NOTION_PARENT_PAGE_ID` | `emitters/notion.py` `config_keys` | Not while emission is dry-run only | Notion emitter. Optional today because Agent Runtime refuses live emission; required before the first real write (#21). |

The runs bucket is deliberately separate from the telemetry/logs bucket.
Pointing `LESSON_ENGINE_RUNS_BUCKET` at any other bucket is a configuration
error, not a shortcut: the runs bucket is versioned and never
force-destroyed, the logs bucket is neither.

The reasoning engine resource ignores drift on `deployment_spec`, so Terraform
sets these values only when it first creates the engine. Every later deploy
must carry the same keys through `agents-cli deploy --update-env-vars`. The
cicd tree publishes the values as GitHub Actions variables
(`RUNS_BUCKET_NAME_STAGING`, `RUNS_BUCKET_NAME_PROD`, `LESSON_ENGINE_*`) so the
workflows read them from one place, and both deploy workflows fail before
deploying if any of them is empty.

## External routes

Agent Runtime exposes custom HTTP routes behind a passthrough path that
already ends in `/api`:

```
https://{region}-aiplatform.googleapis.com/reasoningEngines/v1/projects/{project}/locations/{region}/reasoningEngines/{id}/api{route}
```

The container therefore registers routes with no `/api` of their own (see
`app/runtime_api.py`). Registering `/api/lesson-jobs` inside the container
would produce `/api/api/lesson-jobs` externally and a 404. The URL contains
exactly one `/api`. Tests in `tests/test_runtime_api.py` pin this for every
route, not just the first one.

| Method | `{route}` | What it is for |
| --- | --- | --- |
| `POST` | `/lesson-jobs` | Start one lesson. It runs until the first human node and returns `halted_at`. |
| `GET` | `/lesson-runs/{run_id}/review` | The packet at the node the run waits at: the outputs, the inputs they were built from, the judge's evidence, the option banks, and the verdicts this node offers. |
| `GET` | `/lesson-runs/{run_id}/review/page` | The same packet as HTML. The page written into the run at the halt is addressed `gs://`, which opens in nobody's browser. |
| `POST` | `/lesson-runs/{run_id}/review` | Submit a verdict. The decision is recorded first, then the engine acts on it in the same call, so the response carries both the written review and wherever the run stopped next. |
| `POST` | `/lesson-runs/{run_id}/resume` | Carry a halted run on with no verdict. Not every halt waits on a person -- a spent call budget or a failed review delivery does not. |

Starting a run is the smallest part of serving one: every lesson halts at the
first of nine human nodes, so a deployment with only `/lesson-jobs` can begin
lessons and finish none (#55, #56).

All four take an optional `?node=` to address a node other than the one the
run is currently waiting at. Nothing is re-validated at the HTTP edge: the
adapter re-applies the job guards and `ReviewDesk` does the refusing, so these
routes and `lesson-engine --review` cannot drift into disagreeing about what a
valid decision is. An unknown run is a 404, a request that does not fit the
run's state is a 422, and a refused job is the 400 it has always been.

### Exercising the review surface on a dry run

A mocked run auto-approves by default, so it completes without stopping and
proves only that `/lesson-jobs` works. To make a practice deploy exercise the
halt/review/resume cycle, build the adapter with a file approval provider:

```python
LessonEngineAdapter(approvals=lambda store: FileApprovalProvider(store.path))
```

The run then stops at every human node the way a real-model run does, with no
real model and no live emission.

## Two identities

| Identity | Who uses it | Where it is granted |
| --- | --- | --- |
| **Runtime** (`app_sa`, one per environment) | The lesson engine container | Deploy project(s): project-wide roles in `iam.tf`, bucket grants in `storage.tf`, Firestore and secret grants in `durable_state.tf` |
| **Deployment** (`cicd_runner_sa`, cicd tree only) | GitHub Actions through WIF | CI/CD project (`cicd_roles`) and deploy projects (`cicd_sa_deployment_required_roles`) |
| **Vertex AI service agent** (Google-managed) | Agent Runtime pulling the staged source | Deploy project (`vertex_service_identity_roles`) |

No role appears in more than one list unless both identities need it.

## Permission matrix

### Runtime identity

| Grant | Scope | Why |
| --- | --- | --- |
| `roles/aiplatform.user` | project | Call Gemini on Vertex AI. |
| `roles/logging.logWriter` | project | Container logs. |
| `roles/cloudtrace.agent` | project | OpenTelemetry traces. |
| `roles/datastore.user` | project | Read and write the Firestore ledger. Firestore has no collection-scoped IAM role; the collection boundary is enforced by `LESSON_ENGINE_FIRESTORE_COLLECTION` in code. |
| `roles/serviceusage.serviceUsageConsumer` | project | Bill API calls to the runtime project. |
| `roles/storage.objectUser` | runs bucket | Write and read run artifacts. Object-level only; cannot change bucket policy or create buckets. |
| `roles/storage.objectUser` | logs bucket | Telemetry completion uploads. |
| `roles/secretmanager.secretAccessor` | each secret id in `runtime_secret_ids` **and** each id behind a `runtime_secret_env` entry | Read the destination credentials — the Teams webhook and the Notion pair. Terraform never creates the secrets or reads their values. Injecting a secret the runtime cannot read is a deploy that fails at start-up, so the two lists are unioned rather than maintained separately. |

Removed from the template: `roles/storage.admin` on the runtime identity. The
engine never creates buckets and never needs bucket-policy access.

### Deployment identity (cicd tree)

| Grant | Scope | Why |
| --- | --- | --- |
| `roles/iam.workloadIdentityUser` | the runner SA (binding on the SA, `wif.tf`) | Let GitHub Actions impersonate the runner. |
| `roles/serviceusage.serviceUsageConsumer` | CI/CD project | Quota project for the runner's own API calls. |
| `roles/iam.serviceAccountUser` | staging, prod | Deploy the engine so it runs as that environment's runtime identity. |
| `roles/aiplatform.user` | staging, prod | Create and update the reasoning engine. |
| `roles/storage.admin` | staging, prod | `agents-cli deploy` stages the source archive in a bucket it creates in the target project, and the staging workflow copies load-test reports to the logs bucket. Bucket creation has no bucket-scoped equivalent, so this is the one broad storage grant left. It sits on the deployment identity, not the runtime. |
| `roles/iam.serviceAccountTokenCreator`, `roles/iam.serviceAccountUser` | each runtime SA (binding on the SA) | Impersonate the runtime identity during deploy. |

Removed from the template: `roles/storage.admin`, `roles/aiplatform.user`,
`roles/logging.logWriter`, `roles/cloudtrace.agent`,
`roles/artifactregistry.writer`, `roles/cloudbuild.builds.builder` in the
CI/CD project. Those served a Cloud Build trigger variant; with GitHub
Actions and WIF nothing runs or is stored in the CI/CD project.

**Narrowing path for `storage.admin`:** pre-create the staging bucket
`agents-cli deploy` uses, point the deploy at it, and replace `storage.admin`
with `roles/storage.objectUser` on that bucket plus the logs bucket. Do this
once a deploy has actually run and the bucket name it chose is known; guessing
it before then is how a deploy gets locked out.

### Single-project tree

The single-project tree has no deployment identity. Whoever runs
`agents-cli deploy` uses their own credentials. The default compute service
account keeps `roles/cloudbuild.builds.builder` for the build step of a manual
deploy; that is deploy-time, not runtime, and is documented in `iam.tf`.

### Vertex AI service agent

`roles/storage.objectViewer` at project scope: Agent Runtime's own identity
reads the staged source archive. Fallback if a deploy fails on that read:
grant `objectViewer` on the specific staging bucket instead. It never touches
the runs bucket for writes.

## Durable state created by Terraform

| Resource | Setting | Why |
| --- | --- | --- |
| Runs bucket `<project>-<name>-runs` | uniform access, public access prevention enforced, versioning on, no `force_destroy` | Durable record of every run and approval. Never deleted by Terraform. |
| Logs bucket `<project>-<name>-logs` | uniform access, `force_destroy` (template) | Telemetry and load-test reports. |
| Firestore `(default)`, Native mode | `deletion_policy = "ABANDON"` | The ledger. Terraform never deletes it. Set `create_firestore_database = false` when the project already has one. |

APIs enabled per deploy project add `storage`, `firestore`, and
`secretmanager` to the template's list.

## Reviewing a plan without applying

Terraform is not on PATH on the current development machine, so plans have
not been run here. The procedure when it is available:

```bash
cd deployment/terraform/single-project
terraform init -backend=false
terraform validate
terraform plan -var-file=vars/env.tfvars -out=plan.tfplan
terraform show plan.tfplan
```

**The plan will refuse to run until a project is chosen**, and that is
deliberate (#67). Every project-id variable carries a `validation` block that
rejects the checked-in placeholder, so the error you get first is:

```
project_id is still the checked-in placeholder. Set it to the real Google
Cloud project id in vars/env.tfvars before planning.
```

Replace `REPLACE_ME` in `vars/env.tfvars` (and the three `your-*-project-id`
values in the cicd tree) with the real project id. The file used to ship
`notion-agents-502317`, a scaffolded default with the exact shape of a real
project id; a plan against it would have targeted whatever project that string
names.

**The project is created in Google Antigravity, not from this repository**, so
until it exists there is no id to put here and the refusal is the correct
state. Record the id in this file when Antigravity creates it (#67).
Confirmed deploy target: `notion-agents-502317` (Decision #19 / #67).

For the cicd tree use `vars/env.tfvars` there and expect three projects in the
plan. Review the plan for:

1. Every `google_project_iam_member` and `*_iam_member` in the plan appears in
   the permission matrix above with the same scope.
2. No `force_destroy = true` on the runs bucket. No `DELETE` deletion policy
   on Firestore.
3. `deployment_spec.env` contains no `GOOGLE_CLOUD_PROJECT` and no secret
   value. Every credential appears as a `secret_env` block naming a secret by
   id; a credential in an `env` block is the defect this check exists for.
4. The `lesson_engine_env` output (single-project) or the GitHub variables
   (cicd) carry the same names `config.py` `ENV_KEYS` reads, and
   `lesson_engine_secret_env` / the `*_SECRET_ID` variables carry every
   destination credential.

`terraform apply` is a separate, explicitly approved step. Applying the
tightened IAM to a project where the template roles were already applied will
show removals; those removals are the point, and the plan is how they are
reviewed. In the single-project tree the Vertex AI service-agent grant changed
its `for_each` key shape, so a previously applied grant will be destroyed and
re-created with the same role.

## Deploy workflows

| Workflow | Trigger | Gate |
| --- | --- | --- |
| `pr_checks.yaml` | PR to `main` | Offline `verify` job: Ruff, `mypy --strict src/lesson_engine app`, tests with coverage, per-file floors, generated specs match their build. Integration job runs only where WIF variables exist. |
| `staging.yaml` | push to `main` | `verify` must pass, then deploy to staging with the full `LESSON_ENGINE_*` set, then load test. Does **not** call production. |
| `deploy-to-prod.yaml` | `workflow_dispatch` only, with `confirm=deploy` | `verify`, then the `production` environment's required-reviewer rule, then deploy. `workflow_call` was removed so nothing chains into it. |

Configure the `production` environment's required reviewers in GitHub before
the first production deploy; the environment exists (Terraform creates it)
but the protection rule is set in the GitHub UI.

## Status

Nothing here has been applied. No GCP project has been chosen for a real
deployment: `vars/env.tfvars` carries `REPLACE_ME`, and a `validation` block
refuses it, so the documented plan command stops rather than targeting a
project nobody picked (#67). The region is fixed at `us-east1` by decision
#19. Model IDs are the policy's targets and must be confirmed in Model Garden
for the chosen region before a real run.
