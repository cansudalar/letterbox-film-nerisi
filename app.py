"""
Letterboxd Film Keşif Uygulaması - Aşama 3 (Streamlit)
------------------------------------------------------
Üç sekme:
  1. Veri Özeti  — istatistikler, grafikler
  2. Ruh Hali    — 10 ruh hali profili ile film önerisi
  3. Benzer Film — içerik bazlı benzerlik

Çalıştırma:
    streamlit run app.py
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import streamlit as st

from recommender import MOODS, load_films as load_recommender_df, recommend, resolve_mood
from similarity import SimilarityEngine, load_films as load_similarity_df
from analysis import (
    load_detail_df,
    summary_stats,
)


DATA_DIR = Path(__file__).parent / "data"
PLOTS_DIR = DATA_DIR / "plots"


# ---------------------------------------------------------------------------
# Sayfa yapılandırması
# ---------------------------------------------------------------------------

st.set_page_config(
    page_title="Letterboxd Film Keşif",
    page_icon="🎬",
    layout="wide",
)


@st.cache_data(show_spinner=False)
def load_data():
    df = load_detail_df()
    return df


@st.cache_resource(show_spinner=False)
def get_similarity_engine():
    df = load_similarity_df()
    return SimilarityEngine(df)


df = load_data()

# ---------------------------------------------------------------------------
# Sidebar — genel istatistikler
# ---------------------------------------------------------------------------

with st.sidebar:
    st.title("🎬 Letterboxd Keşif")
    st.caption("Aşama 1-2-3 entegre gösterim")
    st.divider()
    st.metric("Toplam film", len(df))
    if "rating" in df and df["rating"].notna().any():
        st.metric("Ortalama puan", f"{df['rating'].mean():.2f} / 5")
    if "runtime_minutes" in df and df["runtime_minutes"].notna().any():
        st.metric("Ortalama süre", f"{df['runtime_minutes'].mean():.0f} dk")
    if "year" in df and df["year"].notna().any():
        yr = df["year"].dropna().astype(int)
        st.metric("Yıl aralığı", f"{yr.min()} – {yr.max()}")
    st.divider()
    st.caption("Veri: Letterboxd (scraper.py ile toplandı)")


# ---------------------------------------------------------------------------
# Sekmeler
# ---------------------------------------------------------------------------

tab_overview, tab_mood, tab_similar = st.tabs(
    ["📊 Veri Özeti", "😊 Ruh Haline Göre Öneri", "🔗 Benzer Film"]
)


# =============================================================================
# TAB 1 — Veri Özeti
# =============================================================================

with tab_overview:
    st.header("Veri Seti Özeti")

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Film sayısı", len(df))
    col2.metric("Ortalama puan", f"{df['rating'].mean():.2f}")
    col3.metric("Ortalama süre", f"{df['runtime_minutes'].mean():.0f} dk")
    col4.metric("Toplam oy", f"{int(df['rating_count'].sum()):,}")

    st.divider()

    # Grafikleri 2 sütunda göster
    plots = [
        ("rating_dist.png", "Puan Dağılımı"),
        ("runtime_dist.png", "Süre Dağılımı"),
        ("genre_counts.png", "Tür Frekansları"),
        ("year_trend.png", "Yıl Trendi"),
        ("top_rated.png", "En Yüksek Puanlılar"),
        ("runtime_vs_rating.png", "Süre – Puan"),
    ]
    cols = st.columns(2)
    for i, (fname, title) in enumerate(plots):
        path = PLOTS_DIR / fname
        if path.exists():
            with cols[i % 2]:
                st.subheader(title)
                st.image(str(path), use_container_width=True)
        else:
            cols[i % 2].info(f"{fname} bulunamadı — önce `python analysis.py` çalıştırın.")

    st.divider()
    st.subheader("Tüm Filmler")
    display_cols = ["title", "year", "rating", "runtime_minutes", "director", "genres"]
    table = df[display_cols].copy()
    table["genres"] = table["genres"].apply(lambda xs: ", ".join(xs) if isinstance(xs, list) else "")
    table.columns = ["Başlık", "Yıl", "Puan", "Süre (dk)", "Yönetmen", "Türler"]
    st.dataframe(
        table.sort_values("Puan", ascending=False),
        use_container_width=True,
        hide_index=True,
    )

    with st.expander("Özet istatistikler (metin)"):
        st.code(summary_stats(df), language="text")


# =============================================================================
# TAB 2 — Ruh Haline Göre Öneri
# =============================================================================

with tab_mood:
    st.header("Ruh Haline Göre Film Önerisi")
    st.caption("10 profil arasından seçim yap; tür, puan ve süre filtreleri otomatik uygulanır.")

    col_l, col_r = st.columns([1, 2])

    with col_l:
        mood_key = st.selectbox(
            "Ruh halini seç",
            options=list(MOODS.keys()),
            format_func=lambda k: f"{k} — {MOODS[k].description}",
        )
        mood = MOODS[mood_key]

        limit = st.slider("Kaç film önerilsin?", 1, 20, 10)

        st.subheader("İnce ayar (opsiyonel)")
        override_min_rating = st.slider(
            "Minimum puan",
            min_value=3.0, max_value=5.0,
            value=float(mood.min_rating),
            step=0.1,
        )
        override_max_runtime = st.slider(
            "Maximum süre (dk)",
            min_value=60, max_value=240,
            value=int(mood.max_runtime) if mood.max_runtime else 240,
            step=5,
        )

        st.divider()
        st.markdown(f"**Profil**: `{mood.key}`")
        st.markdown(f"**Hedef türler**: {', '.join(mood.genres)}")
        if mood.avoid_genres:
            st.markdown(f"**Kaçınılan**: {', '.join(mood.avoid_genres)}")

    with col_r:
        rec_df = load_recommender_df()
        picks = recommend(
            rec_df,
            mood,
            limit=limit,
            max_runtime=override_max_runtime,
            min_rating=override_min_rating,
        )

        if picks.empty:
            st.warning("Bu profil + filtrelerle eşleşen film bulunamadı. Filtreleri gevşet.")
        else:
            st.success(f"{len(picks)} film bulundu")
            for row in picks.itertuples():
                year = int(row.year) if pd.notna(row.year) else "—"
                rating = f"{row.rating:.2f}" if pd.notna(row.rating) else "—"
                rt = f"{int(row.runtime_minutes)} dk" if pd.notna(row.runtime_minutes) else "—"
                genres_text = ", ".join(row.genres[:3]) if row.genres else ""

                with st.container(border=True):
                    c1, c2 = st.columns([3, 1])
                    c1.markdown(f"### {row.title} ({year})")
                    c1.caption(f"**Tür**: {genres_text}  ·  **Süre**: {rt}")
                    c1.markdown(
                        f"[Letterboxd sayfası]({row.url})  ·  "
                        f"**Skor**: {row.score:.2f}"
                    )
                    c2.metric("Puan", rating)


# =============================================================================
# TAB 3 — Benzer Film
# =============================================================================

with tab_similar:
    st.header("İçerik Bazlı Benzer Film Bulucu")
    st.caption("Bir film seç, türü + yönetmeni + oyuncuları benzer olan filmleri TF-IDF/cosine ile bul.")

    engine = get_similarity_engine()
    slugs_sorted = sorted(engine.df["slug"].tolist(), key=lambda s: s)
    titles_map = dict(zip(engine.df["slug"], engine.df["title"]))

    col_l, col_r = st.columns([1, 2])

    with col_l:
        chosen_slug = st.selectbox(
            "Film seç",
            options=slugs_sorted,
            format_func=lambda s: titles_map.get(s, s),
        )
        sim_limit = st.slider("Kaç benzer film?", 3, 15, 8)

        source = engine.df.loc[engine.slug_to_idx[chosen_slug]]
        st.divider()
        year = int(source["year"]) if pd.notna(source["year"]) else "—"
        st.markdown(f"### {source['title']} ({year})")
        st.markdown(f"**Yönetmen**: {source.get('director') or '—'}")
        st.markdown(f"**Türler**: {', '.join(source.get('genres') or [])}")
        if pd.notna(source.get("rating")):
            st.metric("Letterboxd Puanı", f"{source['rating']:.2f}")
        if source.get("description"):
            st.caption(source["description"])

    with col_r:
        picks = engine.find_similar(chosen_slug, limit=sim_limit)
        st.subheader("Benzer filmler")
        for row in picks.itertuples():
            year = int(row.year) if pd.notna(row.year) else "—"
            rating = f"{row.rating:.2f}" if pd.notna(row.rating) else "—"
            genres_text = ", ".join(row.genres[:3]) if row.genres else ""
            with st.container(border=True):
                c1, c2 = st.columns([3, 1])
                c1.markdown(f"**{row.title}** ({year})")
                c1.caption(f"{genres_text}  ·  yön: {row.director or '—'}")
                c1.progress(min(float(row.similarity), 1.0), text=f"Benzerlik: {row.similarity:.3f}")
                c1.markdown(f"[Letterboxd]({row.url})")
                c2.metric("Puan", rating)
