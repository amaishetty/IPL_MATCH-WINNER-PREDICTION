"""
feature_engineering.py
-----------------------
Loads raw match data from MySQL and builds the feature matrix
used for model training.

Upgrade (squad-based):
  - compute_batting_rating / compute_bowling_rating / compute_fielding_rating
    derive normalised 0-10 ratings from raw player_stats on-the-fly.
  - build_features now adds team1/2 batting/bowling/fielding strength columns
    (approximated from the team's season roster for historical training).
"""

import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pandas as pd
from config.database import fetch_all


# ──────────────────────────────────────────────
# 1. Raw data loaders
# ──────────────────────────────────────────────

def load_matches() -> pd.DataFrame:
    """Return historical_matches joined with team/venue names."""
    rows = fetch_all("""
        SELECT
            hm.match_id,
            hm.season,
            hm.team1_id,
            hm.team2_id,
            hm.venue_id,
            hm.toss_winner  AS toss_winner_id,
            hm.toss_decision,
            hm.winner       AS winner_id,
            t1.team_name    AS team1_name,
            t2.team_name    AS team2_name,
            tw.team_name    AS toss_winner_name,
            w.team_name     AS winner_name,
            v.venue_name,
            v.pitch_type,
            v.avg_score,
            v.spin_support,
            v.pace_support,
            v.boundary_size
        FROM historical_matches hm
        JOIN teams  t1 ON hm.team1_id    = t1.team_id
        JOIN teams  t2 ON hm.team2_id    = t2.team_id
        JOIN teams  tw ON hm.toss_winner = tw.team_id
        JOIN teams   w ON hm.winner      = w.team_id
        JOIN venues  v ON hm.venue_id    = v.venue_id
        ORDER BY hm.match_id
    """)
    return pd.DataFrame(rows)


def load_teams() -> pd.DataFrame:
    rows = fetch_all("SELECT team_id, team_name, short_name FROM teams ORDER BY team_id")
    return pd.DataFrame(rows)


def load_venues() -> pd.DataFrame:
    rows = fetch_all("SELECT venue_id, venue_name, city FROM venues ORDER BY venue_id")
    return pd.DataFrame(rows)


# ──────────────────────────────────────────────
# 2. Player rating computation (on-the-fly)
# ──────────────────────────────────────────────

# DB role → simplified IPL role for pool assignment in JS
def map_ipl_role(role: str, bowling_style: str) -> str:
    """
    Returns one of:
      Batter | Batting Allrounder | Bowling Allrounder |
      Fast Bowler | Spinner | Wicket Keeper

    JavaScript then assigns each to the correct slot pools:
      Opener/Top Order/Middle Order  ← Batter + Batting Allrounder
      All Rounder                    ← Batting Allrounder + Bowling Allrounder
      Wicket Keeper                  ← Wicket Keeper
      Fast Bowler                    ← Fast Bowler + Bowling Allrounder
      Spinner                        ← Spinner + Bowling Allrounder
    """
    if role == "Wicketkeeper Batter":
        return "Wicket Keeper"
    if role == "Batting Allrounder":
        return "Batting Allrounder"
    if role == "Bowling Allrounder":
        # Distinguish spin-bowling vs pace-bowling allrounder
        bs = (bowling_style or "").lower()
        if any(x in bs for x in ["spin", "break", "orthodox", "wrist"]):
            return "Bowling Allrounder (Spin)"
        return "Bowling Allrounder"
    if role == "Bowler":
        bs = (bowling_style or "").lower()
        if any(x in bs for x in ["spin", "break", "orthodox", "wrist", "legbreak", "offbreak"]):
            return "Spinner"
        return "Fast Bowler"
    # role == "Batter" or anything else → generic batter
    return "Batter"


def compute_batting_rating(runs, average, strike_rate) -> float:
    """
    Batting rating 0–10 from raw stats.
    Formula: weighted blend of normalised runs, average, strike_rate.
    Accepts decimal.Decimal or float/int from MySQL.
    """
    runs, average, strike_rate = float(runs or 0), float(average or 0), float(strike_rate or 0)
    # Normalise (rough IPL-scale maxima: runs≈8000, avg≈60, sr≈220)
    r = min(runs / 8000.0, 1.0)
    a = min(average / 60.0, 1.0)
    s = min(strike_rate / 220.0, 1.0)
    raw = 0.40 * r + 0.35 * a + 0.25 * s
    return round(raw * 10, 2)


def compute_bowling_rating(wickets, economy, matches) -> float:
    """
    Bowling rating 0–10 from raw stats.
    Formula: wickets per match (normalised) + inverted economy contribution.
    Accepts decimal.Decimal or float/int from MySQL.
    """
    wickets, economy, matches = float(wickets or 0), float(economy or 0), float(matches or 0)
    if matches == 0:
        return 0.0
    wpm = wickets / matches  # wickets per match, max ~2
    wpm_norm = min(wpm / 2.0, 1.0)
    eco_norm  = max(0.0, 1.0 - (economy - 5.0) / 10.0) if economy > 0 else 0.0
    raw = 0.55 * wpm_norm + 0.45 * eco_norm
    return round(raw * 10, 2)


def compute_fielding_rating(matches) -> float:
    """
    Simple fielding proxy: experience normalised (more matches → better fielder).
    Max ~300 IPL matches. Accepts decimal.Decimal or float/int from MySQL.
    """
    matches = float(matches or 0)
    return round(min(matches / 300.0, 1.0) * 10, 2)


def load_player_ratings(team_id: int = None, season: str = None) -> pd.DataFrame:
    """
    Load players with computed batting/bowling/fielding ratings.
    If team_id and season given, filters to that team's season squad.
    """
    if team_id and season:
        rows = fetch_all("""
            SELECT
                p.player_id,
                p.player_name,
                p.role,
                p.bowling_style,
                ps.matches,
                ps.runs,
                ps.average,
                ps.strike_rate,
                ps.wickets,
                ps.economy
            FROM players p
            JOIN team_player tp ON p.player_id = tp.player_id
            JOIN player_stats ps ON p.player_id = ps.player_id
            WHERE tp.team_id = %s AND tp.season = %s
        """, (team_id, season))
    else:
        rows = fetch_all("""
            SELECT
                p.player_id,
                p.player_name,
                p.role,
                p.bowling_style,
                ps.matches,
                ps.runs,
                ps.average,
                ps.strike_rate,
                ps.wickets,
                ps.economy
            FROM players p
            JOIN player_stats ps ON p.player_id = ps.player_id
        """)

    df = pd.DataFrame(rows)
    if df.empty:
        return df

    df["batting_rating"]  = df.apply(
        lambda r: compute_batting_rating(r["runs"], r["average"], r["strike_rate"]), axis=1
    )
    df["bowling_rating"]  = df.apply(
        lambda r: compute_bowling_rating(r["wickets"], r["economy"], r["matches"]), axis=1
    )
    df["fielding_rating"] = df["matches"].apply(compute_fielding_rating)
    df["ipl_role"]        = df.apply(
        lambda r: map_ipl_role(r["role"], r["bowling_style"]), axis=1
    )
    return df


# ──────────────────────────────────────────────
# 3. Team strength from a list of player rows
# ──────────────────────────────────────────────

def compute_squad_strengths(player_rows: list) -> dict:
    """
    Given a list of player dicts (each with batting_rating, bowling_rating,
    fielding_rating), return summed team strengths.
    """
    if not player_rows:
        return {"batting": 5.0, "bowling": 5.0, "fielding": 5.0}
    batting  = sum(p.get("batting_rating", 0)  for p in player_rows)
    bowling  = sum(p.get("bowling_rating", 0)  for p in player_rows)
    fielding = sum(p.get("fielding_rating", 0) for p in player_rows)
    return {"batting": round(batting, 2), "bowling": round(bowling, 2), "fielding": round(fielding, 2)}


# ──────────────────────────────────────────────
# 4. Computed / derived historical features
# ──────────────────────────────────────────────

def compute_win_rates(df: pd.DataFrame) -> dict:
    """Returns { team_id: win_rate } based on full history."""
    all_teams = pd.concat([df["team1_id"], df["team2_id"]]).unique()
    rates = {}
    for tid in all_teams:
        played = df[(df["team1_id"] == tid) | (df["team2_id"] == tid)].shape[0]
        won    = df[df["winner_id"] == tid].shape[0]
        rates[tid] = round(won / played, 4) if played else 0.0
    return rates


def compute_head_to_head(df: pd.DataFrame) -> dict:
    """Returns { (team_a_id, team_b_id): win_rate_of_team_a } (smaller id first)."""
    h2h = {}
    pairs = df.apply(
        lambda r: (min(r["team1_id"], r["team2_id"]),
                   max(r["team1_id"], r["team2_id"])),
        axis=1
    ).unique()

    for (a, b) in pairs:
        subset = df[((df["team1_id"] == a) & (df["team2_id"] == b)) |
                    ((df["team1_id"] == b) & (df["team2_id"] == a))]
        total  = len(subset)
        a_wins = (subset["winner_id"] == a).sum()
        h2h[(a, b)] = round(a_wins / total, 4) if total else 0.5
    return h2h


def compute_recent_form(df: pd.DataFrame, window: int = 5) -> dict:
    """Returns { team_id: wins_in_last_<window>_matches }."""
    form = {}
    all_teams = pd.concat([df["team1_id"], df["team2_id"]]).unique()
    for tid in all_teams:
        recent = df[(df["team1_id"] == tid) | (df["team2_id"] == tid)].tail(window)
        form[tid] = int((recent["winner_id"] == tid).sum())
    return form


def _season_team_strengths() -> dict:
    """
    Pre-compute (team_id, season) → {batting, bowling, fielding} strengths
    for use when building historical training features.
    Cached in memory after first call.
    """
    rows = fetch_all("""
        SELECT
            tp.team_id,
            tp.season,
            ps.runs,
            ps.average,
            ps.strike_rate,
            ps.wickets,
            ps.economy,
            ps.matches
        FROM team_player tp
        JOIN player_stats ps ON tp.player_id = ps.player_id
    """)
    from collections import defaultdict
    buckets = defaultdict(list)
    for r in rows:
        key = (r["team_id"], r["season"])
        buckets[key].append({
            "batting_rating" : compute_batting_rating(r["runs"], r["average"], r["strike_rate"]),
            "bowling_rating" : compute_bowling_rating(r["wickets"], r["economy"], r["matches"]),
            "fielding_rating": compute_fielding_rating(r["matches"]),
        })
    result = {}
    for key, players in buckets.items():
        result[key] = compute_squad_strengths(players)
    return result


# ──────────────────────────────────────────────
# 5. Build full feature dataframe
# ──────────────────────────────────────────────

SUPPORT_MAP  = {"Low": 0, "Medium": 1, "High": 2}
BOUNDARY_MAP = {"Small": 0, "Medium": 1, "Large": 2}
PITCH_MAP    = {"Balanced": 0, "Batting": 1, "Spin": 2, "Pace": 3}

def build_features(df: pd.DataFrame) -> pd.DataFrame:
    """
    Accepts raw dataframe from load_matches() and returns a
    feature-engineered dataframe ready for ML.
    Now includes team batting/bowling/fielding strengths.
    """
    win_rates  = compute_win_rates(df)
    h2h        = compute_head_to_head(df)
    form       = compute_recent_form(df)
    strengths  = _season_team_strengths()

    rows = []
    for _, r in df.iterrows():
        t1, t2 = r["team1_id"], r["team2_id"]
        tw     = r["toss_winner_id"]
        season = str(r["season"])

        h2h_key = (min(t1, t2), max(t1, t2))
        h2h_val = h2h.get(h2h_key, 0.5)
        if t1 > t2:
            h2h_val = 1 - h2h_val

        s1 = strengths.get((t1, season), {"batting": 5.0, "bowling": 5.0, "fielding": 5.0})
        s2 = strengths.get((t2, season), {"batting": 5.0, "bowling": 5.0, "fielding": 5.0})

        row = {
            # Core IDs
            "team1_id"     : t1,
            "team2_id"     : t2,
            "venue_id"     : r["venue_id"],
            # Toss
            "toss_winner"  : tw,
            "toss_decision": 0 if r["toss_decision"] == "Bat" else 1,
            "toss_is_team1": int(tw == t1),
            # Win rates
            "wr_team1"     : win_rates.get(t1, 0.5),
            "wr_team2"     : win_rates.get(t2, 0.5),
            # Recent form
            "form_team1"   : form.get(t1, 0),
            "form_team2"   : form.get(t2, 0),
            # Head-to-head (from team1 perspective)
            "h2h_team1"    : h2h_val,
            # Venue features
            "pitch_type"   : PITCH_MAP.get(r["pitch_type"], 0),
            "avg_score"    : r["avg_score"] if r["avg_score"] else 160,
            "spin_support" : SUPPORT_MAP.get(str(r["spin_support"]), 1),
            "pace_support" : SUPPORT_MAP.get(str(r["pace_support"]), 1),
            "boundary_size": BOUNDARY_MAP.get(str(r["boundary_size"]), 1),
            # Squad strength features (NEW)
            "t1_batting"   : s1["batting"],
            "t1_bowling"   : s1["bowling"],
            "t1_fielding"  : s1["fielding"],
            "t2_batting"   : s2["batting"],
            "t2_bowling"   : s2["bowling"],
            "t2_fielding"  : s2["fielding"],
            # Target
            "target"       : int(r["winner_id"] == t1),
        }
        rows.append(row)

    return pd.DataFrame(rows)


FEATURE_COLS = [
    "team1_id", "team2_id", "venue_id",
    "toss_winner", "toss_decision", "toss_is_team1",
    "wr_team1", "wr_team2",
    "form_team1", "form_team2",
    "h2h_team1",
    "pitch_type", "avg_score",
    "spin_support", "pace_support", "boundary_size",
    # Squad strength (NEW)
    "t1_batting", "t1_bowling", "t1_fielding",
    "t2_batting", "t2_bowling", "t2_fielding",
]


if __name__ == "__main__":
    df_raw = load_matches()
    print(f"Loaded {len(df_raw)} matches")

    df_feat = build_features(df_raw)
    print(df_feat.head())
    print(f"\nFeature columns: {FEATURE_COLS}")
    print(f"Target distribution:\n{df_feat['target'].value_counts()}")
