import data_fetcher
import json

print("Starting fetch...")
feeds = data_fetcher.get_target_feeds()

intercity = []

for f in feeds:
    locations = f.get('locations', [])
    states = set([loc.get('subdivision_name') for loc in locations if loc.get('subdivision_name')])
    
    # We want to filter out long-distance intercity. Let's see if this heuristic finds Greyhound/etc
    if len(states) >= 3:
        intercity.append((f.get('provider', 'Unknown'), list(states)))

print(f"\nFound {len(intercity)} potential intercity feeds:")
for provider, states in intercity:
    print(f"- {provider} ({len(states)} states): {states[:5]}")

