"""
Letterboxd Analiz - Aşama 2
---------------------------
data/ altındaki JSON dosyalarını pandas DataFrame'e çevirir, temizler,
özet istatistikler çıkarır ve data/plots/ altına grafikler üretir.

Üretilen çıktılar:
  - data/films_clean.csv        → detay DataFrame'i (analiz için hazır)
  - data/summary_stats.txt      → özet istatistikler
  - data/plots/rating_dist.png  → puan dağılımı
  - data/plots/runtime_dist.png → süre dağılımı
  - data/plots/genre_counts.png → tür frekansları
  - data/plots/year_trend.png   → yıl bazlı film sayısı
  - data/plots/top_rated.png    → en yüksek puanlı 15 film
"""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")  # başsız (non-interactive) backend
import matplotlib.pyplot as plt
import pandas as pd


DATA_DIR = Path(__file__).parent / "data"
PLOTS_DIR = DATA_DIR / "plots"


# ---------------------------------------------------------------------------
# Veri yükleme & temizlik
# ---------------------------------------------------------------------------

def load_detail_df(path: Path = DATA_DIR / "films_detail.json") -> pd.DataFrame:
    """films_detail.json → DataFrame, liste alanları dahil."""
    records = json.loads(path.read_text(encoding="utf-8"))
    df = pd.DataFrame(records)

    # Sayısal alanları kesin tipe çevir
    for col in ("year", "rating_count", "runtime_minutes"):
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce").astype("Int64")
    if "rating" in df.columns:
        df["rating"] = pd.to_numeric(df["rating"], errors="coerce")

    # Liste alanlarının tipini garantile (JSON okurken None geldiyse [] yap)
    for col in ("genres", "cast", "countries"):
        if col in df.columns:
            df[col] = df[col].apply(lambda x: x if isinstance(x, list) else [])
        else:
            df[col] = [[] for _ in range(len(df))]

    # Kolay filtreleme için türlerin lowercase string set'i
    df["genres_norm"] = df["genres"].apply(lambda gs: {g.lower() for g in gs})

    return df


def load_summary_df(path: Path) -> pd.DataFrame:
    """popular_films.json veya genre_*.json → DataFrame."""
    records = json.loads(path.read_text(encoding="utf-8"))
    df = pd.DataFrame(records)
    if "average_rating" in df.columns:
        df["average_rating"] = pd.to_numeric(df["average_rating"], errors="coerce")
    return df


def load_all_genre_lists() -> dict[str, pd.DataFrame]:
    """data/genre_*.json dosyalarını yükle, {tür: DataFrame} döner."""
    out: dict[str, pd.DataFrame] = {}
    for p in sorted(DATA_DIR.glob("genre_*.json")):
        genre = p.stem.replace("genre_", "")
        out[genre] = load_summary_df(p)
    return out


# ---------------------------------------------------------------------------
# Özet istatistikler
# ---------------------------------------------------------------------------

def summary_stats(df: pd.DataFrame) -> str:
    """Açıklayıcı istatistikleri düz metin olarak döner."""
    lines: list[str] = []
    lines.append("=" * 60)
    lines.append("LETTERBOXD DETAY VERİ SETİ - ÖZET")
    lines.append("=" * 60)
    lines.append(f"Toplam film: {len(df)}")
    lines.append("")

    # Puan
    r = df["rating"].dropna()
    if len(r):
        lines.append(f"PUAN (0-5):")
        lines.append(f"  ortalama : {r.mean():.2f}")
        lines.append(f"  medyan   : {r.median():.2f}")
        lines.append(f"  min/max  : {r.min():.2f} / {r.max():.2f}")
        lines.append(f"  std      : {r.std():.2f}")
        lines.append("")

    # Süre
    rt = df["runtime_minutes"].dropna()
    if len(rt):
        lines.append(f"SÜRE (dakika):")
        lines.append(f"  ortalama : {rt.mean():.0f}")
        lines.append(f"  medyan   : {rt.median():.0f}")
        lines.append(f"  min/max  : {rt.min()} / {rt.max()}")
        lines.append("")

    # Yıl
    yr = df["year"].dropna()
    if len(yr):
        lines.append(f"YIL:")
        lines.append(f"  en eski  : {yr.min()}")
        lines.append(f"  en yeni  : {yr.max()}")
        lines.append(f"  ortalama : {yr.mean():.0f}")
        lines.append("")

    # Oy sayısı
    rc = df["rating_count"].dropna()
    if len(rc):
        lines.append(f"OY SAYISI:")
        lines.append(f"  toplam   : {int(rc.sum()):,}")
        lines.append(f"  ortalama : {int(rc.mean()):,}")
        lines.append("")

    # En çok geçen türler
    all_genres = [g for gs in df["genres"] for g in gs]
    if all_genres:
        top = pd.Series(all_genres).value_counts().head(10)
        lines.append("EN ÇOK GEÇEN 10 TÜR:")
        for name, n in top.items():
            lines.append(f"  {name:20s} {n}")
        lines.append("")

    # En yüksek 10 puan
    top_rated = df.dropna(subset=["rating"]).nlargest(10, "rating")
    lines.append("EN YÜKSEK PUANLI 10 FİLM:")
    for _, row in top_rated.iterrows():
        lines.append(f"  {row['rating']:.2f}  {row['title']} ({row['year']})")

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Grafikler
# ---------------------------------------------------------------------------

def _save(fig, name: str) -> None:
    PLOTS_DIR.mkdir(parents=True, exist_ok=True)
    path = PLOTS_DIR / name
    fig.tight_layout()
    fig.savefig(path, dpi=120, bbox_inches="tight")
    plt.close(fig)
    print(f"[GRAFİK] {path.name}")


def plot_rating_distribution(df: pd.DataFrame) -> None:
    r = df["rating"].dropna()
    if r.empty:
        return
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.hist(r, bins=15, color="#00c030", edgecolor="#113", alpha=0.85)
    ax.axvline(r.mean(), color="#d33", linestyle="--", label=f"Ortalama = {r.mean():.2f}")
    ax.set_title("Letterboxd Puan Dağılımı", fontsize=14)
    ax.set_xlabel("Puan (0-5)")
    ax.set_ylabel("Film sayısı")
    ax.legend()
    ax.grid(alpha=0.3)
    _save(fig, "rating_dist.png")


def plot_runtime_distribution(df: pd.DataFrame) -> None:
    rt = df["runtime_minutes"].dropna()
    if rt.empty:
        return
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.hist(rt, bins=15, color="#40a0e0", edgecolor="#113", alpha=0.85)
    ax.axvline(rt.mean(), color="#d33", linestyle="--", label=f"Ortalama = {rt.mean():.0f} dk")
    ax.set_title("Film Süresi Dağılımı", fontsize=14)
    ax.set_xlabel("Süre (dakika)")
    ax.set_ylabel("Film sayısı")
    ax.legend()
    ax.grid(alpha=0.3)
    _save(fig, "runtime_dist.png")


def plot_genre_counts(df: pd.DataFrame, top_n: int = 12) -> None:
    all_genres = [g for gs in df["genres"] for g in gs]
    if not all_genres:
        return
    counts = pd.Series(all_genres).value_counts().head(top_n)
    fig, ax = plt.subplots(figsize=(9, 5))
    ax.barh(counts.index[::-1], counts.values[::-1], color="#ffa030", edgecolor="#113")
    ax.set_title(f"En Çok Geçen {top_n} Tür", fontsize=14)
    ax.set_xlabel("Film sayısı")
    ax.grid(alpha=0.3, axis="x")
    _save(fig, "genre_counts.png")


def plot_year_trend(df: pd.DataFrame) -> None:
    yr = df["year"].dropna().astype(int)
    if yr.empty:
        return
    counts = yr.value_counts().sort_index()
    fig, ax = plt.subplots(figsize=(9, 5))
    ax.bar(counts.index, counts.values, color="#c040a0", edgecolor="#113")
    ax.set_title("Yapım Yılına Göre Film Sayısı", fontsize=14)
    ax.set_xlabel("Yıl")
    ax.set_ylabel("Film sayısı")
    ax.grid(alpha=0.3, axis="y")
    _save(fig, "year_trend.png")


def plot_top_rated(df: pd.DataFrame, top_n: int = 15) -> None:
    top = df.dropna(subset=["rating"]).nlargest(top_n, "rating")
    if top.empty:
        return
    labels = [f"{r.title[:30]} ({r.year})" for r in top.itertuples()]
    fig, ax = plt.subplots(figsize=(10, 6))
    ax.barh(labels[::-1], top["rating"].values[::-1], color="#00c030", edgecolor="#113")
    ax.set_xlim(3.5, 5.0)
    ax.set_title(f"En Yüksek Puanlı {top_n} Film", fontsize=14)
    ax.set_xlabel("Puan (0-5)")
    ax.grid(alpha=0.3, axis="x")
    _save(fig, "top_rated.png")


def plot_rating_vs_runtime(df: pd.DataFrame) -> None:
    sub = df.dropna(subset=["rating", "runtime_minutes"])
    if sub.empty:
        return
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.scatter(sub["runtime_minutes"], sub["rating"], s=40, c="#00c030", edgecolors="#113", alpha=0.7)
    ax.set_title("Süre ve Puan İlişkisi", fontsize=14)
    ax.set_xlabel("Süre (dakika)")
    ax.set_ylabel("Puan")
    ax.grid(alpha=0.3)
    _save(fig, "runtime_vs_rating.png")


# ---------------------------------------------------------------------------
# Ana akış
# ---------------------------------------------------------------------------

def main() -> None:
    df = load_detail_df()
    print(f"[YÜKLE] films_detail.json -> {len(df)} kayıt\n")

    # Temizlenmiş CSV kaydet (liste alanlarını virgül ile birleştir)
    csv_df = df.copy()
    for col in ("genres", "cast", "countries"):
        csv_df[col] = csv_df[col].apply(lambda xs: ", ".join(xs) if isinstance(xs, list) else "")
    csv_df = csv_df.drop(columns=["genres_norm"], errors="ignore")
    csv_path = DATA_DIR / "films_clean.csv"
    csv_df.to_csv(csv_path, index=False, encoding="utf-8-sig")
    print(f"[KAYIT] {csv_path.name}")

    # Özet istatistikler
    txt = summary_stats(df)
    (DATA_DIR / "summary_stats.txt").write_text(txt, encoding="utf-8")
    print(f"[KAYIT] summary_stats.txt\n")
    print(txt)
    print()

    # Grafikler
    plot_rating_distribution(df)
    plot_runtime_distribution(df)
    plot_genre_counts(df)
    plot_year_trend(df)
    plot_top_rated(df)
    plot_rating_vs_runtime(df)

    print("\n[TAMAM] Analiz bitti. data/ ve data/plots/ klasörlerine bak.")


if __name__ == "__main__":
    main()
