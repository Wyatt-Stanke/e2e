import osmnx as ox

print("Testing OSMnx point download size...")
G = ox.graph_from_point((38.89, -77.01), dist=500, network_type='drive')
for u, v, data in G.edges(data=True):
    print(data)
    break
