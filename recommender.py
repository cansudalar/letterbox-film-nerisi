"""
Letterboxd Ruh Hali Bazlı Film Öneri Sistemi - Aşama 2
------------------------------------------------------
films_detail.json'u okur, kullanıcının ruh haline göre türleri, puanı ve
süreyi filtreler, sıralı bir öneri listesi üretir.

Kullanım (CLI):
    python recommender.py mutlu
    python recommender.py uzgun --limit 5
    python recommender.py heyecan --max-runtime 120
    python recommender.py --list        # ruh hallerini listele
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import pandas as pd


DATA_DIR = Path(__file__).parent / "data"


# ---------------------------------------------------------------------------
# Ruh hali -> filtre profilleri
# ---------------------------------------------------------------------------
#
# Her ruh hali için:
#   - genres       : öncelikli türler (lowercase)
#   - avoid_genres : bu türler varsa düşür
#   - min_rating   : altındaki filmleri at
#   - max_runtime  : saatten uzun olsun istemiyorsak limit (opsiyonel)
#   - mood_desc    : kullanıcıya açıklama
#
@dataclass
class MoodProfile:
    key: str
    aliases: tuple[str, ...]
    description: str
    genres: tuple[str, ...]
    avoid_genres: tuple[str, ...] = ()
    min_rating: float = 3.5
    max_runtime: Optional[int] = None
    min_runtime: Optional[int] = None


MOODS: dict[str, MoodProfile] = {
    "mutlu": MoodProfile(
        key="mutlu",
        aliases=("happy", "neşeli", "keyifli"),
        description="Neşelendiren, hafif, içini ısıtan filmler",
        genres=("comedy", "animation", "family", "adventure", "music"),
        avoid_genres=("horror", "war", "crime"),
        min_rating=3.6,
        max_runtime=140,
    ),
    "uzgun": MoodProfile(
        key="uzgun",
        aliases=("üzgün", "sad", "hüzünlü", "melankolik"),
        description="Duygusal, düşündüren dramlar — kendine gelme filmleri",
        genres=("drama", "romance"),
        avoid_genres=("horror",),
        min_rating=3.8,
    ),
    "heyecan": MoodProfile(
        key="heyecan",
        aliases=("heyecanlı", "excited", "aksiyon", "macera"),
        description="Adrenalin pompalayan aksiyon, macera ve gerilim",
        genres=("action", "adventure", "thriller", "science fiction"),
        avoid_genres=("romance", "music"),
        min_rating=3.6,
    ),
    "korku": MoodProfile(
        key="korku",
        aliases=("korkmuş", "scared", "horror", "ürkmüş"),
        description="Tüyler ürperten korku ve psikolojik gerilim",
        genres=("horror", "thriller", "mystery"),
        min_rating=3.5,
    ),
    "romantik": MoodProfile(
        key="romantik",
        aliases=("romance", "aşk", "aşık"),
        description="Romantik hikayeler — tek başına veya ikili için",
        genres=("romance", "drama"),
        avoid_genres=("horror", "war"),
        min_rating=3.6,
        max_runtime=150,
    ),
    "dusunceli": MoodProfile(
        key="dusunceli",
        aliases=("düşünceli", "thoughtful", "felsefi", "derin"),
        description="Kafa karıştıran, üzerine düşündüren filmler",
        genres=("drama", "science fiction", "mystery", "documentary"),
        min_rating=3.9,
    ),
    "rahat": MoodProfile(
        key="rahat",
        aliases=("rahatlamak", "chill", "relaxed", "sakin"),
        description="Kafa boşaltmak için hafif ama kaliteli filmler",
        genres=("comedy", "animation", "family", "romance"),
        avoid_genres=("horror", "war", "crime"),
        min_rating=3.5,
        max_runtime=120,
    ),
    "nostaljik": MoodProfile(
        key="nostaljik",
        aliases=("nostalgic", "eski", "klasik"),
        description="Klasikler ve zamansız filmler",
        genres=("drama", "romance", "comedy"),
        min_rating=3.8,
    ),
    "eglence": MoodProfile(
        key="eglence",
        aliases=("eğlence", "fun", "komedi"),
        description="Kafa yormadan eğlenmek için",
        genres=("comedy", "adventure", "action", "animation"),
        avoid_genres=("horror", "war", "drama"),
        min_rating=3.5,
    ),
    "epik": MoodProfile(
        key="epik",
        aliases=("epic", "destan", "büyük"),
        description="Büyük çaplı, görsel şölen filmler",
        genres=("adventure", "science fiction", "fantasy", "action", "war"),
        min_rating=3.8,
        min_runtime=120,
    ),
}


def resolve_mood(name: str) -> Optional[MoodProfile]:
    """Kullanıcının yazdığı ismi bir ruh hali profiline çevirir."""
    name = name.lower().strip()
    for m in MOODS.values():
        if name == m.key or name in m.aliases:
            return m
    return None


# ---------------------------------------------------------------------------
# Veri yükleme
# ---------------------------------------------------------------------------

def load_films(path: Path = DATA_DIR / "films_detail.json") -> pd.DataFrame:
    """films_detail.json → DataFrame (öneri için gerekli alanlar)."""
    if not path.exists():
        print(f"[HATA] {path} bulunamadı. Önce scraper.py'yi çalıştırın.")
        sys.exit(1)

    records = json.loads(path.read_text(encoding="utf-8"))
    df = pd.DataFrame(records)

    df["rating"] = pd.to_numeric(df.get("rating"), errors="coerce")
    df["runtime_minutes"] = pd.to_numeric(df.get("runtime_minutes"), errors="coerce")
    df["year"] = pd.to_numeric(df.get("year"), errors="coerce")

    df["genres"] = df.get("genres", pd.Series([[]] * len(df))).apply(
        lambda x: x if isinstance(x, list) else []
    )
    df["genres_norm"] = df["genres"].apply(lambda gs: {g.lower() for g in gs})

    return df


# ---------------------------------------------------------------------------
# Öneri motoru
# ---------------------------------------------------------------------------

def score_film(row: pd.Series, mood: MoodProfile) -> float:
    """
    Bir filmin ruh haline uygunluk puanını hesaplar.
    Yüksek puan = daha iyi eşleşme.
    """
    genres = row["genres_norm"]
    if not genres:
        return -1.0

    # Ruh halinin istediği türler
    wanted = set(mood.genres)
    overlap = genres & wanted
    if not overlap:
        return -1.0  # tür eşleşmesi yoksa öneremeyiz

    # Ruh halinin kaçındığı türler varsa ağır ceza
    avoid = set(mood.avoid_genres)
    if genres & avoid:
        return -1.0

    score = 0.0

    # 1) Tür eşleşme sayısı (her eşleşen tür +1)
    score += len(overlap) * 1.0

    # 2) Letterboxd puanı (3.0-5.0 → 0.0-2.0)
    rating = row.get("rating")
    if pd.notna(rating):
        score += max(0.0, (float(rating) - 3.0)) * 1.0

    # 3) Süre sınırları
    rt = row.get("runtime_minutes")
    if pd.notna(rt):
        rt = int(rt)
        if mood.max_runtime and rt > mood.max_runtime:
            score -= (rt - mood.max_runtime) / 30.0
        if mood.min_runtime and rt < mood.min_runtime:
            score -= (mood.min_runtime - rt) / 30.0

    return score


def recommend(
    df: pd.DataFrame,
    mood: MoodProfile,
    limit: int = 10,
    max_runtime: Optional[int] = None,
    min_rating: Optional[float] = None,
) -> pd.DataFrame:
    """Bir ruh hali için filtrelenmiş ve sıralanmış film listesi döner."""
    # Kullanıcı override'ları
    mr = min_rating if min_rating is not None else mood.min_rating
    xr = max_runtime if max_runtime is not None else mood.max_runtime

    working = df.copy()
    working = working[working["rating"].fillna(0) >= mr]
    if xr is not None:
        working = working[
            working["runtime_minutes"].isna() | (working["runtime_minutes"] <= xr)
        ]

    # Skor uygula
    working["score"] = working.apply(lambda r: score_film(r, mood), axis=1)
    working = working[working["score"] > 0]

    # Skora göre sırala, eşitlikte rating'e göre kır
    working = working.sort_values(["score", "rating"], ascending=[False, False])

    return working.head(limit)


# ---------------------------------------------------------------------------
# Sunum
# ---------------------------------------------------------------------------

def format_results(mood: MoodProfile, picks: pd.DataFrame) -> str:
    lines: list[str] = []
    lines.append("=" * 68)
    lines.append(f"RUH HALİ: {mood.key.upper()}")
    lines.append(f"  {mood.description}")
    lines.append(f"  Hedef türler   : {', '.join(mood.genres)}")
    if mood.avoid_genres:
        lines.append(f"  Kaçınılan      : {', '.join(mood.avoid_genres)}")
    lines.append(f"  Min puan       : {mood.min_rating}")
    if mood.max_runtime:
        lines.append(f"  Max süre       : {mood.max_runtime} dk")
    if mood.min_runtime:
        lines.append(f"  Min süre       : {mood.min_runtime} dk")
    lines.append("=" * 68)

    if picks.empty:
        lines.append("\n[!] Bu ruh hali için uygun film bulunamadı.")
        lines.append("    İpucu: detay havuzunu büyütmek için scraper.py'de detail_limit arttır.")
        return "\n".join(lines)

    for i, row in enumerate(picks.itertuples(), 1):
        year = f"({int(row.year)})" if pd.notna(row.year) else ""
        rating = f"{row.rating:.2f}" if pd.notna(row.rating) else "  - "
        rt = f"{int(row.runtime_minutes)}dk" if pd.notna(row.runtime_minutes) else "  -"
        genres = ", ".join(row.genres[:3])
        lines.append(f"\n{i:2d}. {row.title} {year}")
        lines.append(f"    puan={rating}  süre={rt:>5}  tür={genres}")
        lines.append(f"    {row.url}")

    return "\n".join(lines)


def list_moods() -> str:
    lines = ["Mevcut ruh halleri:\n"]
    for m in MOODS.values():
        al = f"  ({', '.join(m.aliases)})" if m.aliases else ""
        lines.append(f"  {m.key:12s}{al}")
        lines.append(f"    {m.description}")
        lines.append(f"    türler: {', '.join(m.genres)}")
        lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main() -> None:
    ap = argparse.ArgumentParser(description="Letterboxd ruh hali bazlı film önerici")
    ap.add_argument("mood", nargs="?", help="Ruh hali adı (örn: mutlu, uzgun, heyecan)")
    ap.add_argument("--limit", type=int, default=10, help="Kaç film önerilsin (varsayılan 10)")
    ap.add_argument("--max-runtime", type=int, help="Max süre (dk) override")
    ap.add_argument("--min-rating", type=float, help="Min puan override")
    ap.add_argument("--list", action="store_true", help="Tüm ruh hallerini listele")
    args = ap.parse_args()

    if args.list or not args.mood:
        print(list_moods())
        if not args.mood:
            print("Kullanım: python recommender.py <ruh-hali> [--limit N]")
        return

    mood = resolve_mood(args.mood)
    if mood is None:
        print(f"[HATA] '{args.mood}' ruh hali tanınmadı.\n")
        print(list_moods())
        sys.exit(1)

    df = load_films()
    picks = recommend(
        df,
        mood,
        limit=args.limit,
        max_runtime=args.max_runtime,
        min_rating=args.min_rating,
    )
    print(format_results(mood, picks))


if __name__ == "__main__":
    main()
