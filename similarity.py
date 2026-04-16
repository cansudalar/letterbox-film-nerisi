"""
İçerik Bazlı Benzer Film Önericisi - Aşama 3
---------------------------------------------
Bir filmi seçtiğinizde (slug ile), ona en benzer filmleri bulur.
Benzerlik: tür + yönetmen + oyuncular üzerinden TF-IDF + cosine similarity.

Kullanım (CLI):
    python similarity.py interstellar
    python similarity.py parasite-2019 --limit 8
    python similarity.py --list
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


DATA_DIR = Path(__file__).parent / "data"


def load_films(path: Path = DATA_DIR / "films_detail.json") -> pd.DataFrame:
    """films_detail.json → DataFrame."""
    if not path.exists():
        print(f"[HATA] {path} bulunamadı. Önce scraper.py'yi çalıştırın.")
        sys.exit(1)
    records = json.loads(path.read_text(encoding="utf-8"))
    df = pd.DataFrame(records)
    df["rating"] = pd.to_numeric(df.get("rating"), errors="coerce")
    df["year"] = pd.to_numeric(df.get("year"), errors="coerce")
    for col in ("genres", "cast", "countries"):
        if col in df.columns:
            df[col] = df[col].apply(lambda x: x if isinstance(x, list) else [])
    return df


# ---------------------------------------------------------------------------
# Özellik vektörü üretimi
# ---------------------------------------------------------------------------

_WS_RE = re.compile(r"\s+")


def _tokenize(text: str) -> str:
    """Boşlukları alt çizgiye çevirir — 'Christopher Nolan' → 'christopher_nolan'
    böylece TF-IDF isimleri tek token olarak görür, 'nolan' başka bir filmde
    'Nolan Ross' ile karıştırılmaz."""
    return _WS_RE.sub("_", text.strip().lower())


def build_feature_text(row: pd.Series) -> str:
    """
    Bir film için TF-IDF'e beslenecek "bag of words" metni üretir.
    Türlere ağırlık vermek için 3 kez, yönetmene 2 kez tekrarlıyoruz —
    basit ama etkili bir weighting.
    """
    parts: list[str] = []

    # Türler — 3 kere (en güçlü sinyal)
    genres = [_tokenize(g) for g in (row.get("genres") or [])]
    parts.extend(genres * 3)

    # Yönetmen — 2 kere
    director = row.get("director")
    if director:
        parts.extend([_tokenize(director)] * 2)

    # Oyuncular — ilk 8'i (daha fazlası gürültü yaratıyor)
    cast = [_tokenize(c) for c in (row.get("cast") or [])[:8]]
    parts.extend(cast)

    # Ülke (hafif sinyal)
    countries = [_tokenize(c) for c in (row.get("countries") or [])]
    parts.extend(countries)

    return " ".join(parts)


class SimilarityEngine:
    """Hesaplanan TF-IDF matrisi ve benzerlik skoru için küçük bir sınıf."""

    def __init__(self, df: pd.DataFrame):
        self.df = df.reset_index(drop=True)
        self.df["features"] = self.df.apply(build_feature_text, axis=1)

        self.vectorizer = TfidfVectorizer(
            token_pattern=r"[^\s]+",  # tokenize ettiğimiz için boşluk ayırıcı yeter
            lowercase=False,
            min_df=1,
        )
        self.matrix = self.vectorizer.fit_transform(self.df["features"])

        # slug → satır index'i
        self.slug_to_idx = {slug: i for i, slug in enumerate(self.df["slug"])}

    def find_similar(self, slug: str, limit: int = 10) -> pd.DataFrame:
        """Verilen slug'a en benzer filmleri döner (kendini hariç tutarak)."""
        if slug not in self.slug_to_idx:
            raise KeyError(f"'{slug}' havuzda yok. Mevcut slug'lar için --list")

        idx = self.slug_to_idx[slug]
        sims = cosine_similarity(self.matrix[idx], self.matrix).ravel()
        sims[idx] = -1.0  # kendini atla

        top_idx = np.argsort(-sims)[:limit]
        out = self.df.iloc[top_idx].copy()
        out["similarity"] = sims[top_idx]
        return out


# ---------------------------------------------------------------------------
# Sunum
# ---------------------------------------------------------------------------

def format_results(source_row: pd.Series, picks: pd.DataFrame) -> str:
    lines: list[str] = []
    lines.append("=" * 68)
    year = f"({int(source_row['year'])})" if pd.notna(source_row["year"]) else ""
    lines.append(f"KAYNAK FİLM: {source_row['title']} {year}")
    lines.append(f"  Yönetmen : {source_row.get('director') or '-'}")
    lines.append(f"  Türler   : {', '.join(source_row.get('genres') or [])}")
    lines.append("=" * 68)
    lines.append("\nBENZER FİLMLER:\n")

    for i, row in enumerate(picks.itertuples(), 1):
        year = f"({int(row.year)})" if pd.notna(row.year) else ""
        rating = f"{row.rating:.2f}" if pd.notna(row.rating) else "  - "
        genres = ", ".join(row.genres[:3]) if row.genres else ""
        lines.append(f"{i:2d}. [{row.similarity:.3f}] {row.title} {year}")
        lines.append(f"     puan={rating}  tür={genres}")
        lines.append(f"     yönetmen={row.director or '-'}")
        lines.append("")

    return "\n".join(lines)


def list_slugs(df: pd.DataFrame) -> str:
    lines = ["Mevcut filmler (slug → başlık):\n"]
    for _, row in df.sort_values("title").iterrows():
        year = f"({int(row['year'])})" if pd.notna(row["year"]) else ""
        lines.append(f"  {row['slug']:45s} {row['title']} {year}")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main() -> None:
    ap = argparse.ArgumentParser(description="İçerik bazlı benzer film bulucu")
    ap.add_argument("slug", nargs="?", help="Film slug'ı (örn: interstellar)")
    ap.add_argument("--limit", type=int, default=10, help="Kaç benzer film (varsayılan 10)")
    ap.add_argument("--list", action="store_true", help="Havuzdaki tüm slug'ları listele")
    args = ap.parse_args()

    df = load_films()

    if args.list or not args.slug:
        print(list_slugs(df))
        if not args.slug:
            print("\nKullanım: python similarity.py <slug> [--limit N]")
        return

    engine = SimilarityEngine(df)
    try:
        picks = engine.find_similar(args.slug, limit=args.limit)
    except KeyError as exc:
        print(f"[HATA] {exc}")
        sys.exit(1)

    source = df.loc[engine.slug_to_idx[args.slug]]
    print(format_results(source, picks))


if __name__ == "__main__":
    main()
