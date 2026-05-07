"""
Headless tests for World Cup 2026 Calendar app logic.
Run with: python test_logic.py
No Streamlit needed.
"""

import sys
import traceback
from datetime import datetime, timedelta
import pytz

# Force UTF-8 output on Windows so Unicode symbols print correctly
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

UTC = pytz.utc

PASS = "PASS"
FAIL = "FAIL"
results = []

def check(name, condition, detail=""):
    status = PASS if condition else FAIL
    results.append((status, name, detail))
    sym = "✓" if condition else "✗"
    print(f"  {sym} {name}" + (f": {detail}" if detail else ""))


# ─────────────────────────────────────────────────────────────────────────────
# 1. Static data
# ─────────────────────────────────────────────────────────────────────────────
print("\n[1] Static data (src/data.py)")
try:
    from src.data import GROUPS, STATIC_GROUP_FIXTURES, STATIC_KNOCKOUT_FIXTURES, STATIC_ALL_FIXTURES
    check("12 groups defined", len(GROUPS) == 12, f"got {len(GROUPS)}")
    check("England in Group L", "England" in GROUPS.get("L", []))
    check("USA in Group D", "USA" in GROUPS.get("D", []))
    check("72 group fixtures", len(STATIC_GROUP_FIXTURES) == 72, f"got {len(STATIC_GROUP_FIXTURES)}")
    check("32 knockout fixtures", len(STATIC_KNOCKOUT_FIXTURES) == 32, f"got {len(STATIC_KNOCKOUT_FIXTURES)}")
    check("104 total fixtures", len(STATIC_ALL_FIXTURES) == 104, f"got {len(STATIC_ALL_FIXTURES)}")
    # All fixtures have required keys
    for f in STATIC_ALL_FIXTURES[:5]:
        for k in ("id", "stage", "home", "away", "start", "end", "venue"):
            check(f"fixture {f['id']} has key '{k}'", k in f)
    # Start times are UTC-aware datetimes
    sample = STATIC_ALL_FIXTURES[0]
    check("start is datetime", isinstance(sample["start"], datetime))
    check("start is UTC-aware", sample["start"].tzinfo is not None)
except Exception as e:
    print(f"  ✗ IMPORT ERROR: {e}")
    traceback.print_exc()


# ─────────────────────────────────────────────────────────────────────────────
# 2. filter_fixtures
# ─────────────────────────────────────────────────────────────────────────────
print("\n[2] filter_fixtures (src/calendar_gen.py)")
try:
    from src.calendar_gen import filter_fixtures
    from src.data import STATIC_ALL_FIXTURES, GROUPS

    # Scenario: no teams, no flags → 0 fixtures
    result = filter_fixtures(STATIC_ALL_FIXTURES, frozenset(), False, False)
    check("no teams, no flags → 0", len(result) == 0, f"got {len(result)}")

    # Scenario: no teams, include_all_groups → all 72 group fixtures
    result = filter_fixtures(STATIC_ALL_FIXTURES, frozenset(), True, False)
    check("no teams, include_all_groups=True → 72", len(result) == 72, f"got {len(result)}")

    # Scenario: no teams, include_knockout → all 32 knockout fixtures
    result = filter_fixtures(STATIC_ALL_FIXTURES, frozenset(), False, True)
    check("no teams, include_knockout=True → 32", len(result) == 32, f"got {len(result)}")

    # Scenario: England selected, no flags → only England group games (3 fixtures)
    result = filter_fixtures(STATIC_ALL_FIXTURES, frozenset(["England"]), False, False)
    check("England only → 3 group fixtures", len(result) == 3, f"got {len(result)}: {[(f['home'],f['away']) for f in result]}")
    check("all England fixtures have England", all("England" in (f["home"], f["away"]) for f in result))

    # Scenario: England + Croatia → 3 + 3 - 1 shared game = 5
    result = filter_fixtures(STATIC_ALL_FIXTURES, frozenset(["England", "Croatia"]), False, False)
    check("England + Croatia → 5 fixtures", len(result) == 5, f"got {len(result)}: {[(f['home'],f['away']) for f in result]}")

    # Scenario: England selected, include_all_groups=True → 72 (all group games)
    result = filter_fixtures(STATIC_ALL_FIXTURES, frozenset(["England"]), True, False)
    check("England + include_all_groups → 72", len(result) == 72, f"got {len(result)}")

    # Scenario: England, include_knockout → 3 group + 32 knockout
    result = filter_fixtures(STATIC_ALL_FIXTURES, frozenset(["England"]), False, True)
    check("England + include_knockout → 35", len(result) == 35, f"got {len(result)}")

    # Verify no TBD fixtures sneak into group-only results
    result = filter_fixtures(STATIC_ALL_FIXTURES, frozenset(["England"]), False, False)
    check("no TBD fixtures in England-only result", all(f["home"] != "TBD" for f in result))

except Exception as e:
    print(f"  ✗ ERROR: {e}")
    traceback.print_exc()


# ─────────────────────────────────────────────────────────────────────────────
# 3. build_calendar
# ─────────────────────────────────────────────────────────────────────────────
print("\n[3] build_calendar (src/calendar_gen.py)")
try:
    from src.calendar_gen import build_calendar, filter_fixtures
    from src.data import STATIC_ALL_FIXTURES

    selected_teams = frozenset(["England", "France"])
    fixtures = filter_fixtures(STATIC_ALL_FIXTURES, selected_teams, False, False)
    ics_bytes = build_calendar(
        fixtures=fixtures,
        selected_teams=selected_teams,
        team_labels={"England": "My team", "France": ""},
        player_selections={"England": ["Harry Kane"], "France": []},
        player_labels={"England": {"Harry Kane": "Sweepstake"}, "France": {}},
    )
    check("returns bytes", isinstance(ics_bytes, bytes))
    check("is valid ICS", ics_bytes.startswith(b"BEGIN:VCALENDAR"))
    check("contains VEVENT", b"BEGIN:VEVENT" in ics_bytes)
    check("contains England", b"England" in ics_bytes)
    check("contains team label", b"My team" in ics_bytes)
    check("contains Harry Kane", b"Harry Kane" in ics_bytes)
    check("contains player label", b"Sweepstake" in ics_bytes)

    # Count events: England has 3 group fixtures, France has 3 → no overlap → 6
    event_count = ics_bytes.count(b"BEGIN:VEVENT")
    check("6 events for England+France (no overlap)", event_count == 6, f"got {event_count}")

    # Knockout included
    fixtures_k = filter_fixtures(STATIC_ALL_FIXTURES, selected_teams, False, True)
    ics_k = build_calendar(
        fixtures=fixtures_k,
        selected_teams=selected_teams,
        team_labels={},
        player_selections={},
        player_labels={},
    )
    # TBD events are always included when include_knockout=True
    check("knockout events included", ics_k.count(b"BEGIN:VEVENT") > 6)

except Exception as e:
    print(f"  ✗ ERROR: {e}")
    traceback.print_exc()


# ─────────────────────────────────────────────────────────────────────────────
# 4. hydrate_fixtures (ISO string → datetime)
# ─────────────────────────────────────────────────────────────────────────────
print("\n[4] hydrate_fixtures (src/fetcher.py)")
try:
    from src.fetcher import hydrate_fixtures

    raw = [
        {
            "id": 999,
            "stage": "Group A",
            "matchday": 1,
            "home": "Team A",
            "away": "Team B",
            "start": "2026-06-11T20:00:00+00:00",
            "end": "2026-06-11T22:00:00+00:00",
            "venue": "Test Stadium",
            "group": "A",
            "status": "SCHEDULED",
        }
    ]
    hydrated = hydrate_fixtures(raw)
    check("returns list", isinstance(hydrated, list))
    check("preserves fixture", len(hydrated) == 1)
    f = hydrated[0]
    check("start is datetime", isinstance(f["start"], datetime))
    check("start is UTC-aware", f["start"].tzinfo is not None)
    check("start value correct", f["start"].hour == 20)

except Exception as e:
    print(f"  ✗ ERROR: {e}")
    traceback.print_exc()


# ─────────────────────────────────────────────────────────────────────────────
# 5. derive_groups_from_fixtures
# ─────────────────────────────────────────────────────────────────────────────
print("\n[5] derive_groups_from_fixtures (src/fetcher.py)")
try:
    from src.fetcher import derive_groups_from_fixtures
    from src.data import STATIC_GROUP_FIXTURES

    groups = derive_groups_from_fixtures(STATIC_GROUP_FIXTURES)
    check("returns dict", isinstance(groups, dict))
    check("12 groups derived", len(groups) == 12, f"got {len(groups)}")
    check("Group L contains England", "England" in groups.get("L", []))
    check("each group has 4 teams", all(len(v) == 4 for v in groups.values()),
          str({k: len(v) for k, v in groups.items() if len(v) != 4}))

    # Should return None or {} for knockout-only fixtures
    from src.data import STATIC_KNOCKOUT_FIXTURES
    groups_ko = derive_groups_from_fixtures(STATIC_KNOCKOUT_FIXTURES)
    check("knockout-only fixtures → empty/None", not groups_ko)

except Exception as e:
    print(f"  ✗ ERROR: {e}")
    traceback.print_exc()


# ─────────────────────────────────────────────────────────────────────────────
# 6. Live fetch (network — may fail offline)
# ─────────────────────────────────────────────────────────────────────────────
print("\n[6] Live fetch (network — skip if offline)")
try:
    from src.fetcher import get_fixtures, get_squads, _load_cache

    print("  Trying ESPN fixtures…")
    fixtures, ts = get_fixtures()
    if fixtures:
        check("got fixtures", len(fixtures) > 0, f"{len(fixtures)} fixtures")
        check("fixture has start datetime", isinstance(fixtures[0]["start"], (str, datetime)))
        check("has timestamp", ts is not None)
    else:
        print("  ⚠ No live fixtures (ESPN unreachable or no API key) — skipping")

    print("  Trying ESPN/Wikipedia squads…")
    squads, ts2 = get_squads()
    if squads:
        check("got squads", len(squads) > 0, f"{len(squads)} teams")
        # Pick any team and verify structure
        sample_team = next(iter(squads))
        sample_squad = squads[sample_team]
        check("squad has GK key", "GK" in sample_squad, f"keys: {list(sample_squad.keys())}")
        check("GK list is non-empty", len(sample_squad.get("GK", [])) > 0)
        check("has timestamp", ts2 is not None)
    else:
        print("  ⚠ No squads fetched — skipping squad checks")

except Exception as e:
    print(f"  ⚠ Network fetch error (may be offline): {e}")


# ─────────────────────────────────────────────────────────────────────────────
# Summary
# ─────────────────────────────────────────────────────────────────────────────
print("\n" + "=" * 60)
passed = sum(1 for r in results if r[0] == PASS)
failed = sum(1 for r in results if r[0] == FAIL)
print(f"Results: {passed} passed, {failed} failed")
if failed:
    print("\nFailed tests:")
    for status, name, detail in results:
        if status == FAIL:
            print(f"  ✗ {name}" + (f": {detail}" if detail else ""))
    sys.exit(1)
else:
    print("All tests passed!")
