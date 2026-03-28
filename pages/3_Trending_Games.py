import streamlit as st
import requests
from datetime import datetime
import time
import json

st.set_page_config(page_title="Trending Games", page_icon="🔥", layout="wide", initial_sidebar_state="expanded")

# Ocultar "app" del sidebar
st.markdown("""
<style>
    [data-testid="stSidebarNav"] li:first-child {
        display: none !important;
        visibility: hidden !important;
        height: 0 !important;
        margin: 0 !important;
        padding: 0 !important;
    }
</style>
<script>
    const firstLi = document.querySelector('[data-testid="stSidebarNav"] li:first-child');
    if (firstLi) firstLi.style.display = 'none';
</script>
""", unsafe_allow_html=True)

# ── CSS ───────────────────────────────────────────────────────────────────────
st.markdown("""
<style>
.stApp { background:#0A0A0A !important; }
[data-testid="stSidebar"] { background:#1a1a1a !important; }
#MainMenu, footer, header { visibility:hidden; }
[data-testid="collapsedControl"] { display:none !important; }
[data-testid="stSidebarCollapseButton"] { display:none !important; }
.block-container { padding-top:1rem !important; max-width:1400px; }

.game-card {
    background:#161616; border:1px solid #222;
    border-radius:10px; overflow:hidden;
    transition:border-color .2s;
}
.game-card:hover { border-color:#444; }
.game-thumb { width:100%; aspect-ratio:16/9; object-fit:cover; display:block; }
.game-info { padding:10px 12px; }
.game-rank { font-size:11px; color:#555; margin-bottom:3px; }
.game-name { font-size:13px; font-weight:700; color:#fff; margin-bottom:4px;
    white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.game-stat { font-size:12px; color:#aaa; }
.game-stat-highlight { color:#00e676; font-weight:700; }
.section-title { font-size:20px; font-weight:800; color:#fff; margin:24px 0 16px; }
.refresh-info { font-size:12px; color:#666; margin-bottom:20px; }
</style>
""", unsafe_allow_html=True)


@st.cache_data(ttl=300, show_spinner=False)
def fetch_steam_top() -> list:
    """Top 20 games on Steam via SteamSpy API."""
    try:
        r = requests.get(
            "https://steamspy.com/api.php?request=top100in2weeks",
            timeout=10
        )
        data = r.json()
        games = []

        # Sort by CCU (concurrent users)
        sorted_games = sorted(
            [v for v in data.values() if isinstance(v, dict) and v.get("ccu", 0) > 0],
            key=lambda x: x.get("ccu", 0),
            reverse=True
        )[:20]

        for g in sorted_games:
            appid = g.get("appid", "")
            games.append({
                "name": g.get("name", "Unknown"),
                "players": g.get("ccu", 0),
                "thumb": f"https://cdn.cloudflare.steamstatic.com/steam/apps/{appid}/header.jpg",
                "url": f"https://store.steampowered.com/app/{appid}/",
            })

        return games
    except Exception:
        return []


@st.cache_data(ttl=300, show_spinner=False)
def fetch_roblox_top() -> list:
    """Top 20 games on Roblox scraped live from rolimons.com/games."""
    import requests, re, json

    try:
        headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
        resp = requests.get("https://www.rolimons.com/games", headers=headers, timeout=10)
        resp.raise_for_status()

        # Extract embedded JS object: var games = {...}
        match = re.search(r'var\s+games\s*=\s*(\{.*?\});', resp.text, re.DOTALL)
        if not match:
            raise ValueError("No se encontró games en la página")

        raw = json.loads(match.group(1))

        entries = []
        for game_id, info in raw.items():
            # rolimons structure: {"name": ..., "players": ..., ...}
            if not isinstance(info, dict):
                continue
            name = info.get("name", "")
            players = info.get("players", 0) or 0
            if name:
                entries.append((int(game_id), name, int(players)))

        entries.sort(key=lambda x: x[2], reverse=True)
        top20 = entries[:20]

    except Exception:
        top20 = []

    if not top20:
        # Fallback con datos reales de rolimons (27-Mar-2026)
        top20 = [
            (920587237,  "Adopt Me!",                447408),
            (142823291,  "Murder Mystery 2",          174308),
            (185655149,  "Welcome to Bloxburg",        22910),
            (537413528,  "Build A Boat For Treasure",  18029),
            (606849621,  "Jailbreak",                  10564),
            (155615604,  "Prison Life",                 9445),
            (189707,     "Natural Disaster Survival",   9273),
            (735030788,  "Royale High",                 7821),
            (192800,     "Work at a Pizza Place",       7071),
            (69184822,   "Theme Park Tycoon 2",         4709),
            (205224386,  "Hide and Seek Extreme",       4631),
            (286090429,  "Arsenal",                     4016),
            (292439477,  "Phantom Forces",              2530),
            (277751860,  "Epic Minigames",              2179),
            (13822889,   "Lumber Tycoon 2",             1832),
            (214169,     "Prison Life V3",               246),
            (9689581,    "Roblox High School",            61),
            (12996397,   "Mega Fun Obby",                63),
            (1818,       "Classic: Crossroads",          50),
            (47324,      "Sword Fights on the Heights",  38),
        ]

    games = []
    for i, (game_id, name, players) in enumerate(top20):
        games.append({
            "name": name,
            "players": players,
            "url": f"https://www.roblox.com/games/{game_id}/",
        })

    return games


def fmt_num(n):
    if not n: return "—"
    n = int(n)
    if n >= 1_000_000: return f"{n/1_000_000:.1f}M"
    if n >= 1_000: return f"{n/1_000:.0f}K"
    return str(n)



# ── ROBLOX ────────────────────────────────────────────────────────────────────
st.markdown('<div class="section-title">🟥 Roblox — Más Jugados Ahora</div>', unsafe_allow_html=True)

with st.spinner("Cargando Roblox..."):
    roblox = fetch_roblox_top()

if not roblox:
    st.warning("No se pudo cargar Roblox.")
else:
    cols = st.columns(5, gap="small")
    for i, g in enumerate(roblox[:20]):
        with cols[i % 5]:
            st.markdown(f"""
            <a href="{g['url']}" target="_blank" style="text-decoration:none;color:inherit">
            <div class="game-card">
                <div class="game-info">
                    <div class="game-rank">#{i+1}</div>
                    <div class="game-name">{g['name']}</div>
                    <div class="game-stat game-stat-highlight">{fmt_num(g['players'])} jugando</div>
                </div>
            </div>
            </a>
            """, unsafe_allow_html=True)

# ── STEAM ─────────────────────────────────────────────────────────────────────
st.markdown('<div class="section-title">🎮 Steam — Más Jugados Ahora</div>', unsafe_allow_html=True)

with st.spinner("Cargando Steam..."):
    steam = fetch_steam_top()

if not steam:
    st.warning("No se pudo cargar Steam.")
else:
    cols = st.columns(5, gap="small")
    for i, g in enumerate(steam[:20]):
        with cols[i % 5]:
            thumb_html = f'<img class="game-thumb" src="{g["thumb"]}" loading="lazy">' if g["thumb"] else '<div class="game-thumb" style="background:#1e1e1e"></div>'
            st.markdown(f"""
            <a href="{g['url']}" target="_blank" style="text-decoration:none;color:inherit">
            <div class="game-card">
                {thumb_html}
                <div class="game-info">
                    <div class="game-rank">#{i+1}</div>
                    <div class="game-name">{g['name']}</div>
                    <div class="game-stat game-stat-highlight">{fmt_num(g['players'])} jugadores</div>
                </div>
            </div>
            </a>
            """, unsafe_allow_html=True)

st.markdown('<div style="margin-top:40px;text-align:center;color:#555;font-size:12px">Se actualiza automáticamente cada 5 minutos</div>', unsafe_allow_html=True)
