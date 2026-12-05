# AI Coach for Coros

AI coaching layer on top of Coros. FastAPI backend + SQLite + Flutter app.
See `tasks.md` for the full task breakdown and `Architecture/` for design docs.

## Layout

- `backend/` — FastAPI modular monolith (`app/api`, `app/modules`, `app/ai`, `app/integrations/coros`, `app/core`)
- `mobile/` — Flutter app (`lib/features/*`, `lib/core/{api,models}`)
- `Architecture/`, `Business_Requirements/`, `UX/` — design sources

## Backend quickstart (Windows)

```bash
cd backend
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt
copy .env.example .env   # defaults: AI_PROVIDER=ollama, COROS_PROVIDER=mock
.venv/Scripts/uvicorn app.main:app --reload
```

For offline dev without Ollama/Coros credentials, set in `.env`:

```
AI_PROVIDER=mock
COROS_PROVIDER=mock
```

## Tests

```bash
cd backend
.venv/Scripts/python -m pytest tests/ -v
```

## Config

| Env var | Purpose |
|---|---|
| `DB_URL` | SQLAlchemy URL (`sqlite:///./ai_coach.db`, Postgres-ready) |
| `AI_PROVIDER` | `ollama` \| `gemini` \| `claude` \| `openai` \| `mock` |
| `GEMINI_API_KEY` / `GEMINI_MODEL` | Google AI Studio key (free tier) / model, e.g. `gemini-2.5-flash` |
| `OLLAMA_BASE_URL` / `OLLAMA_MODEL` | Ollama endpoint/model |
| `COROS_PROVIDER` | `mock` \| `coros` |
| `COROS_MCP_URL` | Coros MCP endpoint |
| `COROS_MCP_TOKEN` | Bearer token for standalone Coros MCP access |
