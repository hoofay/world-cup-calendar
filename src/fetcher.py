"""
Live data fetcher for World Cup 2026.

Squads  : ESPN unofficial API (primary, all 48 teams, no key, parallel fetch)
           → Wikipedia WC squads page (fallback)
Fixtures: ESPN unofficial API (primary, no key)
           → football-data.org (if FOOTBALL_DATA_API_KEY env var is set)
           → static data in data.py (last resort)
Groups  : Wikipedia WC squads page (scraped alongside squads)

Cache: data/cache/{fixtures,squads,groups}.json
  TTL: fixtures 1 h, squads/groups 12 h
"""

import json
import os
import re
import traceback
from datetime import datetime, timedelta
from pathlib import Path

import pytz
import requests

# ── Config ────────────────────────────────────────────────────────────────────
CACHE_DIR = Path(__file__).parent.parent / "data" / "cache"
CACHE_TTL = {
    "fixtures": timedelta(hours=1),
    "squads":   timedelta(hours=12),
    "groups":   timedelta(hours=12),
}
FOOTBALL_DATA_KEY  = os.environ.get("FOOTBALL_DATA_API_KEY", "")
FOOTBALL_DATA_BASE = "https://api.football-data.org/v4"
WIKI_SQUADS_URL    = "https://en.wikipedia.org/wiki/2026_FIFA_World_Cup_squads"
ESPN_BASE          = "https://site.api.espn.com/apis/site/v2/sports/soccer/fifa.world/scoreboard"
ESPN_HEADERS       = {"User-Agent": "Mozilla/5.0"}

# Normalise team names from external sources to a consistent internal name
TEAM_NAME_MAP = {
    # football-data.org / Wikipedia variations
    "United States":                    "USA",
    "Korea Republic":                   "South Korea",
    "IR Iran":                          "Iran",
    "Côte d'Ivoire":                    "Ivory Coast",
    "Cote d'Ivoire":                    "Ivory Coast",
    "Congo DR":                         "DR Congo",
    "Democratic Republic of the Congo": "DR Congo",
    "Türkiye":                          "Turkey",
    # ESPN variations
    "Bosnia-Herzegovina":               "Bosnia and Herzegovina",
    "Curacao":                          "Curaçao",
    "DR Congo":                         "DR Congo",
    "Ivory Coast":                      "Ivory Coast",
}

# Position cell may contain jersey number e.g. "1GK" or "23FW"
_POS_RE = re.compile(r"(GK|DF|MF|FW)")
POS_MAP = {"GK": "GK", "DF": "DEF", "MF": "MID", "FW": "FWD"}

# Groups/teams to ignore when parsing headings
_HEADING_SKIP = {
    "Contents", "References", "External links", "Notes", "See also",
    "Squads", "Reserves and last-minute replacements",
    "Age", "Coaches representation by country",
}

UTC = pytz.utc


# ── Disk cache helpers ─────────────────────────────────────────────────────────

def _cache_path(name):
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    return CACHE_DIR / f"{name}.json"


def _load_cache(name):
    """Return (data, fetched_at) or (None, None)."""
    path = _cache_path(name)
    if not path.exists():
        return None, None
    try:
        with open(path, encoding="utf-8") as f:
            cached = json.load(f)
        ts = datetime.fromisoformat(cached["timestamp"])
        return cached["data"], ts
    except Exception:
        return None, None


def _save_cache(name, data):
    path = _cache_path(name)
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"timestamp": datetime.utcnow().isoformat(), "data": data},
                  f, ensure_ascii=False)


def _is_fresh(ts, key):
    if ts is None:
        return False
    age = datetime.utcnow() - ts.replace(tzinfo=None)
    return age < CACHE_TTL[key]


def _norm(name):
    return TEAM_NAME_MAP.get(name, name)


# ── Wikipedia fetch (shared HTML for squads + groups) ─────────────────────────

def _fetch_wiki_html():
    resp = requests.get(
        WIKI_SQUADS_URL, timeout=15,
        headers={"User-Agent": "Mozilla/5.0 (WC2026CalendarApp/1.0; educational)"},
    )
    resp.raise_for_status()
    return resp.text


def _parse_wiki(html):
    """
    Parse the Wikipedia WC squads page in one pass.

    Returns:
        groups  – {letter: [team, ...]}  e.g. {"A": ["Mexico", ...]}
        squads  – {team: {"GK": [...], "DEF": [...], "MID": [...], "FWD": [...]}}
    """
    from bs4 import BeautifulSoup
    try:
        soup = BeautifulSoup(html, "lxml")
    except Exception:
        soup = BeautifulSoup(html, "html.parser")

    groups = {}        # letter → [team]
    squads = {}        # team  → {pos → [player]}
    current_group = None
    current_team  = None

    content = soup.find("div", {"id": "mw-content-text"}) or soup

    for tag in content.find_all(["h2", "h3", "table"]):
        # ── Heading ───────────────────────────────────────────────────────────
        if tag.name in ("h2", "h3"):
            text = tag.get_text(strip=True)

            if tag.name == "h2":
                if text.startswith("Group ") and len(text) == 7:
                    # "Group A" … "Group L"
                    current_group = text[-1]   # just the letter
                    groups[current_group] = []
                    current_team = None
                else:
                    current_group = None
                    current_team = None
                continue

            # h3 = team within a group
            if text in _HEADING_SKIP:
                current_team = None
                continue
            current_team = _norm(text)
            if current_group and current_team not in groups.get(current_group, []):
                groups.setdefault(current_group, []).append(current_team)

        # ── Table ─────────────────────────────────────────────────────────────
        elif tag.name == "table" and current_team:
            if "wikitable" not in (tag.get("class") or []):
                continue

            # Must be a squad table: needs Pos. and Player columns
            header_row = tag.find("tr")
            if not header_row:
                continue
            headers = [th.get_text(strip=True) for th in header_row.find_all(["th", "td"])]

            pos_idx = next(
                (i for i, h in enumerate(headers) if h in ("Pos.", "Pos", "Position")), None
            )
            player_idx = next(
                (i for i, h in enumerate(headers) if "Player" in h or "Name" in h), None
            )
            if pos_idx is None or player_idx is None:
                continue

            team_squad = {"GK": [], "DEF": [], "MID": [], "FWD": []}
            for row in tag.find_all("tr")[1:]:
                cells = row.find_all(["td", "th"])
                if len(cells) <= max(pos_idx, player_idx):
                    continue

                # Position cell may be "1GK", "23FW", or just "GK"
                pos_cell = cells[pos_idx].get_text(strip=True)
                m = _POS_RE.search(pos_cell)
                if not m:
                    continue
                pos = POS_MAP[m.group(1)]

                # Player name: prefer linked text, strip annotations
                cell = cells[player_idx]
                link = cell.find("a")
                name = link.get_text(strip=True) if link else cell.get_text(strip=True)
                name = re.sub(r"\s*\([^)]*\)\s*", "", name).strip()
                name = re.sub(r"^\d+\s*", "", name).strip()
                if name and len(name) > 1:
                    team_squad[pos].append(name)

            if any(v for v in team_squad.values()):
                squads[current_team] = team_squad

    return groups, squads


# ── Public: squads + groups ────────────────────────────────────────────────────

def _fetch_wiki_data():
    """Fetch and parse Wikipedia. Returns (groups, squads) or (None, None)."""
    try:
        html = _fetch_wiki_html()
        groups, squads = _parse_wiki(html)
        print(f"[fetcher] Wikipedia: {len(groups)} groups, {len(squads)} squads with player data")
        return groups, squads
    except Exception:
        traceback.print_exc()
        return None, None


def get_groups(force=False):
    """Return ({letter: [team]}, fetched_at) from cache or Wikipedia."""
    data, ts = _load_cache("groups")
    if not force and _is_fresh(ts, "groups") and data:
        return data, ts

    groups, squads = _fetch_wiki_data()
    if groups:
        _save_cache("groups", groups)
        if squads:
            _save_cache("squads", squads)
        return groups, datetime.utcnow()

    return data, ts


def get_squads(force=False):
    """Return ({team: {pos: [player]}}, fetched_at).
    ESPN is always tried first (fast, all 48 teams, no key).
    Wikipedia is the permanent fallback if ESPN is unreachable.
    Both are auto-refreshed every 12 h via disk cache."""
    data, ts = _load_cache("squads")
    if not force and _is_fresh(ts, "squads") and data:
        return data, ts

    # Try ESPN first — fast, parallel, covers all 48 teams
    fresh = _fetch_squads_espn()
    if fresh:
        _save_cache("squads", fresh)
        return fresh, datetime.utcnow()

    # Fall back to Wikipedia
    _, wiki_squads = _fetch_wiki_data()
    if wiki_squads:
        _save_cache("squads", wiki_squads)
        return wiki_squads, datetime.utcnow()

    return data, ts


# ── ESPN Squad fetching ───────────────────────────────────────────────────────

ESPN_POS_MAP = {"G": "GK", "D": "DEF", "M": "MID", "F": "FWD"}
ESPN_TEAMS_URL = "https://site.api.espn.com/apis/site/v2/sports/soccer/fifa.world/teams"


def _fetch_squads_espn():
    """Fetch all 48 WC2026 squads from ESPN — no key, parallel requests."""
    try:
        import concurrent.futures

        # Step 1: get team list with IDs
        resp = requests.get(ESPN_TEAMS_URL, headers=ESPN_HEADERS, timeout=10)
        resp.raise_for_status()
        raw_teams = (
            resp.json()
            .get("sports", [{}])[0]
            .get("leagues", [{}])[0]
            .get("teams", [])
        )
        team_id_map = {}  # normalised_name → espn_id
        for entry in raw_teams:
            t = entry["team"]
            name = _norm(t["displayName"])
            team_id_map[name] = t["id"]

        if not team_id_map:
            return None

        # Step 2: fetch rosters in parallel
        def _fetch_roster(name_id):
            name, tid = name_id
            try:
                r = requests.get(
                    f"https://site.api.espn.com/apis/site/v2/sports/soccer"
                    f"/fifa.world/teams/{tid}/roster",
                    headers=ESPN_HEADERS,
                    timeout=10,
                )
                r.raise_for_status()
                athletes = r.json().get("athletes", [])
                squad = {"GK": [], "DEF": [], "MID": [], "FWD": []}
                for a in athletes:
                    pos_raw = (a.get("position") or {}).get("abbreviation", "")
                    pos = ESPN_POS_MAP.get(pos_raw)
                    if pos:
                        player_name = a.get("displayName", "").strip()
                        if player_name:
                            squad[pos].append(player_name)
                return name, squad
            except Exception:
                return name, None

        squads = {}
        with concurrent.futures.ThreadPoolExecutor(max_workers=12) as executor:
            for name, squad in executor.map(_fetch_roster, team_id_map.items()):
                if squad and any(v for v in squad.values()):
                    squads[name] = squad

        print(f"[fetcher] ESPN squads: {len(squads)}/{len(team_id_map)} teams fetched")
        return squads if squads else None

    except Exception:
        traceback.print_exc()
        return None


# ── Fixture fetching ───────────────────────────────────────────────────────────

def _fetch_fixtures_api():
    """Fetch from football-data.org. Returns None if key missing or error."""
    if not FOOTBALL_DATA_KEY:
        return None
    try:
        resp = requests.get(
            f"{FOOTBALL_DATA_BASE}/competitions/WC/matches",
            headers={"X-Auth-Token": FOOTBALL_DATA_KEY},
            timeout=10,
        )
        resp.raise_for_status()
        return _parse_api_fixtures(resp.json())
    except Exception as e:
        print(f"[fetcher] football-data.org error: {e}")
        return None


def _parse_api_fixtures(raw):
    STAGE_MAP = {
        "GROUP_STAGE":    lambda g: f"Group {g.replace('GROUP_', '') if g else '?'}",
        "LAST_32":        lambda _: "Round of 32",
        "ROUND_OF_32":    lambda _: "Round of 32",
        "LAST_16":        lambda _: "Round of 16",
        "ROUND_OF_16":    lambda _: "Round of 16",
        "QUARTER_FINALS": lambda _: "Quarter-final",
        "SEMI_FINALS":    lambda _: "Semi-final",
        "THIRD_PLACE":    lambda _: "Third Place",
        "FINAL":          lambda _: "Final",
    }
    fixtures = []
    for i, m in enumerate(raw.get("matches", []), start=1):
        stage_raw = m.get("stage", "")
        group_raw = m.get("group") or ""
        stage = STAGE_MAP.get(stage_raw, lambda _: stage_raw)(group_raw)
        group_letter = group_raw.replace("GROUP_", "") if group_raw.startswith("GROUP_") else None

        try:
            start = datetime.fromisoformat(m["utcDate"].replace("Z", "+00:00"))
        except Exception:
            continue

        home_raw = ((m.get("homeTeam") or {}).get("name")) or "TBD"
        away_raw = ((m.get("awayTeam") or {}).get("name")) or "TBD"

        fixtures.append({
            "id":       i,
            "stage":    stage,
            "matchday": m.get("matchday"),
            "home":     _norm(home_raw),
            "away":     _norm(away_raw),
            "start":    start.isoformat(),
            "end":      (start + timedelta(hours=2)).isoformat(),
            "venue":    m.get("venue") or "",
            "group":    group_letter,
            "status":   m.get("status", "SCHEDULED"),
        })
    return fixtures


def _fetch_fixtures_espn():
    """
    Fetch all WC2026 fixtures from ESPN's unofficial public API — no key required.
    Makes two requests: group stage dates + knockout dates.
    """
    try:
        all_events = []
        for date_range in ("20260611-20260703", "20260704-20260719"):
            resp = requests.get(
                ESPN_BASE,
                params={"dates": date_range, "limit": 200},
                headers=ESPN_HEADERS,
                timeout=10,
            )
            resp.raise_for_status()
            all_events.extend(resp.json().get("events", []))
        if not all_events:
            return None
        return _parse_espn_fixtures(all_events)
    except Exception as e:
        print(f"[fetcher] ESPN API error: {e}")
        return None


def _parse_espn_fixtures(events):
    """Convert ESPN events list to our fixture format."""
    # Build team→group lookup from cached groups (or static fallback)
    team_to_group = {}
    groups_data, _ = _load_cache("groups")
    if groups_data:
        for letter, teams in groups_data.items():
            for t in teams:
                team_to_group[t] = letter

    # Date-based stage detection for knockout rounds
    def _stage_from_date(dt):
        d = dt.date()
        from datetime import date
        if d <= date(2026, 7, 3):  return "group"
        if d <= date(2026, 7, 8):  return "Round of 32"
        if d <= date(2026, 7, 11): return "Round of 16"
        if d <= date(2026, 7, 14): return "Quarter-final"
        if d <= date(2026, 7, 17): return "Semi-final"
        if d == date(2026, 7, 19): return "Final"  # may be Final or Third Place
        return "Knockout"

    fixtures = []
    for i, event in enumerate(events, start=1):
        comp = event["competitions"][0]
        try:
            start = datetime.fromisoformat(event["date"].replace("Z", "+00:00"))
        except Exception:
            continue

        competitors = comp.get("competitors", [])
        home = next((c["team"]["displayName"] for c in competitors if c["homeAway"] == "home"), "TBD")
        away = next((c["team"]["displayName"] for c in competitors if c["homeAway"] == "away"), "TBD")
        home = _norm(home)
        away = _norm(away)

        venue = (comp.get("venue") or {}).get("fullName", "")

        # Determine stage and group
        stage_hint = _stage_from_date(start)
        if stage_hint == "group":
            group = team_to_group.get(home) or team_to_group.get(away)
            stage = f"Group {group}" if group else "Group Stage"
        else:
            group = None
            # Distinguish Third Place vs Final on July 19
            if stage_hint == "Final":
                name = event.get("name", "")
                stage = "Third Place" if "3rd" in name.lower() or "third" in name.lower() else "Final"
            else:
                stage = stage_hint

        fixtures.append({
            "id":       i,
            "stage":    stage,
            "matchday": None,
            "home":     home,
            "away":     away,
            "start":    start.isoformat(),
            "end":      (start + timedelta(hours=2)).isoformat(),
            "venue":    venue,
            "group":    group,
            "status":   "SCHEDULED",
        })

    return fixtures


def get_fixtures(force=False):
    """Return (fixtures_list, fetched_at).
    ESPN is always tried first (no key needed).
    football-data.org is used instead if FOOTBALL_DATA_API_KEY is set.
    Falls back to disk cache if both are unreachable, then None (static data used by app)."""
    data, ts = _load_cache("fixtures")
    if not force and _is_fresh(ts, "fixtures") and data:
        return data, ts

    # Try football-data.org first if API key configured
    fresh = _fetch_fixtures_api()
    if fresh:
        _save_cache("fixtures", fresh)
        return fresh, datetime.utcnow()

    # Fall back to ESPN (no key required)
    fresh = _fetch_fixtures_espn()
    if fresh:
        _save_cache("fixtures", fresh)
        return fresh, datetime.utcnow()

    return data, ts  # stale cache or None


# ── Helpers ───────────────────────────────────────────────────────────────────

def derive_groups_from_fixtures(fixtures):
    """Build {letter: [team]} from fixture list."""
    from collections import defaultdict
    groups = defaultdict(set)
    for f in fixtures:
        g = f.get("group")
        if g:
            for side in ("home", "away"):
                t = f.get(side)
                if t and t != "TBD":
                    groups[g].add(t)
    return {k: sorted(v) for k, v in sorted(groups.items())}


def hydrate_fixtures(fixtures):
    """Convert ISO string datetimes back to aware datetime objects."""
    result = []
    for f in fixtures:
        f = dict(f)
        for key in ("start", "end"):
            val = f.get(key)
            if isinstance(val, str):
                try:
                    dt = datetime.fromisoformat(val)
                    if dt.tzinfo is None:
                        dt = UTC.localize(dt)
                    f[key] = dt
                except Exception:
                    pass
        result.append(f)
    return result
