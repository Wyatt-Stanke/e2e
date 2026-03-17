import os
import requests
from dotenv import load_dotenv
import concurrent.futures
from tqdm import tqdm

load_dotenv()
API_KEY = os.getenv("FIREBASE_API_KEY")


def get_access_token():
    refresh_token = os.getenv("MOBILITYDATABASE_REFRESH_TOKEN")
    url = f"https://securetoken.googleapis.com/v1/token?key={API_KEY}"
    payload = {"grant_type": "refresh_token", "refresh_token": refresh_token}
    resp = requests.post(url, json=payload, timeout=10)
    resp.raise_for_status()
    return resp.json()["id_token"]


def get_target_feeds():
    token = get_access_token()
    headers = {"Authorization": f"Bearer {token}"}
    states = [
        "District of Columbia",
        "Maryland",
        "Delaware",
        "Pennsylvania",
        "New Jersey",
        "New York",
        "Connecticut",
        "Rhode Island",
        "Massachusetts",
    ]
    all_feeds = []
    seen_ids = set()

    for state in states:
        url = "https://api.mobilitydatabase.org/v1/gtfs_feeds"
        params = {
            "country_code": "US",
            "subdivision_name": state,
            "limit": 100,
            "offset": 0,
        }

        while True:
            resp = requests.get(url, headers=headers, params=params, timeout=15)
            resp.raise_for_status()
            data = resp.json()
            if not data:
                break

            for f in data:
                feed_id = f.get("id")
                if feed_id not in seen_ids:
                    seen_ids.add(feed_id)
                    all_feeds.append(f)

            if len(data) < params["limit"]:
                break
            params["offset"] += params["limit"]

    # Filter heuristic
    valid_feeds = []
    for f in all_feeds:
        locations = f.get("locations", [])
        st = set(
            [
                loc.get("subdivision_name")
                for loc in locations
                if loc.get("subdivision_name")
            ]
        )

        provider = f.get("provider", "").lower()
        if len(st) >= 4 or "amtrak" in provider:
            continue

        dataset = f.get("latest_dataset")
        if not dataset or not dataset.get("hosted_url"):
            continue

        valid_feeds.append(f)

    return valid_feeds


def download_feed(feed):
    feed_id = feed["id"]
    url = feed["latest_dataset"]["hosted_url"]
    path = f"data/{feed_id}.zip"

    if os.path.exists(path):
        return

    try:
        r = requests.get(url, timeout=30)
        r.raise_for_status()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f_out:
            f_out.write(r.content)
        # print(f"Downloaded {feed_id}")
    except Exception as e:
        print(f"Failed {feed_id}: {e}")


def main():
    feeds = get_target_feeds()
    print(f"Downloading {len(feeds)} feeds...")
    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as executor:
        list(
            tqdm(
                executor.map(download_feed, feeds),
                total=len(feeds),
                desc="Downloading GTFS Zip feeds",
            )
        )
    print("Done downloading!")


if __name__ == "__main__":
    main()
