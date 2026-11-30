"""
model_registry.py — resolves which model a Session runs on: the website's
LLMModel record, if it is active and known in config.LLM_MODELS with its
provider's key set; otherwise config.MODEL_DEFAULT.
"""

from connectors import supabase_client as db
import config
from connectors import llm_client
_engine_key_cache = {}  # LLMModel id -> engine_key (one lookup per model)


def model_for_session(session: dict) -> str:
    model_id = session.get("llm_model")
    if not model_id:
        return config.MODEL_DEFAULT
    if model_id not in _engine_key_cache:
        try:
            rec = db.get_record("LLMModel", model_id)
        except db.RateLimited:
            raise
        except db.LabDBError as e:
            # can't tell a deleted record from a 5xx/timeout, so treat it as transient: don't cache
            print(f"[model_registry] session model {model_id!r} lookup failed ({e}) — using {config.MODEL_DEFAULT}")
            return config.MODEL_DEFAULT
        key = rec.get("engine_key")
        if not (rec.get("active") and key in config.LLM_MODELS
                and llm_client.provider_has_key(config.LLM_MODELS[key]["provider"])):
            key = None
            print(f"[model_registry] session model {model_id!r} unavailable — using {config.MODEL_DEFAULT}")
        _engine_key_cache[model_id] = key  # definitive answer; warn once
    return _engine_key_cache[model_id] or config.MODEL_DEFAULT
