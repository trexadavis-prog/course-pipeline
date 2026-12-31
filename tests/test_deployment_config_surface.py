"""Every env name the code reads must reach a deployment path (#58).

``TEAMS_WEBHOOK_URL`` was read by ``notifier.py`` and set by nothing: not
Terraform, not the deploy workflows, not ``.env.example``, not the README's
env table. Nothing failed, because a notifier with no destination records
``delivered: False`` and carries on. A deployed run would have halted for a
human review and paged nobody.

The gap was possible because the engine has **two** categories of
configuration and only one of them is enumerated in a single place:

* ``config.py`` ``ENV_KEYS`` -- what the engine itself resolves.
* Destination credentials -- declared by the module that owns the
  destination (``notifier.CONFIG_KEYS``, ``Emitter.config_keys``) and
  resolved through ``EngineConfig.with_keys``. ``config.py`` deliberately
  never learns their names, which is exactly why nothing noticed they were
  missing downstream.

These tests walk the second category and check each name actually appears
where a deployer would look. They are about the *deploy surface*, not about
values: no secret is read and none is expected to exist.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from lesson_engine import notifier
from lesson_engine.config import ENV_KEYS
from lesson_engine.emitters import KNOWN_EMITTERS, emitter_class

REPO_ROOT = Path(__file__).resolve().parents[1]
ENV_EXAMPLE = REPO_ROOT / ".env.example"
DEPLOY_README = REPO_ROOT / "deployment" / "README.md"
WORKFLOWS = (
    REPO_ROOT / ".github" / "workflows" / "staging.yaml",
    REPO_ROOT / ".github" / "workflows" / "deploy-to-prod.yaml",
)
SERVICE_TF = (
    REPO_ROOT / "deployment" / "terraform" / "single-project" / "service.tf",
    REPO_ROOT / "deployment" / "terraform" / "cicd" / "service.tf",
)


def destination_credentials() -> dict[str, str]:
    """``env var -> who declares it``, for every credential outside ENV_KEYS."""
    found = dict.fromkeys(notifier.CONFIG_KEYS.values(), "notifier.CONFIG_KEYS")
    for emitter_name in KNOWN_EMITTERS:
        implementation = emitter_class(emitter_name)
        for name in implementation.config_keys.values():
            found[name] = f"{emitter_name} emitter config_keys"
    return found


CREDENTIALS = destination_credentials()

#: Deploy plumbing, not configuration the engine reads. ``<ENV>_SECRET_ID``
#: is a GitHub Actions variable holding a Secret Manager *id*; the credential
#: itself arrives under ``<ENV>``. ``*_STAGING`` / ``*_PROD`` name one
#: environment's value of a shared key.
PLUMBING_SUFFIXES = ("_SECRET_ID", "_STAGING", "_PROD")


def engine_variable_names(text: str) -> set[str]:
    """Every name in ``text`` that claims to be a key the engine resolves.

    Scoped to the engine's own prefixes: the deployment files also carry
    ``OTEL_*`` and ``ADK_*`` keys, which belong to the runtime rather than to
    this configuration and are not ours to check.
    """
    found = set(re.findall(r"\b(?:LESSON_ENGINE|NOTION|TEAMS)_[A-Z0-9_]+\b", text))
    return {name for name in found if not name.endswith(PLUMBING_SUFFIXES)}


def test_the_two_configuration_categories_do_not_overlap() -> None:
    """A destination credential in ENV_KEYS would be resolved twice, two ways.

    ``with_keys`` skips a key already supplied as an explicit override, so a
    name in both tables resolves by whichever path ran last. Keeping the
    tables disjoint is what makes the precedence rule a single rule.
    """
    assert not set(ENV_KEYS.values()) & set(CREDENTIALS)


@pytest.mark.parametrize("env_name", sorted(CREDENTIALS))
def test_a_destination_credential_is_named_in_the_env_example(env_name: str) -> None:
    """Someone setting up locally has to be able to find the name."""
    text = ENV_EXAMPLE.read_text(encoding="utf-8")
    assert env_name in text, (
        f"{env_name} is read by {CREDENTIALS[env_name]} but appears nowhere in "
        f".env.example, so a local setup cannot discover it"
    )


@pytest.mark.parametrize("env_name", sorted(CREDENTIALS))
def test_a_destination_credential_is_named_in_the_deployment_readme(env_name: str) -> None:
    """And someone deploying has to be told where the value comes from."""
    text = DEPLOY_README.read_text(encoding="utf-8")
    assert env_name in text, (
        f"{env_name} is read by {CREDENTIALS[env_name]} but appears nowhere in "
        f"deployment/README.md, so no deployment path sets it"
    )


def test_every_runtime_variable_the_readme_lists_is_one_the_code_reads() -> None:
    """The reverse drift: a row for a name nothing resolves any more.

    Scanned over the whole file rather than the env table alone, because a
    stale name is just as misleading in the permission matrix or the
    plan-review checklist.
    """
    known = (
        set(ENV_KEYS.values())
        | set(CREDENTIALS)
        | {
            # Set by Agent Runtime or the ADK, not resolved through config.py.
            "GOOGLE_GENAI_USE_VERTEXAI",
            "GEMINI_API_KEY",
            "LOGS_BUCKET_NAME",
        }
    )
    unknown = engine_variable_names(DEPLOY_README.read_text(encoding="utf-8")) - known
    assert not unknown, f"deployment/README.md names variables nothing reads: {sorted(unknown)}"


@pytest.mark.parametrize("workflow", WORKFLOWS, ids=lambda p: p.name)
def test_a_deploy_workflow_only_sets_env_names_the_engine_reads(workflow: Path) -> None:
    """A typo in --update-env-vars is silent: the engine just sees no value."""
    mentioned = engine_variable_names(workflow.read_text(encoding="utf-8"))
    unknown = mentioned - set(ENV_KEYS.values()) - set(CREDENTIALS)
    assert not unknown, f"{workflow.name} sets variables nothing reads: {sorted(unknown)}"


@pytest.mark.parametrize("workflow", WORKFLOWS, ids=lambda p: p.name)
def test_a_deploy_workflow_can_carry_a_secret_into_the_container(workflow: Path) -> None:
    """Env vars go through --update-env-vars; credentials must not.

    A destination credential has to arrive as a secret reference the platform
    resolves, so the value never enters a workflow log, a Terraform plan, or
    this repository. This pins the mechanism, not any particular secret id --
    the ids are supplied per-environment as repository variables.
    """
    text = workflow.read_text(encoding="utf-8")
    assert "--secrets" in text, (
        f"{workflow.name} has no --secrets flag, so no credential can reach the deployed container"
    )


@pytest.mark.parametrize("service_tf", SERVICE_TF, ids=lambda p: p.parent.name)
def test_terraform_can_inject_a_secret_without_putting_it_in_state(
    service_tf: Path,
) -> None:
    """``secret_env`` references a secret by id; ``env`` would hold the value.

    Terraform must never carry a credential value, so the creation-time path
    has to be the reference form too -- otherwise the only way to configure
    the notifier at apply time is the one that leaks it into state.
    """
    text = service_tf.read_text(encoding="utf-8")
    assert "secret_env" in text, (
        f"{service_tf.parent.name}/service.tf has no secret_env block, so Terraform "
        f"can only create the engine with credentials absent or in plaintext"
    )
