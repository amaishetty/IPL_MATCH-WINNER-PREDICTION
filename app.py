"""
app.py
------
Flask web application for Advanced IPL Winner Prediction.

Routes:
  GET  /                 → Squad-selection prediction form
  POST /predict          → Returns full prediction report
  GET  /api/players      → JSON: players for a given team & season
  GET  /api/teams        → JSON: all teams
  GET  /about            → Project info page
"""

import os, sys
import joblib
import numpy as np
from flask import Flask, render_template, request, jsonify

sys.path.insert(0, os.path.dirname(__file__))
from config.database import fetch_all
from models.feature_engineering import (
    FEATURE_COLS, SUPPORT_MAP, BOUNDARY_MAP, PITCH_MAP,
    compute_batting_rating, compute_bowling_rating, compute_fielding_rating,
    map_ipl_role, compute_squad_strengths
)

app = Flask(__name__)

# ──────────────────────────────────────────────
# Load model + metadata at startup
# ──────────────────────────────────────────────
SAVED_DIR  = os.path.join(os.path.dirname(__file__), "saved_models")
MODEL_PATH = os.path.join(SAVED_DIR, "winner_prediction.pkl")
META_PATH  = os.path.join(SAVED_DIR, "model_meta.pkl")

model = None
meta  = {}

def load_model():
    global model, meta
    if os.path.exists(MODEL_PATH) and os.path.exists(META_PATH):
        model = joblib.load(MODEL_PATH)
        meta  = joblib.load(META_PATH)
        print(f"[app] Model loaded: {meta.get('model_name')}  "
              f"(acc={meta.get('accuracy', 0):.2%})")
    else:
        print("[app] WARNING: No saved model found. Run train_model.py first.")

load_model()


# ──────────────────────────────────────────────
# Helpers
# ──────────────────────────────────────────────

DEFAULT_SEASON = "2026"

# Match format multipliers for score prediction
FORMAT_OVERS = {
    "T20": 20,
    "T10": 10,
    "ODI": 50,
}
FORMAT_LABELS = {
    "T20": "T20 (20 Overs)",
    "T10": "T10 (10 Overs)",
    "ODI": "ODI-style (50 Overs)",
}

def get_teams():
    return fetch_all("SELECT team_id, team_name, short_name FROM teams ORDER BY team_name")

def get_venues():
    return fetch_all("""
        SELECT venue_id, venue_name, city,
               pitch_type, avg_score,
               spin_support, pace_support, boundary_size
        FROM venues ORDER BY venue_name
    """)

def get_players_for_team(team_id: int, season: str = DEFAULT_SEASON) -> list:
    """Return ALL players who have EVER played for a team (all seasons), with computed ratings."""
    rows = fetch_all("""
        SELECT DISTINCT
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
        WHERE tp.team_id = ?
        ORDER BY p.player_name
    """, (team_id,))

    # Fetch ALL seasons each player has played for this specific team
    season_rows = fetch_all("""
        SELECT player_id, GROUP_CONCAT(season ORDER BY season SEPARATOR ',') AS seasons
        FROM team_player
        WHERE team_id = ?
        GROUP BY player_id
    """, (team_id,))
    season_map = {r["player_id"]: r["seasons"].split(",") if r["seasons"] else [] for r in season_rows}

    for r in rows:
        r["batting_rating"]  = compute_batting_rating(
            r["runs"], r["average"], r["strike_rate"]
        )
        r["bowling_rating"]  = compute_bowling_rating(
            r["wickets"], r["economy"], r["matches"]
        )
        r["fielding_rating"] = compute_fielding_rating(r["matches"])
        r["ipl_role"]        = map_ipl_role(r["role"], r["bowling_style"])
        r["seasons"]         = season_map.get(r["player_id"], [])
    return rows


def build_input_vector(
    team1_id, team2_id, venue_id,
    toss_winner_id, toss_decision,
    win_rates, h2h, recent_form,
    venue_row,
    squad1_strengths: dict,
    squad2_strengths: dict
):
    """Convert form inputs into the feature vector expected by the model."""
    t1, t2, tw = int(team1_id), int(team2_id), int(toss_winner_id)

    h2h_key = (min(t1, t2), max(t1, t2))
    h2h_val = h2h.get(h2h_key, 0.5)
    if t1 > t2:
        h2h_val = 1 - h2h_val

    feat = {
        "team1_id"     : t1,
        "team2_id"     : t2,
        "venue_id"     : int(venue_id),
        "toss_winner"  : tw,
        "toss_decision": 0 if toss_decision == "Bat" else 1,
        "toss_is_team1": int(tw == t1),
        "wr_team1"     : win_rates.get(t1, 0.5),
        "wr_team2"     : win_rates.get(t2, 0.5),
        "form_team1"   : recent_form.get(t1, 0),
        "form_team2"   : recent_form.get(t2, 0),
        "h2h_team1"    : h2h_val,
        "pitch_type"   : PITCH_MAP.get(venue_row.get("pitch_type", "Balanced"), 0),
        "avg_score"    : venue_row.get("avg_score") or 160,
        "spin_support" : SUPPORT_MAP.get(str(venue_row.get("spin_support", "Medium")), 1),
        "pace_support" : SUPPORT_MAP.get(str(venue_row.get("pace_support", "Medium")), 1),
        "boundary_size": BOUNDARY_MAP.get(str(venue_row.get("boundary_size", "Medium")), 1),
        # Squad strength features
        "t1_batting"   : squad1_strengths.get("batting", 5.0),
        "t1_bowling"   : squad1_strengths.get("bowling", 5.0),
        "t1_fielding"  : squad1_strengths.get("fielding", 5.0),
        "t2_batting"   : squad2_strengths.get("batting", 5.0),
        "t2_bowling"   : squad2_strengths.get("bowling", 5.0),
        "t2_fielding"  : squad2_strengths.get("fielding", 5.0),
    }
    return np.array([feat[c] for c in FEATURE_COLS], dtype=float).reshape(1, -1)


def confidence_label(prob: float) -> str:
    if prob >= 0.70: return "High"
    if prob >= 0.55: return "Medium"
    return "Low"


def predict_player_of_match(players: list) -> dict:
    """
    Rank players by: 0.6*batting_rating + 0.3*(strike_rate/220*10) + 0.1*fielding_rating
    Return the highest scoring player dict.
    """
    best = None
    best_score = -1
    for p in players:
        sr_norm = min(float(p.get("strike_rate") or 0) / 220.0, 1.0) * 10
        score = (0.6 * p["batting_rating"]
                 + 0.3 * sr_norm
                 + 0.1 * p["fielding_rating"])
        if score > best_score:
            best_score = score
            best = p
    return best


def predict_top_scorer(batsmen: list) -> dict:
    """
    Predict top scorer from batting-focused players.
    Expected runs ≈ average * (strike_rate/100) * 0.4 (normalised for T20 ~20 overs).
    """
    best = None
    best_exp = -1
    for p in batsmen:
        avg = float(p.get("average") or 0)
        sr  = float(p.get("strike_rate") or 100)
        # T20 innings exposure factor ~ 0.3-0.6 depending on batting position
        exp = avg * (sr / 100) * 0.45
        if exp > best_exp:
            best_exp = exp
            best = dict(p)
            best["expected_runs"] = round(exp, 0)
    return best


def predict_top_wicket_taker(bowlers: list) -> dict:
    """
    Predict top wicket taker from bowling-focused players.
    Expected wickets ≈ (wickets/matches) * 1.2 (adjusted for T20 match).
    """
    best = None
    best_exp = -1
    for p in bowlers:
        matches = float(p.get("matches") or 1)
        wkts    = float(p.get("wickets") or 0)
        wpm = (wkts / matches) * 1.2 if matches > 0 else 0
        if wpm > best_exp:
            best_exp = wpm
            best = dict(p)
            best["expected_wickets"] = max(1, round(wpm, 0))
    return best


def predict_team_score(players: list, match_duration: str = "T20") -> int:
    """
    Predict expected total for a selected XI based on match format.

    Method:
      - Sort selected XI by batting_rating (desc) → positions 1-11
      - Each position gets a realistic ball allocation scaled by format overs
      - Expected runs = balls_faced × (strike_rate / 100)
      - Scaled by a consistency factor derived from batting average
      - Clamped to a realistic range per format
    """
    if not players:
        overs = FORMAT_OVERS.get(match_duration, 20)
        return round(overs * 7.5)  # default 7.5 rpo

    overs = FORMAT_OVERS.get(match_duration, 20)
    total_balls = overs * 6  # total balls in innings

    # Ball distribution per batting position — scaled to total_balls
    # T20 base: [24,22,20,17,14,10,6,3,2,1,1] = 120 balls
    t20_balls = [24, 22, 20, 17, 14, 10, 6, 3, 2, 1, 1]
    scale = total_balls / 120.0
    balls_per_pos = [max(1, round(b * scale)) for b in t20_balls]

    # Sort by batting_rating desc (best batters at top)
    xi = sorted(players, key=lambda p: float(p.get("batting_rating", 0) or 0), reverse=True)

    # Adjust consistency for longer formats (better averages matter more in ODI)
    avg_scale = 28.0 if match_duration == "T20" else (35.0 if match_duration == "ODI" else 22.0)
    cap_sr    = 220.0 if match_duration == "T20" else (150.0 if match_duration == "ODI" else 180.0)

    total = 0.0
    for i, p in enumerate(xi[:11]):
        balls   = balls_per_pos[i] if i < len(balls_per_pos) else 1
        avg     = float(p.get("average", 25) or 25)
        sr      = float(p.get("strike_rate", 120) or 120)
        if match_duration == "ODI":
            sr = min(sr, cap_sr)  # cap strike rate for ODI format
        consistency = min(avg / avg_scale, 1.6)
        exp_runs = balls * (sr / 100.0) * consistency
        total += exp_runs

    # Clamp to realistic range per format
    ranges = {
        "T20": (120, 240),
        "T10": (60,  130),
        "ODI": (200, 400),
    }
    lo, hi = ranges.get(match_duration, (120, 240))
    return max(lo, min(hi, round(total)))


# ──────────────────────────────────────────────
# Routes
# ──────────────────────────────────────────────

@app.route("/")
def index():
    teams  = get_teams()
    venues = get_venues()
    model_ready = model is not None
    model_name  = meta.get("model_name", "N/A")
    model_acc   = f"{meta.get('accuracy', 0)*100:.1f}%" if meta else "N/A"
    return render_template(
        "index.html",
        teams=teams,
        venues=venues,
        model_ready=model_ready,
        model_name=model_name,
        model_acc=model_acc,
        default_season=DEFAULT_SEASON
    )


@app.route("/api/players")
def api_players():
    """
    Return ALL players who have EVER played for a specific team across all seasons.
    If team_id is omitted, fall back to returning all players.
    """
    team_id = request.args.get("team_id", type=int)

    if team_id:
        # Fetch every player who has ever appeared for this franchise (any season)
        rows = fetch_all("""
            SELECT DISTINCT
                p.player_id,
                p.player_name,
                p.role,
                p.bowling_style,
                p.country,
                ps.matches,
                ps.runs,
                ps.average,
                ps.strike_rate,
                ps.wickets,
                ps.economy
            FROM players p
            JOIN team_player tp ON p.player_id = tp.player_id
            JOIN player_stats ps ON p.player_id = ps.player_id
            WHERE tp.team_id = ?
            ORDER BY p.player_name
        """, (team_id,))

        # Fetch full season history for each player with this team
        season_rows = fetch_all("""
            SELECT player_id, GROUP_CONCAT(season ORDER BY season SEPARATOR ',') AS seasons
            FROM team_player
            WHERE team_id = ?
            GROUP BY player_id
        """, (team_id,))
        season_map = {r["player_id"]: r["seasons"].split(",") if r["seasons"] else [] for r in season_rows}
    else:
        rows = fetch_all("""
            SELECT DISTINCT
                p.player_id,
                p.player_name,
                p.role,
                p.bowling_style,
                p.country,
                ps.matches,
                ps.runs,
                ps.average,
                ps.strike_rate,
                ps.wickets,
                ps.economy
            FROM players p
            JOIN player_stats ps ON p.player_id = ps.player_id
            ORDER BY p.player_name
        """)
        season_map = {}

    for r in rows:
        r["batting_rating"]  = compute_batting_rating(
            float(r["runs"] or 0), float(r["average"] or 0), float(r["strike_rate"] or 0)
        )
        r["bowling_rating"]  = compute_bowling_rating(
            float(r["wickets"] or 0), float(r["economy"] or 0), float(r["matches"] or 1)
        )
        r["fielding_rating"] = compute_fielding_rating(float(r["matches"] or 0))
        r["ipl_role"]        = map_ipl_role(r["role"], r["bowling_style"])
        r["seasons"]         = season_map.get(r["player_id"], [])
        for key in ["average", "strike_rate", "economy",
                    "batting_rating", "bowling_rating", "fielding_rating"]:
            r[key] = float(r.get(key) or 0)

    return jsonify(rows)


@app.route("/api/players/all")
def api_players_all():
    """
    Return ALL players from every franchise with their team info.
    Used by the 'All IPL' toggle in the player picker modal.
    Each player appears once with their most recent team assignment.
    """
    season = request.args.get("season", DEFAULT_SEASON)

    rows = fetch_all("""
        SELECT DISTINCT
            p.player_id,
            p.player_name,
            p.role,
            p.bowling_style,
            p.country,
            ps.matches,
            ps.runs,
            ps.average,
            ps.strike_rate,
            ps.wickets,
            ps.economy,
            t.team_name,
            t.short_name
        FROM players p
        JOIN player_stats  ps ON p.player_id = ps.player_id
        LEFT JOIN team_player tp ON p.player_id = tp.player_id
                                 AND tp.season = ?
        LEFT JOIN teams t ON tp.team_id = t.team_id
        ORDER BY p.player_name
    """, (season,))

    # De-duplicate: keep first occurrence per player_id
    seen = set()
    unique = []
    for r in rows:
        if r["player_id"] in seen:
            continue
        seen.add(r["player_id"])
        r["batting_rating"]  = compute_batting_rating(
            float(r["runs"] or 0),
            float(r["average"] or 0),
            float(r["strike_rate"] or 0)
        )
        r["bowling_rating"]  = compute_bowling_rating(
            float(r["wickets"] or 0),
            float(r["economy"] or 0),
            float(r["matches"] or 1)
        )
        r["fielding_rating"] = compute_fielding_rating(float(r["matches"] or 0))
        r["ipl_role"]        = map_ipl_role(r["role"], r["bowling_style"])
        for key in ["average", "strike_rate", "economy",
                    "batting_rating", "bowling_rating", "fielding_rating"]:
            r[key] = float(r.get(key) or 0)
        unique.append(r)

    return jsonify(unique)


@app.route("/predict", methods=["POST"])
def predict():
    if model is None:
        return render_template("result.html",
                               error="Model not trained yet. Run train_model.py first.")

    try:
        team1_id        = request.form["team1"]
        team2_id        = request.form["team2"]
        venue_id        = request.form["venue"]
        toss_winner_id  = request.form["toss_winner"]
        toss_decision   = request.form["toss_decision"]
        match_duration  = request.form.get("match_duration", "T20")

        # Feature weights from sliders (0-10 scale, normalise to 0-1)
        w_batting = float(request.form.get("w_batting", 7)) / 10.0
        w_bowling = float(request.form.get("w_bowling", 7)) / 10.0
        w_form    = float(request.form.get("w_form",    6)) / 10.0
        w_venue   = float(request.form.get("w_venue",   5)) / 10.0
        w_toss    = float(request.form.get("w_toss",    3)) / 10.0

        if team1_id == team2_id:
            return render_template("result.html",
                                   error="Team 1 and Team 2 cannot be the same.")

        # Collect selected player IDs from form
        # Form fields: t1_players[] and t2_players[]
        t1_player_ids = request.form.getlist("t1_players[]")
        t2_player_ids = request.form.getlist("t2_players[]")

        # Fetch player details for selected players
        def fetch_player_details(player_ids: list) -> list:
            if not player_ids:
                return []
            placeholders = ",".join(["?"] * len(player_ids))
            rows = fetch_all(f"""
                SELECT
                    p.player_id, p.player_name, p.role, p.bowling_style,
                    ps.matches, ps.runs, ps.average, ps.strike_rate,
                    ps.wickets, ps.economy
                FROM players p
                JOIN player_stats ps ON p.player_id = ps.player_id
                WHERE p.player_id IN ({placeholders})
            """, tuple(player_ids))
            for r in rows:
                r["batting_rating"]  = compute_batting_rating(
                    float(r["runs"]), float(r["average"] or 0), float(r["strike_rate"] or 0)
                )
                r["bowling_rating"]  = compute_bowling_rating(
                    float(r["wickets"]), float(r["economy"] or 0), float(r["matches"] or 1)
                )
                r["fielding_rating"] = compute_fielding_rating(float(r["matches"] or 0))
                r["ipl_role"]        = map_ipl_role(r["role"], r["bowling_style"])
                # Ensure JSON-safe floats
                for key in ["average", "strike_rate", "economy",
                             "batting_rating", "bowling_rating", "fielding_rating"]:
                    r[key] = float(r.get(key) or 0)
            return rows

        squad1 = fetch_player_details(t1_player_ids)
        squad2 = fetch_player_details(t2_player_ids)

        # Fall back to team season average if no players selected
        season = request.form.get("season", DEFAULT_SEASON)
        if not squad1:
            squad1 = get_players_for_team(int(team1_id), season)
        if not squad2:
            squad2 = get_players_for_team(int(team2_id), season)

        squad1_str = compute_squad_strengths(squad1)
        squad2_str = compute_squad_strengths(squad2)

        # Apply feature weight multipliers to squad strengths
        def apply_weights(s, wb, wbl):
            return {
                "batting":  round(s["batting"]  * wb,  2),
                "bowling":  round(s["bowling"]  * wbl, 2),
                "fielding": round(s["fielding"],        2),
            }
        squad1_str_w = apply_weights(squad1_str, w_batting, w_bowling)
        squad2_str_w = apply_weights(squad2_str, w_batting, w_bowling)

        # Fetch venue details
        venue_rows = fetch_all("SELECT * FROM venues WHERE venue_id = ?", (venue_id,))
        venue_row  = venue_rows[0] if venue_rows else {}

        # Build feature vector using weight-adjusted squad strengths
        X = build_input_vector(
            team1_id, team2_id, venue_id,
            toss_winner_id, toss_decision,
            meta.get("win_rates", {}),
            meta.get("h2h", {}),
            meta.get("recent_form", {}),
            venue_row,
            squad1_str_w,
            squad2_str_w
        )

        proba   = model.predict_proba(X)[0]
        p_team1 = float(proba[1])
        p_team2 = float(proba[0])

        # Apply toss weight bias (minor adjustment)
        toss_id = int(toss_winner_id)
        toss_bias = (w_toss - 0.3) * 0.05  # small nudge ±
        if toss_id == int(team1_id):
            p_team1 = min(0.97, p_team1 + toss_bias)
            p_team2 = max(0.03, 1.0 - p_team1)
        else:
            p_team2 = min(0.97, p_team2 + toss_bias)
            p_team1 = max(0.03, 1.0 - p_team2)

        winner_id   = int(team1_id) if p_team1 >= 0.5 else int(team2_id)
        winner_prob = max(p_team1, p_team2)

        # Team name lookup
        teams_map = {t["team_id"]: t for t in get_teams()}
        team1  = teams_map[int(team1_id)]
        team2  = teams_map[int(team2_id)]
        winner = teams_map[winner_id]

        # ── Player insights ─────────────────────────
        all_players = squad1 + squad2

        # Player of the Match – all players
        potm = predict_player_of_match(all_players)

        # Top run scorer – batters from both squads
        batters = [p for p in all_players
                   if p.get("ipl_role") in ("Opener", "Top Order", "Middle Order",
                                            "Wicket Keeper", "All Rounder",
                                            "Batter", "Batting Allrounder",
                                            "Wicket Keeper")]
        if not batters:
            batters = all_players  # fallback
        top_scorer = predict_top_scorer(batters) if batters else None

        # Top wicket taker – bowlers from both squads
        bowlers = [p for p in all_players
                   if p.get("ipl_role") in ("Fast Bowler", "Spinner", "All Rounder",
                                            "Bowling Allrounder", "Bowling Allrounder (Spin)")]
        if not bowlers:
            bowlers = all_players  # fallback
        top_bowler = predict_top_wicket_taker(bowlers) if bowlers else None

        # ── Predicted team totals (format-aware) ────────────────────
        team1_score = predict_team_score(squad1, match_duration)
        team2_score = predict_team_score(squad2, match_duration)

        # Compute win rate & form info for display
        win_rates   = meta.get("win_rates", {})
        recent_form = meta.get("recent_form", {})
        t1_wr  = round(win_rates.get(int(team1_id), 0.5) * 100, 1)
        t2_wr  = round(win_rates.get(int(team2_id), 0.5) * 100, 1)
        t1_frm = int(recent_form.get(int(team1_id), 0))
        t2_frm = int(recent_form.get(int(team2_id), 0))

        h2h     = meta.get("h2h", {})
        h2h_key = (min(int(team1_id), int(team2_id)), max(int(team1_id), int(team2_id)))
        h2h_t1  = round(h2h.get(h2h_key, 0.5) * 100, 1)
        if int(team1_id) > int(team2_id):
            h2h_t1 = round(100 - h2h_t1, 1)
        h2h_t2  = round(100 - h2h_t1, 1)

        return render_template(
            "result.html",
            team1=team1,
            team2=team2,
            winner=winner,
            p_team1=round(p_team1 * 100, 1),
            p_team2=round(p_team2 * 100, 1),
            confidence=confidence_label(winner_prob),
            model_name=meta.get("model_name", ""),
            toss_decision=toss_decision,
            toss_winner=teams_map[int(toss_winner_id)]["team_name"],
            venue_name=venue_row.get("venue_name", ""),
            venue_city=venue_row.get("city", ""),
            venue_pitch=venue_row.get("pitch_type", "Balanced"),
            venue_avgscore=venue_row.get("avg_score") or 160,
            venue_spin=venue_row.get("spin_support", "Medium"),
            venue_pace=venue_row.get("pace_support", "Medium"),
            venue_boundary=venue_row.get("boundary_size", "Medium"),
            match_duration=match_duration,
            match_duration_label=FORMAT_LABELS.get(match_duration, "T20"),
            squad1=squad1,
            squad2=squad2,
            squad1_str=squad1_str,
            squad2_str=squad2_str,
            potm=potm,
            top_scorer=top_scorer,
            top_bowler=top_bowler,
            team1_score=team1_score,
            team2_score=team2_score,
            t1_win_rate=t1_wr,
            t2_win_rate=t2_wr,
            t1_form=t1_frm,
            t2_form=t2_frm,
            h2h_t1=h2h_t1,
            h2h_t2=h2h_t2,
            w_batting=round(w_batting * 10),
            w_bowling=round(w_bowling * 10),
            w_form=round(w_form * 10),
            w_venue=round(w_venue * 10),
            w_toss=round(w_toss * 10),
        )

    except Exception as e:
        import traceback
        traceback.print_exc()
        return render_template("result.html", error=str(e))


@app.route("/api/predict", methods=["POST"])
def api_predict():
    """JSON API endpoint (for programmatic use)."""
    if model is None:
        return jsonify({"error": "Model not ready"}), 503

    data = request.get_json(force=True)
    try:
        venue_rows = fetch_all(
            "SELECT * FROM venues WHERE venue_id = ?", (data["venue_id"],)
        )
        venue_row = venue_rows[0] if venue_rows else {}

        squad1_str = data.get("squad1_strengths", {"batting": 5.0, "bowling": 5.0, "fielding": 5.0})
        squad2_str = data.get("squad2_strengths", {"batting": 5.0, "bowling": 5.0, "fielding": 5.0})

        X = build_input_vector(
            data["team1_id"], data["team2_id"], data["venue_id"],
            data["toss_winner_id"], data["toss_decision"],
            meta.get("win_rates", {}),
            meta.get("h2h", {}),
            meta.get("recent_form", {}),
            venue_row,
            squad1_str,
            squad2_str
        )
        proba   = model.predict_proba(X)[0]
        p_team1 = float(proba[1])
        winner_id = int(data["team1_id"]) if p_team1 >= 0.5 else int(data["team2_id"])
        return jsonify({
            "winner_team_id": winner_id,
            "p_team1_wins"  : round(p_team1, 4),
            "p_team2_wins"  : round(float(proba[0]), 4),
            "confidence"    : confidence_label(max(p_team1, float(proba[0]))),
            "model"         : meta.get("model_name"),
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 400


@app.route("/about")
def about():
    return render_template("about.html",
                           model_name=meta.get("model_name", "N/A"),
                           model_acc=f"{meta.get('accuracy', 0)*100:.1f}%")


if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=5000)
