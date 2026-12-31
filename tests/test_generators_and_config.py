"""The agent seam, the harness tools, and the config/secrets seam. All offline."""

from __future__ import annotations

import json

import pytest

from lesson_engine import config as config_module
from lesson_engine.config import EngineConfig, load_config
from lesson_engine.errors import ConfigError, GenerationError, SpecSourceError
from lesson_engine.generators import (
    FakeGenerator,
    GenerationRequest,
    GeneratorRunner,
    HarnessTools,
    build_generator_runner,
)
from lesson_engine.sentinels import SentinelBlock, SentinelSpec, parse_sentinel_blocks
from lesson_engine.specs import LocalSpecSource, SpecLoader

SPECS = (
    SentinelSpec(name="lesson_draft", type="lesson", durable=True),
    SentinelSpec(name="key_terms", type="list", commitment_type="vocabulary"),
)


def request(**overrides) -> GenerationRequest:
    data = {
        "step_id": "draft",
        "instructions": "author the draft",
        "expected_sentinels": SPECS,
        "context": {"lesson_id": "u01-l01", "unit": "unit-1"},
    }
    data.update(overrides)
    return GenerationRequest(**data)


def run(agent: FakeGenerator, req: GenerationRequest, tools: HarnessTools | None = None):
    return agent.run(req, tools or HarnessTools())


def test_fake_agent_satisfies_the_interface():
    assert isinstance(FakeGenerator(), GeneratorRunner)


def test_fake_agent_emits_exactly_the_expected_sentinels():
    result = run(FakeGenerator(), request())
    blocks = parse_sentinel_blocks(result.text)

    assert set(blocks) == {"lesson_draft", "key_terms"}
    assert blocks["lesson_draft"].durable_block_id == "blk-draft-lesson_draft"
    assert blocks["key_terms"].durable_block_id is None
    assert result.mocked is True
    assert result.usage == {"input_tokens": 0, "output_tokens": 0}


def test_commitment_sentinels_are_one_value_per_line():
    blocks = parse_sentinel_blocks(run(FakeGenerator(), request()).text)
    lines = blocks["key_terms"].lines()
    assert 2 <= len(lines) <= 3
    assert all(" " not in line for line in lines)


def test_no_two_stages_claim_the_same_commitment_value(tmp_path):
    """Distinct claims by construction, not by luck.

    The fake vocabulary is 24 words, and windows used to be drawn from it at
    random. Two stages landing on the same term sent the ledger down its
    duplicate path, so a mocked run exercised duplicate handling by accident
    -- and whether it did depended on the request fingerprint, which every
    unrelated input changes.
    """
    agent = FakeGenerator()
    claims = [
        line
        for stage in (
            "stage-1-skill-1",
            "stage-1-skill-1.2",
            "stage-2-skill-2",
            "stage-4-skill-4",
            "stage-5-skill-5",
        )
        for line in parse_sentinel_blocks(run(agent, request(step_id=stage)).text)[
            "key_terms"
        ].lines()
    ]

    assert len(claims) == len(set(claims))

    # A repair of the same block re-claims what it already claimed.
    again = parse_sentinel_blocks(run(agent, request(step_id="stage-1-skill-1", attempt=2)).text)
    assert again["key_terms"].lines() == claims[: len(again["key_terms"].lines())]


def test_fake_agent_is_deterministic():
    first = run(FakeGenerator(), request())
    second = run(FakeGenerator(), request())
    assert first.text == second.text
    assert first.request_fingerprint == second.request_fingerprint


# --------------------------------------------------------------------------
# Option banks. Every Step 0-5 checkpoint that asks a human to CHOOSE reads
# a bank the previous stage emitted, so the fake has to emit banks a
# checkpoint can select from -- ids to pick, and text that a rejected option
# leaves behind for the leak gate to look for.


def bank(stage: str, name: str, *, phase: str = "core", inputs: dict | None = None) -> dict:
    result = run(
        FakeGenerator(),
        request(
            step_id=stage,
            context={"lesson_id": "u01-l01", "phase": phase},
            expected_sentinels=(SentinelSpec(name=name, type="json"),),
            inputs=inputs or {},
        ),
    )
    payload = json.loads(parse_sentinel_blocks(result.text)[name].payload)
    assert payload["version"] == 1
    assert isinstance(payload["options"], list) and payload["options"]
    return payload


def test_fake_agent_offers_three_gospel_bridges_to_choose_one_from():
    options = bank("stage-1-skill-1", "gospel_bridge_options")["options"]
    assert [o["id"] for o in options] == ["A", "B", "C"]
    for option in options:
        assert option["title"] and "u01-l01" in option["text"]
    # Distinct prose per option: a rejected bridge is detectable by its words.
    texts = [o["text"] for o in options]
    assert len(set(texts)) == 3


def test_fake_agent_proposes_three_breaks_with_a_manifest_each():
    options = bank("stage-1-skill-1", "break_proposals")["options"]
    assert [o["id"] for o in options] == ["BREAK-1", "BREAK-2", "BREAK-3"]
    assert [o["after_segment"] for o in options] == [1, 2, 3]
    for option in options:
        manifest = option["manifest"]
        assert set(manifest) == {"activity", "materials", "minutes"}
        assert isinstance(manifest["materials"], list)
        assert manifest["minutes"] > 0


def _by_module(options: list[dict]) -> dict[str, list[dict]]:
    grouped: dict[str, list[dict]] = {}
    for option in options:
        grouped.setdefault(str(option["module"]), []).append(option)
    return grouped


def test_the_apply_it_bank_emits_19_options_across_three_merged_segments():
    """Dec 17 Stage 3.1 emits 19 options in Phase 2/3 across Check It, Apply It, Review It."""
    options = bank("stage-3-skill-3.1", "apply_it_option_bank")["options"]
    grouped = _by_module(options)

    assert set(grouped) == {"Check It", "Apply It", "Review It"}
    assert len(options) == 19
    assert [len(grouped["Check It"]), len(grouped["Apply It"]), len(grouped["Review It"])] == [
        4,
        13,
        2,
    ]
    assert all(o["id"] and o["body"] for o in options)


def test_the_apply_it_bank_adds_flashcards_in_phase_1_and_accepts_three_breaks():
    """Phase 1 adds 4 FLASHCARDS options (23 total) across Check It, Apply It, Review It."""
    selected = SentinelBlock(
        "breaks_selected",
        "json",
        json.dumps({"version": 1, "options": [{"id": f"BREAK-{n}"} for n in (1, 2, 3)]}),
    )
    options = bank(
        "stage-3-skill-3.1",
        "apply_it_option_bank",
        phase="1",
        inputs={"breaks_selected": selected},
    )["options"]
    grouped = _by_module(options)

    assert set(grouped) == {"Check It", "Apply It", "Review It"}
    assert len(options) == 23
    assert [len(grouped["Check It"]), len(grouped["Apply It"]), len(grouped["Review It"])] == [
        4,
        13,
        6,
    ]
    assert all(o["category"] == "ACTIVITY" for o in grouped["Review It"])


@pytest.mark.parametrize(("phase", "total"), [("2", 10), ("3", 16)])
def test_the_quiz_bank_is_written_at_the_exact_phase_distribution(phase, total):
    """10 items for Phase 2, 16 for Phase 3, numbered straight through; Phase 1 has none."""
    options = bank("stage-4-skill-4", "lesson_quiz_bank", phase=phase)["options"]

    assert len(options) == total
    assert [o["number"] for o in options] == list(range(1, total + 1))
    assert [o["id"] for o in options] == [f"Q{n}" for n in range(1, total + 1)]
    for option in options:
        assert option["band"] == "Research"
        assert "**Answer:**" in option["body"] and "**Explanation:**" in option["body"]


def test_phase_one_quiz_bank_emits_zero_options():
    result = run(
        FakeGenerator(),
        request(
            step_id="stage-4-skill-4",
            context={"lesson_id": "u01-l01", "phase": "1"},
            expected_sentinels=(SentinelSpec(name="lesson_quiz_bank", type="json"),),
        ),
    )
    payload = json.loads(parse_sentinel_blocks(result.text)["lesson_quiz_bank"].payload)
    assert payload["options"] == []


def test_an_unphased_job_still_gets_a_well_formed_quiz_bank():
    """A mocked job carries phase `core`; the fake falls back to Phase 2 (10 items)."""
    options = bank("stage-4-skill-4", "lesson_quiz_bank")["options"]
    assert len(options) == 10


def test_a_json_sentinel_that_is_not_a_bank_is_still_well_formed_json():
    """A json block with no builder of its own still parses as json.

    The block named here must be one with neither an option bank nor an
    assembler behind it, because those two paths exist precisely to replace
    this generic shape.
    """
    result = run(
        FakeGenerator(),
        request(
            step_id="stage-5-skill-5",
            expected_sentinels=(SentinelSpec(name="unbuilt_json_block", type="json"),),
        ),
    )
    payload = json.loads(parse_sentinel_blocks(result.text)["unbuilt_json_block"].payload)
    assert payload["version"] == 1
    assert payload["stage"] == "stage-5-skill-5"
    assert payload["sentinel"] == "unbuilt_json_block"
    assert payload["lesson_id"] == "u01-l01"
    assert payload["items"] == []


def test_option_banks_are_keyed_by_sentinel_name_not_by_stage():
    """A bank belongs to the block that asks for it. Whichever stage emits
    `lesson_quiz_bank` gets the quiz bank, so a registry re-route does not
    silently hand a checkpoint an empty list to choose from."""
    from_elsewhere = bank("stage-1-skill-1", "lesson_quiz_bank")["options"]
    from_assessment = bank("stage-4-skill-4", "lesson_quiz_bank")["options"]
    assert [o["id"] for o in from_elsewhere] == [o["id"] for o in from_assessment]


def test_fingerprint_tracks_everything_that_changes_the_output():
    base = request().fingerprint
    assert request(instructions="something else").fingerprint != base
    assert request(attempt=2).fingerprint != base
    assert request(purpose="repair").fingerprint != base
    assert request(step_id="adapt").fingerprint != base
    assert request(params={"temperature": 0.2}).fingerprint != base
    assert request(spec_chain=("skills/draft/SKILL.md",)).fingerprint != base
    assert request(current_output="prior text").fingerprint != base


def test_omit_knob_drops_a_sentinel_on_the_first_attempt_only():
    agent = FakeGenerator(omit_on_first_attempt={"draft": ["key_terms"]})

    first = parse_sentinel_blocks(run(agent, request(attempt=1)).text)
    second = parse_sentinel_blocks(run(agent, request(attempt=2)).text)

    assert set(first) == {"lesson_draft"}
    assert set(second) == {"lesson_draft", "key_terms"}


def test_repair_calls_are_never_omitted():
    agent = FakeGenerator(omit_on_first_attempt={"draft": ["key_terms"]})
    blocks = parse_sentinel_blocks(run(agent, request(purpose="repair")).text)
    assert set(blocks) == {"lesson_draft", "key_terms"}


def test_scripted_output_is_returned_verbatim():
    agent = FakeGenerator(scripted={"draft": "exactly this"})
    assert run(agent, request()).text == "exactly this"


def test_json_typed_sentinel_gets_json_payload():
    result = run(
        FakeGenerator(),
        request(expected_sentinels=(SentinelSpec(name="report", type="json"),)),
    )
    assert parse_sentinel_blocks(result.text)["report"].as_json()["sentinel"] == "report"


def test_build_agent_runner_mock_needs_nothing():
    assert isinstance(build_generator_runner("mock", load_config({})), FakeGenerator)


def test_build_agent_runner_real_requires_cloud_configuration(tmp_path):
    with pytest.raises(ConfigError, match="GOOGLE_CLOUD_PROJECT"):
        build_generator_runner("real", load_config({}, cwd=tmp_path, env={}))


def test_build_agent_runner_rejects_unknown_modes():
    with pytest.raises(GenerationError, match="unknown generator mode"):
        build_generator_runner("half-real", load_config({}))


# ---- harness tools -----------------------------------------------------------


@pytest.fixture
def tools_factory(tmp_path):
    """HarnessTools over a tiny on-disk spec tree."""

    def _build(chain=("skills/draft/SKILL.md", "skills/draft/spec/law.md")):
        root = tmp_path / "specs"
        for relpath in chain:
            target = root / relpath
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(f"content of {relpath}", encoding="utf-8")
        return HarnessTools(
            spec_loader=SpecLoader(LocalSpecSource(root)),
            spec_chain=chain,
        )

    return _build


def test_read_spec_serves_the_chain_and_records_the_attestation(tools_factory):
    tools = tools_factory()
    text = tools.read_spec("skills/draft/SKILL.md")
    assert text == "content of skills/draft/SKILL.md"
    assert tools.attested == {"skills/draft/SKILL.md"}
    assert tools.missing_attestations() == ("skills/draft/spec/law.md",)

    tools.read_spec("skills/draft/spec/law.md")
    assert tools.missing_attestations() == ()


def test_read_spec_refuses_paths_outside_the_chain(tools_factory):
    tools = tools_factory()
    with pytest.raises(GenerationError, match="not in its resolved spec chain"):
        tools.read_spec("../secrets.md")
    assert tools.attested == set()


def test_read_spec_reports_a_missing_chain_file(tmp_path):
    root = tmp_path / "specs"
    root.mkdir()
    tools = HarnessTools(
        spec_loader=SpecLoader(LocalSpecSource(root)),
        spec_chain=("skills/draft/SKILL.md",),
    )
    with pytest.raises(SpecSourceError):
        tools.read_spec("skills/draft/SKILL.md")
    assert tools.missing_attestations() == ("skills/draft/SKILL.md",)


def test_ledger_snapshot_without_a_reader_is_empty_not_an_error():
    tools = HarnessTools(unit="unit-1")
    assert tools.ledger_snapshot() == {"unit": "unit-1", "by_type": {}}


def test_fake_agent_attests_its_chain(tools_factory):
    tools = tools_factory()
    result = FakeGenerator().run(request(spec_chain=tools.spec_chain), tools)
    assert tools.missing_attestations() == ()
    assert parse_sentinel_blocks(result.text)


def test_fake_agent_skip_reads_leaves_the_attestation_incomplete(tools_factory):
    tools = tools_factory()
    agent = FakeGenerator(skip_reads={"draft": ["skills/draft/spec/law.md"]})
    agent.run(request(spec_chain=tools.spec_chain), tools)
    assert tools.missing_attestations() == ("skills/draft/spec/law.md",)


# ---- config seam ------------------------------------------------------------


def test_config_defaults_need_no_credentials(tmp_path):
    config = load_config({}, cwd=tmp_path, env={})
    assert config.get("github_token") is None
    assert config.default_emitter == "notion"
    assert config.get("structure_schema") is None
    assert str(config.ledger_path).endswith("ledger.sqlite3")


def test_env_vars_are_read(tmp_path):
    config = load_config(
        {},
        cwd=tmp_path,
        env={
            "GITHUB_TOKEN": "secret-token",
            "GOOGLE_CLOUD_PROJECT": "example-project",
            "GOOGLE_CLOUD_LOCATION": "global",
            "LESSON_ENGINE_GEMINI_MODEL": "example-model",
        },
    )
    assert config.get("github_token") == "secret-token"
    assert config.get("gcp_project") == "example-project"
    assert config.get("gcp_region") == "global"
    assert config.get("gemini_model") == "example-model"
    # The Claude keys went with the Fable tier (ADR 0009); nothing resolves them.
    assert config.get("claude_model") is None


def test_overrides_beat_the_environment(tmp_path):
    config = load_config(
        {"github_token": "override"}, cwd=tmp_path, env={"GITHUB_TOKEN": "from-env"}
    )
    assert config.get("github_token") == "override"


def test_config_file_is_read(tmp_path):
    (tmp_path / "engine.config.json").write_text(
        '{"github_token": "from-file", "runs_root": "somewhere"}', encoding="utf-8"
    )
    config = load_config({}, cwd=tmp_path, env={})
    assert config.get("github_token") == "from-file"
    assert str(config.runs_root) == "somewhere"


def test_require_names_the_environment_variable():
    with pytest.raises(ConfigError, match="GITHUB_TOKEN"):
        EngineConfig({}).require("github_token", why="a fetch needs a token")


# ---- keys declared by someone else ------------------------------------------
#
# The shared table names only the engine's own keys. Anything else -- today an
# emitter's credentials -- is declared by its owner and collected here.

DECLARED = {"new_dest_token": "NEW_DEST_TOKEN"}


def test_a_declared_key_is_unknown_until_it_is_declared(tmp_path):
    config = load_config({}, cwd=tmp_path, env={"NEW_DEST_TOKEN": "from-env"})
    assert config.get("new_dest_token") is None
    assert config.with_keys(DECLARED).get("new_dest_token") == "from-env"


def test_a_declared_key_keeps_the_precedence_order(tmp_path):
    (tmp_path / "engine.config.json").write_text(
        '{"new_dest_token": "from-file"}', encoding="utf-8"
    )

    from_file = load_config({}, cwd=tmp_path, env={})
    assert from_file.with_keys(DECLARED).get("new_dest_token") == "from-file"

    env_wins = load_config({}, cwd=tmp_path, env={"NEW_DEST_TOKEN": "from-env"})
    assert env_wins.with_keys(DECLARED).get("new_dest_token") == "from-env"

    override_wins = load_config(
        {"new_dest_token": "override"}, cwd=tmp_path, env={"NEW_DEST_TOKEN": "from-env"}
    )
    assert override_wins.with_keys(DECLARED).get("new_dest_token") == "override"


def test_a_declared_key_names_its_own_variable_in_errors(tmp_path):
    config = load_config({}, cwd=tmp_path, env={}).with_keys(DECLARED)
    with pytest.raises(ConfigError, match="NEW_DEST_TOKEN"):
        config.require("new_dest_token", why="a live emit needs a token")


def test_declaring_keys_leaves_the_shared_table_alone(tmp_path):
    before = dict(config_module.ENV_KEYS)
    load_config({}, cwd=tmp_path, env={"NEW_DEST_TOKEN": "x"}).with_keys(DECLARED)
    assert before == config_module.ENV_KEYS


def test_explicit_missing_config_file_is_reported(tmp_path):
    with pytest.raises(ConfigError, match="missing file"):
        load_config({}, cwd=tmp_path, env={"LESSON_ENGINE_CONFIG": str(tmp_path / "nope.yaml")})


# ---- the per-lesson model-call cap ------------------------------------------
#
# CLAUDE.md's failure ladder ends with "per-lesson call cap reached -> stop and
# escalate". The accounting has always been there; these are the tests for the
# setting that turns it on, because a cap nothing can set is a cap that is off.


def test_no_cap_is_the_default_and_says_so(tmp_path):
    """Uncapped is the honest state for an engine nobody has chosen a number
    for. It is not spelled as a very large number, which would read as a
    decision somebody made."""
    assert load_config({}, cwd=tmp_path, env={}).call_cap is None


def test_a_cap_is_read_from_the_environment_or_an_override(tmp_path):
    from_env = load_config({}, cwd=tmp_path, env={"LESSON_ENGINE_CALL_CAP": "40"})
    assert from_env.call_cap == 40
    # ... and an explicit override still outranks it, the same as every other key.
    override = load_config({"call_cap": 12}, cwd=tmp_path, env={"LESSON_ENGINE_CALL_CAP": "40"})
    assert override.call_cap == 12


def test_a_cap_that_is_not_a_number_is_refused_by_name(tmp_path):
    """The cap decides when a run stops spending. A typo read as "no cap"
    would be the one failure mode the setting exists to prevent."""
    config = load_config({}, cwd=tmp_path, env={"LESSON_ENGINE_CALL_CAP": "lots"})
    with pytest.raises(ConfigError, match="LESSON_ENGINE_CALL_CAP"):
        assert config.call_cap


@pytest.mark.parametrize("value", ["0", "-3"])
def test_a_cap_below_one_is_refused_and_the_message_names_the_alternative(tmp_path, value):
    """A cap of zero would stop every lesson before its first call, which is
    not a budget. The message says to unset the key instead."""
    config = load_config({}, cwd=tmp_path, env={"LESSON_ENGINE_CALL_CAP": value})
    with pytest.raises(ConfigError, match="unset"):
        assert config.call_cap
