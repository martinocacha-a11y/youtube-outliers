"""
YouTube Channel Outliers Analyzer
==================================
Identificar videos con rendimiento excepcional (outliers) en canales de YouTube.
"""

import streamlit as st
import pandas as pd
import numpy as np
import plotly.graph_objects as go
from datetime import datetime
from typing import List, Dict, Tuple, Optional
import requests
import logging
import os
from dotenv import load_dotenv

# ═══════════════════════════════════════════════════════════════════════════
# CONFIGURACIÓN INICIAL
# ═══════════════════════════════════════════════════════════════════════════

load_dotenv(dotenv_path=os.path.join(os.path.dirname(__file__), "..", ".env"))
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Cargar API key desde .env o usar default configurado
if "api_key" not in st.session_state:
    api_key_from_env = os.getenv("YOUTUBE_API_KEY", "").strip()
    # API Key configurada automáticamente (usuario ha asumido el riesgo)
    default_api_key = "AIzaSyCIqUwYwwJmKjXt_aTB7NWYHXtlApS9YSc"
    st.session_state.api_key = api_key_from_env if api_key_from_env else default_api_key

st.set_page_config(
    page_title="YouTube Outliers",
    page_icon="🔥",
    layout="wide"
)

# Ocultar "app" del sidebar en todas las páginas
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
    // Ocultar inmediatamente sin parpadeo
    document.addEventListener('DOMContentLoaded', function() {
        const firstLi = document.querySelector('[data-testid="stSidebarNav"] li:first-child');
        if (firstLi) firstLi.style.display = 'none';
    });

    // Por si acaso, ejecutar también al instante
    const firstLi = document.querySelector('[data-testid="stSidebarNav"] li:first-child');
    if (firstLi) firstLi.style.display = 'none';
</script>
""", unsafe_allow_html=True)

# Paleta de colores Ecotronk
COLOR_PRIMARY = "#FF0000"
COLOR_SECONDARY = "#FFFFFF"
COLOR_BACKGROUND = "#0A0A0A"
COLOR_ACCENT = "#FF3333"
COLOR_NORMAL = "#D3D3D3"

# ═══════════════════════════════════════════════════════════════════════════
# FUNCIONES PRINCIPALES
# ═══════════════════════════════════════════════════════════════════════════

def extract_handle_from_url(input_str: str) -> str:
    """Extrae el handle de diferentes formatos de URL."""
    input_str = input_str.strip()

    # Si es una URL completa
    if "youtube.com/" in input_str:
        if "/@" in input_str:
            # https://youtube.com/@nombre o youtube.com/@nombre
            handle = input_str.split("/@")[-1].split("?")[0].split("/")[0]
            return f"@{handle}"
        elif "/c/" in input_str:
            # https://youtube.com/c/nombre
            handle = input_str.split("/c/")[-1].split("?")[0].split("/")[0]
            return handle
        elif "/user/" in input_str:
            # https://youtube.com/user/nombre
            handle = input_str.split("/user/")[-1].split("?")[0].split("/")[0]
            return handle

    # Si ya es un handle o ID
    return input_str


def get_channel_id_from_handle(handle: str, api_key: str) -> Optional[str]:
    """Obtiene el ID del canal a partir del handle (@nombre)."""
    try:
        if handle.startswith("@"):
            handle = handle[1:]

        url = "https://www.googleapis.com/youtube/v3/search"
        params = {
            "part": "snippet",
            "q": f"@{handle}",
            "type": "channel",
            "key": api_key,
            "maxResults": 1
        }

        response = requests.get(url, params=params, timeout=10)
        response.raise_for_status()
        data = response.json()

        if data.get("items"):
            return data["items"][0]["snippet"]["channelId"]
        return None

    except Exception as e:
        logger.error(f"Error obteniendo channel ID: {e}")
        return None


def get_channel_videos(channel_id: str, api_key: str, max_results: int = 100) -> List[Dict]:
    """Obtiene los últimos videos de un canal."""
    try:
        videos_data = []
        next_page_token = None

        url = "https://www.googleapis.com/youtube/v3/channels"
        params = {
            "part": "contentDetails",
            "id": channel_id,
            "key": api_key
        }

        response = requests.get(url, params=params, timeout=10)
        response.raise_for_status()
        data = response.json()

        if not data.get("items"):
            raise ValueError("Canal no encontrado")

        uploads_playlist_id = data["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]

        url = "https://www.googleapis.com/youtube/v3/playlistItems"

        while len(videos_data) < max_results:
            params = {
                "part": "contentDetails,snippet",
                "playlistId": uploads_playlist_id,
                "key": api_key,
                "maxResults": min(50, max_results - len(videos_data)),
                "pageToken": next_page_token
            }

            response = requests.get(url, params=params, timeout=10)
            response.raise_for_status()
            data = response.json()

            for item in data.get("items", []):
                video_id = item["contentDetails"]["videoId"]
                videos_data.append({
                    "video_id": video_id,
                    "title": item["snippet"]["title"],
                    "published_at": item["snippet"]["publishedAt"],
                })

            next_page_token = data.get("nextPageToken")
            if not next_page_token:
                break

        return videos_data[:max_results]

    except Exception as e:
        logger.error(f"Error obteniendo videos: {e}")
        raise


def format_duration(seconds: int) -> str:
    """Convierte segundos a formato MM:SS o HH:MM:SS."""
    hours = seconds // 3600
    minutes = (seconds % 3600) // 60
    secs = seconds % 60

    if hours > 0:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    else:
        return f"{minutes}:{secs:02d}"


def format_time_ago(published_at: pd.Timestamp) -> str:
    """Convierte timestamp a 'hace X días/horas/minutos'."""
    now = pd.Timestamp.now(tz=published_at.tz)
    diff = now - published_at

    days = diff.days
    hours = diff.seconds // 3600
    minutes = (diff.seconds % 3600) // 60

    if days > 0:
        return f"hace {days} día{'s' if days > 1 else ''}"
    elif hours > 0:
        return f"hace {hours} hora{'s' if hours > 1 else ''}"
    else:
        return f"hace {minutes} minuto{'s' if minutes > 1 else ''}"


def calculate_views_per_hour(views: int, published_at: pd.Timestamp) -> float:
    """Calcula vistas por hora desde la publicación."""
    now = pd.Timestamp.now(tz=published_at.tz)
    hours_elapsed = max((now - published_at).total_seconds() / 3600, 1)
    return views / hours_elapsed


def parse_duration(duration_str: str) -> int:
    """Convierte duración ISO 8601 a segundos."""
    import re
    pattern = r'PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?'
    match = re.match(pattern, duration_str)
    if match:
        hours = int(match.group(1) or 0)
        minutes = int(match.group(2) or 0)
        seconds = int(match.group(3) or 0)
        return hours * 3600 + minutes * 60 + seconds
    return 0


def get_video_statistics(video_ids: List[str], api_key: str) -> Dict[str, Dict]:
    """Obtiene estadísticas de videos."""
    try:
        stats = {}

        for i in range(0, len(video_ids), 50):
            batch = video_ids[i:i+50]
            url = "https://www.googleapis.com/youtube/v3/videos"
            params = {
                "part": "statistics,contentDetails",
                "id": ",".join(batch),
                "key": api_key
            }

            response = requests.get(url, params=params, timeout=10)
            response.raise_for_status()
            data = response.json()

            for item in data.get("items", []):
                video_id = item["id"]
                duration_seconds = parse_duration(item["contentDetails"]["duration"])
                is_short = duration_seconds <= 90

                stats[video_id] = {
                    "views": int(item["statistics"].get("viewCount", 0)),
                    "likes": int(item["statistics"].get("likeCount", 0)),
                    "comments": int(item["statistics"].get("commentCount", 0)),
                    "duration": duration_seconds,
                    "type": "SF" if is_short else "LF"
                }

        return stats

    except Exception as e:
        logger.error(f"Error obteniendo estadísticas: {e}")
        raise


def identify_outliers(df: pd.DataFrame, threshold: float = 2.5) -> Tuple[pd.DataFrame, float, float]:
    """Identifica videos outliers."""
    median_views = df["views"].median()
    outlier_threshold = median_views * threshold

    df["is_outlier"] = df["views"] >= outlier_threshold
    df["performance_ratio"] = df["views"] / median_views

    return df, median_views, outlier_threshold


def create_scatter_plot(df: pd.DataFrame, median_views: float) -> go.Figure:
    """Crea gráfico de dispersión."""
    outliers = df[df["is_outlier"]]
    normal = df[~df["is_outlier"]]

    fig = go.Figure()

    if not normal.empty:
        fig.add_trace(go.Scatter(
            x=normal["published_at"],
            y=normal["views"],
            mode="markers",
            name="Videos Normales",
            marker=dict(
                size=8,
                color=COLOR_NORMAL,
                opacity=0.6,
            ),
            text=normal["title"],
            hovertemplate="<b>%{text}</b><br>Vistas: %{y:,.0f}<extra></extra>"
        ))

    if not outliers.empty:
        fig.add_trace(go.Scatter(
            x=outliers["published_at"],
            y=outliers["views"],
            mode="markers",
            name="Outliers 🔥",
            marker=dict(
                size=12,
                color=COLOR_PRIMARY,
                opacity=0.9,
            ),
            text=outliers["title"],
            hovertemplate="<b>%{text}</b><br>Vistas: %{y:,.0f}<extra></extra>",
        ))

    fig.add_hline(
        y=median_views,
        line_dash="dash",
        line_color=COLOR_PRIMARY,
        annotation_text="Mediana"
    )

    fig.update_layout(
        title="📊 Vistas en el Tiempo",
        xaxis_title="Fecha",
        yaxis_title="Vistas",
        hovermode="closest",
        template="plotly_dark",
        plot_bgcolor=COLOR_BACKGROUND,
        paper_bgcolor=COLOR_BACKGROUND,
        height=500,
    )

    return fig


# ═══════════════════════════════════════════════════════════════════════════
# INTERFAZ
# ═══════════════════════════════════════════════════════════════════════════

# Espacio en blanco y centrar contenido
for _ in range(12):
    st.markdown("")

st.markdown("""
<style>
    .centered-container {
        display: flex;
        justify-content: center;
        flex-direction: column;
        align-items: center;
        max-width: 600px;
        margin: 0 auto;
    }
</style>
<div class="centered-container">
""", unsafe_allow_html=True)

st.markdown("## 📺 URL del Canal")

channel_input = st.text_input(
    "Pega aquí el URL o handle del canal",
    placeholder="https://youtube.com/@nombre o @nombre o UCxxxxxx",
    label_visibility="collapsed"
)

# Valores fijos
max_videos = 100000  # Descargar todos los videos del canal
outlier_threshold = 2.5  # Umbral fijo de outliers

analyze_button = st.button("🚀 Analizar", use_container_width=True, type="primary")

st.markdown("</div>", unsafe_allow_html=True)

if analyze_button:
    if not channel_input.strip():
        st.error("❌ Ingresa un handle o ID de canal")
        st.stop()

    if not st.session_state.api_key:
        st.error("❌ Configura tu YouTube API Key")
        st.stop()

    with st.spinner("🔍 Analizando..."):
        try:
            # Extraer handle del URL si es necesario
            channel_input_clean = extract_handle_from_url(channel_input)

            if channel_input_clean.startswith("@") or (len(channel_input_clean) < 24 and "UC" not in channel_input_clean):
                st.info("🔄 Buscando canal...")
                channel_id = get_channel_id_from_handle(channel_input_clean, st.session_state.api_key)
                if not channel_id:
                    st.error(f"❌ No se encontró canal '{channel_input_clean}'")
                    st.stop()
            else:
                channel_id = channel_input_clean

            st.info(f"📥 Descargando todos los videos del canal...")
            videos = get_channel_videos(channel_id, st.session_state.api_key, max_videos)

            if not videos:
                st.error("❌ No se encontraron videos")
                st.stop()

            st.info("📊 Obteniendo estadísticas...")
            video_ids = [v["video_id"] for v in videos]
            stats = get_video_statistics(video_ids, st.session_state.api_key)

            data = []
            for video in videos:
                video_id = video["video_id"]
                if video_id in stats:
                    data.append({
                        "title": video["title"],
                        "video_id": video_id,
                        "published_at": pd.to_datetime(video["published_at"]),
                        "views": stats[video_id]["views"],
                        "likes": stats[video_id]["likes"],
                        "comments": stats[video_id]["comments"],
                        "url": f"https://www.youtube.com/watch?v={video_id}",
                        "thumbnail": f"https://img.youtube.com/vi/{video_id}/maxresdefault.jpg",
                        "type": stats[video_id]["type"],
                        "duration": stats[video_id]["duration"]
                    })

            df = pd.DataFrame(data)
            df = df.sort_values("published_at", ascending=False)

            df, median_views, outlier_threshold_value = identify_outliers(df, outlier_threshold)
            outliers_df = df[df["is_outlier"]].sort_values("views", ascending=False)

            st.success("✅ Análisis completado")

        except ValueError as e:
            st.error(f"❌ Error: {str(e)}")
            st.stop()
        except Exception as e:
            st.error(f"❌ Error: {str(e)}")
            st.stop()

    # RESULTADOS - SOLO OUTLIERS
    if len(outliers_df) > 0:
        st.markdown(f"## 🔥 {len(outliers_df)} Outliers Encontrados")

        col1, col2, col3 = st.columns(3)
        with col1:
            st.metric("Total de Videos", f"{len(df)}")
        with col2:
            st.metric("Mediana de Vistas", f"{int(median_views):,}")
        with col3:
            st.metric("% Outliers", f"{(len(outliers_df)/len(df)*100):.1f}%")

        st.divider()

        # Mostrar outliers con miniaturas
        for idx, row in outliers_df.iterrows():
            col1, col2 = st.columns([1, 4])

            with col1:
                st.image(row["thumbnail"], use_container_width=True, width=150)

            with col2:
                type_badge = "(LF)" if row["type"] == "LF" else "(SF)"
                st.markdown(f"### [{row['title']}]({row['url']}) {type_badge}")

                views_per_hour = calculate_views_per_hour(int(row["views"]), row["published_at"])

                metric_col1, metric_col2, metric_col3, metric_col4, metric_col5 = st.columns(5)
                with metric_col1:
                    st.metric("Vistas", f"{int(row['views']):,}")
                with metric_col2:
                    st.metric("Likes", f"{int(row['likes']):,}")
                with metric_col3:
                    st.metric("Duración", format_duration(int(row["duration"])))
                with metric_col4:
                    st.metric("VPH", f"{int(views_per_hour):,}")
                with metric_col5:
                    st.metric("Rendimiento", f"🔥 {row['performance_ratio']:.1f}x")

            st.divider()
    else:
        st.info("ℹ️ No se encontraron outliers en este canal")
