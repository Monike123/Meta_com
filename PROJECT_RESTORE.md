# PROJECT_RESTORE — Meta_com

## 1. Project identity

- **Name:** Meta_com (OpenEnv git conflict agent)
- **Path:** `C:\Users\Manas\Desktop\Meta_com`
- **Repo:** https://github.com/Monike123/Meta_com.git
- **Purpose:** OpenEnv-compatible RL/LLM environment for autonomous merge-conflict resolution + Gradio/FastAPI UI

## 2. What this project is

- `server/app.py` — FastAPI + Gradio (`app = FastAPI()`, `main()` runs uvicorn on **7860**)
- `inference.py`, `my_env_v4.py` — agent / sandbox env
- `pyproject.toml` script: `server = "server.app:main"`
- Lockfile: `uv.lock` (prefer **uv sync**); also `requirements.txt`

## 3–5. Cleanup

**Removed:** `.venv`, `__pycache__`  
**Kept:** all source, `uv.lock`, Dockerfile, skills/docs

## 6. Bring-back

```powershell
cd "C:\Users\Manas\Desktop\Meta_com"
# Preferred if uv installed:
uv sync
# Or:
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
# or: pip install -e .

# Correct launch (matches server/app.py):
.\.venv\Scripts\python.exe -m uvicorn server.app:app --host 0.0.0.0 --port 7860
# or: python -c "from server.app import main; main()"
```

Open http://localhost:7860

> Note: older README line `uvicorn app:app` is outdated relative to `server/app.py`.

## 7–10

Configure OpenAI-compatible endpoint keys as required by `inference.py` / env. Verify UI loads and `/reset` style APIs respond.
