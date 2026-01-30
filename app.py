import re
from typing import Any, Callable, Dict, Optional

import pandas as pd
import plotly.express as px
import streamlit as st

from distance_comparisons import get_distance_comparison
from time_comparisons import get_time_comparison
from strava_api import (
    build_authorization_url,
    exchange_code_for_tokens,
    ensure_fresh_tokens,
    fetch_activities_dataframe,
)


def _format_duration(hours: float) -> str:
    total_minutes = int(hours * 60)
    h = total_minutes // 60
    m = total_minutes % 60
    if h == 0:
        return f"{m} minutes"
    elif m == 0:
        return f"{h} hours"
    return f"{h} hours {m} minutes"


def _parse_duration_to_hours(dur_str: Any) -> float:
    if pd.isna(dur_str) or not dur_str:
        return 0.0
    dur_str = str(dur_str).lower()
    hours, minutes = 0.0, 0.0
    hour_match = re.search(r'(\d+)\s*hour', dur_str)
    min_match = re.search(r'(\d+)\s*min', dur_str)
    if hour_match:
        hours = float(hour_match.group(1))
    if min_match:
        minutes = float(min_match.group(1))
    return hours + minutes / 60.0


def _build_summary(df: pd.DataFrame) -> Dict[str, Any]:
    total_distance = df["distance_miles"].sum()
    total_hours = df["duration_h"].sum()
    n_activities = len(df)
    n_sports = df["sport"].nunique()

    distance_by_sport = df.groupby("sport")["distance_miles"].sum()
    hours_by_sport = df.groupby("sport")["duration_h"].sum()
    
    tennis_hours = hours_by_sport.get("Tennis", 0) or 0
    pickleball_hours = hours_by_sport.get("Pickleball", 0) or 0
    
    hours_only_sports = ["WeightTraining", "Workout", "Yoga", "Crossfit", "Elliptical", "StairStepper", "Tennis", "Pickleball"]
    
    sport_breakdown = {}
    for sport in df["sport"].unique():
        distance = distance_by_sport.get(sport, 0)
        hours = hours_by_sport.get(sport, 0)
        
        if sport in hours_only_sports and hours > 0:
            sport_breakdown[sport] = {"value": round(hours, 1), "unit": "h", "type": "time"}
        elif distance > 0:
            sport_breakdown[sport] = {"value": round(distance, 1), "unit": "mi", "type": "distance"}
        elif hours > 0:
            sport_breakdown[sport] = {"value": round(hours, 1), "unit": "h", "type": "time"}
    
    sport_breakdown = dict(sorted(sport_breakdown.items(), key=lambda x: x[1]["value"], reverse=True))

    kudos_by_person = {}
    total_kudos = 0
    
    for _, row in df.iterrows():
        kudos_count = row.get("kudos", 0) or 0
        if pd.notna(kudos_count):
            total_kudos += int(kudos_count)
        
        if pd.notna(row.get("kudos_from")) and row.get("kudos_from"):
            names = [name.strip() for name in str(row["kudos_from"]).split(",") if name.strip() and name != "None"]
            for name in names:
                kudos_by_person[name] = kudos_by_person.get(name, 0) + 1
    
    top_supporters = []
    if kudos_by_person:
        sorted_supporters = sorted(kudos_by_person.items(), key=lambda x: x[1], reverse=True)
        top_supporters = [{"name": name, "kudos": count} for name, count in sorted_supporters[:5]]
    
    df_with_date = df.copy()
    df_with_date["date"] = pd.to_datetime(df_with_date["datetime"]).dt.date
    kudos_by_date = df_with_date.groupby("date")["kudos"].sum().sort_values(ascending=False)
    best_kudos_day = None
    if not kudos_by_date.empty:
        best_date = kudos_by_date.index[0]
        best_kudos_day = {
            "date": best_date,
            "kudos": int(kudos_by_date.iloc[0]),
            "formatted_date": best_date.strftime("%B %d, %Y")
        }
    
    location_counts = df[(df["location"] != "Unknown") & (df["location"] != "Indoors")]["location"].value_counts()
    top_locations = []
    if not location_counts.empty:
        top_locations = [{"name": loc, "count": int(count)} for loc, count in location_counts.head(5).items()]
    
    unique_locations = [loc for loc in sorted(df["location"].unique()) if loc != "Unknown"]
    locations = ", ".join(unique_locations) if unique_locations else "No location data available"

    return {
        "total_distance_miles": total_distance,
        "total_hours": total_hours,
        "n_activities": n_activities,
        "n_sports": n_sports,
        "sport_breakdown": sport_breakdown,
        "top_supporters": top_supporters,
        "best_kudos_day": best_kudos_day,
        "locations": locations,
        "top_locations": top_locations,
        "distance_comparison": get_distance_comparison(total_distance),
        "time_comparison": get_time_comparison(total_hours),
        "total_kudos": int(total_kudos),
        "tennis_hours": round(tennis_hours, 1),
        "pickleball_hours": round(pickleball_hours, 1),
    }


def _hours_by_month_chart(df: pd.DataFrame) -> Any:
    df_copy = df.copy()
    if "month" not in df_copy.columns:
        df_copy["month"] = pd.to_datetime(df_copy["datetime"]).dt.month_name()
    by_month = df_copy.groupby(["month", "sport"])["duration_h"].sum().reset_index()
    by_month["label"] = by_month["duration_h"].apply(lambda x: f'{x:.1f}' if x > 0.05 else '')
    
    month_order = ["January", "February", "March", "April", "May", "June", 
                   "July", "August", "September", "October", "November", "December"]
    all_months = [m for m in month_order if m in by_month["month"].unique()]
    
    all_sports = list(by_month["sport"].unique())
    priority_sports = ["Tennis", "Pickleball"]
    sport_order = [s for s in priority_sports if s in all_sports]
    sport_order += sorted([s for s in all_sports if s not in priority_sports])
    
    fig = px.bar(
        by_month, x="month", y="duration_h", color="sport",
        title="Hours by Month", labels={"duration_h": "Hours", "month": "Month"},
        text="label", category_orders={"month": all_months, "sport": sport_order},
    )
    fig.update_traces(textposition='inside', textfont=dict(size=7, color='white'), insidetextanchor='middle')
    fig.update_layout(
        template="plotly_dark", height=500, barmode='stack',
        xaxis=dict(tickangle=-45, tickmode='array', tickvals=all_months, type='category'),
        uniformtext_minsize=4, uniformtext_mode='show',
    )
    return fig


def _time_by_sport_chart(df: pd.DataFrame) -> Any:
    by_sport = df.groupby("sport")["duration_h"].sum().reset_index()
    by_sport["duration_minutes"] = (by_sport["duration_h"] * 60).round().astype(int)
    fig = px.pie(by_sport, names="sport", values="duration_h", title="Time by Sport", custom_data=["duration_minutes"])
    fig.update_traces(
        textposition="inside", textinfo="percent+label",
        hovertemplate="<b>%{label}</b><br>%{value:.1f} hours<br>%{percent}<extra></extra>"
    )
    fig.update_layout(height=400)
    return fig


def _activity_heatmap_chart(df: pd.DataFrame) -> Any:
    df_copy = df.copy()
    df_copy["date"] = pd.to_datetime(df_copy["datetime"])
    df_copy["day_of_week"] = df_copy["date"].dt.day_name()
    df_copy["month"] = df_copy["date"].dt.month_name()
    
    heatmap_data = df_copy.groupby(["day_of_week", "month"]).size().reset_index(name="count")
    pivot_data = heatmap_data.pivot(index="day_of_week", columns="month", values="count").fillna(0)
    
    day_order = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    pivot_data = pivot_data.reindex([d for d in day_order if d in pivot_data.index])
    
    fig = px.imshow(
        pivot_data.values, labels=dict(x="Month", y="Day of Week", color="Activities"),
        x=pivot_data.columns, y=pivot_data.index,
        title="Activity Heatmap: When Do You Move?", color_continuous_scale="Viridis",
    )
    fig.update_layout(height=400)
    return fig


def _weekly_pattern_chart(df: pd.DataFrame) -> Any:
    df_copy = df.copy()
    df_copy["date"] = pd.to_datetime(df_copy["datetime"])
    df_copy["day_of_week"] = df_copy["date"].dt.day_name()
    
    day_order = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    by_day = df_copy.groupby("day_of_week").size().reset_index(name="count")
    by_day["day_of_week"] = pd.Categorical(by_day["day_of_week"], categories=day_order, ordered=True)
    by_day = by_day.sort_values("day_of_week")
    
    fig = px.bar(by_day, x="day_of_week", y="count", title="Weekly Activity Pattern",
                 labels={"day_of_week": "Day of Week", "count": "Number of Activities"})
    fig.update_layout(height=400, template="plotly_dark")
    return fig


def _kudos_over_time_chart(df: pd.DataFrame) -> Any:
    df_copy = df.copy()
    df_copy["date"] = pd.to_datetime(df_copy["datetime"]).dt.date
    kudos_by_date = df_copy.groupby("date")["kudos"].sum().reset_index().sort_values("date")
    
    fig = px.line(kudos_by_date, x="date", y="kudos", title="Kudos Over Time",
                  labels={"date": "Date", "kudos": "Total Kudos"})
    fig.update_layout(height=400, template="plotly_dark", yaxis=dict(rangemode='tozero'))
    return fig


def _activity_frequency_chart(df: pd.DataFrame) -> Any:
    df_copy = df.copy()
    df_copy["date"] = pd.to_datetime(df_copy["datetime"]).dt.date
    activities_by_date = df_copy.groupby("date").size().reset_index(name="count").sort_values("date")
    
    fig = px.line(activities_by_date, x="date", y="count", title="Activity Frequency Over Time",
                  labels={"date": "Date", "count": "Activities per Day"})
    fig.update_layout(height=400, template="plotly_dark", yaxis=dict(rangemode='tozero'))
    return fig


def _get_tokens_from_session() -> Optional[Dict[str, Any]]:
    return st.session_state.get("strava_tokens")


def _save_tokens_to_session(tokens: Dict[str, Any]) -> None:
    st.session_state["strava_tokens"] = tokens


def _handle_oauth_callback() -> None:
    try:
        try:
            params = st.query_params
        except AttributeError:
            params = st.experimental_get_query_params()

        code = None
        if params:
            raw = params.get("code")
            code = raw[0] if isinstance(raw, list) else raw

        if code and "strava_tokens" not in st.session_state:
            tokens = exchange_code_for_tokens(code)
            _save_tokens_to_session(tokens)
            st.success("Connected to Strava! You can now generate your Wrapped.")
    except (ValueError, RuntimeError, KeyError) as exc:
        st.error(f"Problem completing Strava connection: {exc}")


def _render_share_card(summary: Dict[str, Any], df: pd.DataFrame) -> None:
    year = df["datetime"].dt.year.mode().iloc[0] if not df.empty else 2025
    
    total_miles = summary.get("total_distance_miles", 0)
    total_hours = summary.get("total_hours", 0)
    total_activities = summary.get("n_activities", 0)
    total_kudos = summary.get("total_kudos", 0)
    distance_comparison = summary.get("distance_comparison", "")
    time_comparison = summary.get("time_comparison", "")
    top_supporter = summary.get("top_supporters", [{}])[0] if summary.get("top_supporters") else None
    top_location = summary.get("top_locations", [{}])[0] if summary.get("top_locations") else None
    
    share_card_html = f"""
    <div style="background: linear-gradient(135deg, #1a1a2e 0%, #16213e 50%, #0f3460 100%);
        border-radius: 20px; padding: 40px; max-width: 500px; margin: 20px auto;
        font-family: 'Segoe UI', sans-serif; color: white; box-shadow: 0 10px 40px rgba(0,0,0,0.3);">
        <div style="text-align: center; margin-bottom: 30px;">
            <h1 style="margin: 0; font-size: 28px; font-weight: 300; letter-spacing: 2px;">MY {year}</h1>
            <h2 style="margin: 5px 0 0 0; font-size: 42px; font-weight: 700; color: #fc4c02;">STRAPPED</h2>
            <p style="margin: 5px 0 0 0; font-size: 12px; color: #888; letter-spacing: 1px;">UNOFFICIAL STRAVA WRAPPED</p>
        </div>
        <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 20px; margin-bottom: 25px;">
            <div style="text-align: center; background: rgba(255,255,255,0.05); border-radius: 12px; padding: 20px;">
                <div style="font-size: 36px; font-weight: 700; color: #fc4c02;">{total_miles:,.0f}</div>
                <div style="font-size: 14px; color: #aaa; text-transform: uppercase;">Miles</div>
            </div>
            <div style="text-align: center; background: rgba(255,255,255,0.05); border-radius: 12px; padding: 20px;">
                <div style="font-size: 36px; font-weight: 700; color: #fc4c02;">{total_hours:,.0f}</div>
                <div style="font-size: 14px; color: #aaa; text-transform: uppercase;">Hours</div>
            </div>
            <div style="text-align: center; background: rgba(255,255,255,0.05); border-radius: 12px; padding: 20px;">
                <div style="font-size: 36px; font-weight: 700; color: #fc4c02;">{total_activities}</div>
                <div style="font-size: 14px; color: #aaa; text-transform: uppercase;">Activities</div>
            </div>
            <div style="text-align: center; background: rgba(255,255,255,0.05); border-radius: 12px; padding: 20px;">
                <div style="font-size: 36px; font-weight: 700; color: #fc4c02;">{total_kudos:,}</div>
                <div style="font-size: 14px; color: #aaa; text-transform: uppercase;">Kudos</div>
            </div>
        </div>
        <div style="background: rgba(255,255,255,0.05); border-radius: 12px; padding: 20px; margin-bottom: 20px;">
            <div style="font-size: 14px; color: #aaa; margin-bottom: 8px;">DISTANCE EQUIVALENT</div>
            <div style="font-size: 18px; font-weight: 600;">{distance_comparison}</div>
        </div>
        <div style="background: rgba(255,255,255,0.05); border-radius: 12px; padding: 20px; margin-bottom: 20px;">
            <div style="font-size: 14px; color: #aaa; margin-bottom: 8px;">TIME EQUIVALENT</div>
            <div style="font-size: 18px; font-weight: 600;">{time_comparison}</div>
        </div>
        {"<div style='background: rgba(255,255,255,0.05); border-radius: 12px; padding: 20px; margin-bottom: 20px;'><div style='font-size: 14px; color: #aaa; margin-bottom: 8px;'>TOP SUPPORTER</div><div style='font-size: 18px; font-weight: 600;'>" + top_supporter['name'] + " - " + str(top_supporter['kudos']) + " kudos</div></div>" if top_supporter else ""}
        {"<div style='background: rgba(255,255,255,0.05); border-radius: 12px; padding: 20px;'><div style='font-size: 14px; color: #aaa; margin-bottom: 8px;'>FAVORITE SPOT</div><div style='font-size: 18px; font-weight: 600;'>" + top_location['name'] + "</div></div>" if top_location else ""}
        <div style="text-align: center; margin-top: 25px; padding-top: 20px; border-top: 1px solid rgba(255,255,255,0.1);">
            <span style="font-size: 11px; color: #666;">GENERATED WITH STRAPPED</span>
        </div>
    </div>
    """
    st.markdown(share_card_html, unsafe_allow_html=True)
    st.caption("Screenshot this card to share on Instagram or LinkedIn!")
    
    if st.button("Close Share Card"):
        st.session_state["show_share_card"] = False
        st.rerun()


def main() -> None:
    st.set_page_config(page_title="Unofficial Strava Wrapped - Strapped", page_icon="🚴", layout="wide")

    st.markdown("<h1 style='text-align: center; font-size: 3rem;'>Unofficial Strava Wrapped - Strapped</h1>", unsafe_allow_html=True)
    st.markdown(
        "<p style='text-align: center; font-size: 1.1rem;'>"
        "Your year in miles, hours, and kudos without Strava Premium.<br>"
        "Just connect your account and we'll pull your activities instantly.</p>",
        unsafe_allow_html=True,
    )

    _handle_oauth_callback()
    tokens = _get_tokens_from_session()

    with st.container():
        st.markdown("### Start here")
        year = st.selectbox("Year to analyze", options=[2025, 2024, 2023], index=0)

        if not tokens:
            st.info(
                "Strava requires secure authentication to access your activity data. "
                "We use their official API - no passwords stored, fully secure."
            )
            try:
                redirect_uri = st.secrets.get("APP_URL", "http://localhost:8501")
            except (FileNotFoundError, AttributeError, KeyError):
                redirect_uri = "http://localhost:8501"
            auth_url = build_authorization_url(redirect_uri=redirect_uri)
            st.markdown(
                f'<div style="text-align: center; margin: 20px 0;">'
                f'<a href="{auth_url}" style="background-color: #FC4C02; color: white; padding: 15px 30px; '
                f'text-decoration: none; border-radius: 5px; font-size: 1.2rem; font-weight: bold; display: inline-block;">'
                f'🚴 Connect with Strava</a></div>',
                unsafe_allow_html=True
            )
            st.caption("You'll be redirected to Strava to authorize. Revoke access anytime from Strava settings.")
            return

        col1, col2 = st.columns([1, 3])
        with col1:
            go_button = st.button("Generate my Wrapped", type="primary", use_container_width=True)
        with col2:
            st.caption(f"You're connected to Strava. Click the button to build your Wrapped for {year}.")

    st.markdown("### Fetch Options")
    
    force_refetch = st.checkbox(
        "Force re-fetch all data",
        value=False,
        help="Delete cached data and fetch everything from scratch. Use if you need fresh data."
    )
    
    fetch_detailed = st.checkbox(
        "Fetch detailed data (locations + kudos)",
        value=True,
        help="Gets location data for outdoor activities and who gave kudos. Slower but more complete."
    )
    
    if not force_refetch:
        st.info("Using cached data if available. New activities since last fetch will be added automatically.")
    else:
        st.warning("Will delete cache and fetch ALL activities. This may take a while due to API rate limits.")
    
    if not go_button:
        st.info("Choose a year, configure options above, and click **Generate my Wrapped**.")
        return

    access_token, updated_tokens = ensure_fresh_tokens(tokens)
    _save_tokens_to_session(updated_tokens)
    
    progress_bar = st.progress(0)
    status_text = st.empty()
    
    def update_progress(current: int, total: int) -> None:
        progress_bar.progress(current / total)
        requests_remaining = (total - current) * 2
        windows_remaining = (requests_remaining + 199) // 200
        estimated_minutes = windows_remaining * 15
        if estimated_minutes > 60:
            time_str = f"~{int(estimated_minutes / 60)}h {estimated_minutes % 60}m"
        elif estimated_minutes > 0:
            time_str = f"~{estimated_minutes} min"
        else:
            time_str = "almost done!"
        status_text.text(f"Fetching activity {current} of {total}... ({time_str} remaining)")
    
    with st.spinner("Fetching activities..."):
        try:
            df = fetch_activities_dataframe(
                access_token=access_token, 
                year=year,
                fetch_detailed=fetch_detailed,
                fetch_kudos=fetch_detailed,
                progress_callback=update_progress,
                use_cache=not force_refetch,
            )
        except RuntimeError as e:
            error_msg = str(e)
            if "rate limit" in error_msg.lower():
                st.error(error_msg)
                st.info("Strava's daily limit resets at midnight UTC. Check https://time.is/UTC for current time.")
                return
            raise
    
    progress_bar.empty()
    status_text.empty()
    
    if not df.empty:
        st.success(f"Loaded {len(df)} activities for {year}")
        df["month"] = pd.to_datetime(df["datetime"]).dt.month_name()
        
        # Handle duration - check if it needs to be created or recalculated
        if "duration_h" not in df.columns:
            if "duration" in df.columns:
                df["duration_h"] = df["duration"].apply(_parse_duration_to_hours)
            else:
                df["duration_h"] = 0.0
        else:
            # Convert to numeric, handling empty strings and NaN
            df["duration_h"] = pd.to_numeric(df["duration_h"], errors='coerce')
            
            # If duration_h is all NaN/empty/zero AND we have duration column, parse from duration
            if df["duration_h"].isna().all() or df["duration_h"].sum() == 0.0:
                if "duration" in df.columns:
                    df["duration_h"] = df["duration"].apply(_parse_duration_to_hours)
                else:
                    df["duration_h"] = df["duration_h"].fillna(0.0)
            else:
                df["duration_h"] = df["duration_h"].fillna(0.0)
        
        if "name" in df.columns:
            def relabel_sport(row):
                name = str(row.get("name", "")).lower()
                if "tennis" in name:
                    return "Tennis"
                elif "pickleball" in name:
                    return "Pickleball"
                return row["sport"]
            df["sport"] = df.apply(relabel_sport, axis=1)

    if df.empty:
        st.warning("No activities found for that year. Try a different year.")
        return

    summary = _build_summary(df)

    st.markdown("### Your year at a glance")
    cols = st.columns(4)
    cols[0].metric("Total distance", f"{summary['total_distance_miles']:.1f} mi")
    cols[1].metric("Total time", _format_duration(summary['total_hours']))
    cols[2].metric("# of activities", summary["n_activities"])
    cols[3].metric("# of sports", summary["n_sports"])
    
    if summary["sport_breakdown"]:
        st.markdown("#### Activity by sport")
        sport_items = list(summary["sport_breakdown"].items())
        n_cols = min(4, len(sport_items))
        cols = st.columns(n_cols)
        for idx, (sport, data) in enumerate(sport_items):
            cols[idx % n_cols].metric(sport, f"{data['value']:.1f} {data['unit']}")

    st.markdown("### Highlights")
    col_left, col_right = st.columns([2, 1])
    with col_left:
        highlights = f"**Distance traveled** That's the equivalent of {summary['distance_comparison']}!\n\n"
        highlights += f"**Time spent** That's the equivalent of {summary['time_comparison']}!\n\n"
        if summary.get("total_kudos", 0) > 0:
            highlights += f"**Total kudos received** {summary['total_kudos']} kudos across all activities\n\n"
        
        if summary.get("top_locations"):
            highlights += "**Top 5 places you moved through**\n"
            for i, loc in enumerate(summary["top_locations"], 1):
                highlights += f"{i}. {loc['name']} ({loc['count']} times)\n"
            highlights += "\n"
        
        if summary["top_supporters"]:
            highlights += "**Top 5 kudos givers**\n"
            for i, s in enumerate(summary["top_supporters"], 1):
                highlights += f"{i}. {s['name']} with {s['kudos']} kudos\n"
            highlights += "\n"
        
        if summary.get("best_kudos_day"):
            highlights += f"**Best kudos day** {summary['best_kudos_day']['formatted_date']} with {summary['best_kudos_day']['kudos']} kudos\n"
        
        st.markdown(highlights)
    
    with col_right:
        if st.button("Generate Share Card"):
            st.session_state["show_share_card"] = True
        if st.session_state.get("show_share_card", False):
            _render_share_card(summary, df)

    st.markdown("### Visual story")
    c1, c2 = st.columns(2)
    with c1:
        st.plotly_chart(_hours_by_month_chart(df), use_container_width=True)
    with c2:
        st.plotly_chart(_time_by_sport_chart(df), use_container_width=True)
    
    st.markdown("#### More insights")
    c3, c4 = st.columns(2)
    with c3:
        st.plotly_chart(_activity_heatmap_chart(df), use_container_width=True)
    with c4:
        st.plotly_chart(_weekly_pattern_chart(df), use_container_width=True)
    
    c5, c6 = st.columns(2)
    with c5:
        st.plotly_chart(_kudos_over_time_chart(df), use_container_width=True)
    with c6:
        st.plotly_chart(_activity_frequency_chart(df), use_container_width=True)

    st.markdown("#### Raw activities (for data nerds)")
    df_display = df.copy()
    df_display["duration"] = df_display["duration_h"].apply(_format_duration)
    st.dataframe(
        df_display[["datetime", "sport", "distance_miles", "duration", "location", "kudos", "kudos_from"]],
        use_container_width=True, hide_index=True,
    )


if __name__ == "__main__":
    main()
