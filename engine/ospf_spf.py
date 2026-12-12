import heapq


def compute_spf(nodes: list[dict], links: list[dict], source_id: str) -> dict:
    adj: dict[str, list[tuple[str, int, dict]]] = {n["id"]: [] for n in nodes}
    for link in links:
        if link["status"] != "up":
            continue
        adj[link["a"]].append((link["b"], int(link["cost"]), link))
        adj[link["b"]].append((link["a"], int(link["cost"]), link))

    dist: dict[str, int] = {source_id: 0}
    prev: dict[str, tuple[str | None, dict | None]] = {source_id: (None, None)}
    heap: list[tuple[int, str]] = [(0, source_id)]

    while heap:
        cost, u = heapq.heappop(heap)
        if cost > dist.get(u, float("inf")):
            continue
        for v, weight, link in adj.get(u, []):
            cand = cost + weight
            if cand < dist.get(v, float("inf")):
                dist[v] = cand
                prev[v] = (u, link)
                heapq.heappush(heap, (cand, v))

    routes = {}
    for target, total_cost in sorted(dist.items()):
        if target == source_id:
            continue
        path_nodes = []
        path_links = []
        cur: str | None = target
        while cur is not None:
            path_nodes.append(cur)
            parent, via = prev[cur]
            if via is not None:
                path_links.append(via)
            cur = parent
        path_nodes.reverse()
        path_links.reverse()
        routes[target] = {
            "cost": total_cost,
            "path": path_nodes,
            "links": path_links,
            "min_mtu": min(int(l["mtu"]) for l in path_links),
        }
    return routes


def generate_lsdb(nodes: list[dict], links: list[dict]) -> list[dict]:
    lsdb = []
    for n in nodes:
        attached = [
            f"{l['b'] if l['a'] == n['id'] else l['a']}(cost={l['cost']})"
            for l in links
            if l["status"] == "up" and (l["a"] == n["id"] or l["b"] == n["id"])
        ]
        lsdb.append({
            "lsa_type": "Type-1 (Router)",
            "area": n["ospf_area"],
            "adv_router": n["router_id"],
            "node_id": n["id"],
            "links": attached,
        })
    return lsdb