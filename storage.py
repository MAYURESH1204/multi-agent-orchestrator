from contextlib import contextmanager
import json
import os
import sqlite3
from typing import Any, Dict, Iterator, List


DEFAULT_DB_PATH = os.getenv(
    "MISSION_CONTROL_DB",
    os.path.join(os.path.dirname(__file__), "mission_control.db"),
)


class StateStorage:
    """Thread-safe SQLite persistence for events, desktops, printer queue, and agent configs."""

    def __init__(self, db_path: str = DEFAULT_DB_PATH):
        self.db_path = db_path
        db_dir = os.path.dirname(os.path.abspath(self.db_path))
        if db_dir:
            os.makedirs(db_dir, exist_ok=True)
        self._init_schema()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY,
                    time TEXT NOT NULL,
                    sender TEXT NOT NULL,
                    message TEXT NOT NULL,
                    type TEXT NOT NULL,
                    agent_states TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS desktops (
                    agent_id TEXT PRIMARY KEY,
                    owner TEXT NOT NULL,
                    role TEXT NOT NULL,
                    status TEXT NOT NULL,
                    active_file TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    content TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS printer_queue (
                    seq INTEGER PRIMARY KEY AUTOINCREMENT,
                    filename TEXT NOT NULL,
                    task TEXT NOT NULL,
                    author TEXT NOT NULL,
                    timestamp TEXT NOT NULL,
                    content TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS printer_meta (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    has_new INTEGER NOT NULL DEFAULT 0
                );

                CREATE TABLE IF NOT EXISTS agent_configs (
                    agent_id TEXT PRIMARY KEY,
                    model TEXT NOT NULL,
                    temperature REAL NOT NULL,
                    system_prompt TEXT NOT NULL
                );
                """
            )
            conn.execute(
                "INSERT OR IGNORE INTO printer_meta (id, has_new) VALUES (1, 0)"
            )

    def load_state(self, default_desktops: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
        """Hydrates SIM_STATE and returns max_event_id."""
        with self._connect() as conn:
            event_rows = conn.execute(
                "SELECT id, time, sender, message, type, agent_states FROM events ORDER BY id ASC"
            ).fetchall()
            events: List[Dict[str, Any]] = [
                {
                    "id": row["id"],
                    "time": row["time"],
                    "sender": row["sender"],
                    "message": row["message"],
                    "type": row["type"],
                    "agent_states": json.loads(row["agent_states"] or "{}"),
                }
                for row in event_rows
            ]
            max_event_id = events[-1]["id"] if events else 0

            desktops = {k: dict(v) for k, v in default_desktops.items()}
            desk_rows = conn.execute(
                "SELECT agent_id, owner, role, status, active_file, updated_at, content FROM desktops"
            ).fetchall()
            for row in desk_rows:
                if row["agent_id"] in desktops:
                    desktops[row["agent_id"]] = {
                        "agent_id": row["agent_id"],
                        "owner": row["owner"],
                        "role": row["role"],
                        "status": row["status"],
                        "active_file": row["active_file"],
                        "updated_at": row["updated_at"],
                        "content": row["content"],
                    }

            queue_rows = conn.execute(
                "SELECT filename, task, author, timestamp, content FROM printer_queue ORDER BY seq DESC"
            ).fetchall()
            queue = [
                {
                    "filename": row["filename"],
                    "task": row["task"],
                    "author": row["author"],
                    "timestamp": row["timestamp"],
                    "content": row["content"],
                }
                for row in queue_rows
            ]

            meta_row = conn.execute(
                "SELECT has_new FROM printer_meta WHERE id = 1"
            ).fetchone()
            has_new = bool(meta_row["has_new"]) if meta_row else False

        return {
            "max_event_id": max_event_id,
            "sim_state": {
                "printer": {
                    "has_new": has_new,
                    "latest_file": queue[0] if queue else None,
                    "queue": queue,
                },
                "desktops": desktops,
                "events": events,
            },
        }

    def save_event(self, event: Dict[str, Any]) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO events (id, time, sender, message, type, agent_states) VALUES (?, ?, ?, ?, ?, ?)",
                (
                    event["id"],
                    event["time"],
                    event["sender"],
                    event["message"],
                    event["type"],
                    json.dumps(event.get("agent_states") or {}),
                ),
            )

    def save_desktop(self, desktop: Dict[str, Any]) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO desktops (agent_id, owner, role, status, active_file, updated_at, content)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(agent_id) DO UPDATE SET
                    owner = excluded.owner,
                    role = excluded.role,
                    status = excluded.status,
                    active_file = excluded.active_file,
                    updated_at = excluded.updated_at,
                    content = excluded.content
                """,
                (
                    desktop["agent_id"],
                    desktop["owner"],
                    desktop["role"],
                    desktop["status"],
                    desktop["active_file"],
                    desktop["updated_at"],
                    desktop["content"],
                ),
            )

    def add_print_job(self, item: Dict[str, Any]) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO printer_queue (filename, task, author, timestamp, content) VALUES (?, ?, ?, ?, ?)",
                (
                    item["filename"],
                    item["task"],
                    item["author"],
                    item["timestamp"],
                    item["content"],
                ),
            )
            conn.execute("UPDATE printer_meta SET has_new = 1 WHERE id = 1")

    def set_printer_ack(self) -> None:
        with self._connect() as conn:
            conn.execute("UPDATE printer_meta SET has_new = 0 WHERE id = 1")

    def load_agent_configs(self) -> Dict[str, Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT agent_id, model, temperature, system_prompt FROM agent_configs"
            ).fetchall()
            return {
                row["agent_id"]: {
                    "model": row["model"],
                    "temperature": row["temperature"],
                    "system_prompt": row["system_prompt"],
                }
                for row in rows
            }

    def save_agent_config(self, agent_id: str, model: str, temperature: float, system_prompt: str) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO agent_configs (agent_id, model, temperature, system_prompt)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(agent_id) DO UPDATE SET
                    model = excluded.model,
                    temperature = excluded.temperature,
                    system_prompt = excluded.system_prompt
                """,
                (agent_id, model, float(temperature), system_prompt),
            )

    def delete_agent_config(self, agent_id: str) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM agent_configs WHERE agent_id = ?", (agent_id,))
