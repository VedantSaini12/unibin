"""
mock_data.py
------------
Sample bin data used while Arduino hardware is not yet connected.
Replace this with real data from arduino_client.py when ready.

Single bin with 4 compartments: Water Bottle, Food Waste, Cans, Paper.
"""

from datetime import datetime, timedelta

MOCK_BINS = [
    {
        "id": "BIN-001",
        "name": "UniBin Alpha",
        "location": "Building A — Ground Floor Lobby",
        "status": "online",
        "volume_capacity_litres": 160,
        "last_emptied": (datetime.now() - timedelta(hours=5)).isoformat(),
        "compartments": [
            {"type": "Water Bottle", "icon": "🧴", "fill_level": 0},
            {"type": "Food Waste", "icon": "🍎", "fill_level": 0},
            {"type": "Cans", "icon": "🥫", "fill_level": 0},
            {"type": "Paper", "icon": "📄", "fill_level": 0},
        ],
        "sorting_log": [
            {
                "timestamp": (datetime.now() - timedelta(minutes=6)).isoformat(),
                "item": "Plastic water bottle",
                "compartment": "Water Bottle",
            },
            {
                "timestamp": (datetime.now() - timedelta(minutes=14)).isoformat(),
                "item": "Banana peel",
                "compartment": "Food Waste",
            },
            {
                "timestamp": (datetime.now() - timedelta(minutes=23)).isoformat(),
                "item": "Coke can",
                "compartment": "Cans",
            },
            {
                "timestamp": (datetime.now() - timedelta(minutes=37)).isoformat(),
                "item": "Newspaper",
                "compartment": "Paper",
            },
            {
                "timestamp": (
                    datetime.now() - timedelta(hours=1, minutes=5)
                ).isoformat(),
                "item": "Evian bottle",
                "compartment": "Water Bottle",
            },
            {
                "timestamp": (
                    datetime.now() - timedelta(hours=1, minutes=28)
                ).isoformat(),
                "item": "Apple core",
                "compartment": "Food Waste",
            },
            {
                "timestamp": (
                    datetime.now() - timedelta(hours=1, minutes=50)
                ).isoformat(),
                "item": "Aluminium can",
                "compartment": "Cans",
            },
            {
                "timestamp": (
                    datetime.now() - timedelta(hours=2, minutes=15)
                ).isoformat(),
                "item": "Cardboard box",
                "compartment": "Paper",
            },
        ],
        "emptying_log": [
            {
                "timestamp": (datetime.now() - timedelta(hours=5)).isoformat(),
                "compartment": "All",
            },
            {
                "timestamp": (datetime.now() - timedelta(days=1, hours=3)).isoformat(),
                "compartment": "Food Waste",
            },
            {
                "timestamp": (datetime.now() - timedelta(days=1, hours=10)).isoformat(),
                "compartment": "All",
            },
            {
                "timestamp": (datetime.now() - timedelta(days=2, hours=7)).isoformat(),
                "compartment": "Cans",
            },
        ],
    },
]
