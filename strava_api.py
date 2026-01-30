from __future__ import annotations

import os
import time
import warnings
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

import pandas as pd
import streamlit as st
from geopy.exc import GeocoderServiceError, GeocoderTimedOut
from geopy.geocoders import Nominatim
from stravalib import Client
from stravalib.exc import RateLimitExceeded

warnings.filterwarnings("ignore", message="Unable to set attribute.*")

SCOPES = ["read", "activity:read_all"]
MAX_REQUESTS_PER_WINDOW = 200
WINDOW_DURATION = 15 * 60
REQUEST_DELAY = 0.05

_geocoder = None
_geocode_cache = {}


def _get_geocoder():
    global _geocoder
    if _geocoder is None:
        _geocoder = Nominatim(user_agent="strava_wrapped_app", timeout=10)
    return _geocoder


def _reverse_geocode(lat: float, lng: float) -> Optional[str]:
    cache_key = (round(lat, 2), round(lng, 2))
    if cache_key in _geocode_cache:
        return _geocode_cache[cache_key]
    
    try:
        location = _get_geocoder().reverse(f"{lat}, {lng}", language="en")
        if location and location.raw:
            address = location.raw.get("address", {})
            city = (address.get("city") or address.get("town") or 
                   address.get("village") or address.get("suburb") or
                   address.get("municipality") or address.get("county"))
            state = address.get("state")
            
            if city and state:
                result = f"{city}, {state}"
            elif city:
                result = city
            elif state:
                result = state
            else:
                result = None
            
            _geocode_cache[cache_key] = result
            time.sleep(0.1)
            return result
    except (GeocoderTimedOut, GeocoderServiceError):
        pass
    except (ValueError, KeyError, AttributeError):
        pass
    
    _geocode_cache[cache_key] = None
    return None


def _get_credentials():
    # Try Streamlit secrets first (for Streamlit Cloud), then env vars (for local)
    try:
        client_id = st.secrets.get("STRAVA_CLIENT_ID")
        client_secret = st.secrets.get("STRAVA_CLIENT_SECRET")
        if client_id and client_secret:
            return str(client_id), str(client_secret)
    except (AttributeError, KeyError, FileNotFoundError):
        pass
    
    client_id = os.environ.get("STRAVA_CLIENT_ID")
    client_secret = os.environ.get("STRAVA_CLIENT_SECRET")
    return client_id, client_secret


def get_client() -> Client:
    client_id, client_secret = _get_credentials()
    if not client_id or not client_secret:
        raise RuntimeError("Missing STRAVA_CLIENT_ID or STRAVA_CLIENT_SECRET. Set in Streamlit secrets or env vars.")
    client = Client()
    client.client_id = client_id
    client.client_secret = client_secret
    return client


def build_authorization_url(redirect_uri: str, state: Optional[str] = None) -> str:
    client = get_client()
    client_id, _ = _get_credentials()
    try:
        client_id_int = int(client_id)
    except (ValueError, TypeError):
        raise ValueError(
            f"STRAVA_CLIENT_ID must be a numeric value (e.g., 123456), "
            f"but got: {client_id}. Get your Client ID from https://www.strava.com/settings/api"
        )
    return client.authorization_url(
        client_id=client_id_int,
        redirect_uri=redirect_uri,
        scope=SCOPES,
        state=state,
        approval_prompt="auto",
    )


def exchange_code_for_tokens(code: str) -> Dict[str, Any]:
    client_id, client_secret = _get_credentials()
    if not client_id or not client_secret:
        raise RuntimeError("STRAVA_CLIENT_ID and STRAVA_CLIENT_SECRET required")
    
    try:
        client_id_int = int(client_id)
    except (ValueError, TypeError):
        raise ValueError(
            f"STRAVA_CLIENT_ID must be a numeric value (e.g., 123456), "
            f"but got: {client_id}. Get your Client ID from https://www.strava.com/settings/api"
        )
    
    client = get_client()
    token_response = client.exchange_code_for_token(
        client_id=client_id_int,
        client_secret=client_secret,
        code=code
    )
    return {
        "access_token": token_response["access_token"],
        "refresh_token": token_response["refresh_token"],
        "expires_at": token_response["expires_at"],
        "athlete": token_response.get("athlete"),
    }


def refresh_access_token(refresh_token: str) -> Dict[str, Any]:
    client_id, client_secret = _get_credentials()
    if not client_id or not client_secret:
        raise RuntimeError("STRAVA_CLIENT_ID and STRAVA_CLIENT_SECRET required")
    
    try:
        client_id_int = int(client_id)
    except (ValueError, TypeError):
        raise ValueError(
            f"STRAVA_CLIENT_ID must be a numeric value (e.g., 123456), "
            f"but got: {client_id}. Get your Client ID from https://www.strava.com/settings/api"
        )
    
    client = get_client()
    refresh_response = client.refresh_access_token(
        client_id=client_id_int,
        client_secret=client_secret,
        refresh_token=refresh_token
    )
    return {
        "access_token": refresh_response["access_token"],
        "refresh_token": refresh_response["refresh_token"],
        "expires_at": refresh_response["expires_at"],
    }


def _activity_to_row(activity, client: Optional[Client] = None, detailed_activity=None) -> Dict[str, Any]:
    distance_miles = float(activity.distance.num) / 1609.34 if activity.distance else 0.0
    
    # Calculate duration - use moving_time if available, fallback to elapsed_time
    duration_h = 0.0
    if hasattr(activity, 'moving_time') and activity.moving_time:
        try:
            duration_h = float(activity.moving_time.total_seconds()) / 3600.0
        except (AttributeError, TypeError):
            pass
    
    # Fallback to elapsed_time if moving_time is 0 or unavailable
    if duration_h == 0.0 and hasattr(activity, 'elapsed_time') and activity.elapsed_time:
        try:
            duration_h = float(activity.elapsed_time.total_seconds()) / 3600.0
        except (AttributeError, TypeError):
            pass

    location = None
    if detailed_activity:
        city = getattr(detailed_activity, 'location_city', None)
        state = getattr(detailed_activity, 'location_state', None)
        
        if city and str(city).lower() not in ['none', '']:
            if state and str(state).lower() not in ['none', '']:
                location = f"{city}, {state}"
            else:
                location = str(city)
        
        if not location:
            start_latlng = getattr(detailed_activity, 'start_latlng', None)
            if start_latlng:
                try:
                    if hasattr(start_latlng, 'lat') and hasattr(start_latlng, 'lon'):
                        lat, lng = start_latlng.lat, start_latlng.lon
                    elif isinstance(start_latlng, (list, tuple)) and len(start_latlng) >= 2:
                        lat, lng = start_latlng[0], start_latlng[1]
                    else:
                        lat, lng = None, None
                    
                    if lat and lng:
                        location = _reverse_geocode(float(lat), float(lng))
                except (ValueError, TypeError, AttributeError):
                    pass
    
    if not location:
        location = "Indoors"

    kudos = getattr(detailed_activity, "kudos_count", 0) if detailed_activity else getattr(activity, "kudos_count", 0)
    kudos = kudos or 0

    sport = str(activity.sport_type) if getattr(activity, "sport_type", None) else str(activity.type)
    
    activity_name = str(getattr(activity, "name", "")).lower()
    if "tennis" in activity_name:
        sport = "Tennis"
    elif "pickleball" in activity_name:
        sport = "Pickleball"

    return {
        "datetime": activity.start_date_local if activity.start_date_local else datetime.utcnow(),
        "sport": sport,
        "name": str(getattr(activity, "name", "")),
        "distance_miles": distance_miles,
        "duration_h": duration_h,
        "location": location,
        "kudos": kudos,
        "kudos_from": None,
    }


def get_cache_file_path(year: int) -> Path:
    data_dir = Path(__file__).parent / "data"
    data_dir.mkdir(exist_ok=True)
    return data_dir / f"activities_{year}.csv"


def load_cached_data(year: int) -> Optional[pd.DataFrame]:
    cache_file = get_cache_file_path(year)
    if cache_file.exists():
        try:
            df = pd.read_csv(cache_file, parse_dates=["datetime"])
            print(f"Loaded {len(df)} cached activities for {year}")
            return df
        except (pd.errors.EmptyDataError, pd.errors.ParserError, IOError, OSError) as e:
            print(f"Error loading cache: {e}")
            return None
    return None


def save_cached_data(df: pd.DataFrame, year: int):
    cache_file = get_cache_file_path(year)
    try:
        df.to_csv(cache_file, index=False)
        print(f"Saved {len(df)} activities to cache: {cache_file}")
    except (IOError, OSError, PermissionError) as e:
        print(f"Error saving cache: {e}")


def get_last_activity_date(df: pd.DataFrame) -> Optional[datetime]:
    if df.empty:
        return None
    if not pd.api.types.is_datetime64_any_dtype(df["datetime"]):
        df["datetime"] = pd.to_datetime(df["datetime"])
    return df["datetime"].max()


def fetch_activities_dataframe(
    access_token: str,
    year: int,
    fetch_detailed: bool = True,
    fetch_kudos: bool = True,
    progress_callback=None,
    use_cache: bool = True,
) -> pd.DataFrame:
    client = get_client()
    client.access_token = access_token
    
    cached_df = None
    last_date = None
    
    if use_cache:
        cached_df = load_cached_data(year)
        if cached_df is not None and not cached_df.empty:
            last_date = get_last_activity_date(cached_df)
            if last_date:
                print(f"Last cached activity: {last_date.strftime('%Y-%m-%d %H:%M:%S')}")
                print(f"Fetching activities after this date...")
    else:
        cache_file = get_cache_file_path(year)
        if cache_file.exists():
            cache_file.unlink()
            print(f"Deleted cache file: {cache_file}")
        print("Force re-fetch: fetching ALL activities...")

    after = last_date if last_date else datetime(year, 1, 1)
    before = datetime(year + 1, 1, 1)

    try:
        activities_list = list(client.get_activities(after=after, before=before))
    except RateLimitExceeded as e:
        error_msg = str(e)
        if "read rate limit" in error_msg.lower() or "daily" in error_msg.lower():
            now_utc = datetime.now(timezone.utc)
            midnight_utc = datetime(now_utc.year, now_utc.month, now_utc.day + 1, 0, 0, 0, tzinfo=timezone.utc)
            hours_until_reset = (midnight_utc - now_utc).total_seconds() / 3600
            raise RuntimeError(
                f"Daily rate limit exceeded (2,000 requests/day). "
                f"Resets at midnight UTC (in {hours_until_reset:.1f} hours)."
            ) from e
        else:
            raise RuntimeError("Rate limit exceeded (200 requests per 15 minutes). Wait 15 minutes.") from e
    except (ConnectionError, TimeoutError, ValueError) as e:
        raise RuntimeError(f"Error fetching activities: {e}") from e
    
    total = len(activities_list)
    rows = []
    request_count = 0
    window_start_time = time.time()
    
    def check_and_wait_for_window():
        nonlocal request_count, window_start_time
        elapsed = time.time() - window_start_time
        
        if request_count >= MAX_REQUESTS_PER_WINDOW:
            wait_time = WINDOW_DURATION - elapsed + 5
            if wait_time > 0:
                print(f"Made {request_count} requests. Waiting {wait_time/60:.1f} min for rate limit...")
                time.sleep(wait_time)
            request_count = 0
            window_start_time = time.time()
        elif elapsed >= WINDOW_DURATION:
            request_count = 0
            window_start_time = time.time()
    
    for idx, activity in enumerate(activities_list):
        try:
            if idx > 0 and idx % 50 == 0:
                print(f"Processing activity {idx + 1} of {total}...")
                if progress_callback:
                    progress_callback(idx, total)
            
            sport_type = str(getattr(activity, "sport_type", None) or getattr(activity, "type", "")).lower()
            indoor_sports = ["weighttraining", "workout", "yoga", "crossfit", "elliptical", 
                           "stairstepper", "virtualride", "virtualrun", "indoorcycling",
                           "indoorrowing", "indoorrunning", "indoorwalk", "indoorworkout"]
            is_indoor = any(indoor in sport_type for indoor in indoor_sports)
            
            activity_name = str(getattr(activity, "name", "")).lower()
            if "treadmill" in activity_name:
                is_indoor = True
            
            detailed_activity = None
            if fetch_detailed and hasattr(activity, "id") and not is_indoor:
                for retry in range(3):
                    try:
                        check_and_wait_for_window()
                        detailed_activity = client.get_activity(activity.id)
                        request_count += 1
                        time.sleep(REQUEST_DELAY)
                        break
                    except RateLimitExceeded:
                        print(f"Rate limit hit. Waiting 15 min...")
                        time.sleep(900)
                        request_count = 0
                        window_start_time = time.time()
                    except (ConnectionError, TimeoutError, ValueError, AttributeError):
                        break
            
            row = _activity_to_row(activity, client=client, detailed_activity=detailed_activity)
            
            kudos_data = []
            kudos_count = row.get("kudos", 0)
            
            if fetch_kudos and hasattr(activity, "id") and kudos_count > 0:
                for retry in range(5):
                    try:
                        check_and_wait_for_window()
                        kudos_list = list(client.get_activity_kudos(activity.id))
                        request_count += 1
                        
                        for k in kudos_list:
                            name = None
                            if hasattr(k, 'firstname') and hasattr(k, 'lastname'):
                                first = getattr(k, 'firstname', None)
                                last = getattr(k, 'lastname', None)
                                if first and last:
                                    name = f"{first} {last}"
                                elif first:
                                    name = first
                            elif hasattr(k, 'firstname'):
                                name = getattr(k, 'firstname', None)
                            
                            if name and name.strip() and name != "None":
                                kudos_data.append(name.strip())
                        
                        time.sleep(REQUEST_DELAY)
                        break
                    except RateLimitExceeded:
                        print(f"Rate limit hit fetching kudos. Waiting 15 min...")
                        time.sleep(900)
                        request_count = 0
                        window_start_time = time.time()
                    except (ConnectionError, TimeoutError, ValueError, AttributeError):
                        time.sleep(2)
            
            if kudos_data:
                row["kudos_from"] = ", ".join(kudos_data)
            
            rows.append(row)
            
            if progress_callback:
                try:
                    progress_callback(idx + 1, total)
                except Exception:
                    pass
        
        except (AttributeError, ValueError, TypeError, KeyError) as e:
            print(f"Error processing activity {idx + 1}: {e}")
            try:
                minimal_row = _activity_to_row(activity, client=client, detailed_activity=None)
                rows.append(minimal_row)
            except (AttributeError, ValueError, TypeError, KeyError):
                pass
    
    if not rows:
        return pd.DataFrame(columns=["datetime", "sport", "distance_miles", "duration_h", "location", "kudos", "kudos_from"])

    df = pd.DataFrame(rows)
    
    if cached_df is not None and not cached_df.empty and not df.empty:
        combined_df = pd.concat([cached_df, df], ignore_index=True)
        combined_df = combined_df.sort_values("datetime", ascending=False)
        combined_df = combined_df.drop_duplicates(subset=["datetime", "sport", "distance_miles"], keep="first")
        df = combined_df.reset_index(drop=True)
        print(f"Merged: {len(cached_df)} cached + {len(rows)} new = {len(df)} total")
    elif cached_df is not None and not cached_df.empty:
        df = cached_df
        print(f"No new activities, using {len(df)} cached")
    
    if use_cache and not df.empty:
        save_cached_data(df, year)
    
    df["date"] = pd.to_datetime(df["datetime"]).dt.date
    df["month"] = pd.to_datetime(df["datetime"]).dt.to_period("M").astype(str)
    return df


def is_token_expired(expires_at: int, now_ts: Optional[int] = None) -> bool:
    if now_ts is None:
        now_ts = int(time.time())
    return now_ts >= int(expires_at)


def ensure_fresh_tokens(tokens: Dict[str, Any]) -> Tuple[str, Dict[str, Any]]:
    if not tokens or "access_token" not in tokens:
        raise ValueError("Missing token bundle.")

    if not is_token_expired(tokens.get("expires_at", 0)):
        return tokens["access_token"], tokens

    refreshed = refresh_access_token(tokens["refresh_token"])
    tokens.update(refreshed)
    return tokens["access_token"], tokens
