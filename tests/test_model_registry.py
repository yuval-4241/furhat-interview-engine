import pytest

from connectors import model_registry
from tests.fakes import FakeLabDB


@pytest.fixture
def fake(monkeypatch):
    store = FakeLabDB()
    monkeypatch.setattr(model_registry, "db", store)
    monkeypatch.setattr(model_registry, "_engine_key_cache", {})
    monkeypatch.setattr(model_registry.config, "LLM_MODELS", {
        "gpt-4o-mini": {"provider": "openai", "display_name": "GPT-4o mini"},
        "llama3.1-8b": {"provider": "lab", "display_name": "Llama 3.1 8B"},
    })
    monkeypatch.setenv("OPENAI_API_KEY", "x")
    monkeypatch.delenv("LAB_LLM_TOKEN", raising=False)
    return store


def test_model_for_session_uses_chosen_model(fake):
    m = fake.add("LLMModel", engine_key="gpt-4o-mini", display_name="GPT-4o mini", active=True)
    assert model_registry.model_for_session({"llm_model": m["id"]}) == "gpt-4o-mini"


def test_model_for_session_falls_back_when_key_missing(fake):
    m = fake.add("LLMModel", engine_key="llama3.1-8b", display_name="Llama", active=False)
    assert model_registry.model_for_session({"llm_model": m["id"]}) == model_registry.config.MODEL_DEFAULT
    assert model_registry.model_for_session({}) == model_registry.config.MODEL_DEFAULT


def test_model_for_session_website_error_falls_back_and_is_retried(fake, monkeypatch, capsys):
    calls = []

    def boom(entity, record_id):
        calls.append(record_id)
        raise model_registry.db.LabDBError("503")

    monkeypatch.setattr(fake, "get_record", boom)

    for _ in range(2):
        assert model_registry.model_for_session({"llm_model": "gone"}) == model_registry.config.MODEL_DEFAULT

    assert calls == ["gone", "gone"]  # transient: not cached, retried next poll
    assert "gone" not in model_registry._engine_key_cache
    assert capsys.readouterr().out.count("lookup failed") == 2


def test_model_for_session_inactive_record_is_cached_and_warns_once(fake, monkeypatch, capsys):
    m = fake.add("LLMModel", engine_key="llama3.1-8b", display_name="Llama", active=False)
    calls = []
    real = fake.get_record
    monkeypatch.setattr(fake, "get_record", lambda e, i: calls.append(i) or real(e, i))

    for _ in range(2):
        assert model_registry.model_for_session({"llm_model": m["id"]}) == model_registry.config.MODEL_DEFAULT

    assert calls == [m["id"]]
    assert capsys.readouterr().out.count("unavailable") == 1


def test_model_for_session_falls_back_when_provider_key_unset(fake, monkeypatch):
    m = fake.add("LLMModel", engine_key="gpt-4o-mini", display_name="GPT-4o mini", active=True)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    assert model_registry.model_for_session({"llm_model": m["id"]}) == model_registry.config.MODEL_DEFAULT


def test_model_for_session_rate_limit_propagates(fake, monkeypatch):
    def limited(entity, record_id):
        raise model_registry.db.RateLimited("429")

    monkeypatch.setattr(fake, "get_record", limited)

    with pytest.raises(model_registry.db.RateLimited):
        model_registry.model_for_session({"llm_model": "x"})
    assert "x" not in model_registry._engine_key_cache
