#!/bin/bash
# fetch_osm.sh
# Downloads the US-Northeast PBF data to a local directory for use by the Overpass Docker container.

mkdir -p data/osm
echo "Downloading US Northeast OSM PBF from Geofabrik..."
curl -L -o data/osm/us-northeast-latest.osm.pbf https://download.geofabrik.de/north-america/us-northeast-latest.osm.pbf

echo "Download complete! You can now start the docker-compose services."
