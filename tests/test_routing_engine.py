import copy
import json
from pathlib import Path

from engine.bgp_bestpath import select_best_paths
from engine.bgp_fsm import advance_bgp_state
from engine.cli_parser import execute_cli
from engine.ospf_spf import compute_spf
from engine.packet_tracer import trace_packet

SEED = json.loads((Path(__file__).resolve().parents[1] / "data" / "topology_seed.json").read_text(encoding="utf-8"))


def test_bgp_fsm_full_lifecycle_and_reset():
    state = "Idle"
    for event in ("manual_start", "tcp_cr_acked", "bgp_open_rx", "keepalive_rx"):
        state = advance_bgp_state(state, event)
    assert state == "Established"
    assert advance_bgp_state(state, "hold_timer_expired") == "Idle"


def test_bgp_bestpath_as_path_and_local_pref_override():
    state = copy.deepcopy(SEED)
    initial = select_best_paths(state["bgp_paths"])["203.0.113.0/24"]
    assert initial["best"]["id"] == "P1"
    assert "Shortest AS_PATH" in initial["reasons"][0]

    execute_cli("bgp P2 local-pref set 200", state)
    updated = select_best_paths(state["bgp_paths"])["203.0.113.0/24"]
    assert updated["best"]["id"] == "P2"
    assert "Highest Local Preference" in updated["reasons"][0]


def test_ospf_spf_failover_on_link_cut():
    state = copy.deepcopy(SEED)
    before = compute_spf(state["nodes"], state["links"], "DIST-N9300-1")["EDGE-ASR1001-1"]
    assert before["cost"] == 35

    execute_cli("link L2 down", state)
    after = compute_spf(state["nodes"], state["links"], "DIST-N9300-1")["EDGE-ASR1001-1"]
    assert after["cost"] > before["cost"]
    assert "CORE-C9500-2" in after["path"]


def test_packet_tracer_acl_and_mtu_df_blackhole():
    state = copy.deepcopy(SEED)
    telnet = trace_packet(
        state["nodes"], state["links"], state["acls"],
        "DIST-N9300-1", "EDGE-ASR1001-1", "10.20.1.10", "203.0.113.50", "tcp", 23,
    )
    assert telnet["delivered"] is False
    assert telnet["stage"] == "ACL"

    execute_cli("link L2 mtu 1400", state)
    blackhole = trace_packet(
        state["nodes"], state["links"], state["acls"],
        "DIST-N9300-1", "EDGE-ASR1001-1", "10.20.1.10", "203.0.113.50", "tcp", 443,
        packet_size=1500, df_bit=True,
    )
    assert blackhole["delivered"] is False
    assert blackhole["stage"] == "MTU"