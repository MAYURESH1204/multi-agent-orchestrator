import ast
import os
import py_compile
import re
import tempfile
import time
import zipfile
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional, Tuple

from agents import AGENTS, MENTION_ALIASES, get_agent

MAX_QA_RETRIES = 2
_FILE_HEADER_RE = re.compile(r"^===\s*FILE:\s*([^\n=]+?)\s*===\s*$", re.MULTILINE)


def strip_markdown_fences(text: str) -> str:
    """Extracts clean code or markdown if the LLM wraps the entire output in a single fence."""
    pattern = r"^```[a-zA-Z0-9_-]*\n([\s\S]*?)\n```$"
    match = re.match(pattern, text.strip())
    return match.group(1).strip() if match else text.strip()


def slugify(text: str) -> str:
    clean = re.sub(r"[^a-zA-Z0-9]+", "_", text.lower()).strip("_")
    return clean[:24] or "deliverable"


def detect_file_extension(prompt: str, content: str) -> str:
    p = prompt.lower()
    if any(w in p for w in ["python", "flask", "fastapi", "django", "script", "api", "login", "neo4j", "pandas"]):
        return ".py"
    if any(w in p for w in ["javascript", "js", "node", "react"]):
        return ".js"
    if "html" in p:
        return ".html"
    if "sql" in p:
        return ".sql"
    if content.lstrip().startswith(("import ", "from ", "def ", "class ")):
        return ".py"
    return ".md"


def parse_multi_file_bundle(text: str) -> Dict[str, str]:
    """Parses `=== FILE: relative/path.ext ===` blocks into {safe_rel_path: content}."""
    matches = list(_FILE_HEADER_RE.finditer(text))
    if len(matches) < 2:
        return {}

    bundle: Dict[str, str] = {}
    for idx, match in enumerate(matches):
        raw_path = match.group(1).strip().replace("\\", "/").lstrip("/")
        if not raw_path or ".." in raw_path.split("/"):
            continue
        start = match.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(text)
        body = strip_markdown_fences(text[start:end])
        bundle[raw_path] = body

    return bundle if len(bundle) >= 2 else {}


def run_automated_qa_check(content: str, ext: str) -> Tuple[bool, str]:
    """Runs deterministic syntax/compile checks on Python code before Marcus's QA audit."""
    stripped = content.strip()
    if not stripped or stripped.startswith("# [OFFLINE FALLBACK") or stripped.startswith("[LLM Error"):
        return True, "Skipped automated syntax check (offline/fallback output)."

    bundle = parse_multi_file_bundle(stripped)
    python_sources: Dict[str, str] = {}

    if bundle:
        python_sources = {
            path: body for path, body in bundle.items() if path.lower().endswith(".py")
        }
    elif ext == ".py":
        python_sources = {"deliverable.py": strip_markdown_fences(stripped)}

    if not python_sources:
        return True, "No Python source files detected for syntax pre-check."

    errors: List[str] = []
    for rel_path, source in python_sources.items():
        try:
            ast.parse(source, filename=rel_path)
            with tempfile.NamedTemporaryFile(
                mode="w", suffix=".py", encoding="utf-8", delete=False
            ) as tmp:
                tmp.write(source)
                tmp_path = tmp.name
            try:
                py_compile.compile(tmp_path, doraise=True)
            finally:
                if os.path.exists(tmp_path):
                    os.remove(tmp_path)
        except SyntaxError as exc:
            errors.append(
                f"{rel_path}: SyntaxError on line {exc.lineno}: {exc.msg}"
            )
        except py_compile.PyCompileError as exc:
            errors.append(f"{rel_path}: PyCompileError: {exc.msg}")

    if errors:
        return False, "Automated Python syntax/compile check FAILED:\n- " + "\n- ".join(errors)

    checked_list = ", ".join(python_sources.keys())
    return True, f"Automated Python syntax/compile check PASSED ({checked_list})."


def _build_followup_context(sim_state: dict, state_lock, current_message: str) -> str:
    """Summarizes recent turns and latest printed deliverable for follow-up iterations."""
    with state_lock:
        events = list(sim_state.get("events", []))
        latest_file = sim_state.get("printer", {}).get("latest_file")

    prior_turns: List[str] = []
    relevant = (
        events[:-1]
        if events and events[-1].get("type") == "user" and events[-1].get("message") == current_message
        else events
    )
    for ev in relevant[-12:]:
        if ev.get("type") in ("user", "complete"):
            snippet = ev.get("message", "").replace("\n", " ")[:220]
            prior_turns.append(f"[{ev.get('sender')}] {snippet}")

    parts: List[str] = []
    if prior_turns:
        parts.append("Recent conversation:\n" + "\n".join(prior_turns[-6:]))
    if latest_file:
        code_preview = (latest_file.get("content") or "")[:1200]
        parts.append(
            f"Latest Printed Deliverable ({latest_file.get('filename')}, task: {latest_file.get('task')}):\n"
            f"{code_preview}"
        )
    return "\n\n".join(parts)


def _handoff_state_for(next_agent_id: str) -> str:
    if next_agent_id == "developer":
        return "handoff_to_dev"
    if next_agent_id == "reviewer":
        return "handoff_to_rev"
    if next_agent_id == "suggestor":
        return "handoff_to_sug"
    return "idle"


def _make_tool_notifier(push_event: Callable, agent_id: str) -> Callable:
    def _notify(agent_name: str, tool_name: str, args: Dict[str, Any], result: str) -> None:
        args_str = ", ".join(f"{k}={repr(v)[:40]}" for k, v in args.items())
        push_event(
            agent_name,
            f"[TOOL] `{tool_name}({args_str})` -> {result[:140]}",
            "relay",
            {agent_id: {"state": "busy", "bubble": f"Tool: {tool_name}"}},
        )
    return _notify


def _format_metrics_tag(agent) -> str:
    m = getattr(agent, "last_metrics", None) or {}
    if not m:
        return ""
    parts = [f"{m.get('latency_ms', 0)}ms"]
    if m.get("total_tokens"):
        parts.append(f"{m['total_tokens']} tok")
    if m.get("tool_calls"):
        parts.append(f"{m['tool_calls']} tool(s)")
    return f" [{', '.join(parts)}]"


def _should_spool_mention(agent_id: str, question: str, reply: str, ext: str) -> bool:
    if parse_multi_file_bundle(reply):
        return True
    if ext != ".md":
        return True
    q_low = question.lower()
    if any(k in q_low for k in ["print", "download", "export", "save", "file", "update", "change", "modify", "fix", "add", "write", "create", "build"]):
        return True
    return agent_id != "admin" and len(reply.strip()) > 200


def _handle_direct_mention(
    msg: str,
    history_context: str,
    sim_state: dict,
    state_lock,
    push_event: Callable,
    update_desktop: Callable,
    outputs_dir: str,
    on_print_saved: Optional[Callable[[dict], None]] = None,
) -> bool:
    mention_match = re.match(r"^@([a-zA-Z0-9_-]+)\b\s*(.*)", msg)
    if not mention_match:
        return False

    raw_target = mention_match.group(1).lower()
    if raw_target not in MENTION_ALIASES:
        return False

    question = mention_match.group(2).strip() or "Provide your current status and advice."
    agent_id = MENTION_ALIASES[raw_target]
    agent = get_agent(agent_id)

    push_event(
        agent.name,
        "Seated at workstation—processing your direct request...",
        "relay",
        {agent_id: {"state": "busy", "bubble": "Thinking..."}},
    )

    prompt_input = (
        f"Recent Studio Context:\n{history_context}\n\nDirect Request: {question}"
        if history_context
        else question
    )
    llm_reply = agent.run(
        prompt_input,
        system_override=(
            agent.system_prompt
            + " Respond directly to the user in a helpful, peer-to-peer tone. "
            "If you generate or modify code, output clean, complete code (or `=== FILE: ... ===` blocks for multi-file projects)."
        ),
        on_tool_call=_make_tool_notifier(push_event, agent_id),
    )

    ext = detect_file_extension(question, llm_reply)
    clean_content = strip_markdown_fences(llm_reply) if ext != ".md" else llm_reply
    summary_preview = clean_content[:320] + ("..." if len(clean_content) > 320 else "")
    metrics_tag = _format_metrics_tag(agent)

    if _should_spool_mention(agent_id, question, clean_content, ext):
        fname = _spool_to_printer(
            sim_state=sim_state,
            state_lock=state_lock,
            outputs_dir=outputs_dir,
            base_slug=f"{agent.name.lower()}_{slugify(question)}",
            ext=ext,
            task=msg,
            author_pipeline=agent.name,
            content=clean_content,
            on_print_saved=on_print_saved,
        )
        update_desktop(agent_id, fname, clean_content)
        push_event(
            agent.name,
            (
                f"{summary_preview}\n\n*(Saved to [{agent.name.upper()} PC] and spooled to the "
                f"**Office Laser Printer** as `{fname}`{metrics_tag})*"
            ),
            "complete",
            {agent_id: {"state": "walk_printer", "bubble": "Printed file! 📄", "desktop_ready": True}},
        )
    else:
        fname = f"{agent.name.lower()}_{slugify(question)}{ext}"
        update_desktop(agent_id, fname, clean_content)
        push_event(
            agent.name,
            f"{summary_preview}\n\n*(Full output saved to [{agent.name.upper()} PC] as `{fname}`{metrics_tag})*",
            "complete",
            {agent_id: {"state": "idle", "bubble": "Updated PC! ✔", "desktop_ready": True}},
        )
    return True


def _spool_to_printer(
    sim_state: dict,
    state_lock,
    outputs_dir: str,
    base_slug: str,
    ext: str,
    task: str,
    author_pipeline: str,
    content: str,
    on_print_saved: Optional[Callable[[dict], None]] = None,
) -> str:
    bundle = parse_multi_file_bundle(content)
    ts_suffix = int(time.time()) % 10000

    if bundle:
        filename = f"{base_slug}_{ts_suffix}.zip"
        filepath = os.path.join(outputs_dir, filename)
        with zipfile.ZipFile(filepath, "w", zipfile.ZIP_DEFLATED) as zf:
            for rel_path, file_body in bundle.items():
                zf.writestr(rel_path, file_body)

        preview_sections = [
            f"# MULTI-FILE DELIVERABLE BUNDLE ({len(bundle)} files) -> Download ZIP: {filename}"
        ]
        for rel_path, file_body in bundle.items():
            preview_sections.append(f"\n=== FILE: {rel_path} ===\n{file_body}")
        preview_content = "\n".join(preview_sections)
    else:
        filename = f"{base_slug}_{ts_suffix}{ext}"
        filepath = os.path.join(outputs_dir, filename)
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(content)
        preview_content = content

    print_item = {
        "filename": filename,
        "task": task,
        "author": author_pipeline,
        "timestamp": datetime.now().strftime("%H:%M:%S"),
        "content": preview_content,
    }
    with state_lock:
        sim_state["printer"]["has_new"] = True
        sim_state["printer"]["latest_file"] = print_item
        sim_state["printer"]["queue"].insert(0, print_item)

    if on_print_saved:
        on_print_saved(print_item)

    return filename


def _run_qa_loop(
    msg: str,
    reviewer,
    builder,
    context: Dict[str, Optional[str]],
    history_context: str,
    push_event: Callable,
    update_desktop: Callable,
) -> Tuple[str, str]:
    """Runs bounded QA audit + automated Python syntax check between builder and reviewer."""
    current_draft = context.get(builder.agent_id) or ""
    review_output = ""

    for attempt in range(MAX_QA_RETRIES + 1):
        can_reject = attempt < MAX_QA_RETRIES
        draft_ext = detect_file_extension(msg, current_draft)
        qa_passed, qa_report = run_automated_qa_check(current_draft, draft_ext)

        if not qa_passed and can_reject:
            approved = False
            review_output = qa_report
        else:
            approved, review_output = reviewer.review(
                msg,
                draft=current_draft,
                sophia_plan=context.get("planner"),
                alex_notes=context.get("suggestor"),
                allow_rejection=can_reject,
                qa_check_report=qa_report,
                history_context=history_context,
                on_tool_call=_make_tool_notifier(push_event, reviewer.agent_id),
            )

        if approved:
            if attempt > 0:
                push_event(
                    reviewer.name,
                    f"[APPROVED] Revision {attempt}/{MAX_QA_RETRIES} passed QA audit!",
                    "relay",
                    {reviewer.agent_id: {"state": "busy", "bubble": "Approved! ✔"}},
                )
            break

        retry_num = attempt + 1
        feedback_preview = review_output[:240] + ("..." if len(review_output) > 240 else "")
        push_event(
            reviewer.name,
            f"[REJECTED - Revision {retry_num}/{MAX_QA_RETRIES}] Returning draft to @{builder.name.lower()}: {feedback_preview}",
            "relay",
            {
                reviewer.agent_id: {"state": "handoff_to_dev", "bubble": "QA Rejected!"},
                builder.agent_id: {"state": "busy", "bubble": f"Fixing QA ({retry_num}/{MAX_QA_RETRIES})..."},
            },
        )
        time.sleep(0.8)

        current_draft = builder.build(
            msg,
            sophia_plan=context.get("planner"),
            alex_notes=context.get("suggestor"),
            revision_feedback=review_output,
            previous_draft=current_draft,
            history_context=history_context,
            on_tool_call=_make_tool_notifier(push_event, builder.agent_id),
        )
        context[builder.agent_id] = current_draft
        ext = detect_file_extension(msg, current_draft)
        clean_draft = strip_markdown_fences(current_draft) if ext != ".md" else current_draft
        rev_file = f"{builder.artifact_prefix}_v{retry_num + 1}_{slugify(msg)}{ext}"
        update_desktop(builder.agent_id, rev_file, clean_draft)

        push_event(
            builder.name,
            f"Revised build `{rev_file}` ready. Returning to @{reviewer.name.lower()} for re-audit.",
            "relay",
            {
                builder.agent_id: {
                    "state": "handoff_to_rev",
                    "bubble": f"Handoff -> {reviewer.name}",
                    "desktop_ready": True,
                },
                reviewer.agent_id: {"state": "busy", "bubble": "Re-auditing..."},
            },
        )
        time.sleep(0.8)

    final_ext = detect_file_extension(msg, review_output)
    final_content = strip_markdown_fences(review_output) if final_ext != ".md" else review_output
    return final_content, final_ext


def _handle_spool_latest_request(
    msg: str,
    sim_state: dict,
    state_lock,
    push_event: Callable,
    outputs_dir: str,
    on_print_saved: Optional[Callable[[dict], None]] = None,
) -> bool:
    """If the user asks to download/print an existing desktop file without requesting new code, spool it."""
    low = msg.lower().strip()
    wants_export = any(w in low for w in ["download", "print", "spool", "printer"])
    asks_new_work = any(w in low for w in ["write", "create", "build", "implement", "design", "refactor", "add ", "fix "])
    if not wants_export or asks_new_work:
        return False

    target_id = None
    for alias, aid in MENTION_ALIASES.items():
        if re.search(rf"\b{re.escape(alias)}\b", low):
            target_id = aid
            break

    with state_lock:
        desktops = sim_state.get("desktops", {})
        if not target_id:
            # Prefer the most recently modified non-boot desktop (developer first if tied)
            candidates = [
                d for d in desktops.values()
                if d.get("updated_at") not in (None, "", "System Boot")
                and d.get("active_file") != "workspace_init.md"
            ]
            if not candidates:
                return False
            # Pick last updated; developer prioritized if timestamps match
            candidates.sort(key=lambda d: (d.get("updated_at", ""), 1 if d.get("agent_id") == "developer" else 0), reverse=True)
            chosen = dict(candidates[0])
        else:
            chosen = dict(desktops.get(target_id, {}))

    if not chosen or chosen.get("active_file") == "workspace_init.md":
        return False

    aid = chosen["agent_id"]
    agent = AGENTS[aid]
    raw_content = chosen.get("content", "")
    active_name = chosen.get("active_file", "deliverable.md")
    _, ext = os.path.splitext(active_name)
    if not ext or ext == ".zip":
        ext = detect_file_extension(active_name, raw_content)

    spooled_name = _spool_to_printer(
        sim_state=sim_state,
        state_lock=state_lock,
        outputs_dir=outputs_dir,
        base_slug=slugify(os.path.splitext(active_name)[0]),
        ext=ext,
        task=msg,
        author_pipeline=agent.name,
        content=raw_content,
        on_print_saved=on_print_saved,
    )
    push_event(
        agent.name,
        f"Spooled `{spooled_name}` from [{agent.name.upper()} PC] to the **Office Laser Printer** — click the Printer to download!",
        "complete",
        {aid: {"state": "walk_printer", "bubble": "Printing file! 📄", "desktop_ready": True}},
    )
    return True


def run_chat_workflow(
    user_message: str,
    sim_state: dict,
    state_lock,
    push_event: Callable,
    update_desktop: Callable,
    outputs_dir: str,
    on_print_saved: Optional[Callable[[dict], None]] = None,
) -> None:
    """Executes @mention chat or scalable Admin-routed dynamic multi-agent orchestration."""
    msg = user_message.strip()
    history_context = _build_followup_context(sim_state, state_lock, msg)

    # 1. Direct 1-on-1 @mention Handling (bypasses Admin)
    if _handle_direct_mention(
        msg,
        history_context,
        sim_state,
        state_lock,
        push_event,
        update_desktop,
        outputs_dir,
        on_print_saved,
    ):
        return

    # 1b. Direct "download / print it" request for an existing desktop file
    if _handle_spool_latest_request(msg, sim_state, state_lock, push_event, outputs_dir, on_print_saved):
        return

    # 2. Dynamic Admin Routing
    admin = get_agent("admin")
    push_event(
        admin.name,
        "Evaluating request & assembling optimal agent team...",
        "relay",
        {"admin": {"state": "busy", "bubble": "Routing task..."}},
    )

    route = admin.route_task(msg, AGENTS, history_context=history_context)
    assigned_agents: List[str] = route["assigned_agents"]
    reasoning: str = route["reasoning"]

    if assigned_agents == ["admin"]:
        admin_input = (
            f"Recent Studio Context:\n{history_context}\n\nUser Question: {msg}"
            if history_context
            else msg
        )
        reply = admin.run(admin_input, on_tool_call=_make_tool_notifier(push_event, "admin"))
        update_desktop("admin", "quick_reply.md", reply)
        push_event(
            admin.name,
            reply,
            "complete",
            {"admin": {"state": "idle", "bubble": "Done!", "desktop_ready": True}},
        )
        return

    assigned_names = " -> ".join(AGENTS[aid].name for aid in assigned_agents)
    push_event(
        admin.name,
        f"Routing plan: **{assigned_names}** ({reasoning}){_format_metrics_tag(admin)}",
        "relay",
        {"admin": {"state": "idle", "bubble": "Dispatched!"}},
    )

    # 3. Scalable Plugin-Driven Pipeline over assigned_agents
    context: Dict[str, Optional[str]] = {aid: None for aid in AGENTS}
    total_stages = len(assigned_agents)
    final_content = ""
    final_ext = ".md"
    final_agent_id = assigned_agents[-1]

    # Identify if a qa_reviewable agent (e.g. Jack) ran upstream of reviewer
    qa_builder = next(
        (AGENTS[aid] for aid in assigned_agents if getattr(AGENTS[aid], "qa_reviewable", False)),
        None,
    )

    for idx, agent_id in enumerate(assigned_agents):
        stage_num = idx + 1
        agent = AGENTS[agent_id]
        prev_agent_id = assigned_agents[idx - 1] if idx > 0 else None
        next_agent_id = assigned_agents[idx + 1] if idx + 1 < total_stages else None

        start_states = {
            agent_id: {"state": "busy", "bubble": f"Working ({stage_num}/{total_stages})..."}
        }
        if prev_agent_id:
            start_states[prev_agent_id] = {"state": "idle", "bubble": "Delivered"}

        push_event(
            agent.name,
            f"[STAGE {stage_num}/{total_stages}] {agent.role} — executing task...",
            "relay",
            start_states,
        )

        if agent_id == "reviewer" and qa_builder is not None and hasattr(qa_builder, "build"):
            final_content, final_ext = _run_qa_loop(
                msg=msg,
                reviewer=agent,
                builder=qa_builder,
                context=context,
                history_context=history_context,
                push_event=push_event,
                update_desktop=update_desktop,
            )
            context[agent_id] = final_content
        else:
            output = agent.execute(
                msg,
                context=context,
                history_context=history_context,
                on_tool_call=_make_tool_notifier(push_event, agent_id),
            )
            context[agent_id] = output
            final_ext = (
                detect_file_extension(msg, output)
                if (getattr(agent, "qa_reviewable", False) or agent_id == "reviewer")
                else ".md"
            )
            final_content = strip_markdown_fences(output) if final_ext != ".md" else output

        stage_file = f"{agent.artifact_prefix}_{slugify(msg)}{final_ext}"
        update_desktop(agent_id, stage_file, final_content)

        if next_agent_id:
            next_name = AGENTS[next_agent_id].name
            push_event(
                agent.name,
                f"Output `{stage_file}` ready{_format_metrics_tag(agent)}. Handing off to @{next_name.lower()}.",
                "relay",
                {
                    agent_id: {
                        "state": _handoff_state_for(next_agent_id),
                        "bubble": f"Handoff -> {next_name}",
                        "desktop_ready": True,
                    },
                    next_agent_id: {"state": "busy", "bubble": "Receiving..."},
                },
            )
            time.sleep(0.8)

    # 4. Save final deliverable (single file or multi-file ZIP) & spool to Laser Printer
    final_agent = AGENTS[final_agent_id]
    final_filename = _spool_to_printer(
        sim_state=sim_state,
        state_lock=state_lock,
        outputs_dir=outputs_dir,
        base_slug=slugify(msg),
        ext=final_ext,
        task=msg,
        author_pipeline=assigned_names,
        content=final_content,
        on_print_saved=on_print_saved,
    )
    update_desktop(final_agent_id, final_filename, final_content)

    completion_states = {
        aid: {"state": "idle", "bubble": "Done"}
        for aid in assigned_agents
        if aid != final_agent_id
    }
    completion_states[final_agent_id] = {
        "state": "walk_printer",
        "bubble": "Printing file! 📄",
        "desktop_ready": True,
    }

    push_event(
        final_agent.name,
        (
            f"Pipeline complete ✔ Final deliverable `{final_filename}`{_format_metrics_tag(final_agent)} "
            f"is on my PC and spooled to the **Office Laser Printer**! Click any glowing monitor or the Printer to view & download."
        ),
        "complete",
        completion_states,
    )
