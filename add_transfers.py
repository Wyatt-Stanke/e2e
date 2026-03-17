import pickle
import networkx as nx
import numpy as np
from scipy.spatial import cKDTree
from math import radians, cos, sin, asin, sqrt
from tqdm import tqdm

def haversine(lon1, lat1, lon2, lat2):
    lon1, lat1, lon2, lat2 = map(radians, [lon1, lat1, lon2, lat2])
    dlon = lon2 - lon1 
    dlat = lat2 - lat1 
    a = sin(dlat/2)**2 + cos(lat1) * cos(lat2) * sin(dlon/2)**2
    c = 2 * asin(sqrt(a)) 
    r = 6371 # Radius of earth in kilometers
    return c * r

def add_walk_transfers():
    print("Loading graph...")
    with open('/workspaces/e2e/transit_graph.pkl', 'rb') as f:
        G = pickle.load(f)
        
    nodes = list(G.nodes(data=True))
    node_ids = [n[0] for n in nodes]
    
    # Extract coordinates
    coords = []
    valid_indices = []
    
    for i, n in enumerate(tqdm(nodes, desc="Extracting coordinates")):
        lat, lon = n[1].get('lat', 0), n[1].get('lon', 0)
        # Check validity loosely (NEC is roughly lat 38-43, lon -78 to -70)
        if 35 <= lat <= 45 and -80 <= lon <= -68:
            coords.append([lat, lon])
            valid_indices.append(i)
            
    print(f"Valid coordinates: {len(coords)} out of {len(nodes)}")
    
    # Convert lat/lon to radians for 3D KDTree or use approximate degrees
    # One degree of lat is ~111km. One degree of lon at lat 40 is ~85km
    # We want ~500 meters, which is ~0.005 degrees
    
    coords = np.array(coords)
    tree = cKDTree(coords)
    
    # Search for pairs within 0.005 degrees (~500m)
    print("Building KD-Tree and querying transfers...")
    pairs = tree.query_pairs(0.005)
    
    transfer_edges = 0
    for i, j in tqdm(pairs, desc="Calculating and adding transfer edges"):
        u = node_ids[valid_indices[i]]
        v = node_ids[valid_indices[j]]
        u_feed = nodes[valid_indices[i]][1].get('feed')
        v_feed = nodes[valid_indices[j]][1].get('feed')
        
        # Only add transfers between different feeds to save memory, or if they are just nearby
        # Optional: add all nearby nodes as walkable
        if u_feed != v_feed:
            lat1, lon1 = coords[i]
            lat2, lon2 = coords[j]
            dist_km = haversine(lon1, lat1, lon2, lat2)
            if dist_km <= 0.5: # strictly 500m
                G.add_edge(u, v, weight=dist_km * 10, is_transfer=True) # small penalty for walking 
                G.add_edge(v, u, weight=dist_km * 10, is_transfer=True)
                transfer_edges += 2
                
    print(f"Added {transfer_edges} transfer edges.")
    print("Saving graph with transfers...")
    with open('/workspaces/e2e/transit_graph_transfers.pkl', 'wb') as f:
        pickle.dump(G, f)

if __name__ == "__main__":
    add_walk_transfers()
