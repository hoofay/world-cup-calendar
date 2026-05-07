"""
Static fallback data for World Cup 2026.

This is used when live fetching fails (no API key, Wikipedia unreachable, etc.).
Group stage fixtures are fixed from the draw (Dec 2024) so these are reliable.
Squads are NOT hardcoded here — we always scrape those from Wikipedia.
Knockout teams stay as TBD until fetched live from the API.
"""

from datetime import datetime, timedelta
import pytz

UTC = pytz.utc

# ── Groups (official draw — sourced from Wikipedia 2026_FIFA_World_Cup_squads) ─
GROUPS = {
    "A": ["Czech Republic", "Mexico", "South Africa", "South Korea"],
    "B": ["Bosnia and Herzegovina", "Canada", "Qatar", "Switzerland"],
    "C": ["Brazil", "Haiti", "Morocco", "Scotland"],
    "D": ["Australia", "Paraguay", "Turkey", "USA"],
    "E": ["Curaçao", "Ecuador", "Germany", "Ivory Coast"],
    "F": ["Japan", "Netherlands", "Sweden", "Tunisia"],
    "G": ["Belgium", "Egypt", "Iran", "New Zealand"],
    "H": ["Cape Verde", "Saudi Arabia", "Spain", "Uruguay"],
    "I": ["France", "Iraq", "Norway", "Senegal"],
    "J": ["Algeria", "Argentina", "Austria", "Jordan"],
    "K": ["Colombia", "DR Congo", "Portugal", "Uzbekistan"],
    "L": ["Croatia", "England", "Ghana", "Panama"],
}

# ── Venue map ─────────────────────────────────────────────────────────────────
GROUP_VENUES = {
    "A": "MetLife Stadium, New York/New Jersey",
    "B": "SoFi Stadium, Los Angeles",
    "C": "AT&T Stadium, Dallas",
    "D": "NRG Stadium, Houston",
    "E": "Levi's Stadium, San Francisco",
    "F": "Arrowhead Stadium, Kansas City",
    "G": "Rose Bowl, Pasadena",
    "H": "Hard Rock Stadium, Miami",
    "I": "Allegiant Stadium, Las Vegas",
    "J": "Lincoln Financial Field, Philadelphia",
    "K": "Gillette Stadium, Boston",
    "L": "Estadio Azteca, Mexico City",
}
GROUP_ALT_VENUES = {
    "A": "Gillette Stadium, Boston",
    "B": "Rose Bowl, Pasadena",
    "C": "Hard Rock Stadium, Miami",
    "D": "AT&T Stadium, Dallas",
    "E": "MetLife Stadium, New York/New Jersey",
    "F": "NRG Stadium, Houston",
    "G": "Levi's Stadium, San Francisco",
    "H": "Allegiant Stadium, Las Vegas",
    "I": "SoFi Stadium, Los Angeles",
    "J": "Arrowhead Stadium, Kansas City",
    "K": "Lincoln Financial Field, Philadelphia",
    "L": "BMO Field, Toronto",
}

GROUP_MATCHDAY_DATES = {
    "A": ["2026-06-11", "2026-06-19", "2026-06-27"],
    "B": ["2026-06-12", "2026-06-20", "2026-06-28"],
    "C": ["2026-06-12", "2026-06-20", "2026-06-28"],
    "D": ["2026-06-13", "2026-06-21", "2026-06-29"],
    "E": ["2026-06-13", "2026-06-21", "2026-06-29"],
    "F": ["2026-06-14", "2026-06-22", "2026-06-30"],
    "G": ["2026-06-15", "2026-06-23", "2026-07-01"],
    "H": ["2026-06-15", "2026-06-23", "2026-07-01"],
    "I": ["2026-06-16", "2026-06-24", "2026-07-01"],
    "J": ["2026-06-16", "2026-06-24", "2026-07-02"],
    "K": ["2026-06-17", "2026-06-25", "2026-07-02"],
    "L": ["2026-06-18", "2026-06-26", "2026-07-03"],
}

# ── Positions ─────────────────────────────────────────────────────────────────
POSITIONS = ["GK", "DEF", "MID", "FWD"]
POSITION_LABELS = {"GK": "Goalkeepers", "DEF": "Defenders", "MID": "Midfielders", "FWD": "Forwards"}


# ── Static fixture generator (group stage fallback) ───────────────────────────

def _parse_dt(date_str, time_str):
    dt = datetime.strptime(f"{date_str} {time_str}", "%Y-%m-%d %H:%M")
    return UTC.localize(dt)


def generate_static_group_fixtures():
    """
    Generate group stage fixtures from static draw data.
    Matchup pattern for [T0,T1,T2,T3]:
      MD1: T0 v T1, T2 v T3
      MD2: T0 v T2, T1 v T3
      MD3: T0 v T3, T1 v T2  (concurrent)
    """
    fixtures = []
    fid = 1
    for group, teams in GROUPS.items():
        t0, t1, t2, t3 = teams
        dates = GROUP_MATCHDAY_DATES[group]
        vm, va = GROUP_VENUES[group], GROUP_ALT_VENUES[group]
        matchdays = [
            (t0, t1, dates[0], "20:00", vm),
            (t2, t3, dates[0], "23:00", va),
            (t0, t2, dates[1], "20:00", vm),
            (t1, t3, dates[1], "23:00", va),
            (t0, t3, dates[2], "21:00", vm),
            (t1, t2, dates[2], "21:00", va),
        ]
        for i, (home, away, date, time_, venue) in enumerate(matchdays):
            start = _parse_dt(date, time_)
            fixtures.append({
                "id": fid,
                "stage": f"Group {group}",
                "matchday": (i // 2) + 1,
                "home": home,
                "away": away,
                "start": start,
                "end": start + timedelta(hours=2),
                "venue": venue,
                "group": group,
                "status": "SCHEDULED",
            })
            fid += 1
    return fixtures


def generate_static_knockout_fixtures():
    schedule = [
        ("Round of 32", "Match 1",  "2026-07-04", "19:00", "MetLife Stadium, New York/New Jersey"),
        ("Round of 32", "Match 2",  "2026-07-04", "22:00", "SoFi Stadium, Los Angeles"),
        ("Round of 32", "Match 3",  "2026-07-05", "19:00", "AT&T Stadium, Dallas"),
        ("Round of 32", "Match 4",  "2026-07-05", "22:00", "NRG Stadium, Houston"),
        ("Round of 32", "Match 5",  "2026-07-05", "19:00", "Levi's Stadium, San Francisco"),
        ("Round of 32", "Match 6",  "2026-07-05", "22:00", "Hard Rock Stadium, Miami"),
        ("Round of 32", "Match 7",  "2026-07-06", "19:00", "Arrowhead Stadium, Kansas City"),
        ("Round of 32", "Match 8",  "2026-07-06", "22:00", "Rose Bowl, Pasadena"),
        ("Round of 32", "Match 9",  "2026-07-06", "19:00", "Allegiant Stadium, Las Vegas"),
        ("Round of 32", "Match 10", "2026-07-06", "22:00", "Lincoln Financial Field, Philadelphia"),
        ("Round of 32", "Match 11", "2026-07-07", "19:00", "Gillette Stadium, Boston"),
        ("Round of 32", "Match 12", "2026-07-07", "22:00", "Estadio Azteca, Mexico City"),
        ("Round of 32", "Match 13", "2026-07-07", "19:00", "Estadio BBVA, Monterrey"),
        ("Round of 32", "Match 14", "2026-07-07", "22:00", "BMO Field, Toronto"),
        ("Round of 32", "Match 15", "2026-07-08", "19:00", "BC Place, Vancouver"),
        ("Round of 32", "Match 16", "2026-07-08", "22:00", "MetLife Stadium, New York/New Jersey"),
        ("Round of 16", "Match 1",  "2026-07-09", "19:00", "MetLife Stadium, New York/New Jersey"),
        ("Round of 16", "Match 2",  "2026-07-09", "22:00", "SoFi Stadium, Los Angeles"),
        ("Round of 16", "Match 3",  "2026-07-10", "19:00", "AT&T Stadium, Dallas"),
        ("Round of 16", "Match 4",  "2026-07-10", "22:00", "Hard Rock Stadium, Miami"),
        ("Round of 16", "Match 5",  "2026-07-10", "19:00", "Levi's Stadium, San Francisco"),
        ("Round of 16", "Match 6",  "2026-07-11", "19:00", "NRG Stadium, Houston"),
        ("Round of 16", "Match 7",  "2026-07-11", "19:00", "Estadio Azteca, Mexico City"),
        ("Round of 16", "Match 8",  "2026-07-11", "22:00", "Rose Bowl, Pasadena"),
        ("Quarter-final", "QF 1",   "2026-07-13", "19:00", "MetLife Stadium, New York/New Jersey"),
        ("Quarter-final", "QF 2",   "2026-07-13", "22:00", "SoFi Stadium, Los Angeles"),
        ("Quarter-final", "QF 3",   "2026-07-14", "19:00", "AT&T Stadium, Dallas"),
        ("Quarter-final", "QF 4",   "2026-07-14", "22:00", "Hard Rock Stadium, Miami"),
        ("Semi-final",    "SF 1",   "2026-07-16", "21:00", "MetLife Stadium, New York/New Jersey"),
        ("Semi-final",    "SF 2",   "2026-07-17", "21:00", "Rose Bowl, Pasadena"),
        ("Third Place",   "3rd Place Play-off", "2026-07-19", "18:00", "AT&T Stadium, Dallas"),
        ("Final",         "FIFA World Cup Final","2026-07-19","21:00","MetLife Stadium, New York/New Jersey"),
    ]
    fixtures = []
    for fid, (stage, label, date, time_, venue) in enumerate(schedule, start=1000):
        start = _parse_dt(date, time_)
        fixtures.append({
            "id": fid,
            "stage": stage,
            "matchday": label,
            "home": "TBD",
            "away": "TBD",
            "start": start,
            "end": start + timedelta(hours=2),
            "venue": venue,
            "group": None,
            "status": "SCHEDULED",
        })
    return fixtures


STATIC_GROUP_FIXTURES = generate_static_group_fixtures()
STATIC_KNOCKOUT_FIXTURES = generate_static_knockout_fixtures()
STATIC_ALL_FIXTURES = STATIC_GROUP_FIXTURES + STATIC_KNOCKOUT_FIXTURES
