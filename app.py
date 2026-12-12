import json
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path
from flask import Flask, Response, jsonify, redirect, render_template, request, url_for

from engine.bgp_bestpath import select_best_paths
from engine.bgp_fsm import FSM_STATES, advance_bgp_state
from engine.cli_parser import execute_cli
from engine.ospf_spf import compute_spf, generate_lsdb
from engine.packet_tracer import trace_packet

BASE_DIR = Path(__file__).resolve().parent
SEED_PATH = BASE_DIR / "data" / "topology_seed.json"
DB_PATH = BASE_DIR / "data" / "twin_state.db"

app = Flask(__name__)


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(force_reset: bool = False) -> None:
    seed = json.loads(SEED_PATH.read_text(encoding="utf-8"))
    with _connect() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS twin_state (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                state_json TEXT NOT NULL,
                fsm_state TEXT NOT NULL,
                version INTEGER NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS event_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ts TEXT NOT NULL,
                category TEXT NOT NULL,
                message TEXT NOT NULL
            )
            """
        )
        row = conn.execute("SELECT id FROM twin_state WHERE id = 1").fetchone()
        if row is None or force_reset:
            conn.execute(
                """
                INSERT INTO twin_state (id, state_json, fsm_state, version, updated_at)
                VALUES (1, ?, 'Established', 1, ?)
                ON CONFLICT(id) DO UPDATE SET
                    state_json = excluded.state_json,
                    fsm_state = 'Established',
                    version = twin_state.version + 1,
                    updated_at = excluded.updated_at
                """,
                (json.dumps(seed), _now_iso()),
            )
            msg = "Topology state reset to seed" if force_reset else "Twin database initialized from topology_seed.json"
            conn.execute(
                "INSERT INTO event_logs (ts, category, message) VALUES (?, ?, ?)",
                (_now_iso(), "SYSTEM", msg),
            )
        conn.commit()


def load_snapshot() -> tuple[dict, str, int, str]:
    with _connect() as conn:
        row = conn.execute(
            "SELECT state_json, fsm_state, version, updated_at FROM twin_state WHERE id = 1"
        ).fetchone()
    return json.loads(row["state_json"]), row["fsm_state"], row["version"], row["updated_at"]


def save_snapshot(state: dict, category: str, message: str, fsm_state: str | None = None) -> int:
    with _connect() as conn:
        current = conn.execute("SELECT fsm_state, version FROM twin_state WHERE id = 1").fetchone()
        next_fsm = fsm_state if fsm_state is not None else current["fsm_state"]
        next_ver = int(current["version"]) + 1
        now = _now_iso()
        conn.execute(
            """
            UPDATE twin_state
            SET state_json = ?, fsm_state = ?, version = ?, updated_at = ?
            WHERE id = 1
            """,
            (json.dumps(state), next_fsm, next_ver, now),
        )
        conn.execute(
            "INSERT INTO event_logs (ts, category, message) VALUES (?, ?, ?)",
            (now, category, message),
        )
        conn.commit()
    return next_ver


def recent_logs(limit: int = 25) -> list[dict]:
    with _connect() as conn:
        rows = conn.execute(
            "SELECT id, ts, category, message FROM event_logs ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [dict(r) for r in rows]


init_db()


@app.route("/")
def index():
    state, fsm_state, version, updated_at = load_snapshot()
    source_node = request.args.get("source", "DIST-N9300-1")
    valid_ids = {n["id"] for n in state["nodes"]}
    if source_node not in valid_ids:
        source_node = state["nodes"][0]["id"]

    return render_template(
        "dashboard.html",
        nodes=state["nodes"],
        links=state["links"],
        best_map=select_best_paths(state["bgp_paths"]),
        paths=state["bgp_paths"],
        fsm_state=fsm_state,
        fsm_states=FSM_STATES,
        source_node=source_node,
        spf_table=compute_spf(state["nodes"], state["links"], source_node),
        lsdb=generate_lsdb(state["nodes"], state["links"]),
        acls=state["acls"],
        logs=recent_logs(15),
        version=version,
        updated_at=updated_at,
    )


@app.route("/topology")
def topology_page():
    return redirect(url_for("index") + "#sec-topology")


@app.route("/bgp")
def bgp_page():
    return redirect(url_for("index") + "#sec-bgp")


@app.route("/ospf")
def ospf_page():
    source = request.args.get("source", "DIST-N9300-1")
    return redirect(url_for("index", source=source) + "#sec-ospf")


@app.route("/cli")
def cli_page():
    return redirect(url_for("index") + "#sec-cli")


@app.route("/tracer")
def tracer_page():
    return redirect(url_for("index") + "#sec-tracer")


@app.route("/api/link/<link_id>", methods=["POST"])
def api_update_link(link_id: str):
    payload = request.get_json(silent=True) or {}
    state, _, _, _ = load_snapshot()
    target = next((l for l in state["links"] if l["id"].upper() == link_id.upper()), None)
    if target is None:
        return jsonify({"error": f"Link {link_id} not found"}), 404

    changes = []
    if "status" in payload and payload["status"] in {"up", "down"}:
        target["status"] = payload["status"]
        changes.append(f"status={target['status']}")
    if "mtu" in payload:
        mtu = int(payload["mtu"])
        if mtu < 576 or mtu > 9216:
            return jsonify({"error": "MTU must be between 576 and 9216 bytes"}), 400
        target["mtu"] = mtu
        changes.append(f"mtu={mtu}")
    if "cost" in payload:
        cost = max(1, int(payload["cost"]))
        target["cost"] = cost
        changes.append(f"cost={cost}")

    msg = f"Link {target['id']} ({target['a']} <-> {target['b']}) updated: {', '.join(changes)}"
    ver = save_snapshot(state, "LINK", msg)
    return jsonify({"ok": True, "version": ver, "link": target, "message": msg})


@app.route("/api/bgp/path/<path_id>", methods=["POST"])
def api_update_bgp_path(path_id: str):
    payload = request.get_json(silent=True) or {}
    state, _, _, _ = load_snapshot()
    target = next((p for p in state["bgp_paths"] if p["id"].upper() == path_id.upper()), None)
    if target is None:
        return jsonify({"error": f"BGP path {path_id} not found"}), 404

    if "local_pref" in payload:
        target["local_pref"] = int(payload["local_pref"])
    if "weight" in payload:
        target["weight"] = int(payload["weight"])
    if "med" in payload:
        target["med"] = int(payload["med"])

    msg = (
        f"BGP {target['id']} ({target['edge_router']}) set "
        f"local_pref={target['local_pref']} weight={target['weight']} med={target['med']}"
    )
    ver = save_snapshot(state, "BGP", msg)
    return jsonify({"ok": True, "version": ver, "best_map": select_best_paths(state["bgp_paths"])})


@app.route("/api/bgp/fsm", methods=["POST"])
def api_advance_fsm():
    payload = request.get_json(silent=True) or {}
    event = str(payload.get("event", "")).strip()
    state, fsm_state, _, _ = load_snapshot()
    next_state = advance_bgp_state(fsm_state, event)
    msg = f"BGP FSM event '{event}': {fsm_state} -> {next_state}"
    ver = save_snapshot(state, "FSM", msg, fsm_state=next_state)
    return jsonify({"ok": True, "version": ver, "fsm_state": next_state, "message": msg})


@app.route("/api/cli", methods=["POST"])
def api_cli():
    payload = request.get_json(silent=True) or {}
    command = str(payload.get("command", "")).strip()
    state, _, _, _ = load_snapshot()
    before = json.dumps(state, sort_keys=True)
    output = execute_cli(command, state)
    after = json.dumps(state, sort_keys=True)
    if before != after:
        save_snapshot(state, "CLI", f"Executed '{command}'")
    return jsonify({"ok": True, "command": command, "output": output, "mutated": before != after})


@app.route("/api/trace", methods=["POST"])
def api_trace():
    payload = request.get_json(silent=True) or {}
    state, _, _, _ = load_snapshot()
    dst_port_raw = payload.get("dst_port")
    dst_port = int(dst_port_raw) if dst_port_raw not in (None, "", "null") else None
    result = trace_packet(
        nodes=state["nodes"],
        links=state["links"],
        acls=state["acls"],
        src_node=payload.get("src_node", "DIST-N9300-1"),
        dst_node=payload.get("dst_node", "EDGE-ASR1001-1"),
        src_ip=payload.get("src_ip", "10.20.1.10"),
        dst_ip=payload.get("dst_ip", "203.0.113.50"),
        protocol=payload.get("protocol", "tcp"),
        dst_port=dst_port,
        packet_size=int(payload.get("packet_size", 1500)),
        df_bit=bool(payload.get("df_bit", True)),
    )
    return jsonify(result)


@app.route("/api/reset", methods=["POST"])
def api_reset():
    init_db(force_reset=True)
    return jsonify({"ok": True})


@app.route("/events")
def sse_events():
    def stream():
        last_ver = -1
        for _ in range(120):
            _, fsm_state, version, updated_at = load_snapshot()
            if version != last_ver:
                last_ver = version
                data = json.dumps({"version": version, "fsm_state": fsm_state, "updated_at": updated_at})
                yield f"data: {data}\n\n"
            time.sleep(1.5)

    return Response(stream(), mimetype="text/event-stream")


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5050, debug=True, threaded=True)