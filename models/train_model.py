"""
train_model.py
--------------
Trains multiple classifiers on IPL match data (with squad strength features),
picks the best by cross-validated accuracy, and saves it.

Usage:
    python models/train_model.py
"""

import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import joblib
import numpy  as np
import pandas as pd

from sklearn.model_selection    import train_test_split, cross_val_score, StratifiedKFold
from sklearn.linear_model       import LogisticRegression
from sklearn.ensemble           import RandomForestClassifier, GradientBoostingClassifier
from sklearn.preprocessing      import StandardScaler
from sklearn.pipeline           import Pipeline
from sklearn.metrics            import accuracy_score, classification_report

try:
    from xgboost  import XGBClassifier
    HAS_XGB = True
except ImportError:
    HAS_XGB = False

try:
    from lightgbm import LGBMClassifier
    HAS_LGBM = True
except ImportError:
    HAS_LGBM = False

from models.feature_engineering import (
    load_matches, build_features, FEATURE_COLS,
    compute_win_rates, compute_head_to_head, compute_recent_form
)

SAVED_MODELS_DIR = os.path.join(os.path.dirname(__file__), "..", "saved_models")
MODEL_PATH       = os.path.join(SAVED_MODELS_DIR, "winner_prediction.pkl")
META_PATH        = os.path.join(SAVED_MODELS_DIR, "model_meta.pkl")


# ──────────────────────────────────────────────
# 1. Candidate models
# ──────────────────────────────────────────────

def get_candidates():
    candidates = {
        "Logistic Regression": Pipeline([
            ("scaler", StandardScaler()),
            ("clf",    LogisticRegression(max_iter=1000, random_state=42))
        ]),
        "Random Forest": RandomForestClassifier(
            n_estimators=300,
            max_depth=8,
            min_samples_leaf=4,
            random_state=42,
            n_jobs=-1
        ),
        "Gradient Boosting": GradientBoostingClassifier(
            n_estimators=200,
            learning_rate=0.05,
            max_depth=4,
            random_state=42
        ),
    }
    if HAS_XGB:
        candidates["XGBoost"] = XGBClassifier(
            n_estimators=300,
            learning_rate=0.05,
            max_depth=5,
            eval_metric="logloss",
            random_state=42,
            n_jobs=-1
        )
    if HAS_LGBM:
        candidates["LightGBM"] = LGBMClassifier(
            n_estimators=300,
            learning_rate=0.05,
            max_depth=5,
            random_state=42,
            n_jobs=-1,
            verbose=-1
        )
    return candidates


# ──────────────────────────────────────────────
# 2. Train & select best model
# ──────────────────────────────────────────────

def train():
    print("=" * 60)
    print("  IPL Winner Prediction – Model Training (Squad-Enhanced)")
    print("=" * 60)

    # ── Load data ──────────────────────────────
    print("\n[1] Loading match data from MySQL …")
    df_raw = load_matches()
    if df_raw.empty:
        print("ERROR: No data returned from database. Check your DB connection.")
        sys.exit(1)
    print(f"    {len(df_raw)} matches loaded.")

    # ── Feature engineering ────────────────────
    print("[2] Engineering features (including squad strengths) …")
    df_feat = build_features(df_raw)
    X = df_feat[FEATURE_COLS].values
    y = df_feat["target"].values
    print(f"    Shape: {X.shape}  |  Class balance: {y.mean():.2%} team1 wins")
    print(f"    Features: {FEATURE_COLS}")

    # ── Train / test split ─────────────────────
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42, stratify=y
    )

    # ── Cross-validate each candidate ──────────
    print("\n[3] Cross-validating candidates …\n")
    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    results = {}

    for name, model in get_candidates().items():
        scores = cross_val_score(model, X_train, y_train, cv=cv,
                                 scoring="accuracy", n_jobs=-1)
        results[name] = scores
        print(f"    {name:<25} CV Acc: {scores.mean():.4f} ± {scores.std():.4f}")

    # ── Pick best ─────────────────────────────
    best_name  = max(results, key=lambda k: results[k].mean())
    best_model = get_candidates()[best_name]
    print(f"\n  [OK] Best model: {best_name}")

    # ── Final fit on full training data ───────
    print("[4] Training best model on full train split …")
    best_model.fit(X_train, y_train)

    # ── Evaluate on test set ──────────────────
    print("[5] Evaluating on held-out test set …\n")
    y_pred = best_model.predict(X_test)
    acc    = accuracy_score(y_test, y_pred)
    print(f"    Test Accuracy : {acc:.4f}  ({acc*100:.1f}%)\n")
    print(classification_report(y_test, y_pred,
                                 target_names=["Team 2 wins", "Team 1 wins"]))

    # ── Save ─────────────────────────────────
    os.makedirs(SAVED_MODELS_DIR, exist_ok=True)
    joblib.dump(best_model, MODEL_PATH)

    meta = {
        "model_name"  : best_name,
        "accuracy"    : acc,
        "feature_cols": FEATURE_COLS,
        "win_rates"   : compute_win_rates(df_raw),
        "h2h"         : compute_head_to_head(df_raw),
        "recent_form" : compute_recent_form(df_raw),
    }
    joblib.dump(meta, META_PATH)

    print(f"\n  Model saved  → {MODEL_PATH}")
    print(f"  Meta  saved  → {META_PATH}")
    print("\n" + "=" * 60)


if __name__ == "__main__":
    train()
