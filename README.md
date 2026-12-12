# cisco-iosxe-bgp-evpn-twin

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/Flask-3.1.3-000000?logo=flask&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-Persistent_State-003B57?logo=sqlite&logoColor=white)
![Pytest](https://img.shields.io/badge/pytest-4_passed-22C55E?logo=pytest&logoColor=white)

Control-plane digital twin for an enterprise **Cisco Catalyst 9500 / Nexus 9300 / ASR 1001-X** topology built with Python, Flask, SQLite, and Server-Sent Events (SSE). All six operational modules render simultaneously in a full-width `100vw x 100vh` (3 columns x 2 rows) NOC wall without requiring Docker, GNS3, EVE-NG, or physical routers.

## Unified Widescreen NOC Dashboard

![Unified Widescreen NOC Dashboard](noc-widescreen-dashboard.png)

## Topology & Addressing Seed

The initial network state in `data/topology_seed.json` models **AS 65100** across 8 Cisco devices and 11 point-to-point links (`L1`–`L11`) with configurable OSPF costs and link MTUs:

```text
   [EDGE-ASR1001-1 | 10.255.0.21]       [EDGE-ASR1001-2 | 10.255.0.22]
        |  \   L2 (20) / L4 (40)             /  |   L5 (40) / L3 (20)
        |   \_______                 _______/   |
   [CORE-C9500-1 | Area 0] == L1 (10) == [CORE-C9500-2 | Area 0]
      | L6 (15)       | L9 (15)             | L7 (15)       | L10 (15)
   [DIST-N9300-1]  [DIST-N9300-3]        [DIST-N9300-2]  [DIST-N9300-4]
     (Area 10)       (Area 20)             (Area 10)       (Area 20)
```

## Dashboard Panels

| Panel | Backing Module | Control-Plane Behavior |
|---|---|---|
| **1. Topology & Link Fault Injection** | `data/topology_seed.json`, `/api/link/<id>` | Lists all 8 nodes and 11 links with one-click fiber cuts (`up`/`down`) and link MTU toggles (`1500` B / `1400` B). |
| **2. BGP Best-Path & Session FSM** | `engine/bgp_bestpath.py`, `engine/bgp_fsm.py` | Evaluates Cisco tie-breaking order (`Weight` -> `Local Preference` -> `Locally Originated` -> `AS_PATH` -> `Origin` -> `MED` -> `eBGP vs iBGP` -> `IGP Metric` -> `Router ID`) and transitions FSM states from `Idle` to `Established`. |
| **3. OSPF Dijkstra SPF & LSDB** | `engine/ospf_spf.py` | Computes shortest paths, total cost, and minimum path MTU from any selected root router alongside `Type-1 (Router)` LSAs. |
| **4. IOS XE CLI Console** | `engine/cli_parser.py` | Parses inspection and mutation commands (`show ip bgp summary`, `show ip route <NODE>`, `bgp <PATH_ID> local-pref set <VALUE>`, `link <LINK_ID> <up\|down>`, `link <LINK_ID> mtu <BYTES>`). |
| **5. Packet Flow, ACL & MTU Tracer** | `engine/packet_tracer.py` | Walks packets hop-by-hop across Extended ACL evaluation, OSPF route lookup, edge PAT translation, and DF-bit MTU blackhole checks. |
| **6. Control-Plane Event Log** | `app.py` (`data/twin_state.db`) | Persists state snapshots and timestamped UTC audit entries across browser refreshes and server restarts. |

## Repository Structure

```text
cisco-iosxe-bgp-evpn-twin/
├── app.py                              # Flask server (127.0.0.1:5050), SQLite state & SSE (/events)
├── data/
│   └── topology_seed.json              # 8 Cisco nodes, 11 links, BGP paths P1/P2, Extended ACLs
├── docs/
│   └── images/
│       └── noc-widescreen-dashboard.png
├── engine/
│   ├── bgp_bestpath.py                 # Cisco BGP best-path selection and tie-break explanation
│   ├── bgp_fsm.py                      # BGP session state machine
│   ├── cli_parser.py                   # Interactive IOS XE CLI interpreter
│   ├── ospf_spf.py                     # Dijkstra SPF calculation and Type-1 LSDB generator
│   └── packet_tracer.py                # ACL, RIB, PAT, and DF-bit MTU path validation
├── templates/
│   └── dashboard.html                  # Full-width 3x2 unified NOC wall with live SSE reload
├── tests/
│   └── test_routing_engine.py          # Automated pytest suite (4 tests)
├── requirements.txt
└── README.md
```

## Quick Start (PowerShell)

```powershell
git clone [https://github.com/rezaputrasitanggang16-stack/cisco-iosxe-bgp-evpn-twin.git](https://github.com/rezaputrasitanggang16-stack/cisco-iosxe-bgp-evpn-twin.git)
cd cisco-iosxe-bgp-evpn-twin

py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pytest -v
.\.venv\Scripts\python.exe app.py
```

Open `http://127.0.0.1:5050` in a browser. The SQLite database (`data/twin_state.db`) is created automatically on startup.

## Verification Scenarios

1. **BGP Local-Preference Shift:** Execute `bgp P2 local-pref set 200` in the CLI panel (or update `LP` in the BGP panel) to shift `203.0.113.0/24` from `P1` (`EDGE-ASR1001-1`, shorter `AS_PATH` 2 vs 3) to `P2` (`EDGE-ASR1001-2`, higher `Local Preference` 200 vs 100).
2. **OSPF Backbone Reroute:** Cut link `L2` (`link L2 down`) and inspect the SPF panel rooted at `DIST-N9300-1` to confirm automatic rerouting via `CORE-C9500-2` above the baseline cost of `35`.
3. **ACL Drop & DF-Bit MTU Blackhole:** Trace TCP port `23` to hit the sequence `10` ACL deny rule, then set `L2` MTU to `1400` B and trace a `1500`-byte TCP/`443` packet with `DF = 1` to observe `ICMP Fragmentation Needed`.
