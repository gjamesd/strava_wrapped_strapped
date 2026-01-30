# Strapped - Unofficial Strava Wrapped

Your year in miles, hours, and kudos without Strava Premium.

## Setup

1. Install dependencies: `pip install -r requirements.txt`
2. Set up Streamlit secrets (`.streamlit/secrets.toml`) or environment variables:
   - `STRAVA_CLIENT_ID`
   - `STRAVA_CLIENT_SECRET`
   - `APP_URL` (for local: `http://localhost:8501`)
3. Run: `streamlit run app.py`

## Privacy

Uses Strava's official API with OAuth 2.0. No passwords stored. Tokens only in browser session.
