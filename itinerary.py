import pickle
import networkx as nx
import pandas as pd
import zipfile
import os
from datetime import datetime, timedelta

def build_itinerary():
    print("Loading final path...")
    try:
        with open("/workspaces/e2e/final_path.pkl", "rb") as f:
            data = pickle.load(f)
            path = data['path']
            G = data['graph']
    except FileNotFoundError:
        print("Final path not found. Router might still be running.")
        return

    print(f"Path has {len(path)} nodes. Constructing itinerary...")
    
    current_time = datetime(2026, 3, 17, 8, 0, 0) # Start at Tuesday 8:00 AM
    print(f"\nSTART AT: {path[0]} @ {current_time.strftime('%Y-%m-%d %H:%M:%S')}\n")
    
    # Pre-cache stop_times for feeds as we hit them
    feed_cache = {}
    
    def get_trip_between(feed_id, node1, node2, after_time):
        if feed_id not in feed_cache:
            zip_path = f"/workspaces/e2e/data/{feed_id}.zip"
            if not os.path.exists(zip_path):
                return None, timedelta(minutes=5) # Fallback 5 min
                
            try:
                with zipfile.ZipFile(zip_path) as z:
                    with z.open("stop_times.txt") as sz:
                        df = pd.read_csv(sz, dtype=str, on_bad_lines='skip')
                        # only keep stop_id, trip_id, arrival_time, departure_time, stop_sequence
                        df = df[['trip_id', 'stop_id', 'arrival_time', 'departure_time', 'stop_sequence']]
                        
                        df['node_id'] = feed_id + "_" + df['stop_id'].astype(str)
                        df['stop_sequence'] = pd.to_numeric(df['stop_sequence'])
                        
                        # filter out bad times
                        df = df.dropna(subset=['arrival_time', 'departure_time'])
                        # Convert times like "25:30:00" to deltas (or handled manually)
                        
                        def parse_time(t_str):
                            h, m, s = map(int, str(t_str).split(':'))
                            return timedelta(hours=h, minutes=m, seconds=s)
                            
                        df['arr_td'] = df['arrival_time'].apply(try_parse_time)
                        df['dep_td'] = df['departure_time'].apply(try_parse_time)
                        
                        feed_cache[feed_id] = df
            except Exception as e:
                print(e)
                feed_cache[feed_id] = None
                
        df = feed_cache.get(feed_id)
        if df is None:
            return None, timedelta(minutes=5)
            
        # We need a trip going from node1 to node2
        # Actually, it's a sequence of edges, so it might take 10 stops on the same bus!
        # It's better to group transit segments.
        pass

def try_parse_time(t_str):
    try:
        h, m, s = map(int, str(t_str).split(':'))
        return timedelta(hours=h, minutes=m, seconds=s)
    except:
        return timedelta()

if __name__ == "__main__":
    build_itinerary()