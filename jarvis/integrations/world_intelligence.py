"""LEA World Pulse: live global technology intelligence dashboard.

News is fetched from public GDELT and Hacker News endpoints. The globe marks
technology hubs for visual orientation; it does not claim to plot live incidents.
"""
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo

import plotly.graph_objects as go
import requests
import streamlit as st

GDELT_URL = "https://api.gdeltproject.org/api/v2/doc/doc"
HN_URL = "https://hn.algolia.com/api/v1/search_by_date"
TECH_HUBS = [
    ("San Francisco", 37.7749, -122.4194, "AI · software"),
    ("Seattle", 47.6062, -122.3321, "Cloud · aerospace"),
    ("Boston", 42.3601, -71.0589, "Robotics · biotech"),
    ("New York", 40.7128, -74.0060, "Fintech · research"),
    ("London", 51.5072, -0.1276, "AI · deep tech"),
    ("Berlin", 52.5200, 13.4050, "Industry 4.0"),
    ("Paris", 48.8566, 2.3522, "Aerospace · AI"),
    ("Bengaluru", 12.9716, 77.5946, "Semiconductors · software"),
    ("Hyderabad", 17.3850, 78.4867, "Aerospace · biotech"),
    ("Tokyo", 35.6762, 139.6503, "Robotics · electronics"),
    ("Seoul", 37.5665, 126.9780, "Semiconductors"),
    ("Shenzhen", 22.5431, 114.0579, "Hardware · robotics"),
    ("Singapore", 1.3521, 103.8198, "Research · fintech"),
    ("Tel Aviv", 32.0853, 34.7818, "Cybersecurity"),
]
TIMEZONES = [
    ("ALIGARH", "Asia/Kolkata"),
    ("LONDON", "Europe/London"),
    ("NEW YORK", "America/New_York"),
    ("TOKYO", "Asia/Tokyo"),
]

@st.cache_data(ttl=900, show_spinner=False)
def fetch_gdelt_news():
    params = {
        "query": '(artificial intelligence OR robotics OR aerospace OR semiconductor OR cybersecurity OR quantum computing)',
        "mode": "ArtList", "format": "json", "maxrecords": 30,
        "sort": "DateDesc", "timespan": "24h",
    }
    response = requests.get(GDELT_URL, params=params, timeout=18)
    response.raise_for_status()
    articles = []
    for item in response.json().get("articles", []):
        title, url = (item.get("title") or "").strip(), item.get("url")
        if not title or not url:
            continue
        try:
            published = datetime.strptime(item.get("seendate", ""), "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
        except (TypeError, ValueError):
            published = None
        articles.append({"title": title, "url": url,
            "source": item.get("domain") or item.get("sourceCountry") or "GDELT source",
            "published": published, "kind": "GLOBAL NEWS"})
    return articles

@st.cache_data(ttl=900, show_spinner=False)
def fetch_hacker_news():
    cutoff = int((datetime.now(timezone.utc) - timedelta(hours=36)).timestamp())
    response = requests.get(HN_URL, params={
        "tags": "story", "numericFilters": f"created_at_i>{cutoff}", "hitsPerPage": 18,
    }, timeout=15)
    response.raise_for_status()
    stories = []
    for hit in response.json().get("hits", []):
        title = (hit.get("title") or hit.get("story_title") or "").strip()
        url = hit.get("url") or hit.get("story_url")
        if not title or not url:
            continue
        try:
            published = datetime.fromisoformat(hit["created_at"].replace("Z", "+00:00"))
        except (KeyError, ValueError, TypeError):
            published = None
        stories.append({"title": title, "url": url, "source": "Hacker News",
            "published": published, "kind": "TECH COMMUNITY", "points": hit.get("points") or 0})
    return stories

def _time_label(item):
    stamp = item.get("published")
    return stamp.astimezone(ZoneInfo("Asia/Kolkata")).strftime("%d %b · %H:%M IST") if stamp else "RECENT"

def _globe():
    fig = go.Figure()
    fig.add_trace(go.Scattergeo(
        lat=[p[1] for p in TECH_HUBS], lon=[p[2] for p in TECH_HUBS],
        text=[p[0] for p in TECH_HUBS], customdata=[p[3] for p in TECH_HUBS],
        mode="markers+text", textposition="top center",
        textfont=dict(size=9, color="#9edcf5"),
        marker=dict(size=8, color="#5de0c1", opacity=0.9, line=dict(width=1, color="#c4fff2")),
        hovertemplate="<b>%{text}</b><br>%{customdata}<extra>TECH HUB</extra>",
        name="Technology hubs"))
    fig.update_geos(projection_type="orthographic",
        projection_rotation=dict(lon=-20, lat=15, roll=0),
        showland=True, landcolor="#102c3b", showocean=True, oceancolor="#061725",
        showlakes=True, lakecolor="#061725", showcountries=True, countrycolor="#31546a",
        showcoastlines=True, coastlinecolor="#4e8298", bgcolor="rgba(0,0,0,0)", showframe=False)
    fig.update_layout(height=480, margin=dict(l=0, r=0, t=8, b=0),
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color="#d7edf8"), showlegend=False)
    return fig

@st.fragment(run_every="1s")
def render_world_clocks():
    now = datetime.now(timezone.utc)
    clocks = st.columns(4)
    for col, (label, zone) in zip(clocks, TIMEZONES):
        local = now.astimezone(ZoneInfo(zone))
        col.markdown(f'<div class="pulse-clock"><div>{label}</div><strong>{local:%H:%M:%S}</strong><small>{local:%a, %d %b %Y}</small></div>', unsafe_allow_html=True)


def render_world_dashboard():
    st.markdown("""
    <div class="pulse-hero">
      <div class="pulse-kicker">LEA / GLOBAL INTELLIGENCE NETWORK</div>
      <div class="pulse-title">WORLD <span>PULSE</span></div>
      <div class="pulse-sub">A live window into technology, research and the people shaping tomorrow.</div>
      <div class="pulse-status"><i></i> DATA LINK ACTIVE · PUBLIC SOURCES · LIVE CLOCKS · 15 MIN CACHE</div>
    </div>
    """, unsafe_allow_html=True)
    render_world_clocks()

    st.markdown('<div class="pulse-section-label">01 / PLANETARY TECHNOLOGY NETWORK</div>', unsafe_allow_html=True)
    globe_col, intel_col = st.columns([1.65, 1])
    with globe_col:
        st.plotly_chart(_globe(), use_container_width=True, config={"displayModeBar": False})
        st.caption("Interactive globe · Markers identify established technology hubs, not live incident locations.")
    with intel_col:
        st.markdown("#### Signal map")
        st.markdown('<div class="pulse-info"><b>14</b><span>TECHNOLOGY HUBS</span></div><div class="pulse-info"><b>04</b><span>LIVE CLOCK ZONES</span></div><div class="pulse-info"><b>02</b><span>PUBLIC NEWS STREAMS</span></div>', unsafe_allow_html=True)
        st.markdown("**Network sectors**")
        st.markdown('"AI & COMPUTING" · "AEROSPACE" · "ROBOTICS"')
        st.markdown('"SEMICONDUCTORS" · "CYBERSECURITY" · "QUANTUM"')
        st.info("The next layer will add verified geospatial events, space-object tracking and scientific datasets.")

    st.markdown('<div class="pulse-section-label">02 / GLOBAL SIGNAL FEED</div>', unsafe_allow_html=True)
    refresh_col, status_col = st.columns([1, 4])
    if refresh_col.button("↻ Refresh intelligence", use_container_width=True):
        fetch_gdelt_news.clear()
        fetch_hacker_news.clear()
        st.rerun()
    status_col.caption("GDELT global news + Hacker News technology community. Results are live retrieval, not editorially verified facts.")
    global_items, community_items, errors = [], [], []
    with st.spinner("Connecting to public intelligence streams..."):
        try:
            global_items = fetch_gdelt_news()
        except Exception as exc:
            errors.append("Global news: " + str(exc))
        try:
            community_items = fetch_hacker_news()
        except Exception as exc:
            errors.append("Tech community: " + str(exc))
    items = sorted(global_items + community_items,
        key=lambda x: x.get("published") or datetime.min.replace(tzinfo=timezone.utc), reverse=True)
    m1, m2, m3 = st.columns(3)
    m1.metric("Global news signals", len(global_items))
    m2.metric("Community stories", len(community_items))
    m3.metric("Combined updates", len(items))
    for error in errors:
        st.warning(error + " · The stream may be temporarily unavailable.")
    if not items:
        st.warning("No live stories could be retrieved right now. Use Refresh intelligence to retry.")
    else:
        for item in items[:24]:
            points = f" · ▲ {item['points']}" if item.get("points") else ""
            st.markdown(f'<div class="pulse-story"><div class="pulse-story-meta">{item["kind"]} &nbsp; / &nbsp; {_time_label(item)} &nbsp; / &nbsp; {item["source"]}{points}</div><a href="{item["url"]}" target="_blank" rel="noopener noreferrer">{item["title"]}</a></div>', unsafe_allow_html=True)

    st.markdown('<div class="pulse-section-label">03 / SIGNAL TIMELINE</div>', unsafe_allow_html=True)
    if items:
        timeline = [{"When (IST)": _time_label(item), "Stream": item["kind"],
            "Signal": item["title"], "Source": item["source"], "Link": item["url"]}
            for item in items[:12]]
        st.dataframe(timeline, use_container_width=True, hide_index=True,
            column_config={"Link": st.column_config.LinkColumn("Open source")})
    st.markdown('<div class="pulse-footnote">LEA WORLD PULSE · PUBLIC DATA CONNECTORS · SOURCE LINKS PRESERVED · NOT A REAL-TIME EMERGENCY OR FINANCIAL MONITOR</div>', unsafe_allow_html=True)
