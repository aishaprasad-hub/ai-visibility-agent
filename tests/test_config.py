import pytest

from visibility import config


def test_missing_key_is_skipped_not_fatal():
    available, skipped = config.resolve_providers(None, env={"OPENAI_API_KEY": "sk-test"})
    assert list(available) == ["openai"]
    assert {s["provider"] for s in skipped} == {"anthropic"}
    assert "ANTHROPIC_API_KEY" in next(s for s in skipped if s["provider"] == "anthropic")["reason"]


def test_all_keys_missing():
    available, skipped = config.resolve_providers(["openai", "anthropic"], env={})
    assert available == {} and len(skipped) == 2


def test_blank_key_counts_as_missing():
    available, _ = config.resolve_providers(["openai"], env={"OPENAI_API_KEY": "  "})
    assert available == {}


def test_perplexity_is_disabled_for_now():
    with pytest.raises(config.ConfigError):
        config.resolve_providers(["perplexity"], env={"PERPLEXITY_API_KEY": "x"})


def test_unknown_provider_rejected():
    with pytest.raises(config.ConfigError):
        config.resolve_providers(["bing"], env={})


def test_loads_brand_and_questions():
    brand = config.load_brand("profound")
    assert brand["brand"] == "Profound" and all(f["source"] for f in brand["facts"])
    qs = config.load_questions("profound")["questions"]
    assert len(qs) == 6 and {q["type"] for q in qs} == config.QUESTION_TYPES


def test_missing_brand_file():
    with pytest.raises(config.ConfigError):
        config.load_brand("nope")


def test_dotenv_does_not_override(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text("FOO_KEY=from-file\nBAR_KEY=\n# c\n")
    monkeypatch.setenv("FOO_KEY", "already")
    monkeypatch.delenv("BAR_KEY", raising=False)
    config.load_dotenv(env)
    import os
    assert os.environ["FOO_KEY"] == "already" and "BAR_KEY" not in os.environ
