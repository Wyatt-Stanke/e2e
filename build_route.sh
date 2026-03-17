#!/bin/bash

# Exit immediately if a command exits with a non-zero status
set -e

# Create venv (if it doesn't exist) and activate it (if not already active)
# (if possible to create venv, otherwise use system Python)
if [ ! -d "venv" ]; then
    python3 -m venv venv || python -m venv venv
fi
if [ -d "venv" ]; then
    source venv/bin/activate
fi
if [ ! -d "venv" ]; then
    echo "Warning: Could not create virtual environment. Using system Python."
fi
pip install -r requirements.txt

python data_fetcher.py
python graph_builder.py
python add_transfers.py
python -u router.py
python itinerary.py
