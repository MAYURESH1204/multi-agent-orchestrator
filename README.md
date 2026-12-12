# Autonomous Multi-Agent "Mission Control" Studio

An interactive isometric multi-agent studio powered by Flask, HTML5 Canvas, and dynamic LLM orchestration (`google-genai` / `openai` with offline fallback).

## Architecture

- **`server.py`** — Thin Flask API layer (`GET /`, `POST /api/chat`, `GET /api/poll`, `POST /api/printer/ack`, `GET /download/<filename>`, `GET/POST /api/agents`), `SIM_STATE`, and background thread dispatch.
- **`storage.py`** — SQLite persistence (`mission_control.db`) for events, agent desktops, print queue, and live agent tuning configs.
- **`orchestrator.py`** — Dynamic workflow engine handling `@mention` shortcuts, follow-up memory, Admin-routed multi-agent pipelines, automated Python syntax QA pre-checks (`ast` / `py_compile`), conditional Jack <-> Marcus `[REJECTED]` / `[APPROVED]` revision loops (up to 2 retries), and single-file or multi-file `.zip` Laser Printer output spooling.
- **`agents/`** — Modular agent implementations inheriting from `BaseAgent`:
  - `base.py` — Shared LLM client wrapper, config, and offline fallback.
  - `admin.py` — **Admin**: Dynamic JSON task router and SysOp responder.
  - `planner.py` — **Sophia**: System Architect & Spec Planner.
  - `suggestor.py` — **Alex**: Research & Edge-Case Optimizer.
  - `developer.py` — **Jack**: Lead Full-Stack Creator.
  - `reviewer.py` — **Marcus**: QA Gatekeeper (`[APPROVED]` / `[REJECTED]`) & Humanizer.

Each agent subclass can override `default_model`, `default_temperature`, `system_prompt`, `tools`, `order_priority`, and `routing_hint` independently in its own file.

### Tool Calling (Alex / `SuggestorAgent`)
`agents/tools.py` provides an `AgentTool` abstraction compatible with both Gemini (`google-genai` `FunctionDeclaration`) and OpenAI function calling. Alex (`SuggestorAgent`) is equipped with:
- `search_web_docs(query)` — live documentation & best-practice lookup
- `inspect_workspace_outputs(limit)` — lists recent studio deliverables in `outputs/`
- `read_project_file(relative_path)` — safely inspects workspace files

### Adding a New Agent (Plugin-Scalable Architecture)
`AdminAgent` and `orchestrator.py` discover agents dynamically from `AGENTS` in `agents/__init__.py`—no orchestrator `if/elif` changes needed. To add e.g. a **Summarizer** or **Video Editor** agent:

1. Create `agents/summarizer.py` (or `agents/video_editor.py`):
   ```python
   from agents.base import BaseAgent
   from agents.tools import AgentTool

   class SummarizerAgent(BaseAgent):
       agent_id = "summarizer"
       name = "Maya"
       owner = "Maya (Summarizer)"
       role = "Executive Summarizer"
       order_priority = 25  # Runs after Alex (20), before Jack (30)
       mention_aliases = ["maya", "summarizer"]
       routing_hint = "Summarizing long docs, transcripts, or research notes."
       system_prompt = "You are Maya, concise executive summarizer."
       tools = []  # Attach AgentTool instances here (e.g., ffmpeg trim/extract)
   ```
2. Register `"summarizer": SummarizerAgent()` in `AGENTS` inside `agents/__init__.py`. Admin routing, `@maya` mentions, virtual desktop cards, and live tuning all pick it up automatically.

## Local Setup

1. Create and activate a virtual environment, then install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
2. Configure environment variables in `.env` (e.g., `GEMINI_API_KEY`, `GEMINI_MODEL=gemini-3.5-flash-lite`).
3. Run the server:
   ```bash
   python server.py
   ```
4. Open `http://localhost:5000` in your browser.

## Deploy to Render

This repository includes [render.yaml](render.yaml) and [Dockerfile](Dockerfile) preconfigured for Render:

1. Push this project to a GitHub repository (ensure `.env` is **not** committed — it is excluded by `.gitignore`).
2. In the **Render Dashboard**, click **New +** -> **Blueprint** (or **Web Service** with **Docker** runtime) and connect your GitHub repo.
3. Set your environment variables in Render:
   - `GEMINI_API_KEY` = your Gemini API key
   - `GEMINI_MODEL` = `gemini-3.5-flash-lite`
   - *(Optional)* `STUDIO_AUTH_PASS` = password to enable Basic Auth on the public URL
4. Deploy. Render automatically checks `GET /health` and binds to `$PORT` using `gunicorn --workers 1 --threads 4` so in-memory `SIM_STATE` stays consistent.
