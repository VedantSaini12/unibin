"""
app.py
------
Streamlit dashboard for UniBin — an automatic trash-sorting bin network.
Run with:  streamlit run app.py
"""

import copy
import json
import os
from datetime import datetime, timedelta

import streamlit as st
from arduino_client import (
    fetch_all_bins,
    fetch_bin_data,
    fetch_fill_levels,
    send_command,
)

# ──────────────────────────────────────────────
# Page config
# ──────────────────────────────────────────────
st.set_page_config(
    page_title="UniBin Dashboard",
    page_icon="♻️",
    layout="wide",
)


# ──────────────────────────────────────────────
# Persistence helpers
# ──────────────────────────────────────────────
_CONFIG_PATH = os.path.join(os.path.dirname(__file__), ".compartment_overrides.json")


def _load_overrides() -> dict | None:
    """Load compartment overrides from disk (if any)."""
    try:
        with open(_CONFIG_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return None


def _save_overrides(overrides: list[dict]) -> None:
    """Persist compartment overrides to a small JSON file."""
    with open(_CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(overrides, f, ensure_ascii=False, indent=2)


# ──────────────────────────────────────────────
# Session state initialisation
# ──────────────────────────────────────────────
if "bins_data" not in st.session_state:
    raw = fetch_all_bins()
    st.session_state.bins_data = copy.deepcopy(raw)

    saved = _load_overrides()
    if saved and len(saved) > 0:
        b = st.session_state.bins_data[0]
        for i, comp_override in enumerate(saved):
            if i < len(b["compartments"]):
                b["compartments"][i]["type"] = comp_override["type"]
                b["compartments"][i]["icon"] = comp_override["icon"]

if "last_fill_version" not in st.session_state:
    st.session_state.last_fill_version = -1

if "show_editor" not in st.session_state:
    st.session_state.show_editor = False


# ──────────────────────────────────────────────
# Silent poll — only updates UI when bridge.py
# posts new sensor data (version changes)
# ──────────────────────────────────────────────
@st.fragment(run_every=timedelta(seconds=2))
def _poll_fill_levels():
    data = fetch_fill_levels()
    if data is None:
        return
    version = data.get("_version", 0)
    if version == st.session_state.last_fill_version:
        return  # nothing new, don't touch the UI
    # New data arrived — update everything
    st.session_state.last_fill_version = version
    for b in st.session_state.bins_data:
        for i, comp in enumerate(b.get("compartments", [])):
            comp["fill_level"] = round(data.get(i, 0.0), 1)
    st.rerun()


_poll_fill_levels()


# ──────────────────────────────────────────────
# Styling
# ──────────────────────────────────────────────
def inject_css():
    st.markdown(
        """<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');
html, body, [class*="css"] { font-family: 'Inter', sans-serif; }
.stApp { background: linear-gradient(135deg, #0f0f1a 0%, #1a1a2e 50%, #16213e 100%); }

.dashboard-header { text-align: center; padding: 2rem 0 1rem; }
.dashboard-header h1 {
    font-size: 2.4rem; font-weight: 800;
    background: linear-gradient(135deg, #00d2ff, #3a7bd5, #00d2ff);
    background-size: 200% auto;
    -webkit-background-clip: text; -webkit-text-fill-color: transparent;
    animation: shimmer 3s linear infinite; margin-bottom: 0.2rem;
}
@keyframes shimmer { to { background-position: 200% center; } }
.dashboard-header p { color: #8892b0; font-size: 1rem; margin: 0; }

a.card-link { text-decoration: none; color: inherit; display: block; }

.bin-card {
    background: rgba(255,255,255,0.04); border: 1px solid rgba(255,255,255,0.08);
    border-radius: 18px; padding: 1.6rem;
    transition: all 0.3s cubic-bezier(0.4, 0, 0.2, 1);
    cursor: pointer; position: relative; overflow: hidden;
}
.bin-card::before {
    content: ''; position: absolute; top: 0; left: 0; right: 0; height: 3px;
    background: linear-gradient(90deg, #00d2ff, #3a7bd5); opacity: 0; transition: opacity 0.3s;
}
.bin-card:hover {
    background: rgba(255,255,255,0.07); border-color: rgba(0,210,255,0.25);
    transform: translateY(-4px); box-shadow: 0 12px 40px rgba(0,210,255,0.12);
}
.bin-card:hover::before { opacity: 1; }
.bin-card h3 { color: #e6f1ff; font-weight: 700; font-size: 1.15rem; margin: 0 0 0.25rem; }
.bin-card .location { color: #8892b0; font-size: 0.82rem; margin-bottom: 1rem; }
.bin-card .status-badge {
    display: inline-block; padding: 3px 10px; border-radius: 20px;
    font-size: 0.7rem; font-weight: 600; text-transform: uppercase;
    letter-spacing: 0.5px; margin-bottom: 1rem;
}
.badge-online { background: rgba(0,255,136,0.12); color: #00ff88; border: 1px solid rgba(0,255,136,0.25); }
.badge-offline { background: rgba(255,71,87,0.12); color: #ff4757; border: 1px solid rgba(255,71,87,0.25); }

.compartment-row { display: flex; align-items: center; gap: 0.55rem; margin-bottom: 0.55rem; }
.compartment-icon { font-size: 1.15rem; width: 1.6rem; text-align: center; flex-shrink: 0; }
.compartment-label { color: #a8b2d1; font-size: 0.78rem; width: 5.5rem; flex-shrink: 0; }
.progress-wrap { flex: 1; height: 10px; background: rgba(255,255,255,0.06); border-radius: 6px; overflow: hidden; }
.progress-fill { height: 100%; border-radius: 6px; transition: width 0.6s ease; }
.compartment-pct { color: #8892b0; font-size: 0.75rem; width: 2.5rem; text-align: right; flex-shrink: 0; }

.detail-header { padding: 1.5rem 0 0.5rem; }
.detail-header h1 { color: #e6f1ff; font-weight: 800; font-size: 2rem; margin: 0 0 0.3rem; }
.detail-header p { color: #8892b0; font-size: 0.95rem; margin: 0; }

.detail-card { background: rgba(255,255,255,0.04); border: 1px solid rgba(255,255,255,0.08); border-radius: 18px; padding: 1.5rem; }
.stat-value { font-size: 2rem; font-weight: 800; color: #e6f1ff; line-height: 1; }
.stat-label { font-size: 0.82rem; color: #8892b0; margin-top: 0.25rem; }

.large-progress-wrap { height: 18px; background: rgba(255,255,255,0.06); border-radius: 10px; overflow: hidden; margin-top: 0.5rem; }
.large-progress-fill { height: 100%; border-radius: 10px; transition: width 0.6s ease; }

.log-table { width: 100%; border-collapse: collapse; }
.log-table th { color: #8892b0; font-size: 0.75rem; font-weight: 600; text-transform: uppercase; letter-spacing: 0.5px; padding: 0.6rem 0.8rem; border-bottom: 1px solid rgba(255,255,255,0.08); text-align: left; }
.log-table td { color: #ccd6f6; font-size: 0.85rem; padding: 0.55rem 0.8rem; border-bottom: 1px solid rgba(255,255,255,0.04); }
.log-table tr:last-child td { border-bottom: none; }
.log-table tr:hover td { background: rgba(255,255,255,0.03); }
.log-badge { display: inline-block; padding: 2px 8px; border-radius: 12px; font-size: 0.75rem; font-weight: 600; background: rgba(0,210,255,0.12); color: #00d2ff; border: 1px solid rgba(0,210,255,0.2); }

.action-btn { display: inline-flex; align-items: center; gap: 0.4rem; padding: 0.5rem 1.2rem; border-radius: 12px; font-size: 0.85rem; font-weight: 600; cursor: pointer; transition: all 0.25s ease; text-decoration: none; border: none; }
.btn-primary { background: linear-gradient(135deg, #00d2ff, #3a7bd5); color: #fff; }
.btn-primary:hover { transform: translateY(-2px); box-shadow: 0 6px 20px rgba(0,210,255,0.3); color: #fff; }
.btn-secondary { background: rgba(255,255,255,0.06); border: 1px solid rgba(255,255,255,0.12); color: #ccd6f6; }
.btn-secondary:hover { background: rgba(255,255,255,0.1); border-color: rgba(255,255,255,0.2); transform: translateY(-2px); color: #fff; }
.toolbar { display: flex; justify-content: space-between; align-items: center; margin-bottom: 0.5rem; }

#MainMenu, footer, header { visibility: hidden; }
</style>""",
        unsafe_allow_html=True,
    )


# ──────────────────────────────────────────────
# Icon picker options
# ──────────────────────────────────────────────
ICON_OPTIONS = [
    "🧴",
    "🍎",
    "🥫",
    "📄",
    "🗑️",
    "♻️",
    "🫙",
    "🍌",
    "🥤",
    "🧃",
    "🍶",
    "🪫",
    "🔋",
    "📦",
    "📰",
    "🧻",
    "🥡",
    "🍕",
    "🌿",
    "🍂",
    "🫗",
    "🧊",
    "☕",
    "🫧",
    "💊",
    "🪣",
    "🛢️",
    "🧪",
    "👕",
    "🔌",
    "💡",
    "🎨",
    "🖊️",
    "✏️",
    "📎",
    "🧲",
    "⚙️",
    "🪵",
    "🍞",
    "🥚",
]


# ──────────────────────────────────────────────
# Helpers
# ──────────────────────────────────────────────


def fill_color(pct: int) -> str:
    if pct >= 80:
        return "linear-gradient(90deg, #ff4757, #ff6b81)"
    elif pct >= 50:
        return "linear-gradient(90deg, #ffa502, #ffce54)"
    else:
        return "linear-gradient(90deg, #00d2ff, #3a7bd5)"


def render_compartment_bar(comp: dict, large: bool = False) -> str:
    """Return single-line HTML for a compartment progress bar."""
    pct = comp["fill_level"]
    color = fill_color(pct)
    if large:
        return (
            f'<div style="margin-bottom:1.2rem;">'
            f'<div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:0.4rem;">'
            f'<span style="font-size:1.3rem;">{comp["icon"]}</span>'
            f'<span style="color:#e6f1ff;font-weight:600;font-size:1rem;flex:1;margin-left:0.6rem;">{comp["type"]}</span>'
            f'<span style="color:#e6f1ff;font-weight:700;font-size:1.1rem;">{pct}%</span>'
            f"</div>"
            f'<div class="large-progress-wrap"><div class="large-progress-fill" style="width:{pct}%;background:{color};"></div></div>'
            f"</div>"
        )
    return (
        f'<div class="compartment-row">'
        f'<span class="compartment-icon">{comp["icon"]}</span>'
        f'<span class="compartment-label">{comp["type"]}</span>'
        f'<div class="progress-wrap"><div class="progress-fill" style="width:{pct}%;background:{color};"></div></div>'
        f'<span class="compartment-pct">{pct}%</span>'
        f"</div>"
    )


def render_bin_card(b: dict) -> str:
    """Return single-line HTML for a clickable bin card wrapped in an <a> tag."""
    badge_cls = "badge-online" if b["status"] == "online" else "badge-offline"
    bars = "".join(render_compartment_bar(c) for c in b["compartments"])
    return (
        f'<a class="card-link" href="?bin={b["id"]}">'
        f'<div class="bin-card">'
        f"<h3>{b['name']}</h3>"
        f'<div class="location">📍 {b["location"]}</div>'
        f'<span class="status-badge {badge_cls}">● {b["status"]}</span>'
        f"{bars}"
        f"</div>"
        f"</a>"
    )


def time_ago(iso_str: str) -> str:
    try:
        dt = datetime.fromisoformat(iso_str)
        delta = datetime.now() - dt
        hours = delta.total_seconds() / 3600
        if hours < 1:
            return f"{int(delta.total_seconds() / 60)} min ago"
        elif hours < 24:
            return f"{int(hours)}h ago"
        else:
            return f"{int(hours / 24)}d ago"
    except Exception:
        return "Unknown"


def get_bin(bin_id: str) -> dict | None:
    """Get bin from session state by id."""
    for b in st.session_state.bins_data:
        if b["id"] == bin_id:
            return b
    return None


# ──────────────────────────────────────────────
# Compartment editor dialog
# ──────────────────────────────────────────────
@st.dialog("Edit Compartments", width="large")
def compartment_editor(bin_id: str):
    b = get_bin(bin_id)
    if b is None:
        st.error("Bin not found.")
        return

    st.markdown(
        '<p style="color:#8892b0; margin-bottom:1.2rem;">'
        "Rename compartments or change their icons. Changes take effect immediately."
        "</p>",
        unsafe_allow_html=True,
    )

    compartments = b["compartments"]
    new_values: list[dict] = []

    for i, comp in enumerate(compartments):
        st.markdown(
            f'<div style="color:#a8b2d1;font-weight:600;font-size:0.85rem;margin-bottom:0.3rem;">'
            f"Compartment {i + 1}</div>",
            unsafe_allow_html=True,
        )
        col_icon, col_name = st.columns([1, 3])

        with col_icon:
            current_icon = comp.get("icon", "🗑️")
            try:
                default_idx = ICON_OPTIONS.index(current_icon)
            except ValueError:
                default_idx = 0

            icon = st.selectbox(
                "Icon",
                ICON_OPTIONS,
                index=default_idx,
                key=f"icon_{i}",
                label_visibility="collapsed",
            )

        with col_name:
            name = st.text_input(
                "Name",
                value=comp["type"],
                key=f"name_{i}",
                label_visibility="collapsed",
                placeholder="Compartment name...",
            )

        new_values.append(
            {
                "type": name.strip() if name.strip() else comp["type"],
                "icon": icon,
            }
        )

        if i < len(compartments) - 1:
            st.divider()

    st.markdown("<br>", unsafe_allow_html=True)

    col_save, col_cancel = st.columns(2)
    with col_save:
        if st.button("💾 Save Changes", use_container_width=True, type="primary"):
            for i, nv in enumerate(new_values):
                if i < len(b["compartments"]):
                    old_name = b["compartments"][i]["type"]
                    b["compartments"][i]["type"] = nv["type"]
                    b["compartments"][i]["icon"] = nv["icon"]

                    if old_name != nv["type"]:
                        for entry in b.get("sorting_log", []):
                            if entry.get("compartment") == old_name:
                                entry["compartment"] = nv["type"]
                        for entry in b.get("emptying_log", []):
                            if entry.get("compartment") == old_name:
                                entry["compartment"] = nv["type"]

            _save_overrides(new_values)

            st.toast("✅ Compartments updated!", icon="♻️")
            st.rerun()

    with col_cancel:
        if st.button("Cancel", use_container_width=True):
            st.rerun()


# ──────────────────────────────────────────────
# Views
# ──────────────────────────────────────────────


def dashboard_view():
    """When there's only one bin, skip the grid and show its detail directly."""
    bins = st.session_state.bins_data
    if len(bins) == 1:
        detail_view(bins[0]["id"])
        return

    # Multi-bin grid (future use)
    st.markdown(
        '<div class="dashboard-header">'
        "<h1>♻️ UniBin Dashboard</h1>"
        "<p>Real-time monitoring for your smart waste network</p>"
        "</div>",
        unsafe_allow_html=True,
    )

    tb1, tb2 = st.columns([8, 2])
    with tb2:
        if st.button("➕ Add Bin", use_container_width=True):
            st.toast("Add Bin coming soon!", icon="🚧")

    cols = st.columns(3, gap="large")
    for idx, b in enumerate(bins):
        with cols[idx % 3]:
            st.markdown(render_bin_card(b), unsafe_allow_html=True)


def detail_view(bin_id: str):
    b = get_bin(bin_id)
    if b is None:
        st.error("Bin not found.")
        return

    # Toolbar — edit compartments + export
    t1, t2 = st.columns([8, 2])
    with t1:
        if st.button("✏️ Edit Compartments"):
            compartment_editor(bin_id)
    with t2:
        if st.button("📥 Export Logs", use_container_width=True):
            st.toast("Export coming soon!", icon="🚧")

    # Header
    st.markdown(
        f'<div class="detail-header">'
        f"<h1>{b['name']}</h1>"
        f"<p>📍 {b['location']}</p>"
        f"</div>",
        unsafe_allow_html=True,
    )

    # Stat cards
    avg_fill = int(
        sum(c["fill_level"] for c in b["compartments"]) / len(b["compartments"])
    )
    last_emptied = time_ago(b.get("last_emptied", ""))
    volume = b.get("volume_capacity_litres", "N/A")

    c1, c2, c3, c4 = st.columns(4, gap="medium")
    with c1:
        st.markdown(
            f'<div class="detail-card" style="text-align:center;"><div class="stat-value">{avg_fill}%</div><div class="stat-label">Avg Fill Level</div></div>',
            unsafe_allow_html=True,
        )
    with c2:
        emoji = "🟢" if b["status"] == "online" else "🔴"
        st.markdown(
            f'<div class="detail-card" style="text-align:center;"><div class="stat-value">{emoji}</div><div class="stat-label">Status: {b["status"].title()}</div></div>',
            unsafe_allow_html=True,
        )
    with c3:
        st.markdown(
            f'<div class="detail-card" style="text-align:center;"><div class="stat-value" style="font-size:1.4rem;">{last_emptied}</div><div class="stat-label">Last Emptied</div></div>',
            unsafe_allow_html=True,
        )
    with c4:
        st.markdown(
            f'<div class="detail-card" style="text-align:center;"><div class="stat-value">{volume}L</div><div class="stat-label">Total Capacity</div></div>',
            unsafe_allow_html=True,
        )

    st.markdown("<br>", unsafe_allow_html=True)

    # Compartment bars
    bars = "".join(render_compartment_bar(c, large=True) for c in b["compartments"])
    st.markdown(f'<div class="detail-card">{bars}</div>', unsafe_allow_html=True)

    st.markdown("<br>", unsafe_allow_html=True)

    # Logs
    log_col1, log_col2 = st.columns(2, gap="medium")

    with log_col1:
        rows = ""
        for entry in b.get("sorting_log", []):
            ts = time_ago(entry["timestamp"])
            rows += f'<tr><td>{ts}</td><td>{entry["item"]}</td><td><span class="log-badge">{entry["compartment"]}</span></td></tr>'
        empty_row = '<tr><td colspan="3" style="color:#8892b0;">No sorting activity yet</td></tr>'
        st.markdown(
            f'<div class="detail-card">'
            f'<div style="color:#e6f1ff;font-weight:700;margin-bottom:0.8rem;font-size:1.05rem;">📋 Recent Sorting Log</div>'
            f'<table class="log-table"><thead><tr><th>When</th><th>Item</th><th>Sorted Into</th></tr></thead>'
            f"<tbody>{rows if rows else empty_row}</tbody></table></div>",
            unsafe_allow_html=True,
        )

    with log_col2:
        erows = ""
        for entry in b.get("emptying_log", []):
            ts = time_ago(entry["timestamp"])
            erows += f'<tr><td>{ts}</td><td><span class="log-badge">{entry["compartment"]}</span></td></tr>'
        empty_erow = '<tr><td colspan="2" style="color:#8892b0;">No emptying records yet</td></tr>'
        st.markdown(
            f'<div class="detail-card">'
            f'<div style="color:#e6f1ff;font-weight:700;margin-bottom:0.8rem;font-size:1.05rem;">🧹 Emptying History</div>'
            f'<table class="log-table"><thead><tr><th>When</th><th>Compartment</th></tr></thead>'
            f"<tbody>{erows if erows else empty_erow}</tbody></table></div>",
            unsafe_allow_html=True,
        )

    st.markdown("<br>", unsafe_allow_html=True)

    # Device info
    comp_names = ", ".join(c["icon"] + " " + c["type"] for c in b["compartments"])
    st.markdown(
        f'<div class="detail-card">'
        f'<div style="color:#e6f1ff;font-weight:700;margin-bottom:0.8rem;font-size:1.05rem;">⚙️ Device Info</div>'
        f'<div style="display:flex;gap:2rem;flex-wrap:wrap;">'
        f'<div style="color:#a8b2d1;font-size:0.9rem;"><strong style="color:#ccd6f6;">Bin ID:</strong> {b["id"]}</div>'
        f'<div style="color:#a8b2d1;font-size:0.9rem;"><strong style="color:#ccd6f6;">Location:</strong> {b["location"]}</div>'
        f'<div style="color:#a8b2d1;font-size:0.9rem;"><strong style="color:#ccd6f6;">Compartments:</strong> {len(b["compartments"])}</div>'
        f'<div style="color:#a8b2d1;font-size:0.9rem;"><strong style="color:#ccd6f6;">Capacity:</strong> {volume}L</div>'
        f"</div>"
        f'<div style="color:#a8b2d1;font-size:0.85rem;margin-top:0.8rem;"><strong style="color:#ccd6f6;">Types:</strong> {comp_names}</div>'
        f"</div>",
        unsafe_allow_html=True,
    )


# ──────────────────────────────────────────────
# Main
# ──────────────────────────────────────────────
inject_css()

params = st.query_params
selected_bin = params.get("bin", None)

if selected_bin is None:
    dashboard_view()
else:
    detail_view(selected_bin)
