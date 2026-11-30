# connectors/ — connections to the outside world

The only files that talk to external services. Everything else calls these.

| File | What it does |
|---|---|
| `llm_client.py` | The only file that calls an LLM provider (OpenAI / OpenRouter / the lab server); models per task |
| `supabase_client.py` | The lab website's database (Supabase) |
| `furhat_client.py` | The robot's skill bridge: say, react, listen, persona, health |
| `model_registry.py` | Which LLM model a session runs on (the website's choice, else the default) |
