import json
import os
import time
from typing import Any, Callable, Dict, List, Optional
from dotenv import load_dotenv

from agents.tools import AgentTool

load_dotenv()

MAX_TOOL_ROUNDS = 4

SUPPORTED_MODELS: Dict[str, List[str]] = {
    "gemini": [
        "gemini-3.5-flash-lite",
        "gemini-3.8-flash",
        "gemini-4-hydrogen",
    ],
    "openai": [
        "gpt-4o-mini",
        "gpt-4o",
        "gpt-4.1-mini",
    ],
}

_LIVE_MODELS_CACHE: Dict[str, Any] = {"ts": 0.0, "provider": None, "models": []}


def _init_gemini_client(api_key: str):
    if not api_key or api_key == "your_gemini_api_key_here":
        return None
    try:
        from google import genai
        return genai.Client(api_key=api_key)
    except Exception as exc:
        print(f"[WARN] Failed to load google-genai client: {exc}")
        return None


def _init_openai_client(api_key: str):
    if not api_key or api_key == "your_openai_api_key_here":
        return None
    try:
        from openai import OpenAI
        return OpenAI(api_key=api_key)
    except Exception as exc:
        print(f"[WARN] Failed to load OpenAI client: {exc}")
        return None


class BaseAgent:
    """Shared scalable base class for all Mission Control agents (with native tool calling)."""

    agent_id: str = "base"
    name: str = "Agent"
    owner: str = "Agent"
    role: str = "Assistant"
    routing_hint: str = "General purpose assistant."
    order_priority: int = 50
    mention_aliases: List[str] = []
    artifact_prefix: str = "output"
    qa_reviewable: bool = False
    system_prompt: str = "You are a helpful AI studio agent."
    tools: List[AgentTool] = []
    default_model: Optional[str] = None
    default_temperature: Optional[float] = None

    def __init__(
        self,
        agent_id: Optional[str] = None,
        name: Optional[str] = None,
        owner: Optional[str] = None,
        role: Optional[str] = None,
        system_prompt: Optional[str] = None,
        model: Optional[str] = None,
        temperature: Optional[float] = None,
        provider: Optional[str] = None,
        tools: Optional[List[AgentTool]] = None,
    ):
        if agent_id is not None:
            self.agent_id = agent_id
        if name is not None:
            self.name = name
        if owner is not None:
            self.owner = owner
        if role is not None:
            self.role = role
        if system_prompt is not None:
            self.system_prompt = system_prompt
        if tools is not None:
            self.tools = list(tools)
        else:
            self.tools = list(self.__class__.tools)

        self.mention_aliases = list(self.__class__.mention_aliases)
        self.provider = (provider or os.getenv("LLM_PROVIDER", "gemini")).strip().lower()

        env_model = (
            os.getenv("OPENAI_MODEL", "gpt-4o-mini")
            if self.provider == "openai"
            else os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
        )
        self.model = model or self.default_model or env_model

        if temperature is not None:
            self.temperature = float(temperature)
        elif self.default_temperature is not None:
            self.temperature = float(self.default_temperature)
        else:
            self.temperature = float(os.getenv("AGENT_TEMPERATURE", "0.4"))

        self._initial_model = self.model
        self._initial_temperature = self.temperature
        self._initial_system_prompt = self.system_prompt

        self._gemini_client = None
        self._openai_client = None
        self._clients_initialized = False

        self.last_metrics: Dict[str, Any] = {}
        self.last_tool_calls: List[Dict[str, Any]] = []

    def update_config(
        self,
        model: Optional[str] = None,
        temperature: Optional[float] = None,
        system_prompt: Optional[str] = None,
    ) -> None:
        if model is not None and str(model).strip():
            self.model = str(model).strip()
        if temperature is not None:
            self.temperature = max(0.0, min(2.0, float(temperature)))
        if system_prompt is not None and str(system_prompt).strip():
            self.system_prompt = str(system_prompt).strip()

    def reset_config(self) -> None:
        self.model = self._initial_model
        self.temperature = self._initial_temperature
        self.system_prompt = self._initial_system_prompt

    def available_models(self) -> List[str]:
        """Returns live provider-supported models (cached), with clean static fallback."""
        fallback = list(SUPPORTED_MODELS.get(self.provider, [self.model]))
        self._ensure_clients()
        if self.provider != "gemini" or not self._gemini_client:
            return fallback

        now = time.time()
        if (
            _LIVE_MODELS_CACHE["provider"] == "gemini"
            and _LIVE_MODELS_CACHE["models"]
            and (now - _LIVE_MODELS_CACHE["ts"]) < 3600
        ):
            return list(_LIVE_MODELS_CACHE["models"])

        try:
            excluded = ("embedding", "imagen", "veo", "tts", "aqa", "robotics", "computer-use")
            discovered: List[str] = []
            for m in self._gemini_client.models.list():
                name = (getattr(m, "name", "") or "").replace("models/", "")
                actions = getattr(m, "supported_actions", None) or []
                if (
                    name.startswith("gemini-")
                    and "generateContent" in actions
                    and not any(bad in name.lower() for bad in excluded)
                ):
                    discovered.append(name)

            if discovered:
                preferred = [m for m in fallback if m in discovered]
                others = [m for m in discovered if m not in preferred]
                merged = preferred + others[:12]
                _LIVE_MODELS_CACHE.update({"ts": now, "provider": "gemini", "models": merged})
                return list(merged)
        except Exception:
            pass
        return fallback

    def to_config_dict(self) -> dict:
        return {
            "agent_id": self.agent_id,
            "name": self.name,
            "owner": self.owner,
            "role": self.role,
            "routing_hint": self.routing_hint,
            "order_priority": self.order_priority,
            "tools": [t.name for t in self.tools],
            "provider": self.provider,
            "model": self.model,
            "available_models": self.available_models(),
            "temperature": self.temperature,
            "system_prompt": self.system_prompt,
        }

    def _ensure_clients(self) -> None:
        if self._clients_initialized:
            return
        gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
        openai_key = os.getenv("OPENAI_API_KEY", "").strip()
        self._gemini_client = _init_gemini_client(gemini_key)
        self._openai_client = _init_openai_client(openai_key)
        self._clients_initialized = True

    def is_offline(self) -> bool:
        """Returns True if the configured LLM provider has no active client."""
        self._ensure_clients()
        if self.provider == "gemini":
            return self._gemini_client is None
        if self.provider == "openai":
            return self._openai_client is None
        return True

    def _tool_map(self) -> Dict[str, AgentTool]:
        return {t.name: t for t in self.tools}

    def _run_tool(
        self,
        tool_name: str,
        arguments: Dict[str, Any],
        on_tool_call: Optional[Callable[[str, str, Dict[str, Any], str], None]] = None,
    ) -> str:
        tool = self._tool_map().get(tool_name)
        if not tool:
            result = f"[Tool Error]: Unknown tool '{tool_name}'"
        else:
            result = tool.run(**arguments)

        self.last_tool_calls.append(
            {"tool": tool_name, "args": arguments, "result_preview": result[:240]}
        )
        if on_tool_call:
            on_tool_call(self.name, tool_name, arguments, result)
        return result

    def call_llm(
        self,
        user_prompt: str,
        system_override: Optional[str] = None,
        temperature_override: Optional[float] = None,
        use_tools: bool = True,
        on_tool_call: Optional[Callable[[str, str, Dict[str, Any], str], None]] = None,
    ) -> str:
        """Executes an LLM call (with native tool-calling loop if tools are attached)."""
        self._ensure_clients()
        sys_instruction = system_override if system_override is not None else self.system_prompt
        temp = self.temperature if temperature_override is None else float(temperature_override)
        active_tools = self.tools if (use_tools and self.tools) else []

        self.last_tool_calls = []
        t0 = time.perf_counter()
        prompt_tokens = 0
        completion_tokens = 0

        if self.provider == "gemini" and self._gemini_client:
            try:
                from google.genai import types

                gemini_tools = (
                    [types.Tool(function_declarations=[t.to_gemini_declaration() for t in active_tools])]
                    if active_tools
                    else None
                )
                contents: List[Any] = [user_prompt]
                final_text = ""

                for _ in range(MAX_TOOL_ROUNDS):
                    cfg_kwargs: Dict[str, Any] = {
                        "system_instruction": sys_instruction,
                        "temperature": temp,
                    }
                    if gemini_tools:
                        cfg_kwargs["tools"] = gemini_tools

                    response = self._gemini_client.models.generate_content(
                        model=self.model,
                        contents=contents,
                        config=types.GenerateContentConfig(**cfg_kwargs),
                    )
                    usage = getattr(response, "usage_metadata", None)
                    if usage:
                        prompt_tokens += getattr(usage, "prompt_token_count", 0) or 0
                        completion_tokens += getattr(usage, "candidates_token_count", 0) or 0

                    fn_calls = getattr(response, "function_calls", None) or []
                    if fn_calls and active_tools:
                        if response.candidates and response.candidates[0].content:
                            contents.append(response.candidates[0].content)
                        fn_parts = []
                        for fc in fn_calls:
                            args = dict(fc.args) if fc.args else {}
                            tool_out = self._run_tool(fc.name, args, on_tool_call=on_tool_call)
                            fn_parts.append(
                                types.Part.from_function_response(
                                    name=fc.name,
                                    response={"result": tool_out},
                                )
                            )
                        contents.append(types.Content(role="user", parts=fn_parts))
                        continue

                    final_text = (response.text or "").strip()
                    break

                self.last_metrics = {
                    "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
                    "prompt_tokens": prompt_tokens,
                    "completion_tokens": completion_tokens,
                    "total_tokens": prompt_tokens + completion_tokens,
                    "tool_calls": len(self.last_tool_calls),
                }
                return final_text
            except Exception as err:
                self.last_metrics = {
                    "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
                    "prompt_tokens": prompt_tokens,
                    "completion_tokens": completion_tokens,
                    "total_tokens": prompt_tokens + completion_tokens,
                    "tool_calls": len(self.last_tool_calls),
                }
                return f"[LLM Error - Gemini]: {err}"

        if self.provider == "openai" and self._openai_client:
            try:
                messages: List[Dict[str, Any]] = [
                    {"role": "system", "content": sys_instruction},
                    {"role": "user", "content": user_prompt},
                ]
                openai_tools = [t.to_openai_tool() for t in active_tools] if active_tools else None
                final_text = ""

                for _ in range(MAX_TOOL_ROUNDS):
                    kwargs: Dict[str, Any] = {
                        "model": self.model,
                        "temperature": temp,
                        "messages": messages,
                    }
                    if openai_tools:
                        kwargs["tools"] = openai_tools

                    response = self._openai_client.chat.completions.create(**kwargs)
                    usage = getattr(response, "usage", None)
                    if usage:
                        prompt_tokens += getattr(usage, "prompt_tokens", 0) or 0
                        completion_tokens += getattr(usage, "completion_tokens", 0) or 0

                    msg = response.choices[0].message
                    if getattr(msg, "tool_calls", None) and active_tools:
                        messages.append(msg)
                        for tc in msg.tool_calls:
                            try:
                                args = json.loads(tc.function.arguments or "{}")
                            except Exception:
                                args = {}
                            tool_out = self._run_tool(
                                tc.function.name, args, on_tool_call=on_tool_call
                            )
                            messages.append(
                                {
                                    "role": "tool",
                                    "tool_call_id": tc.id,
                                    "content": tool_out,
                                }
                            )
                        continue

                    final_text = (msg.content or "").strip()
                    break

                self.last_metrics = {
                    "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
                    "prompt_tokens": prompt_tokens,
                    "completion_tokens": completion_tokens,
                    "total_tokens": prompt_tokens + completion_tokens,
                    "tool_calls": len(self.last_tool_calls),
                }
                return final_text
            except Exception as err:
                self.last_metrics = {
                    "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
                    "prompt_tokens": prompt_tokens,
                    "completion_tokens": completion_tokens,
                    "total_tokens": prompt_tokens + completion_tokens,
                    "tool_calls": len(self.last_tool_calls),
                }
                return f"[LLM Error - OpenAI]: {err}"

        # Offline fallback simulation if no valid API key is configured in .env
        tool_notes = ""
        if active_tools:
            first_tool = active_tools[0]
            demo_args = {"query": user_prompt[:80]} if "query" in first_tool.parameters.get("properties", {}) else {}
            tool_out = self._run_tool(first_tool.name, demo_args, on_tool_call=on_tool_call)
            tool_notes = f"\n# Tool [{first_tool.name}] output:\n{tool_out[:300]}\n"

        time.sleep(0.8)
        self.last_metrics = {
            "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "total_tokens": 0,
            "tool_calls": len(self.last_tool_calls),
        }
        return self._offline_fallback(sys_instruction, user_prompt, tool_notes=tool_notes)

    def _offline_fallback(
        self,
        system_instruction: str,
        user_prompt: str,
        tool_notes: str = "",
    ) -> str:
        return (
            f"# [OFFLINE FALLBACK - Add GEMINI_API_KEY to .env for live AI generation]\n"
            f"# Agent: {self.owner} ({self.role})\n"
            f"# System Role: {system_instruction[:90]}...\n"
            f"{tool_notes}\n"
            f"Processed Task Input:\n{user_prompt[:500]}"
        )

    def run(
        self,
        task_input: str,
        system_override: Optional[str] = None,
        use_tools: bool = True,
        on_tool_call: Optional[Callable[[str, str, Dict[str, Any], str], None]] = None,
    ) -> str:
        """Standard agent execution entry point."""
        return self.call_llm(
            task_input,
            system_override=system_override,
            use_tools=use_tools,
            on_tool_call=on_tool_call,
        )

    def execute(
        self,
        user_goal: str,
        context: Dict[str, Optional[str]],
        history_context: str = "",
        on_tool_call: Optional[Callable[[str, str, Dict[str, Any], str], None]] = None,
    ) -> str:
        """Generic pipeline execution interface used by orchestrator.py for all agents (including new plugins)."""
        parts: List[str] = []
        if history_context:
            parts.append(f"Recent Studio Context:\n{history_context}")
        parts.append(f"User Request: {user_goal}")
        for upstream_id, upstream_out in context.items():
            if upstream_out and upstream_id != self.agent_id:
                parts.append(f"Input from {upstream_id}:\n{upstream_out}")
        return self.run("\n\n".join(parts), on_tool_call=on_tool_call)

    def initial_desktop_state(self) -> dict:
        """Returns the initial SIM_STATE['desktops'] entry for this agent."""
        return {
            "agent_id": self.agent_id,
            "owner": self.owner,
            "role": self.role,
            "status": "IDLE",
            "active_file": "workspace_init.md",
            "updated_at": "System Boot",
            "content": (
                f"# {self.owner} Workspace\n"
                f"Role: {self.role}\n"
                f"Tools: {', '.join(t.name for t in self.tools) or 'None'}\n"
                f"Status: Ready for autonomous collaboration."
            ),
        }
