# IPL Winner Prediction System

End-to-end Machine Learning project: MySQL → Feature Engineering → XGBoost/LightGBM → Flask Web App.

---

## Quick Setup

### 1. Install dependencies
```bash
pip install -r requirements.txt
```

### 2. Import the database
```bash
mysql -u root -p < database/ipl_database.sql
```

### 3. Configure DB credentials
Edit `config/database.py` and set your MySQL password.

### 4. Train the model
```bash
python models/train_model.py
```
This auto-selects the best model (LR / Random Forest / GBM / XGBoost / LightGBM)
and saves it to `saved_models/winner_prediction.pkl`.

### 5. Evaluate (optional)
```bash
python models/evaluate_model.py
```

### 6. Launch the web app
```bash
python app.py
```
Open → http://127.0.0.1:5000

---

## Project Structure

```
IPL_Winner_Prediction/
├── app.py                      ← Flask application
├── requirements.txt
├── config/
│   └── database.py             ← MySQL connection helper
├── database/
│   └── ipl_database.sql        ← Full IPL dataset (2008–2026)
├── models/
│   ├── feature_engineering.py  ← Feature builder
│   ├── train_model.py          ← Training + model selection
│   └── evaluate_model.py       ← Metrics, confusion matrix, ROC
├── saved_models/
│   ├── winner_prediction.pkl   ← Saved model (after training)
│   └── model_meta.pkl          ← Win-rates, H2H, form caches
├── templates/
│   ├── index.html              ← Prediction form
│   ├── result.html             ← Result display
│   └── about.html              ← Project info
└── static/
    ├── css/style.css
    └── js/app.js
```

---

## Features Used

| Feature | Description |
|---|---|
| team1_id / team2_id | Label-encoded team identifiers |
| venue_id | Stadium identifier |
| toss_winner | Which team won the toss |
| toss_decision | Bat (0) or Bowl (1) |
| toss_is_team1 | 1 if toss winner is team1 |
| wr_team1 / wr_team2 | All-time win rates |
| form_team1 / form_team2 | Wins in last 5 matches |
| h2h_team1 | Head-to-head win rate for team1 |
| pitch_type | Balanced / Batting / Spin / Pace |
| avg_score | Average first-innings score at venue |
| spin_support | Low / Medium / High |
| pace_support | Low / Medium / High |
| boundary_size | Small / Medium / Large |

---

## API Endpoint

```
POST /api/predict
Content-Type: application/json

{
  "team1_id": 14,
  "team2_id": 1,
  "venue_id": 24,
  "toss_winner_id": 14,
  "toss_decision": "Bat"
}
```

Response:
```json
{
  "winner_team_id": 14,
  "p_team1_wins": 0.6812,
  "p_team2_wins": 0.3188,
  "confidence": "High",
  "model": "XGBoost"
}
```
