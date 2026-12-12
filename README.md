# cisco-iosxe-bgp-evpn-twin

Control-plane digital twin for an enterprise **Cisco Catalyst 9500 / Nexus 9300 / ASR 1001-X** topology built with Python, Flask, SQLite, and Server-Sent Events. Runs locally without Docker or physical routers.

## Architecture

```text
  [EDGE-ASR1001-1 (AS 65100)]     [EDGE-ASR1001-2 (AS 65100)]
          |   \  L2/L4                    /  |   L5/L3
          |    \_____               _____/   |
  [CORE-C9500-1 (Area 0)] == L1 == [CORE-C9500-2 (Area 0)]
      | L6        | L9                 | L7        | L10
  [DIST-N9300-1]  [DIST-N9300-3]   [DIST-N9300-2]  [DIST-N9300-4]
      (Area 10)       (Area 20)        (Area 10)       (Area 20)
```

## Capabilities

- **Topology & Fault Injection (`/topology`)**: Toggle fiber cuts (`up`/`down`) and link MTU (`1500`/`1400` bytes) with persistent SQLite state (`data/twin_state.db`) and live SSE updates (`/events`).
- **BGP Best-Path & FSM (`/bgp`)**: Evaluates Cisco tie-breaking order (`Weight` -> `Local Preference` -> `Locally Originated` -> `AS_PATH` -> `Origin` -> `MED` -> `eBGP vs iBGP` -> `IGP Metric` -> `Router ID`) and steps through `Idle` -> `Connect` -> `Active` -> `OpenSent` -> `OpenConfirm` -> `Established`.
- **OSPF Dijkstra SPF & LSDB (`/ospf`)**: Recomputes shortest paths, path costs, minimum path MTU, and Type-1 (Router) LSAs from any selected node.
- **IOS XE CLI Console (`/cli`)**: Executes inspection and state-changing commands (`show ip bgp summary`, `show ip route <NODE>`, `bgp <PATH_ID> local-pref set <VALUE>`, `link <LINK_ID> <up|down>`, `link <LINK_ID> mtu <BYTES>`).
- **Packet Flow Tracer (`/tracer`)**: Simulates Extended ACL matching, OSPF route lookup, PAT translation on edge exit, and DF-bit MTU blackhole detection.

## Quick Start (PowerShell)

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pytest -v
.\.venv\Scripts\python.exe app.py
```

Open `http://127.0.0.1:5050` in a browser.

## Demo Workflows

1. **Local-Preference Traffic Shift**: Run `bgp P2 local-pref set 200` on `/cli` and confirm `203.0.113.0/24` shifts from `P1` (`EDGE-ASR1001-1`) to `P2` (`EDGE-ASR1001-2`).
2. **Core Uplink Failover**: Cut `L2` on `/topology` and check `/ospf?source=DIST-N9300-1` to observe rerouting through `CORE-C9500-2`.
3. **MTU Blackhole Diagnosis**: Set `L2` MTU to `1400` bytes, then trace a `1500`-byte TCP/443 packet with `DF = 1` on `/tracer` to trigger `ICMP Fragmentation Needed`.