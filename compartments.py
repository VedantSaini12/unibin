"""
compartments.py
---------------
Dynamically fetches compartment names from the UniBin UI data source
(mock_data / arduino_client) and auto-generates CLIP text prompts for each.

Nothing is hardcoded — if a user renames a compartment in the dashboard,
the classifier picks it up on next init or reload.

The Streamlit UI saves compartment edits to .compartment_overrides.json.
This module reads that file and applies overrides on top of the base
bin data so the classifier always uses the latest names.

Usage:
    from compartments import fetch_compartments
    bins = fetch_compartments()
    # bins = {
    #     0: {"name": "Paper", "icon": "📄", "prompts": ["a photo of ...", ...]},
    #     1: {"name": "Food Waste", "icon": "🍎", "prompts": [...]},
    #     ...
    # }
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

# ── Make the ui/ package importable ─────────────────────────────────────────
_UI_DIR = str(Path(__file__).resolve().parent / "ui")
if _UI_DIR not in sys.path:
    sys.path.insert(0, _UI_DIR)


# ── Known prompt expansions ─────────────────────────────────────────────────
# For common compartment names we have curated prompt lists that work well
# with CLIP.  For anything unknown we fall back to auto-generated templates.

_KNOWN_PROMPTS: dict[str, list[str]] = {
    "water bottle": [
        "a photo of a plastic water bottle",
        "a photo of an empty water bottle",
        "a photo of a crushed water bottle",
        "a photo of a disposable water bottle",
        "a photo of a plastic drink bottle",
        "a photo of a reusable water bottle",
        "a photo of a water bottle in a bin",
        "a photo of a plastic Evian bottle",
        "a photo of a plastic Volvic bottle",
        "a photo of a squashed plastic bottle",
        "a photo of a clear plastic bottle",
        "a photo of a water bottle with a cap",
        "a photo of a small plastic water bottle",
        "a photo of a large plastic water bottle",
        "a photo of a plastic sports drink bottle",
        "a photo of a plastic bottle label",
        "a photo of a discarded water bottle",
    ],
    "cans": [
        "a photo of an aluminium can",
        "a photo of a soda can",
        "a photo of a crushed aluminium can",
        "a photo of a tin can",
        "a photo of a beer can",
        "a photo of an energy drink can",
        "a photo of a Coke can",
        "a photo of a Pepsi can",
        "a photo of a metal food can",
        "a photo of a spray can",
        "a photo of an aerosol can",
        "a photo of a metal drink can",
        "a photo of a metal can in a bin",
        "a photo of a crushed soda can",
        "a photo of an empty tin can",
        "a photo of a soup can",
        "a photo of a baked beans can",
        "a photo of a metal can with a ring pull",
    ],
    "paper": [
        "a photo of a cardboard box",
        "a photo of a piece of cardboard",
        "a photo of cardboard packaging",
        "a photo of a newspaper",
        "a photo of a sheet of paper",
        "a photo of a paper bag",
        "a photo of a magazine",
        "a photo of a paper envelope",
        "a photo of a paper cup",
        "a photo of a pizza box",
        "a photo of a cereal box",
        "a photo of wrapping paper",
        "a photo of a paper towel roll",
        "a photo of junk mail",
        "a photo of an egg carton made of cardboard",
        "a photo of a greeting card",
        "a photo of printed notes",
        "a photo of sticky notes",
        "a photo of a paper receipt",
    ],
    "paper/card": [
        "a photo of a cardboard box",
        "a photo of a piece of cardboard",
        "a photo of cardboard packaging",
        "a photo of a newspaper",
        "a photo of a sheet of paper",
        "a photo of a paper bag",
        "a photo of a magazine",
        "a photo of a paper envelope",
        "a photo of a paper cup",
        "a photo of a pizza box",
        "a photo of a cereal box",
        "a photo of wrapping paper",
        "a photo of a paper towel roll",
        "a photo of junk mail",
        "a photo of an egg carton made of cardboard",
        "a photo of a greeting card",
        "a photo of printed notes",
        "a photo of sticky notes",
        "a photo of a paper receipt",
        "a photo of a cardboard tube",
        "a photo of a tissue box",
        "a photo of a birthday card",
        "a photo of a paper plate",
    ],
    "food waste": [
        "a photo of food waste",
        "a photo of a banana peel",
        "a photo of an apple core",
        "a photo of leftover food on a plate",
        "a photo of vegetable scraps",
        "a photo of rotten fruit",
        "a photo of food scraps",
        "a photo of coffee grounds",
        "a photo of a tea bag",
        "a photo of egg shells",
        "a photo of bread crusts",
        "a photo of fruit peel",
        "a photo of wilted lettuce",
        "a photo of used napkin with food",
        "a photo of organic compost material",
        "a photo of a half-eaten sandwich",
        "a photo of leftover rice",
        "a photo of vegetable peelings",
    ],
    "organic/food waste": [
        "a photo of food waste",
        "a photo of a banana peel",
        "a photo of an apple core",
        "a photo of leftover food on a plate",
        "a photo of vegetable scraps",
        "a photo of rotten fruit",
        "a photo of food scraps",
        "a photo of coffee grounds",
        "a photo of a tea bag",
        "a photo of egg shells",
        "a photo of bread crusts",
        "a photo of fruit peel",
        "a photo of wilted lettuce",
        "a photo of organic compost material",
        "a photo of a half-eaten sandwich",
        "a photo of leftover rice",
        "a photo of vegetable peelings",
        "a photo of compost material",
        "a photo of garden waste",
        "a photo of dead leaves",
        "a photo of organic waste in a bin",
    ],
    "organic/food": [
        "a photo of food waste",
        "a photo of a banana peel",
        "a photo of an apple core",
        "a photo of vegetable scraps",
        "a photo of rotten fruit",
        "a photo of food scraps",
        "a photo of coffee grounds",
        "a photo of egg shells",
        "a photo of bread crusts",
        "a photo of fruit peel",
        "a photo of organic compost material",
        "a photo of a half-eaten sandwich",
        "a photo of vegetable peelings",
        "a photo of garden waste",
        "a photo of organic waste",
    ],
    "food": [
        "a photo of food waste",
        "a photo of a banana peel",
        "a photo of an apple core",
        "a photo of leftover food",
        "a photo of vegetable scraps",
        "a photo of rotten fruit",
        "a photo of food scraps",
        "a photo of coffee grounds",
        "a photo of egg shells",
        "a photo of bread crusts",
        "a photo of fruit peel",
        "a photo of a half-eaten sandwich",
    ],
    "organic": [
        "a photo of food waste",
        "a photo of a banana peel",
        "a photo of an apple core",
        "a photo of vegetable scraps",
        "a photo of compost material",
        "a photo of food scraps",
        "a photo of egg shells",
        "a photo of fruit peel",
        "a photo of wilted lettuce",
        "a photo of organic waste",
        "a photo of coffee grounds",
        "a photo of a tea bag",
    ],
    "general waste": [
        "a photo of a glass bottle",
        "a photo of a glass jar",
        "a photo of a wine bottle",
        "a photo of a beer bottle",
        "a photo of broken glass",
        "a photo of a glass container",
        "a photo of a crisp packet",
        "a photo of a chip bag",
        "a photo of a sweet wrapper",
        "a photo of a candy wrapper",
        "a photo of a used tissue",
        "a photo of a cigarette butt",
        "a photo of a dirty nappy",
        "a photo of a broken pen",
        "a photo of a broken ceramic mug",
        "a photo of polystyrene foam packaging",
        "a photo of a rubber band",
        "a photo of cling film",
        "a photo of a disposable lighter",
        "a photo of general rubbish",
        "a photo of non-recyclable waste",
    ],
    "general": [
        "a photo of general waste",
        "a photo of a crisp packet",
        "a photo of a sweet wrapper",
        "a photo of a used tissue",
        "a photo of a broken pen",
        "a photo of non-recyclable waste",
        "a photo of polystyrene foam",
        "a photo of a glass bottle",
        "a photo of broken glass",
        "a photo of general rubbish",
        "a photo of a cigarette butt",
        "a photo of cling film",
    ],
    "plastic": [
        "a photo of a plastic bottle",
        "a photo of an aluminum can",
        "a photo of a tin can",
        "a photo of a plastic container",
        "a photo of a metal food can",
        "a photo of a plastic bag",
        "a photo of plastic packaging",
        "a photo of a soda can",
        "a photo of a plastic cup",
        "a photo of a plastic food tray",
        "a photo of a spray can",
        "a photo of an aerosol can",
        "a photo of a plastic milk jug",
        "a photo of a plastic detergent bottle",
        "a photo of a crushed aluminum can",
        "a photo of a foil tray",
        "a photo of a plastic takeaway container",
        "a photo of a metal lid",
        "a photo of a yoghurt pot",
        "a photo of a plastic wrapper",
        "a photo of a sandwich wrapper made of plastic",
    ],
    "recyclable": [
        "a photo of a plastic bottle",
        "a photo of an aluminum can",
        "a photo of a tin can",
        "a photo of a plastic container",
        "a photo of a soda can",
        "a photo of a plastic cup",
        "a photo of plastic packaging",
        "a photo of a foil tray",
        "a photo of a plastic milk jug",
        "a photo of a crushed aluminum can",
        "a photo of a metal food can",
        "a photo of a yoghurt pot",
    ],
    "glass": [
        "a photo of a glass bottle",
        "a photo of a glass jar",
        "a photo of a wine bottle made of glass",
        "a photo of a beer bottle made of glass",
        "a photo of a glass container",
        "a photo of a broken glass bottle",
        "a photo of a glass sauce jar",
        "a photo of a glass juice bottle",
        "a photo of a glass perfume bottle",
        "a photo of a glass mason jar",
        "a photo of a glass vinegar bottle",
        "a photo of a glass olive oil bottle",
        "a photo of a glass jam jar",
        "a photo of a glass milk bottle",
    ],
    "metal": [
        "a photo of an aluminum can",
        "a photo of a tin can",
        "a photo of a metal food can",
        "a photo of a soda can",
        "a photo of a spray can",
        "a photo of an aerosol can",
        "a photo of a crushed aluminum can",
        "a photo of a foil tray",
        "a photo of a metal lid",
        "a photo of scrap metal",
        "a photo of a metal bottle cap",
    ],
    "compost": [
        "a photo of compost material",
        "a photo of food scraps for composting",
        "a photo of a banana peel",
        "a photo of vegetable peelings",
        "a photo of coffee grounds",
        "a photo of egg shells",
        "a photo of dead leaves",
        "a photo of garden waste",
        "a photo of fruit peel",
        "a photo of organic waste",
    ],
    "electronics": [
        "a photo of a broken phone",
        "a photo of an old battery",
        "a photo of a USB cable",
        "a photo of a circuit board",
        "a photo of electronic waste",
        "a photo of a broken charger",
        "a photo of a dead battery",
        "a photo of a computer mouse",
        "a photo of headphones",
        "a photo of a broken remote control",
    ],
    "textiles": [
        "a photo of old clothes",
        "a photo of a torn shirt",
        "a photo of a rag",
        "a photo of fabric scraps",
        "a photo of an old towel",
        "a photo of a worn out sock",
        "a photo of a piece of cloth",
        "a photo of textile waste",
    ],
    "hazardous": [
        "a photo of a paint can",
        "a photo of a chemical bottle",
        "a photo of a battery",
        "a photo of a light bulb",
        "a photo of a fluorescent tube",
        "a photo of motor oil",
        "a photo of a spray paint can",
        "a photo of hazardous waste",
        "a photo of a medicine bottle",
        "a photo of cleaning chemicals",
    ],
}

# Default icon when the data source doesn't provide one
_DEFAULT_ICONS: dict[str, str] = {
    "water bottle": "\U0001f9f4",
    "cans": "\U0001f96b",
    "paper": "\U0001f4c4",
    "paper/card": "\U0001f4c4",
    "food waste": "\U0001f34e",
    "food": "\U0001f34e",
    "organic": "\U0001f33f",
    "organic/food waste": "\U0001f34e",
    "organic/food": "\U0001f34e",
    "general waste": "\U0001f5d1\ufe0f",
    "general": "\U0001f5d1\ufe0f",
    "plastic": "\u267b\ufe0f",
    "recyclable": "\u267b\ufe0f",
    "glass": "\U0001fad9",
    "metal": "\U0001f9f2",
    "compost": "\U0001fab4",
    "electronics": "\U0001f50c",
    "textiles": "\U0001f455",
    "hazardous": "\u2622\ufe0f",
}


def _generate_prompts(compartment_name: str) -> list[str]:
    """Generate CLIP prompts for a compartment name.

    Checks the curated _KNOWN_PROMPTS dict first (case-insensitive).
    Falls back to auto-generated template prompts for unknown names.
    """
    key = compartment_name.strip().lower()

    # Exact match
    if key in _KNOWN_PROMPTS:
        return list(_KNOWN_PROMPTS[key])

    # Partial match — e.g. "Food & Organic Waste" matches "food"
    for known_key, prompts in _KNOWN_PROMPTS.items():
        if known_key in key or key in known_key:
            return list(prompts)

    # Fallback — generate generic prompts from the name itself
    name = compartment_name.strip()
    return [
        f"a photo of {name.lower()}",
        f"a photo of {name.lower()} waste",
        f"a photo of {name.lower()} rubbish",
        f"a photo of {name.lower()} trash",
        f"a photo of {name.lower()} in a bin",
        f"a photo of {name.lower()} item",
        f"a photo of {name.lower()} material",
        f"a photo of waste that belongs in {name.lower()}",
        f"a photo of an item for the {name.lower()} bin",
        f"a photo of something to put in {name.lower()}",
    ]


def _get_icon(compartment_name: str, data_icon: str | None = None) -> str:
    """Return an icon for the compartment — prefers the one from data."""
    if data_icon:
        return data_icon
    key = compartment_name.strip().lower()
    if key in _DEFAULT_ICONS:
        return _DEFAULT_ICONS[key]
    for known_key, icon in _DEFAULT_ICONS.items():
        if known_key in key or key in known_key:
            return icon
    return "\U0001f5d1\ufe0f"  # 🗑️ fallback


def _extract_compartments_from_bins(bins: list[dict]) -> list[dict]:
    """Extract unique compartment types (preserving order of first appearance)
    from the bin data returned by esp32_client.fetch_all_bins().

    Returns a list of dicts like:
        [{"type": "General Waste", "icon": "🗑️"}, ...]
    """
    seen: set[str] = set()
    compartments: list[dict] = []

    for b in bins:
        for comp in b.get("compartments", []):
            ctype = comp.get("type", "").strip()
            if not ctype:
                continue
            key = ctype.lower()
            if key not in seen:
                seen.add(key)
                compartments.append(
                    {
                        "type": ctype,
                        "icon": comp.get("icon", None),
                    }
                )

    return compartments


# ── Overrides file locations ────────────────────────────────────────────────
# The Streamlit UI writes edits to .compartment_overrides.json in ui/.
# We search several likely locations so the classifier finds it regardless
# of the working directory.
_OVERRIDE_SEARCH_PATHS: list[Path] = [
    Path(__file__).resolve().parent / "ui" / ".compartment_overrides.json",
    Path(__file__).resolve().parent / ".compartment_overrides.json",
    Path.cwd() / "ui" / ".compartment_overrides.json",
    Path.cwd() / ".compartment_overrides.json",
]


def _load_compartment_overrides() -> list[dict] | None:
    """Try to load the overrides JSON written by the Streamlit editor.

    Returns a list of dicts like [{"type": "Cans", "icon": "🥫"}, ...]
    or None if no overrides file is found / readable.
    """
    for p in _OVERRIDE_SEARCH_PATHS:
        try:
            if p.is_file():
                data = json.loads(p.read_text(encoding="utf-8"))
                if isinstance(data, list) and len(data) > 0:
                    return data
        except (json.JSONDecodeError, OSError):
            continue
    return None


def _apply_overrides(raw_compartments: list[dict], overrides: list[dict]) -> list[dict]:
    """Replace compartment type/icon with values from the overrides list.

    Overrides are positional — override[0] applies to compartment[0], etc.
    """
    result = []
    for i, comp in enumerate(raw_compartments):
        entry = dict(comp)  # shallow copy
        if i < len(overrides):
            ov = overrides[i]
            if ov.get("type"):
                entry["type"] = ov["type"]
            if ov.get("icon"):
                entry["icon"] = ov["icon"]
        result.append(entry)
    return result


def fetch_compartments() -> dict[int, dict]:
    """Fetch compartment definitions from the UI data source.

    Reads the base bin data from arduino_client / esp32_client / mock_data,
    then applies any overrides saved by the Streamlit compartment editor
    (.compartment_overrides.json).  This ensures the classifier always
    uses the latest compartment names even while running.

    Returns a dict keyed by internal bin ID (0, 1, 2, ...):
        {
            0: {"name": "Paper", "icon": "📄", "prompts": [...]},
            1: {"name": "Food Waste", "icon": "🍎", "prompts": [...]},
            ...
        }
    """
    # Import the data source — tries arduino_client first, then
    # esp32_client as fallback, from either ui/ or project root.
    fetch_all_bins = None
    for module_name in (
        "arduino_client",
        "ui.arduino_client",
        "esp32_client",
        "ui.esp32_client",
    ):
        try:
            mod = __import__(module_name, fromlist=["fetch_all_bins"])
            fetch_all_bins = mod.fetch_all_bins
            break
        except ImportError:
            continue

    if fetch_all_bins is None:
        raise RuntimeError(
            "Cannot import arduino_client or esp32_client. Make sure ui/ is accessible."
        )

    bins_data = fetch_all_bins()
    raw_compartments = _extract_compartments_from_bins(bins_data)

    if not raw_compartments:
        raise RuntimeError(
            "No compartments found in bin data. "
            "Check mock_data.py or your Arduino endpoints."
        )

    # ── Apply UI overrides if present ───────────────────────────────────
    overrides = _load_compartment_overrides()
    if overrides is not None:
        raw_compartments = _apply_overrides(raw_compartments, overrides)
        override_names = ", ".join(c.get("type", "?") for c in overrides)
        print(
            f"[compartments] Applied UI overrides: {override_names}",
            file=sys.stderr,
        )

    result: dict[int, dict] = {}
    for idx, comp in enumerate(raw_compartments):
        name = comp["type"]
        result[idx] = {
            "name": name,
            "icon": _get_icon(name, comp.get("icon")),
            "prompts": _generate_prompts(name),
        }

    return result


def get_bin_names(compartments: dict[int, dict]) -> dict[int, str]:
    """Extract {id: name} from a compartments dict."""
    return {k: v["name"] for k, v in compartments.items()}


def get_bin_prompts(compartments: dict[int, dict]) -> dict[int, list[str]]:
    """Extract {id: [prompts]} from a compartments dict."""
    return {k: v["prompts"] for k, v in compartments.items()}


def get_bin_icons(compartments: dict[int, dict]) -> dict[int, str]:
    """Extract {id: icon} from a compartments dict."""
    return {k: v["icon"] for k, v in compartments.items()}


# ── CLI test ────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    compartments = fetch_compartments()
    print(f"Found {len(compartments)} compartment(s):\n")
    for idx, comp in compartments.items():
        print(f"  Bin {idx + 1} = {comp['icon']}  {comp['name']}")
        print(f"         {len(comp['prompts'])} CLIP prompts")
        for p in comp["prompts"][:3]:
            print(f"           - {p}")
        if len(comp["prompts"]) > 3:
            print(f"           ... and {len(comp['prompts']) - 3} more")
        print()
