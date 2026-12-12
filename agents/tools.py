from dataclasses import dataclass, field
import json
import os
from typing import Any, Callable, Dict, List
import urllib.parse
import urllib.request

WORKSPACE_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
OUTPUTS_DIR = os.path.join(WORKSPACE_ROOT, "outputs")


@dataclass
class AgentTool:
    """Executable tool definition compatible with Gemini & OpenAI function calling."""

    name: str
    description: str
    parameters: Dict[str, Any]
    func: Callable[..., str]

    def run(self, **kwargs) -> str:
        try:
            result = self.func(**kwargs)
            return str(result)
        except Exception as exc:
            return f"[Tool Error - {self.name}]: {exc}"

    def to_gemini_declaration(self):
        from google.genai import types
        return types.FunctionDeclaration(
            name=self.name,
            description=self.description,
            parameters_json_schema=self.parameters,
        )

    def to_openai_tool(self) -> Dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }


# =========================================================
# SUGGESTOR (ALEX) EXECUTABLE TOOLS
# =========================================================

def _search_web_docs(query: str) -> str:
    """Searches live web docs/references using duckduckgo_search (if installed) or DuckDuckGo Instant Answer API."""
    clean_query = (query or "").strip()
    if not clean_query:
        return "Empty search query."

    # Optional duckduckgo_search package if available
    try:
        from duckduckgo_search import DDGS
        with DDGS() as ddgs:
            results = list(ddgs.text(clean_query, max_results=3))
        if results:
            lines = [
                f"- {r.get('title', 'Result')}: {r.get('body', '')[:220]} ({r.get('href', '')})"
                for r in results
            ]
            return "Web search results:\n" + "\n".join(lines)
    except Exception:
        pass

    # Zero-dependency fallback via DuckDuckGo Instant Answer JSON API
    try:
        url = (
            "https://api.duckduckgo.com/?q="
            + urllib.parse.quote_plus(clean_query)
            + "&format=json&no_html=1&skip_disambig=1"
        )
        req = urllib.request.Request(url, headers={"User-Agent": "MissionControlStudio/1.0"})
        with urllib.request.urlopen(req, timeout=5) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="ignore"))

        snippets: List[str] = []
        if data.get("AbstractText"):
            snippets.append(f"Summary ({data.get('AbstractURL', '')}): {data['AbstractText']}")
        for topic in (data.get("RelatedTopics") or [])[:3]:
            if isinstance(topic, dict) and topic.get("Text"):
                snippets.append(f"- {topic['Text'][:200]}")

        if snippets:
            return "\n".join(snippets)
        return f"No instant abstract returned for '{clean_query}'. Proceed with engineering best practices."
    except Exception as exc:
        return f"[Offline/Network unavailable for web search '{clean_query}']: {exc}"


def _inspect_workspace_outputs(limit: int = 5) -> str:
    """Lists recent deliverables saved in outputs/ so Alex can reference prior artifacts."""
    if not os.path.isdir(OUTPUTS_DIR):
        return "No outputs directory exists yet."

    files = []
    for name in os.listdir(OUTPUTS_DIR):
        full = os.path.join(OUTPUTS_DIR, name)
        if os.path.isfile(full):
            files.append((os.path.getmtime(full), name, os.path.getsize(full)))

    if not files:
        return "outputs/ is currently empty (no prior deliverables)."

    files.sort(reverse=True)
    safe_limit = max(1, min(int(limit or 5), 15))
    lines = [
        f"- {name} ({size} bytes)"
        for _, name, size in files[:safe_limit]
    ]
    return "Recent studio deliverables in outputs/:\n" + "\n".join(lines)


def _read_project_file(relative_path: str) -> str:
    """Safely reads a non-secret file inside the workspace for context."""
    rel = (relative_path or "").strip().replace("\\", "/").lstrip("/")
    if not rel or ".." in rel.split("/"):
        return "Invalid path."

    blocked_names = {".env", "mission_control.db"}
    if os.path.basename(rel).lower() in blocked_names or rel.lower().endswith(".db"):
        return "Access denied for sensitive or binary database files."

    target = os.path.abspath(os.path.join(WORKSPACE_ROOT, rel))
    if not target.startswith(WORKSPACE_ROOT) or not os.path.isfile(target):
        return f"File not found: {rel}"

    with open(target, "r", encoding="utf-8", errors="ignore") as f:
        content = f.read(2500)
    return f"Contents of {rel} (first 2500 chars):\n{content}"


WEB_SEARCH_TOOL = AgentTool(
    name="search_web_docs",
    description="Search live web documentation and references for frameworks, APIs, security advisories, or best practices.",
    parameters={
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "Concise search query (e.g., 'Flask JWT security best practices').",
            }
        },
        "required": ["query"],
    },
    func=_search_web_docs,
)

INSPECT_OUTPUTS_TOOL = AgentTool(
    name="inspect_workspace_outputs",
    description="List recently generated deliverables in the studio outputs/ directory.",
    parameters={
        "type": "object",
        "properties": {
            "limit": {
                "type": "integer",
                "description": "Maximum number of recent files to list (1-15).",
            }
        },
        "required": [],
    },
    func=_inspect_workspace_outputs,
)

READ_PROJECT_FILE_TOOL = AgentTool(
    name="read_project_file",
    description="Read a safe relative file inside the workspace (e.g., 'outputs/app.py' or 'README.md').",
    parameters={
        "type": "object",
        "properties": {
            "relative_path": {
                "type": "string",
                "description": "Relative file path inside the project workspace.",
            }
        },
        "required": ["relative_path"],
    },
    func=_read_project_file,
)
