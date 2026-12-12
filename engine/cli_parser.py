from engine.bgp_bestpath import select_best_paths
from engine.ospf_spf import compute_spf


def execute_cli(command: str, state: dict) -> str:
    tokens = command.strip().split()
    if not tokens:
        return ""
    cmd = " ".join(tokens).lower()

    if cmd == "show ip bgp summary":
        lines = ["Prefix              Next-Hop        AS_PATH         LocPrf Weight Best"]
        best_map = select_best_paths(state["bgp_paths"])
        for prefix, info in best_map.items():
            for p in [info["best"], *info["alternatives"]]:
                mark = "*>" if p["id"] == info["best"]["id"] else "* "
                as_str = " ".join(str(a) for a in p["as_path"])
                lines.append(
                    f"{prefix:<19} {p['next_hop']:<15} {as_str:<15} {p['local_pref']:<6} {p['weight']:<6} {mark}"
                )
        return "\n".join(lines)

    if cmd.startswith("show ip route "):
        router = tokens[3]
        spf = compute_spf(state["nodes"], state["links"], router)
        lines = [f"OSPF RIB for {router}:"]
        for dst, info in spf.items():
            lines.append(f"O  {dst:<15} [110/{info['cost']}] via {' -> '.join(info['path'])} (MTU {info['min_mtu']})")
        return "\n".join(lines)

    if len(tokens) == 5 and tokens[0].lower() == "bgp" and tokens[2].lower() == "local-pref":
        path_id = tokens[1].upper()
        new_lp = int(tokens[3]) if tokens[3].isdigit() else int(tokens[4])
        for p in state["bgp_paths"]:
            if p["id"].upper() == path_id:
                p["local_pref"] = new_lp
                return f"%BGP-5-ADJCHANGE: Updated {path_id} local-preference to {new_lp}"
        return f"% Invalid BGP path id: {path_id}"

    if len(tokens) == 3 and tokens[0].lower() == "link" and tokens[2].lower() in {"up", "down"}:
        link_id = tokens[1].upper()
        new_status = tokens[2].lower()
        for l in state["links"]:
            if l["id"].upper() == link_id:
                l["status"] = new_status
                return f"%LINK-3-UPDOWN: Interface pair {link_id} ({l['a']} <-> {l['b']}) changed state to {new_status}"
        return f"% Invalid link id: {link_id}"

    if len(tokens) == 4 and tokens[0].lower() == "link" and tokens[2].lower() == "mtu":
        link_id = tokens[1].upper()
        new_mtu = int(tokens[3])
        for l in state["links"]:
            if l["id"].upper() == link_id:
                l["mtu"] = new_mtu
                return f"%MTU-5-CHANGE: Link {link_id} MTU set to {new_mtu}"
        return f"% Invalid link id: {link_id}"

    return (
        "Supported commands:\n"
        "  show ip bgp summary\n"
        "  show ip route <ROUTER_ID>\n"
        "  bgp <PATH_ID> local-pref set <VALUE>\n"
        "  link <LINK_ID> <up|down>\n"
        "  link <LINK_ID> mtu <BYTES>"
    )