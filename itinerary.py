import pickle
import networkx as nx
import pandas as pd
import zipfile
import os
from math import radians, cos, sin, asin, sqrt

def haversine(lon1, lat1, lon2, lat2):
    lon1, lat1, lon2, lat2 = map(radians, [lon1, lat1, lon2, lat2])
    dlon = lon2 - lon1 
    dlat = lat2 - lat1 
    a = sin(dlat/2)**2 + cos(lat1) * cos(lat2) * sin(dlon/2)**2
    c = 2 * asin(sqrt(a)) 
    r = 6371 # km
    return c * r

def get_operator_name(feed_id):
    zip_path = f"data/{feed_id}.zip"
    if not os.path.exists(zip_path):
        return feed_id
    try:
        with zipfile.ZipFile(zip_path) as z:
            if 'agency.txt' in z.namelist():
                with z.open('agency.txt') as f:
                    agency_df = pd.read_csv(f, dtype=str)
                    if not agency_df.empty and 'agency_name' in agency_df.columns:
                        return agency_df['agency_name'].iloc[0]
    except Exception:
        pass
    return feed_id

global_feed_cache = {}

def get_route_name(feed_id, u_node, v_node):
    zip_path = f"data/{feed_id}.zip"
    if not os.path.exists(zip_path) or feed_id == 'Unknown':
        return "Local Route"
        
    if feed_id not in global_feed_cache:
        try:
            with zipfile.ZipFile(zip_path) as z:
                files = z.namelist()
                if 'stop_times.txt' not in files or 'trips.txt' not in files or 'routes.txt' not in files:
                    global_feed_cache[feed_id] = None
                else:
                    st = pd.read_csv(z.open('stop_times.txt'), dtype=str, on_bad_lines='skip', usecols=lambda c: c in ['trip_id', 'stop_id'])
                    tr = pd.read_csv(z.open('trips.txt'), dtype=str, on_bad_lines='skip', usecols=lambda c: c in ['trip_id', 'route_id'])
                    ro = pd.read_csv(z.open('routes.txt'), dtype=str, on_bad_lines='skip', usecols=lambda c: c in ['route_id', 'route_short_name', 'route_long_name'])
                    global_feed_cache[feed_id] = {'st': st, 'tr': tr, 'ro': ro}
        except Exception:
            global_feed_cache[feed_id] = None
            
    cache = global_feed_cache.get(feed_id)
    if not cache:
        return "Local Route"
        
    st, tr, ro = cache['st'], cache['tr'], cache['ro']
    
    # node_ids were created as feed_id + "_" + stop_id
    u_stop = str(u_node)[len(str(feed_id))+1:]
    v_stop = str(v_node)[len(str(feed_id))+1:]
    
    # Try finding common trips
    u_trips = set(st[st['stop_id'] == u_stop]['trip_id'])
    v_trips = set(st[st['stop_id'] == v_stop]['trip_id'])
    common = list(u_trips.intersection(v_trips))
    
    if not common:
        common = list(u_trips) # Fallback to any trip from the start node if stops don't align
        
    if not common:
        return "Local Route"
        
    trip_id = common[0]
    route_ids = tr[tr['trip_id'] == trip_id]['route_id']
    if route_ids.empty:
        return "Local Route"
        
    route_id = route_ids.iloc[0]
    route_info = ro[ro['route_id'] == route_id]
    if route_info.empty:
        return "Local Route"
        
    r_short = route_info['route_short_name'].iloc[0] if 'route_short_name' in route_info.columns else ""
    r_long = route_info['route_long_name'].iloc[0] if 'route_long_name' in route_info.columns else ""
    
    if pd.isna(r_short): r_short = ""
    if pd.isna(r_long): r_long = ""
    
    if r_short and r_long:
        return f"{r_short} - {r_long}"
    return str(r_short) or str(r_long) or "Local Route"

def build_itinerary():
    print("Loading final path...")
    try:
        with open("final_path.pkl", "rb") as f:
            data = pickle.load(f)
            path = data['path']
            G = data['graph']
    except FileNotFoundError:
        print("Final path not found. Router might still be running.")
        return

    print(f"Path has {len(path)} nodes. Constructing itinerary...\n")
    
    start_node = G.nodes[path[0]]
    print(f"📍 START: {start_node.get('name', path[0])}\n")
    
    segments = []
    current_ride = None
    
    for i in range(len(path)-1):
        u, v = path[i], path[i+1]
        n1, n2 = G.nodes[u], G.nodes[v]
        
        is_tx = G[u][v].get('is_transfer', False)
        dist_km = haversine(n1['lon'], n1['lat'], n2['lon'], n2['lat'])
        
        if is_tx:
            if current_ride:
                segments.append(current_ride)
                current_ride = None
                
            dist_ft = dist_km * 3280.84
            segments.append({
                'type': 'WALK',
                'raw_dist': dist_ft,
                'dest': n2.get('name', v),
                'feed': n2.get('feed', 'Unknown')
            })
        else:
            if current_ride is None:
                current_ride = {
                    'type': 'RIDE',
                    'start_name': n1.get('name', u),
                    'end_name': n2.get('name', v),
                    'feed': n1.get('feed', 'Unknown'),
                    'dist_km': dist_km,
                    'stops': 1,
                    'start_node': u,
                    'end_node': v
                }
            else:
                current_ride['end_name'] = n2.get('name', v)
                current_ride['end_node'] = v
                current_ride['dist_km'] += dist_km
                current_ride['stops'] += 1
                
    if current_ride:
        segments.append(current_ride)

    operator_cache = {}
    
    for seg in segments:
        if seg['type'] == 'WALK':
            feed = seg['feed']
            print(f"- WALK {seg['raw_dist']:,.0f}ft to {seg['dest']} ({feed})")
        elif seg['type'] == 'RIDE':
            feed = seg['feed']
            if feed not in operator_cache:
                operator_cache[feed] = get_operator_name(feed)
            operator = operator_cache[feed]
            
            dist_mi = seg['dist_km'] * 0.621371
            stops = seg.get('stops', 1)
            route_name = get_route_name(feed, seg['start_node'], seg['end_node'])
            
            print(f"- RIDE {dist_mi:,.1f}mi ({stops} stops) from {seg['start_name']} to {seg['end_name']} on {route_name} ({operator})")
            
    print("\n✅ Arrived at destination!")

if __name__ == "__main__":
    build_itinerary()