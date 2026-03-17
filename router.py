import pickle
import networkx as nx
import osmnx as ox
import numpy as np
import heapq
import time
from math import radians, cos, sin, asin, sqrt
from tqdm import tqdm

ox.settings.log_console = False
ox.settings.use_cache = True
ox.settings.overpass_endpoint = "http://localhost:12345/api/interpreter"


def haversine(lon1, lat1, lon2, lat2):
    lon1, lat1, lon2, lat2 = map(radians, [lon1, lat1, lon2, lat2])
    dlon = lon2 - lon1
    dlat = lat2 - lat1
    a = sin(dlat / 2) ** 2 + cos(lat1) * cos(lat2) * sin(dlon / 2) ** 2
    c = 2 * asin(sqrt(a))
    r = 6371  # Radius of earth in kilometers
    return c * r


cache_penalties = {}


def evaluate_edge_locality(lat1, lon1, lat2, lon2):
    key = (round(lat1, 5), round(lon1, 5), round(lat2, 5), round(lon2, 5))
    if key in cache_penalties:
        return cache_penalties[key]

    dist_km = haversine(lon1, lat1, lon2, lat2)
    if dist_km < 0.2:
        return dist_km * 10  # short local hop

    # Midpoint
    mlat = (lat1 + lat2) / 2
    mlon = (lon1 + lon2) / 2
    radius = max(800, dist_km * 1000 * 1.5)

    # Cap radius to avoid server timeouts on extremely long direct jumps
    if radius > 15000:
        return (
            dist_km * 100000
        )  # Super penalty for unrealistically long transit edges (likely intercity)

    try:
        G_osmnx = ox.graph_from_point(
            (mlat, mlon), dist=radius, network_type="drive", simplify=True
        )
        orig = ox.distance.nearest_nodes(G_osmnx, X=lon1, Y=lat1)
        dest = ox.distance.nearest_nodes(G_osmnx, X=lon2, Y=lat2)

        path = nx.shortest_path(G_osmnx, orig, dest, weight="length")

        total_penalty = 0
        for u, v in zip(path[:-1], path[1:]):
            edge_data = G_osmnx.get_edge_data(u, v)[0]
            length = edge_data.get("length", 10)
            hw = edge_data.get("highway", "")
            lanes = edge_data.get("lanes", "1")

            # Make sure lanes is a number
            if isinstance(lanes, list):
                lanes = lanes[0]
            try:
                lanes_num = int(lanes)
            except:
                lanes_num = 2

            penalty = 1
            if "motorway" in hw:
                penalty += 10000
            elif "trunk" in hw:
                penalty += 5000
            elif "primary" in hw:
                penalty += 100

            penalty += lanes_num * 10

            total_penalty += length * penalty

        cache_penalties[key] = total_penalty
        return total_penalty
    except Exception as e:
        # Fallback if osmnx fails (e.g. no nodes)
        penalty = dist_km * 5000
        cache_penalties[key] = penalty
        return penalty


def active_set_dijkstra():
    print("Loading transit graph...")
    with open("transit_graph_transfers.pkl", "rb") as f:
        G = pickle.load(f)

    # Clean up any nodes without coords
    nodes_to_remove = [
        n
        for n, d in G.nodes(data=True)
        if "lat" not in d or "lon" not in d or (isinstance(n, float) and n != n)
    ]

    # Using subgraph is safer than in-place removal when nan is involved
    valid_nodes = [
        n
        for n in G.nodes
        if n not in nodes_to_remove and not (isinstance(n, float) and n != n)
    ]
    G = G.subgraph(valid_nodes).copy()

    print("Finding closest nodes to Union Station (DC) and South Station (Boston)...")
    # Washington Union Station: 38.897, -77.006
    # Boston South Station: 42.352, -71.055

    def find_nearest(G, target_lat, target_lon):
        min_dist = float("inf")
        closest = None
        for n, d in G.nodes(data=True):
            if "lon" not in d or "lat" not in d:
                continue
            dist = haversine(target_lon, target_lat, d["lon"], d["lat"])
            if dist < min_dist:
                min_dist = dist
                closest = n
        return closest

    start_node = find_nearest(G, 38.897, -77.006)
    end_node = find_nearest(G, 42.352, -71.055)

    print(f"Start: {start_node} ({G.nodes[start_node]['name']})")
    print(f"End: {end_node} ({G.nodes[end_node]['name']})")

    # Initialize basic distances
    for u, v, d in tqdm(
        G.edges(data=True), desc="Initializing base geographic distances"
    ):
        if "evaluated_weight" not in d:
            n1 = G.nodes[u]
            n2 = G.nodes[v]
            h_dist = haversine(n1["lon"], n1["lat"], n2["lon"], n2["lat"])
            # Initial weight is just distance (to aggressively find paths)
            d["evaluated_weight"] = h_dist
            d["is_evaluated"] = False

    iteration = 1
    best_path = None

    while True:
        print(f"\n--- Iteration {iteration} ---")
        try:
            path = nx.shortest_path(
                G, source=start_node, target=end_node, weight="evaluated_weight"
            )
        except nx.NetworkXNoPath:
            print("No path found!")
            break

        unassessed_edges = []
        for i in range(len(path) - 1):
            u, v = path[i], path[i + 1]
            if not G[u][v].get("is_evaluated", False) and not G[u][v].get(
                "is_transfer", False
            ):
                unassessed_edges.append((u, v))

        if not unassessed_edges:
            print("Found a stable path bounded by our locality constraints!")
            best_path = path
            break

        print(
            f"Path has {len(path)} nodes. Evaluating {len(unassessed_edges)} unassessed edges..."
        )

        for u, v in tqdm(unassessed_edges, desc="Evaluating unassessed edges"):
            n1, n2 = G.nodes[u], G.nodes[v]
            penalty = evaluate_edge_locality(n1["lat"], n1["lon"], n2["lat"], n2["lon"])
            G[u][v]["evaluated_weight"] = penalty
            G[u][v]["is_evaluated"] = True

        iteration += 1
        if iteration > 20:  # fail safe
            print("Max iterations reached. Bailing out.")
            best_path = path
            break

    total_dist_km = 0
    if best_path:
        print("\n=== FINAL SILLY LOCAL ROUTE ===")
        for i in range(len(best_path) - 1):
            u, v = best_path[i], best_path[i + 1]
            n1, n2 = G.nodes[u], G.nodes[v]
            d = haversine(n1["lon"], n1["lat"], n2["lon"], n2["lat"])
            total_dist_km += d
            is_tx = G[u][v].get("is_transfer", False)
            if is_tx:
                print(f"- WALK {d * 3280.84:.0f}ft to {n2['name']} ({n2['feed']})")
            else:
                print(f"- RIDE {d * 0.621371:.2f}mi to {n2['name']} ({n2['feed']})")

        print(f"\nTotal physical distance sequence bounded: ~{total_dist_km:.2f} km")
        print(f"Final Path nodes saved to final_path.pkl")
        with open("final_path.pkl", "wb") as f:
            pickle.dump({"path": best_path, "graph": G.subgraph(best_path)}, f)


if __name__ == "__main__":
    active_set_dijkstra()
