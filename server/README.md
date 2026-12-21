# CloudCut AI backend

FastAPI service for project, workflow, and task orchestration. Integrations stay behind small adapter protocols, so the local profile runs with SQLite and an inline executor.

## Start

```bash
cd server
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
cp .env.example .env
.venv/bin/uvicorn app.main:app --reload --port 8000
```

The OpenAPI document is available at `http://127.0.0.1:8000/docs`.
