import ipaddress
from engine.ospf_spf import compute_spf


def evaluate_acl(acls: list[dict], protocol: str, src_ip: str, dst_ip: str, dst_port: int | None) -> dict:
    src = ipaddress.IPv4Address(src_ip)
    dst = ipaddress.IPv4Address(dst_ip)
    for rule in sorted(acls, key=lambda r: int(r["seq"])):
        proto_ok = rule["protocol"] in ("any", protocol.lower())
        src_ok = src in ipaddress.IPv4Network(rule["src_cidr"], strict=False)
        dst_ok = dst in ipaddress.IPv4Network(rule["dst_cidr"], strict=False)
        port_ok = rule["dst_port"] is None or rule["dst_port"] == dst_port
        if proto_ok and src_ok and dst_ok and port_ok:
            return rule
    return {"seq": 9999, "action": "deny", "remark": "Implicit deny any any"}


def trace_packet(
    nodes: list[dict],
    links: list[dict],
    acls: list[dict],
    src_node: str,
    dst_node: str,
    src_ip: str,
    dst_ip: str,
    protocol: str = "tcp",
    dst_port: int | None = 443,
    packet_size: int = 1500,
    df_bit: bool = True,
) -> dict:
    acl_hit = evaluate_acl(acls, protocol, src_ip, dst_ip, dst_port)
    if acl_hit["action"] == "deny":
        return {"delivered": False, "stage": "ACL", "detail": f"Dropped by seq {acl_hit['seq']}: {acl_hit['remark']}"}

    spf = compute_spf(nodes, links, src_node)
    if dst_node not in spf:
        return {"delivered": False, "stage": "RIB", "detail": f"No OSPF route from {src_node} to {dst_node}"}

    route = spf[dst_node]
    if df_bit and packet_size > route["min_mtu"]:
        return {
            "delivered": False,
            "stage": "MTU",
            "path": route["path"],
            "detail": f"ICMP Fragmentation Needed (packet={packet_size}B > path MTU={route['min_mtu']}B, DF=1)",
        }

    return {
        "delivered": True,
        "stage": "FORWARDED",
        "path": route["path"],
        "cost": route["cost"],
        "min_mtu": route["min_mtu"],
        "nat": f"PAT {src_ip} -> 198.51.100.2" if dst_node.startswith("EDGE-") else "No NAT",
        "detail": f"Permitted by seq {acl_hit['seq']} ({acl_hit['remark']})",
    }