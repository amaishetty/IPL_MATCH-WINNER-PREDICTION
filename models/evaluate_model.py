"""
evaluate_model.py
-----------------
Loads the saved model and evaluates it with detailed metrics,
confusion matrix, and feature importance (if available).

Usage:
    python models/evaluate_model.py
"""

import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import joblib
import numpy  as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")          # headless backend
import matplotlib.pyplot as plt

from sklearn.model_selection import train_test_split
from sklearn.metrics import (
    accuracy_score, classification_report,
    confusion_matrix, ConfusionMatrixDisplay, roc_auc_score, roc_curve
)

from models.feature_engineering import load_matches, build_features, FEATURE_COLS

SAVED_DIR  = os.path.join(os.path.dirname(__file__), "..", "saved_models")
MODEL_PATH = os.path.join(SAVED_DIR, "winner_prediction.pkl")
META_PATH  = os.path.join(SAVED_DIR, "model_meta.pkl")
REPORT_DIR = os.path.join(os.path.dirname(__file__), "..", "static", "reports")


def evaluate():
    if not os.path.exists(MODEL_PATH):
        print("No saved model found. Run train_model.py first.")
        sys.exit(1)

    model = joblib.load(MODEL_PATH)
    meta  = joblib.load(META_PATH)

    print("=" * 55)
    print(f"  Evaluating: {meta['model_name']}")
    print("=" * 55)

    df_raw  = load_matches()
    df_feat = build_features(df_raw)
    X = df_feat[FEATURE_COLS].values
    y = df_feat["target"].values

    _, X_test, _, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42, stratify=y
    )

    y_pred  = model.predict(X_test)
    y_proba = model.predict_proba(X_test)[:, 1]

    acc = accuracy_score(y_test, y_pred)
    auc = roc_auc_score(y_test, y_proba)

    print(f"\n  Accuracy : {acc:.4f}  ({acc*100:.1f}%)")
    print(f"  ROC-AUC  : {auc:.4f}\n")
    print(classification_report(y_test, y_pred,
                                 target_names=["Team 2 wins", "Team 1 wins"]))

    # ── Confusion matrix ──────────────────────
    os.makedirs(REPORT_DIR, exist_ok=True)

    cm  = confusion_matrix(y_test, y_pred)
    fig, axes = plt.subplots(1, 2, figsize=(12, 4))

    ConfusionMatrixDisplay(cm, display_labels=["Team 2", "Team 1"]).plot(ax=axes[0])
    axes[0].set_title("Confusion Matrix")

    # ROC curve
    fpr, tpr, _ = roc_curve(y_test, y_proba)
    axes[1].plot(fpr, tpr, label=f"AUC = {auc:.3f}")
    axes[1].plot([0, 1], [0, 1], "k--")
    axes[1].set_xlabel("False Positive Rate")
    axes[1].set_ylabel("True Positive Rate")
    axes[1].set_title("ROC Curve")
    axes[1].legend()

    plt.tight_layout()
    plot_path = os.path.join(REPORT_DIR, "evaluation.png")
    plt.savefig(plot_path, dpi=120)
    print(f"  Plots saved → {plot_path}")

    # ── Feature importance (tree-based models) ─
    clf = model  # may be Pipeline
    if hasattr(model, "named_steps"):
        clf = model.named_steps.get("clf", model)

    if hasattr(clf, "feature_importances_"):
        print("\n  Top-10 Feature Importances:")
        importances = clf.feature_importances_
        idx = np.argsort(importances)[::-1][:10]
        for rank, i in enumerate(idx, 1):
            print(f"    {rank:2}. {FEATURE_COLS[i]:<20} {importances[i]:.4f}")


if __name__ == "__main__":
    evaluate()
