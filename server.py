from collections import defaultdict, deque
from datetime import datetime
import os
import threading
import time
from flask import Flask, Response, jsonify, render_template, request, send_from_directory
from dotenv import load_dotenv

from agents import AGENTS
from orchestrator import _spool_to_printer, detect_file_extension, run_chat_workflow, slugify
from storage import StateStorage

load_dotenv()

app = Flask(__name__)

OUTPUTS_DIR = os.path.join(os.path.dirname(__file__), "outputs")
os.makedirs(OUTPUTS_DIR, exist_ok=True)

PORT = int(os.getenv("PORT") or os.getenv("FLASK_PORT", "5000"))
DEBUG_MODE = os.getenv("FLASK_DEBUG", "false").strip().lower() == "true"
CHAT_RATE_LIMIT = int(os.getenv("CHAT_RATE_LIMIT_PER_MIN", "10"))
STUDIO_AUTH_PASS = os.getenv("STUDIO_AUTH_PASS", "").strip()

# =========================================================
# PERSISTENT STORAGE & HYDRATED SIMULATION STATE
# =========================================================

STORAGE = StateStorage()

for _agent_id, _cfg in STORAGE.load_agent_configs().items():
    if _agent_id in AGENTS:
        AGENTS[_agent_id].update_config(
            model=_cfg["model"],
            temperature=_cfg["temperature"],
            system_prompt=_cfg["system_prompt"],
        )

_DEFAULT_DESKTOPS = {
    agent_id: agent.initial_desktop_state()
    for agent_id, agent in AGENTS.items()
}
_HYDRATED = STORAGE.load_state(_DEFAULT_DESKTOPS)

SIM_STATE = _HYDRATED["sim_state"]
EVENT_COUNTER = _HYDRATED["max_event_id"]
STATE_LOCK = threading.Lock()

# Thread-safe sliding-window per-IP rate limiter for /api/chat
_RATE_BUCKETS = defaultdict(deque)
_RATE_LOCK = threading.Lock()


def _client_ip() -> str:
    forwarded = request.headers.get("X-Forwarded-For", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.remote_addr or "unknown"


def _is_rate_limited(ip: str) -> bool:
    if CHAT_RATE_LIMIT <= 0:
        return False
    now = time.time()
    cutoff = now - 60.0
    with _RATE_LOCK:
        bucket = _RATE_BUCKETS[ip]
        while bucket and bucket[0] < cutoff:
            bucket.popleft()
        if len(bucket) >= CHAT_RATE_LIMIT:
            return True
        bucket.append(now)
        return False


@app.before_request
def _optional_basic_auth():
    if not STUDIO_AUTH_PASS or request.path == "/health":
        return None
    auth = request.authorization
    if not auth or auth.password != STUDIO_AUTH_PASS:
        return Response(
            "Authentication required",
            401,
            {"WWW-Authenticate": 'Basic realm="AI Mission Control Studio"'},
        )
    return None


def push_event(sender, message, event_type="chat", agent_states=None):
    global EVENT_COUNTER
    with STATE_LOCK:
        EVENT_COUNTER += 1
        event = {
            "id": EVENT_COUNTER,
            "time": datetime.now().strftime("%H:%M:%S"),
            "sender": sender,
            "message": message,
            "type": event_type,
            "agent_states": agent_states or {},
        }
        SIM_STATE["events"].append(event)
        STORAGE.save_event(event)


def update_desktop(agent_id, filename, content, status="READY"):
    with STATE_LOCK:
        desktop = SIM_STATE["desktops"][agent_id]
        desktop["active_file"] = filename
        desktop["content"] = content
        desktop["updated_at"] = datetime.now().strftime("%H:%M:%S")
        desktop["status"] = status
        STORAGE.save_desktop(desktop)


# =========================================================
# FLASK HTTP ENDPOINTS
# =========================================================

@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "ok", "agents": len(AGENTS)}), 200


@app.route("/")
def index():
    return render_template("office.html")


@app.route("/api/chat", methods=["POST"])
def api_chat():
    if _is_rate_limited(_client_ip()):
        return jsonify({
            "error": f"Rate limit exceeded ({CHAT_RATE_LIMIT} requests/minute). Please wait a moment."
        }), 429

    data = request.get_json(silent=True) or {}
    message = data.get("message", "").strip()
    if not message:
        return jsonify({"error": "Empty message"}), 400

    push_event("YOU", message, "user")
    t = threading.Thread(
        target=run_chat_workflow,
        args=(
            message,
            SIM_STATE,
            STATE_LOCK,
            push_event,
            update_desktop,
            OUTPUTS_DIR,
            STORAGE.add_print_job,
        ),
        daemon=True,
    )
    t.start()
    return jsonify({"status": "dispatched"})


@app.route("/api/poll", methods=["GET"])
def api_poll():
    since_id = int(request.args.get("since", 0))
    with STATE_LOCK:
        new_events = [e for e in SIM_STATE["events"] if e["id"] > since_id]
        return jsonify({
            "events": new_events,
            "desktops": SIM_STATE["desktops"],
            "printer": SIM_STATE["printer"],
        })


@app.route("/api/printer/ack", methods=["POST"])
def api_printer_ack():
    with STATE_LOCK:
        SIM_STATE["printer"]["has_new"] = False
        STORAGE.set_printer_ack()
    return jsonify({"status": "ok"})


@app.route("/download/<path:filename>")
def download_output(filename):
    return send_from_directory(OUTPUTS_DIR, filename, as_attachment=True)


@app.route("/download/desktop/<agent_id>")
def download_desktop_file(agent_id):
    with STATE_LOCK:
        desk = dict(SIM_STATE["desktops"].get(agent_id) or {})
    if not desk:
        return jsonify({"error": "Unknown agent"}), 404

    fname = os.path.basename(desk.get("active_file") or f"{agent_id}_output.md")
    existing_path = os.path.join(OUTPUTS_DIR, fname)
    if os.path.isfile(existing_path):
        return send_from_directory(OUTPUTS_DIR, fname, as_attachment=True)

    return Response(
        desk.get("content", ""),
        mimetype="text/plain; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


@app.route("/api/printer/spool/<agent_id>", methods=["POST"])
def api_spool_desktop(agent_id):
    agent = AGENTS.get(agent_id)
    if not agent:
        return jsonify({"error": "Unknown agent"}), 404

    with STATE_LOCK:
        desk = dict(SIM_STATE["desktops"].get(agent_id) or {})
    content = desk.get("content", "")
    active_name = desk.get("active_file", "deliverable.md")
    _, ext = os.path.splitext(active_name)
    if not ext or ext == ".zip":
        ext = detect_file_extension(active_name, content)

    spooled_name = _spool_to_printer(
        sim_state=SIM_STATE,
        state_lock=STATE_LOCK,
        outputs_dir=OUTPUTS_DIR,
        base_slug=slugify(os.path.splitext(active_name)[0]),
        ext=ext,
        task=f"Manual spool from {agent.owner}",
        author_pipeline=agent.name,
        content=content,
        on_print_saved=STORAGE.add_print_job,
    )
    push_event(
        agent.name,
        f"Spooled `{spooled_name}` from [{agent.name.upper()} PC] to the **Office Laser Printer**!",
        "complete",
        {agent_id: {"state": "walk_printer", "bubble": "Printing file! 📄", "desktop_ready": True}},
    )
    return jsonify({"status": "spooled", "filename": spooled_name})


@app.route("/api/agents", methods=["GET"])
def api_list_agents():
    with STATE_LOCK:
        return jsonify({
            "agents": [agent.to_config_dict() for agent in AGENTS.values()]
        })


@app.route("/api/agents/<agent_id>", methods=["POST"])
def api_update_agent(agent_id):
    agent = AGENTS.get(agent_id)
    if not agent:
        return jsonify({"error": "Unknown agent"}), 404

    data = request.get_json(silent=True) or {}
    with STATE_LOCK:
        agent.update_config(
            model=data.get("model"),
            temperature=data.get("temperature"),
            system_prompt=data.get("system_prompt"),
        )
        STORAGE.save_agent_config(
            agent_id,
            agent.model,
            agent.temperature,
            agent.system_prompt,
        )
        return jsonify({"status": "updated", "agent": agent.to_config_dict()})


@app.route("/api/agents/<agent_id>/reset", methods=["POST"])
def api_reset_agent(agent_id):
    agent = AGENTS.get(agent_id)
    if not agent:
        return jsonify({"error": "Unknown agent"}), 404

    with STATE_LOCK:
        agent.reset_config()
        STORAGE.delete_agent_config(agent_id)
        return jsonify({"status": "reset", "agent": agent.to_config_dict()})


if __name__ == "__main__":
    app.run(debug=DEBUG_MODE, port=PORT)
