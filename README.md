# FIFA World Cup 2026 — Calendar Builder

A Streamlit app to build a personalised `.ics` calendar for the 2026 FIFA World Cup.

Select the teams and players you care about, add optional labels (e.g. "my sweepstake pick"), and download a calendar file ready to import into Google Calendar, Apple Calendar, or Outlook.

## Features

- **Live data** — squads fetched from ESPN (all 48 teams, no API key needed), with Wikipedia as fallback
- **Live fixtures** — fetched from ESPN; optional [football-data.org](https://www.football-data.org/) key for richer data; static fallback if both are unavailable
- **Team selection** — grouped by draw group, with optional custom labels
- **Player selection** — per-team, by position (GK / DEF / MID / FWD), with optional labels
- **Knockout stage** — include placeholder events for all knockout rounds (teams auto-update as the tournament progresses via the live feed)
- **`.ics` download** — compatible with Google Calendar, Apple Calendar, and Outlook; all times in UTC

## Quick start

```bash
pip install -r requirements.txt
streamlit run app.py
```

Then open `http://localhost:8501` in your browser.

### Optional: live fixtures via football-data.org

Register for a free API key at [football-data.org](https://www.football-data.org/) and set it as an environment variable:

```bash
export FOOTBALL_DATA_API_KEY=your_key_here
```

Without it the app falls back to ESPN fixtures, which covers all group stage and knockout games.

## Data sources

| Data | Primary | Fallback |
|------|---------|----------|
| Squads | ESPN (no key) | Wikipedia |
| Fixtures | ESPN (no key) | football-data.org key → static |
| Groups | Derived from fixtures | Wikipedia → static |

Fetched data is cached to `data/cache/` (fixtures: 1 h TTL, squads/groups: 12 h TTL). Use the **Refresh all data** button in the sidebar to force a refresh.

## Running tests

```bash
python test_logic.py
```

Tests cover static data integrity, filter logic, calendar generation, fixture hydration, and live ESPN fetch (skips gracefully if offline).

## Project structure

```
app.py              # Streamlit UI
src/
  fetcher.py        # Live data fetching and caching (ESPN + Wikipedia)
  data.py           # Static fallback data (groups, fixtures)
  calendar_gen.py   # ICS calendar generation
test_logic.py       # Headless test suite
requirements.txt
```

## Importing the calendar

| App | How to import |
|-----|--------------|
| **Google Calendar** | Settings ⚙️ → Import & Export → Import → select `.ics` |
| **Apple Calendar** | Double-click the `.ics` file, or File → Import |
| **Outlook** | File → Open & Export → Import/Export → Import an iCalendar file |
