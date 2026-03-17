import os
import glob
import zipfile
import pandas as pd
import networkx as nx
import pickle
from tqdm import tqdm


def build_transit_graph():
    data_dir = "data"
    zips = glob.glob(os.path.join(data_dir, "*.zip"))

    G = nx.DiGraph()

    for i, z in enumerate(tqdm(zips, desc="Processing GTFS Zips")):
        feed_id = os.path.basename(z).replace(".zip", "")

        try:
            with zipfile.ZipFile(z) as archive:
                files = archive.namelist()
                if "stops.txt" not in files or "stop_times.txt" not in files:
                    continue

                with archive.open("stops.txt") as f:
                    stops = pd.read_csv(
                        f,
                        dtype=str,
                        usecols=lambda c: (
                            c in ["stop_id", "stop_lat", "stop_lon", "stop_name"]
                        ),
                    )

                # Vectorized node adding
                stops["node_id"] = feed_id + "_" + stops["stop_id"].astype(str)
                for rec in stops.to_dict("records"):
                    try:
                        G.add_node(
                            rec["node_id"],
                            lat=float(rec.get("stop_lat", 0)),
                            lon=float(rec.get("stop_lon", 0)),
                            name=rec.get("stop_name", ""),
                            feed=feed_id,
                        )
                    except:
                        pass

                # Edge adding
                try:
                    with archive.open("stop_times.txt") as f:
                        stop_times = pd.read_csv(f, dtype=str, on_bad_lines="skip")

                        if (
                            "trip_id" not in stop_times.columns
                            or "stop_id" not in stop_times.columns
                        ):
                            continue

                        if "stop_sequence" in stop_times.columns:
                            stop_times["stop_sequence"] = pd.to_numeric(
                                stop_times["stop_sequence"], errors="coerce"
                            )
                            stop_times = stop_times.sort_values(
                                ["trip_id", "stop_sequence"]
                            )

                        stop_times["node_id"] = (
                            feed_id + "_" + stop_times["stop_id"].astype(str)
                        )
                        stop_times["prev_trip"] = stop_times["trip_id"].shift(1)
                        stop_times["prev_node"] = stop_times["node_id"].shift(1)

                        valid_edges = stop_times[
                            stop_times["trip_id"] == stop_times["prev_trip"]
                        ]
                        unique_edges = valid_edges[
                            ["prev_node", "node_id"]
                        ].drop_duplicates()

                        edges_to_add = [
                            (row.prev_node, row.node_id, 1)
                            for row in unique_edges.itertuples()
                        ]
                        G.add_weighted_edges_from(edges_to_add, is_transit=True)
                        print(f"Added {len(edges_to_add)} transit edges for {feed_id}.")
                except Exception as e:
                    pass
        except Exception as e:
            pass

    print(
        f"Graph constructed: {G.number_of_nodes()} nodes, {G.number_of_edges()} edges"
    )
    with open("transit_graph.pkl", "wb") as f:
        pickle.dump(G, f)
    return G


if __name__ == "__main__":
    build_transit_graph()
