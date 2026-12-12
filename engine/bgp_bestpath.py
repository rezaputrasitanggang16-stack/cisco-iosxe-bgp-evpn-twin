import ipaddress

ORIGIN_RANK = {"igp": 0, "egp": 1, "incomplete": 2}
SESSION_RANK = {"ebgp": 0, "ibgp": 1}


def _path_sort_key(path: dict) -> tuple:
    return (
        -int(path.get("weight", 0)),
        -int(path.get("local_pref", 100)),
        0 if path.get("locally_originated", False) else 1,
        len(path.get("as_path", [])),
        ORIGIN_RANK.get(path.get("origin", "incomplete"), 2),
        int(path.get("med", 0)),
        SESSION_RANK.get(path.get("session_type", "ibgp"), 1),
        int(path.get("igp_metric", 9999)),
        int(ipaddress.IPv4Address(path.get("router_id", "255.255.255.255"))),
    )


def _tie_break_reason(winner: dict, runner_up: dict) -> str:
    checks = [
        ("Highest Weight", int(winner["weight"]), int(runner_up["weight"])),
        ("Highest Local Preference", int(winner["local_pref"]), int(runner_up["local_pref"])),
        ("Locally Originated", int(winner["locally_originated"]), int(runner_up["locally_originated"])),
        ("Shortest AS_PATH", len(winner["as_path"]), len(runner_up["as_path"])),
        ("Lowest Origin Code", ORIGIN_RANK[winner["origin"]], ORIGIN_RANK[runner_up["origin"]]),
        ("Lowest MED", int(winner["med"]), int(runner_up["med"])),
        ("eBGP over iBGP", SESSION_RANK[winner["session_type"]], SESSION_RANK[runner_up["session_type"]]),
        ("Lowest IGP Metric", int(winner["igp_metric"]), int(runner_up["igp_metric"])),
        ("Lowest Router ID", winner["router_id"], runner_up["router_id"]),
    ]
    for label, w_val, r_val in checks:
        if w_val != r_val:
            return f"{label} ({w_val} vs {r_val})"
    return "Identical attributes"


def select_best_paths(paths: list[dict]) -> dict[str, dict]:
    grouped: dict[str, list[dict]] = {}
    for p in paths:
        grouped.setdefault(p["prefix"], []).append(p)

    results: dict[str, dict] = {}
    for prefix, candidates in grouped.items():
        ordered = sorted(candidates, key=_path_sort_key)
        winner = ordered[0]
        reasons = [_tie_break_reason(winner, other) for other in ordered[1:]]
        results[prefix] = {
            "prefix": prefix,
            "best": winner,
            "alternatives": ordered[1:],
            "reasons": reasons or ["Single available path"],
        }
    return results