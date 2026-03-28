import streamlit as st
import yt_dlp
import random
import base64
import re
import requests
from io import BytesIO
from PIL import Image
from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor, as_completed

st.set_page_config(page_title="Thumbnail Previewer", page_icon="▶️", layout="wide")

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

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Roboto:wght@400;500;700&display=swap');

* { font-family: "Roboto", "Arial", sans-serif !important; box-sizing: border-box; }
.stApp { background:#0A0A0A !important; }
[data-testid="stSidebar"] { background:#1a1a1a !important; }
[data-testid="stSidebar"] * { color:#fff !important; }
[data-testid="stSidebar"] .stButton button {
    background:#333; color:#fff !important; border:1px solid #555; border-radius:20px;
}
#MainMenu, footer, header { visibility:hidden; }
[data-testid="collapsedControl"] { display:none !important; }
[data-testid="stSidebarCollapseButton"] { display:none !important; }
button[kind="header"] { display:none !important; }
.block-container { padding-top:1.2rem !important; max-width:none !important; padding-left:1.5rem !important; padding-right:1.5rem !important; }
[data-testid="column"] { padding: 0 8px !important; }
p { margin:0 !important; }

/* ── Thumbnail wrapper ── */
.yt-thumb-wrap {
    position:relative; width:100%; aspect-ratio:16/9;
    border-radius:12px; overflow:hidden; background:#1c1c1c;
    display:block;
}
.yt-thumb-wrap img {
    width:100%; height:100%; object-fit:cover; display:block;
}
.yt-duration {
    position:absolute; bottom:4px; right:4px;
    background:rgba(0,0,0,.9); color:#fff;
    font-size:12px; font-weight:500; padding:1px 4px;
    border-radius:4px;
}

/* ── Card metadata ── */
.yt-card { margin-bottom:20px; }
.yt-meta { display:flex; gap:12px; margin-top:12px; align-items:flex-start; position:relative; }
.yt-avatar {
    width:36px; height:36px; min-width:36px; border-radius:50%;
    object-fit:cover; background:#3d3d3d;
}
.yt-avatar-placeholder {
    width:36px; height:36px; min-width:36px; border-radius:50%;
    background:#3d3d3d;
    display:flex; align-items:center; justify-content:center;
    font-size:15px; font-weight:500; color:#fff;
}
.yt-info { flex:1; min-width:0; padding-right:20px; }
.yt-title {
    font-size:14px; font-weight:500; color:#fff; line-height:20px;
    margin:0 0 4px; max-height:40px;
    display:-webkit-box; -webkit-line-clamp:2;
    -webkit-box-orient:vertical; overflow:hidden;
}
.yt-channel-line { font-size:13px; color:#aaa; margin-bottom:1px; line-height:18px; }
.yt-views-line   { font-size:13px; color:#aaa; line-height:18px; }
.yt-dots {
    position:absolute; top:-2px; right:0;
    color:#aaa; font-size:18px; line-height:1; cursor:pointer;
}
.yt-badges { display:flex; gap:5px; margin-top:5px; flex-wrap:wrap; align-items:center; }
.badge-vph  { background:#272727; color:#aaa; font-size:11px; padding:1px 7px; border-radius:12px; font-weight:500; }
.badge-mult-high { background:#cc0000; color:#fff; font-size:11px; font-weight:700; padding:1px 8px; border-radius:12px; }
.badge-mult-med  { background:#1565c0; color:#fff; font-size:11px; font-weight:700; padding:1px 8px; border-radius:12px; }
.badge-mult-low  { background:#2a2a2a; color:#aaa; font-size:11px; font-weight:500; padding:1px 8px; border-radius:12px; }

/* ── Your video ── */
.yours-wrap { box-shadow: 0 0 0 3px #ff0000, 0 0 24px rgba(255,0,0,.4); border-radius:12px; }
.yours-badge {
    display:inline-block; background:#ff0000; color:#fff;
    font-size:10px; font-weight:700; padding:2px 9px;
    border-radius:12px; margin:6px 0 0; letter-spacing:.6px; text-transform:uppercase;
}
</style>
""", unsafe_allow_html=True)

# ── helpers ──────────────────────────────────────────────────────────────────
def img_to_b64(pil_img):
    buf = BytesIO()
    pil_img.save(buf, format="JPEG", quality=85)
    return base64.b64encode(buf.getvalue()).decode()

def fmt_views(v):
    if not v: return ""
    v = int(v)
    if v >= 1_000_000: return f"{v/1_000_000:.1f} M de vistas"
    if v >= 1_000:     return f"{int(v/1000)} k vistas"
    return f"{v} vistas"

def fmt_duration(secs):
    if not secs: return ""
    secs = int(secs)
    h, r = divmod(secs, 3600)
    m, s = divmod(r, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"

def time_ago(ts):
    if not ts: return ""
    try:
        dt = datetime.fromtimestamp(ts, tz=timezone.utc)
        delta = datetime.now(timezone.utc) - dt
        d = delta.days
        if d == 0:   return "hoy"
        if d == 1:   return "hace 1 día"
        if d < 7:    return f"hace {d} días"
        if d < 30:   return f"hace {d//7} semanas"
        if d < 365:  return f"hace {d//30} meses"
        return f"hace {d//365} años"
    except Exception:
        return ""

def vph_badge(views, ts):
    if not views or not ts: return "", ""
    try:
        delta_h = max((datetime.now(timezone.utc) - datetime.fromtimestamp(ts, tz=timezone.utc)).total_seconds() / 3600, 1)
        vph = int(views / delta_h)
        # multiplier vs median (rough estimate)
        mult = vph / max(50, 1)
        if mult >= 10:   mc, ml = "badge-mult-high", f">{int(mult//10)*10}x"
        elif mult >= 2:  mc, ml = "badge-mult-med",  f"{mult:.1f}x"
        else:            mc, ml = "badge-mult-low",   f"{mult:.1f}x"
        vph_str = f"{vph/1000:.1f}k VPH" if vph >= 1000 else f"{vph} VPH"
        return vph_str, (mc, ml)
    except Exception:
        return "", ""

_YT_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Accept-Language": "es-419,es;q=0.9,en;q=0.5",
}

@st.cache_data(ttl=86400, show_spinner=False)
def fetch_channel_avatar(channel_url: str) -> str:
    """Fetch channel avatar via og:image — reliable & fast."""
    if not channel_url:
        return ""
    try:
        r = requests.get(channel_url, headers=_YT_HEADERS, timeout=8)
        m = re.search(r'<meta property="og:image" content="([^"]+)"', r.text)
        if m:
            return m.group(1)
        # fallback: yt3 URL from page source
        m2 = re.search(r'"(https://yt3\.(?:googleusercontent|ggpht)\.com/[^"]{20,})"', r.text)
        if m2:
            return m2.group(1)
    except Exception:
        pass
    return ""

@st.cache_data(ttl=3600, show_spinner=False)
def batch_fetch_avatars(channel_urls_tuple: tuple) -> dict:
    """Fetch all unique channel avatars in parallel."""
    unique = list(set(u for u in channel_urls_tuple if u))
    result = {}
    def _fetch(url):
        return url, fetch_channel_avatar(url)
    with ThreadPoolExecutor(max_workers=10) as ex:
        futures = {ex.submit(_fetch, u): u for u in unique}
        for f in as_completed(futures, timeout=15):
            try:
                url, av = f.result()
                result[url] = av
            except Exception:
                pass
    return result

@st.cache_data(ttl=3600, show_spinner=False)
def fetch_videos(source: str, query: bool = False, max_n: int = 23):
    opts = {
        "quiet": True, "no_warnings": True, "ignoreerrors": True,
        "extract_flat": True, "playlistend": max_n,
        "http_headers": {"Accept-Language": "es-419,es;q=0.9,en;q=0.5"},
        "extractor_args": {"youtube": {"lang": ["es"]}},
    }
    try:
        url = f"ytsearch{max_n}:{source}" if query else source
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=False)
        results = []
        for e in (info.get("entries") or []):
            vid_id = e.get("id","")
            if not vid_id or len(vid_id) != 11: continue
            # build best possible channel URL for avatar fetch
            ch_url = (e.get("uploader_url") or e.get("channel_url") or "")
            if not ch_url:
                ch_id = e.get("channel_id") or ""
                up_id = e.get("uploader_id") or ""
                if ch_id:
                    ch_url = f"https://www.youtube.com/channel/{ch_id}"
                elif up_id:
                    ch_url = f"https://www.youtube.com/{up_id}" if up_id.startswith("@") else f"https://www.youtube.com/@{up_id}"
            results.append({
                "id":          vid_id,
                "title":       (e.get("title") or "Sin título")[:90],
                "channel":     e.get("uploader") or e.get("channel") or "Canal",
                "channel_url": ch_url,
                "views":       e.get("view_count"),
                "duration":    e.get("duration"),
                "timestamp":   e.get("timestamp"),
                "thumb":       f"https://img.youtube.com/vi/{vid_id}/mqdefault.jpg",
            })
            if len(results) >= max_n: break
        return results
    except Exception:
        return []

def render_card(v, is_yours=False, thumb_b64="", user_title="", user_channel=""):
    vid_id   = v.get("id","")
    title    = (user_title or v.get("title","")) if is_yours else v.get("title","")
    channel  = (user_channel or v.get("channel","")) if is_yours else v.get("channel","")
    views    = v.get("views")
    ts       = v.get("timestamp")
    dur      = fmt_duration(v.get("duration"))
    ago      = time_ago(ts)
    views_s  = fmt_views(views)
    vph_s, mult_info = vph_badge(views, ts)

    # thumbnail
    if is_yours and thumb_b64:
        thumb_html = f'<div class="yt-thumb-wrap yours-wrap"><img src="data:image/jpeg;base64,{thumb_b64}"></div>'
    elif is_yours:
        thumb_html = '<div class="yt-thumb-wrap yours-wrap" style="display:flex;align-items:center;justify-content:center;color:#555;font-size:13px">Sube tu miniatura</div>'
    else:
        thumb_html = (
            f'<a href="https://www.youtube.com/watch?v={vid_id}" target="_blank" style="text-decoration:none">'
            f'<div class="yt-thumb-wrap"><img src="{v["thumb"]}" loading="lazy">'
            + (f'<div class="yt-duration">{dur}</div>' if dur else "")
            + '</div></a>'
        )

    # avatar — use uploaded icon for user card, real channel photo for others
    if is_yours:
        icon_b64 = v.get("icon_b64", "")
        if icon_b64:
            avatar_html = f'<img class="yt-avatar" src="data:image/jpeg;base64,{icon_b64}">'
        else:
            avatar_html = f'<div class="yt-avatar-placeholder">{channel[:1].upper()}</div>'
    else:
        avatar_url = v.get("avatar", "")
        if avatar_url:
            avatar_html = f'<img class="yt-avatar" src="{avatar_url}" loading="lazy">'
        else:
            avatar_html = f'<div class="yt-avatar-placeholder">{channel[:1].upper()}</div>'

    # badges
    badges = ""
    if vph_s:
        badges += f'<span class="badge-vph">{vph_s}</span>'
    if mult_info:
        badges += f'<span class="{mult_info[0]}">{mult_info[1]}</span>'
    badges_html = f'<div class="yt-badges">{badges}</div>' if badges else ""

    yours_badge = '<div><span class="yours-badge">Tu video</span></div>' if is_yours else ""

    views_line = ""
    if views_s: views_line += views_s
    if ago:     views_line += f" · {ago}"

    t = title.replace('<','&lt;').replace('>','&gt;')
    ch = channel.replace('<','&lt;').replace('>','&gt;')

    st.markdown(f"""<div class="yt-card">
{thumb_html}
{yours_badge}
<div class="yt-meta">
  {avatar_html}
  <div class="yt-info">
    <div class="yt-title">{t}</div>
    <div class="yt-channel-line">{ch}</div>
    <div class="yt-views-line">{views_line}</div>
    {badges_html}
  </div>
  <div class="yt-dots">⋮</div>
</div>
</div>""", unsafe_allow_html=True)

# ── sidebar ──────────────────────────────────────────────────────────────────
with st.sidebar:

    uploaded      = st.file_uploader("Tu miniatura", type=["jpg","jpeg","png","webp"])
    uploaded_icon = st.file_uploader("Tu ícono de canal", type=["jpg","jpeg","png","webp"])
    user_title    = st.text_input("Tu título",   placeholder="Escribe tu título...")
    user_channel  = st.text_input("Tu canal",    placeholder="Nombre del canal")
    st.divider()
    custom_niche = st.text_input("Nicho / búsqueda", placeholder="ej: roblox, finanzas, autos...")
    col1, col2 = st.columns(2)
    with col1:
        if st.button("Cargar", use_container_width=True):
            q = custom_niche.strip()
            st.session_state["active_niche"] = q if q else "trending"
            st.cache_data.clear()
            st.rerun()
    with col2:
        if st.button("Random", use_container_width=True):
            st.session_state["random_pos"] = random.randint(0, 23)
            st.rerun()

# ── fetch ─────────────────────────────────────────────────────────────────────
active = st.session_state.get("active_niche", "trending")
with st.spinner("Cargando videos..."):
    if active == "trending":
        videos = fetch_videos("https://www.youtube.com/feed/trending", query=False, max_n=23)
    else:
        videos = fetch_videos(active, query=True, max_n=23)
        if active != "trending":
            st.markdown(f'<div style="color:#aaa;font-size:12px;margin-bottom:12px">Competencia: <b style="color:#fff">{active}</b></div>', unsafe_allow_html=True)

# fallback
while len(videos) < 23:
    videos.append({
        "id":"dQw4w9WgXcQ","title":f"Video #{len(videos)+1}",
        "channel":"Canal","views":random.randint(100_000,5_000_000),
        "duration":random.randint(120,1800),"timestamp":None,
        "thumb":"https://img.youtube.com/vi/dQw4w9WgXcQ/mqdefault.jpg","avatar":""
    })

# process thumbnail
thumb_b64 = ""
if uploaded:
    try:
        img = Image.open(uploaded).convert("RGB")
        img.thumbnail((640, 360))
        thumb_b64 = img_to_b64(img)
    except Exception:
        pass

# process channel icon
icon_b64 = ""
if uploaded_icon:
    try:
        ico = Image.open(uploaded_icon).convert("RGB")
        ico.thumbnail((88, 88))
        icon_b64 = img_to_b64(ico)
    except Exception:
        pass

# insert user card
pos = st.session_state.get("random_pos", 0)
user_card = {"id":"","title":user_title or "Tu título aquí","channel":user_channel or "Tu canal",
             "views":None,"duration":None,"timestamp":None,"thumb":"","avatar":"","icon_b64": icon_b64}
cards = [(v, False) for v in videos[:23]]
cards.insert(pos, (user_card, True))
cards = cards[:24]

# ── pre-fetch all channel avatars in parallel ─────────────────────────────────
ch_urls = tuple(v.get("channel_url","") for v, is_yours in cards if not is_yours)
with st.spinner("Cargando fotos de canales..."):
    avatar_cache = batch_fetch_avatars(ch_urls)

# inject cached avatars into video dicts
for v, is_yours in cards:
    if not is_yours:
        ch_url = v.get("channel_url","")
        if ch_url and not v.get("avatar"):
            v["avatar"] = avatar_cache.get(ch_url, "")

# ── grid 6×4 ─────────────────────────────────────────────────────────────────
for row in range(6):
    cols = st.columns(4, gap="medium")
    for ci, col in enumerate(cols):
        idx = row * 4 + ci
        if idx < len(cards):
            vid, is_yours = cards[idx]
            with col:
                render_card(vid, is_yours=is_yours, thumb_b64=thumb_b64 if is_yours else "",
                            user_title=user_title, user_channel=user_channel)
