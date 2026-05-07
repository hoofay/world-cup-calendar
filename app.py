"""
World Cup 2026 Calendar Builder
================================
Live data: squads from Wikipedia, fixtures from football-data.org (optional free key).
"""

import os
from datetime import datetime

import pytz
import streamlit as st

from src.fetcher import (
    get_fixtures, get_squads, get_groups,
    derive_groups_from_fixtures, hydrate_fixtures,
)
from src.data import (
    GROUPS as STATIC_GROUPS,
    POSITIONS, POSITION_LABELS,
    STATIC_ALL_FIXTURES,
    STATIC_GROUP_FIXTURES,
    STATIC_KNOCKOUT_FIXTURES,
)
from src.calendar_gen import build_calendar, filter_fixtures

from src.fetcher import _load_cache as _fetcher_load_cache

def _load_groups_from_cache():
    """Groups are cached as a side-effect of the Wikipedia squads fetch."""
    data, ts = _fetcher_load_cache("groups")
    return data, ts

st.set_page_config(
    page_title="World Cup 2026 Calendar",
    page_icon="⚽",
    layout="wide",
    initial_sidebar_state="expanded",
)

ET = pytz.timezone("America/New_York")

# ── Session state ──────────────────────────────────────────────────────────────
# Team selection uses individual checkbox keys (chk_{team}) as the single source
# of truth. selected_teams is derived after rendering, not stored separately.
for key, default in [
    ("team_labels", {}),
    ("player_selections", {}),
    ("player_labels", {}),
]:
    if key not in st.session_state:
        st.session_state[key] = default

# ── Load live data ─────────────────────────────────────────────────────────────
# We cache in session_state so we don't re-fetch on every widget interaction.
# The "Refresh" button clears these keys.

if "live_fixtures" not in st.session_state:
    with st.spinner("Fetching live fixture data…"):
        raw_fixtures, fixtures_ts = get_fixtures()
    st.session_state.live_fixtures = hydrate_fixtures(raw_fixtures) if raw_fixtures else None
    st.session_state.fixtures_ts = fixtures_ts

if "live_squads" not in st.session_state:
    with st.spinner("Fetching squad data from Wikipedia…"):
        squads_data, squads_ts = get_squads()
    st.session_state.live_squads = squads_data
    st.session_state.squads_ts = squads_ts

if "live_groups" not in st.session_state:
    groups_data, groups_ts = _load_groups_from_cache()
    st.session_state.live_groups = groups_data
    st.session_state.groups_ts = groups_ts

live_fixtures = st.session_state.live_fixtures
live_squads   = st.session_state.live_squads or {}
live_groups   = st.session_state.live_groups
fixtures_ts   = st.session_state.fixtures_ts
squads_ts     = st.session_state.squads_ts

# Decide which fixtures + groups to use
if live_fixtures:
    ALL_FIXTURES = live_fixtures
    GROUPS = derive_groups_from_fixtures(live_fixtures) or live_groups or STATIC_GROUPS
    fixture_source = "football-data.org (live)"
else:
    ALL_FIXTURES = STATIC_ALL_FIXTURES
    GROUPS = live_groups or STATIC_GROUPS
    fixture_source = "Static fallback (set FOOTBALL_DATA_API_KEY for live fixtures)"

ALL_TEAMS = sorted(t for teams in GROUPS.values() for t in teams)
SQUADS = live_squads  # may be empty dict if Wikipedia fetch failed

# ── Sidebar ────────────────────────────────────────────────────────────────────
with st.sidebar:
    st.title("⚽ WC2026 Calendar")
    st.markdown("---")

    include_all_groups = st.checkbox(
        "Include ALL group stage games",
        value=False,
        key="include_all_groups",
        help="Add every group stage match, not just your selected teams.",
    )
    include_knockout = st.checkbox(
        "Include knockout stage",
        value=False,
        key="include_knockout",
        help="Add placeholder/live events for all knockout rounds.",
    )

    st.markdown("---")

    # Data status
    st.markdown("**Data sources**")
    api_key_set = bool(os.environ.get("FOOTBALL_DATA_API_KEY"))

    if live_fixtures:
        ts_str = fixtures_ts.strftime("%d %b %H:%M UTC") if fixtures_ts else "unknown"
        st.success(f"Fixtures: live ({ts_str})")
    else:
        st.warning("Fixtures: static fallback")
        if not api_key_set:
            st.caption(
                "Set the `FOOTBALL_DATA_API_KEY` environment variable "
                "for live fixtures. Get a free key at football-data.org."
            )

    if live_squads:
        ts_str = squads_ts.strftime("%d %b %H:%M UTC") if squads_ts else "unknown"
        team_count = len(live_squads)
        st.success(f"Squads: {team_count} teams ({ts_str})")
    else:
        st.warning("Squads: unavailable (ESPN + Wikipedia both unreachable)")

    st.markdown("---")
    if st.button("🔄 Refresh all data", use_container_width=True):
        for k in ("live_fixtures", "live_squads", "live_groups", "fixtures_ts", "squads_ts", "groups_ts"):
            st.session_state.pop(k, None)
        with st.spinner("Refreshing fixtures…"):
            raw, ts = get_fixtures(force=True)
            st.session_state.live_fixtures = hydrate_fixtures(raw) if raw else None
            st.session_state.fixtures_ts = ts
        with st.spinner("Refreshing squads & groups from Wikipedia…"):
            sq, ts2 = get_squads(force=True)
            st.session_state.live_squads = sq
            st.session_state.squads_ts = ts2
            grp, ts3 = _load_groups_from_cache()
            st.session_state.live_groups = grp
            st.session_state.groups_ts = ts3
        st.rerun()

    st.markdown("---")
    st.caption("All times shown in ET. Calendar events use UTC.")


# ── Header ─────────────────────────────────────────────────────────────────────
st.title("⚽ FIFA World Cup 2026 — Calendar Builder")
st.markdown(
    "Select teams and players, add personal labels, then download a **.ics** file "
    "for **Google Calendar** or **Apple Calendar**."
)
st.markdown("---")

# ── Step 1: Team selection ─────────────────────────────────────────────────────
st.subheader("Step 1 · Select Teams")

c1, c2 = st.columns([1, 1])
with c1:
    if st.button("Select All Teams", use_container_width=True):
        for _t in ALL_TEAMS:
            st.session_state[f"chk_{_t}"] = True
with c2:
    if st.button("Clear All", use_container_width=True):
        for _t in ALL_TEAMS:
            st.session_state[f"chk_{_t}"] = False

# ── Group checkbox grid ──────────────────────────────────────────────────────
st.markdown("#### Groups")
group_cols = st.columns(4)
for i, (group_name, teams) in enumerate(sorted(GROUPS.items())):
    with group_cols[i % 4]:
        st.markdown(f"**Group {group_name}**")
        for team in sorted(teams):
            st.checkbox(team, key=f"chk_{team}")

# Derive selected_teams from checkbox keys — rendered above, so state is settled
selected_teams = frozenset(t for t in ALL_TEAMS if st.session_state.get(f"chk_{t}", False))

# ── Team labels ──────────────────────────────────────────────────────────────
if selected_teams:
    st.markdown("**Add labels to selected teams** *(optional)*")
    st.caption("e.g. 'My Team', 'Sweepstake entry' — shown in the calendar event title.")
    label_cols = st.columns(3)
    for i, team in enumerate(sorted(selected_teams)):
        with label_cols[i % 3]:
            st.text_input(team, placeholder="Optional label…", key=f"label_{team}")

st.markdown("---")

# ── Step 2: Player selection ───────────────────────────────────────────────────
st.subheader("Step 2 · Select Players *(optional)*")

if not selected_teams:
    st.info("Select at least one team above to configure players.")
else:
    if not SQUADS:
        st.warning(
            "Squad data could not be fetched. "
            "Click **Refresh all data** in the sidebar to retry."
        )

    for team in sorted(selected_teams):
        squad = SQUADS.get(team)
        label = (st.session_state.get(f"label_{team}") or "").strip()
        header = f"🏳️ {team} ({label})" if label else f"🏳️ {team}"

        with st.expander(header, expanded=False):
            if not squad:
                st.info(
                    f"No squad data for **{team}** yet. "
                    "The team will still appear in calendar event titles."
                )
                continue

            # Per-position tabs with checkboxes
            tabs = st.tabs([POSITION_LABELS[p] for p in POSITIONS])
            for tab, pos in zip(tabs, POSITIONS):
                with tab:
                    pos_players = squad.get(pos, [])
                    if not pos_players:
                        st.caption("No players listed.")
                        continue
                    sel_col, lbl_col = st.columns([1, 1])
                    with sel_col:
                        st.caption("Select")
                    with lbl_col:
                        st.caption("Label *(optional)*")
                    for player in pos_players:
                        p_key = f"p_{team}_{pos}_{player}"
                        sel_col, lbl_col = st.columns([1, 1])
                        with sel_col:
                            st.checkbox(player, key=p_key)
                        with lbl_col:
                            if st.session_state.get(p_key, False):
                                st.text_input(
                                    f"lbl_{team}_{pos}_{player}",
                                    placeholder="e.g. Sweepstake pick…",
                                    key=f"pl_{team}_{player}",
                                    label_visibility="collapsed",
                                )
                            else:
                                st.write("")

            # Count selected players across all positions
            n_selected = sum(
                1 for pos in POSITIONS for player in (squad.get(pos) or [])
                if st.session_state.get(f"p_{team}_{pos}_{player}", False)
            )
            if n_selected:
                st.success(f"{n_selected} player(s) selected")

st.markdown("---")

# ── Step 3: Preview ────────────────────────────────────────────────────────────
st.subheader("Step 3 · Preview Calendar Events")

fixtures_to_include = filter_fixtures(
    ALL_FIXTURES,
    selected_teams,
    include_all_groups=include_all_groups,
    include_knockout=include_knockout,
)

# Read labels and player selections from widget key state
team_labels = {t: (st.session_state.get(f"label_{t}") or "") for t in selected_teams}

player_selections = {}
player_labels = {}
for team in selected_teams:
    squad = SQUADS.get(team) or {}
    sel = []
    for pos in POSITIONS:
        for player in (squad.get(pos) or []):
            if st.session_state.get(f"p_{team}_{pos}_{player}", False):
                sel.append(player)
    player_selections[team] = sel
    player_labels[team] = {p: (st.session_state.get(f"pl_{team}_{p}") or "") for p in sel}

with st.expander("🔍 Debug info", expanded=False):
    st.write(f"**selected_teams** ({len(selected_teams)}): {sorted(selected_teams)}")
    st.write(f"**include_all_groups**: {include_all_groups}")
    st.write(f"**include_knockout**: {include_knockout}")
    st.write(f"**total fixtures in pool**: {len(ALL_FIXTURES)}")
    st.write(f"**fixtures after filter**: {len(fixtures_to_include)}")

if not fixtures_to_include:
    if not selected_teams and not include_all_groups:
        st.info("Select teams above (or enable 'Include ALL group stage games') to preview events.")
    else:
        st.info("No matching fixtures found.")
else:
    st.success(f"**{len(fixtures_to_include)} calendar event(s)** will be created.")
    rows = []
    for f in fixtures_to_include:
        home, away = f["home"], f["away"]

        if home == "TBD":
            match_str = f"{f['stage']} — {f.get('matchday', '')}"
        else:
            def _disp(t):
                lbl = team_labels.get(t, "").strip()
                return f"{t} ({lbl})" if lbl and t in selected_teams else t
            match_str = f"{_disp(home)} vs {_disp(away)}"

        player_strs = []
        for team in [home, away]:
            for p in player_selections.get(team, []):
                lbl = player_labels.get(team, {}).get(p, "").strip()
                player_strs.append(f"{p} — {lbl}" if lbl else p)

        local_dt = f["start"].astimezone(ET)
        rows.append({
            "Stage": f["stage"],
            "Match": match_str,
            "Date": local_dt.strftime("%a %d %b %Y"),
            "Time (ET)": local_dt.strftime("%H:%M"),
            "Venue": f.get("venue", ""),
            "Your Players": ", ".join(player_strs) if player_strs else "—",
        })

    st.dataframe(rows, use_container_width=True, hide_index=True)

st.markdown("---")

# ── Step 4: Download ───────────────────────────────────────────────────────────
st.subheader("Step 4 · Download Calendar")

if not fixtures_to_include:
    st.info("Configure your selections above, then download.")
else:
    dl_col, info_col = st.columns([1, 2])

    with dl_col:
        ics_bytes = build_calendar(
            fixtures=fixtures_to_include,
            selected_teams=selected_teams,
            team_labels=team_labels,
            player_selections=player_selections,
            player_labels=player_labels,
        )
        st.download_button(
            label="⬇️  Download .ics Calendar",
            data=ics_bytes,
            file_name="worldcup2026.ics",
            mime="text/calendar",
            use_container_width=True,
        )

    with info_col:
        st.markdown(
            """
**How to import:**

**Google Calendar:** Settings ⚙️ → Import & Export → Import → select the `.ics` file

**Apple Calendar (Mac):** Double-click the `.ics` file, or File → Import

**Outlook:** File → Open & Export → Import/Export → Import an iCalendar file
            """
        )

st.markdown("---")
st.caption(
    f"Fixtures source: {fixture_source}  ·  "
    "June 11 – July 19, 2026  ·  USA, Mexico & Canada  ·  All calendar times in UTC."
)
