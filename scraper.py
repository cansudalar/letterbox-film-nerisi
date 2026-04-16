"""
Letterboxd Film Veri Toplama - Aşama 1
---------------------------------------
cloudscraper + BeautifulSoup4 ile Letterboxd'dan film verisi çeker.

Letterboxd notu:
  - Film listeleme sayfaları (/films/popular/ vb.) Cloudflare arkasında ve
    asıl film grid'i "CSI" (Client-Side Include) endpoint'inden yüklenir:
        /csi/films/films-browser-list/popular/
        /csi/films/films-browser-list/popular/genre/<tür>/
        /csi/films/films-browser-list/popular/page/<n>/
  - Düz `requests` Cloudflare challenge'ını geçemez; bu yüzden
    `cloudscraper` kullanıyoruz (aynı API, challenge'ı otomatik çözer).
  - Film detay sayfası (/film/<slug>/) JSON-LD (schema.org) meta verisi
    içerir; puan, yıl, yönetmen, oyuncu, ülke oradan alınır.

Çıktılar (./data/):
  - popular_films.json
  - genre_<tür>.json  (her tür için ayrı)
  - films_detail.json
"""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, asdict, field
from pathlib import Path
from typing import Optional
from urllib.parse import urljoin

import cloudscraper
from bs4 import BeautifulSoup


BASE_URL = "https://letterboxd.com"

# User-Agent + nazik başlıklar. cloudscraper kendi UA'sını kullanır ama
# Referer + XHR başlıkları CSI endpoint'leri için faydalı.
DEFAULT_HEADERS = {
    "Accept-Language": "en-US,en;q=0.9,tr;q=0.8",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}
CSI_HEADERS = {
    **DEFAULT_HEADERS,
    "X-Requested-With": "XMLHttpRequest",
    "Referer": f"{BASE_URL}/films/popular/",
}

REQUEST_DELAY = 1.0  # saniye — sunucuyu yormayalım
DATA_DIR = Path(__file__).parent / "data"


# ---------------------------------------------------------------------------
# Veri sınıfları
# ---------------------------------------------------------------------------

@dataclass
class FilmSummary:
    """Liste sayfalarından çıkan özet bilgi."""
    slug: str
    title: str
    url: str
    film_id: Optional[str] = None
    average_rating: Optional[float] = None   # liste sayfasındaki ortalama puan


@dataclass
class FilmDetail:
    """Film detay sayfasından çıkan tüm bilgiler."""
    slug: str
    title: str
    url: str
    year: Optional[int] = None
    rating: Optional[float] = None           # Letterboxd ortalama puanı (0-5)
    rating_count: Optional[int] = None
    runtime_minutes: Optional[int] = None
    director: Optional[str] = None
    genres: list[str] = field(default_factory=list)
    cast: list[str] = field(default_factory=list)
    countries: list[str] = field(default_factory=list)
    description: Optional[str] = None


# ---------------------------------------------------------------------------
# HTTP yardımcıları
# ---------------------------------------------------------------------------

def make_session():
    """Cloudflare challenge'ını otomatik çözen bir session döner."""
    return cloudscraper.create_scraper(
        browser={"browser": "chrome", "platform": "windows", "mobile": False}
    )


def fetch(url: str, session, headers: Optional[dict] = None) -> Optional[str]:
    """Tek bir URL'yi çeker, hata olursa None döner."""
    try:
        resp = session.get(url, headers=headers or DEFAULT_HEADERS, timeout=20)
    except Exception as exc:
        print(f"[HATA] {url} -> {exc}")
        return None

    if resp.status_code != 200:
        print(f"[HATA] {url} -> HTTP {resp.status_code}")
        return None
    return resp.text


# ---------------------------------------------------------------------------
# Liste sayfası parser (CSI endpoint çıktısı)
# ---------------------------------------------------------------------------

_YEAR_SUFFIX_RE = re.compile(r"\s*\((\d{4})\)\s*$")


def parse_film_list(html: str) -> list[FilmSummary]:
    """
    /csi/films/films-browser-list/... endpoint'inden gelen HTML parçasını
    ayrıştırır. Her film şu yapıda gelir:

        <li class="posteritem" data-average-rating="4.44">
          <div class="react-component"
               data-component-class="LazyPoster"
               data-item-slug="interstellar"
               data-item-name="Interstellar (2014)"
               data-item-link="/film/interstellar/"
               data-film-id="117621"
               ...>
            ...
          </div>
        </li>
    """
    soup = BeautifulSoup(html, "lxml")
    films: list[FilmSummary] = []

    for li in soup.select("li.posteritem"):
        poster = li.find("div", attrs={"data-component-class": "LazyPoster"})
        if not poster:
            continue

        slug = poster.get("data-item-slug")
        if not slug:
            continue

        # "Interstellar (2014)" → başlık + yıl ayrıştırmayı özet için yapmıyoruz
        # (yıl detay sayfasından alınacak). Sadece başlığın (yıl) ekini temizle.
        raw_name = poster.get("data-item-name") or poster.get("data-item-full-display-name") or slug
        title = _YEAR_SUFFIX_RE.sub("", raw_name).strip()

        link_path = poster.get("data-item-link") or poster.get("data-target-link") or f"/film/{slug}/"
        url = urljoin(BASE_URL, link_path)

        film_id = poster.get("data-film-id")

        # Ortalama puan <li> üzerinde
        avg_raw = li.get("data-average-rating")
        try:
            avg = float(avg_raw) if avg_raw not in (None, "", "0.0") else None
        except ValueError:
            avg = None

        films.append(FilmSummary(
            slug=slug,
            title=title,
            url=url,
            film_id=film_id,
            average_rating=avg,
        ))

    return films


def _csi_list_url(genre: Optional[str], page: int) -> str:
    """CSI film listeleme endpoint URL'ini üretir."""
    base = f"{BASE_URL}/csi/films/films-browser-list/popular"
    if genre:
        base = f"{base}/genre/{genre}"
    if page > 1:
        base = f"{base}/page/{page}"
    # Sondaki / şart — yoksa bazı uçlar 404 dönebilir
    return f"{base}/"


def scrape_popular_films(session, pages: int = 1) -> list[FilmSummary]:
    """Popüler filmler listesini çeker (sayfa başı ~72 film)."""
    results: list[FilmSummary] = []
    for page in range(1, pages + 1):
        url = _csi_list_url(genre=None, page=page)
        print(f"[POPÜLER] Sayfa {page}: {url}")
        html = fetch(url, session, headers=CSI_HEADERS)
        if html:
            results.extend(parse_film_list(html))
        time.sleep(REQUEST_DELAY)
    return results


def scrape_genre_films(session, genre: str, pages: int = 1) -> list[FilmSummary]:
    """Belirli bir türdeki filmleri çeker (ör. 'comedy', 'drama', 'horror')."""
    results: list[FilmSummary] = []
    for page in range(1, pages + 1):
        url = _csi_list_url(genre=genre, page=page)
        print(f"[TÜR:{genre}] Sayfa {page}: {url}")
        html = fetch(url, session, headers=CSI_HEADERS)
        if html:
            results.extend(parse_film_list(html))
        time.sleep(REQUEST_DELAY)
    return results


# ---------------------------------------------------------------------------
# Film detay parser
# ---------------------------------------------------------------------------

_RUNTIME_RE = re.compile(r"(\d+)\s*mins?", re.IGNORECASE)


def _extract_jsonld(soup: BeautifulSoup) -> dict:
    """
    Letterboxd film sayfalarında <script type="application/ld+json"> içinde
    puan, yıl, oyuncu, yönetmen, tür gibi yapılandırılmış veri bulunur.
    İçerik CDATA sarmalayıcı içinde geldiği için temizlik gerekiyor.
    """
    tag = soup.find("script", type="application/ld+json")
    if not tag or not tag.string:
        return {}

    raw = tag.string.strip()
    # /* <![CDATA[ */ ... /* ]]> */ sarmalayıcılarını at
    raw = raw.replace("/*<![CDATA[*/", "").replace("/*]]>*/", "")
    raw = raw.replace("/* <![CDATA[ */", "").replace("/* ]]> */", "")
    raw = raw.strip()
    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        print(f"[UYARI] JSON-LD parse hatası: {exc}")
        return {}


def parse_film_detail(html: str, slug: str, url: str) -> FilmDetail:
    """Tek bir film sayfasını ayrıştırır."""
    soup = BeautifulSoup(html, "lxml")
    detail = FilmDetail(slug=slug, title=slug.replace("-", " ").title(), url=url)

    # --- JSON-LD (schema.org) en sağlam kaynak ---
    data = _extract_jsonld(soup)
    if data:
        detail.title = data.get("name") or detail.title

        agg = data.get("aggregateRating") or {}
        rv = agg.get("ratingValue")
        if rv is not None:
            try:
                detail.rating = float(rv)
            except (TypeError, ValueError):
                pass
        rc = agg.get("ratingCount")
        if rc is not None:
            try:
                detail.rating_count = int(rc)
            except (TypeError, ValueError):
                pass

        # Tür
        genres = data.get("genre") or []
        if isinstance(genres, str):
            genres = [genres]
        detail.genres = list(genres)

        # Yönetmen
        directors = data.get("director") or []
        if isinstance(directors, dict):
            directors = [directors]
        if directors:
            detail.director = directors[0].get("name")

        # Oyuncular
        actors = data.get("actors") or []
        if isinstance(actors, dict):
            actors = [actors]
        detail.cast = [a.get("name") for a in actors if a.get("name")]

        # Yıl
        released = data.get("releasedEvent") or []
        if isinstance(released, dict):
            released = [released]
        for ev in released:
            sd = ev.get("startDate")
            if sd and sd[:4].isdigit():
                detail.year = int(sd[:4])
                break
        if detail.year is None:
            dp = data.get("datePublished")
            if dp and str(dp)[:4].isdigit():
                detail.year = int(str(dp)[:4])

        # Ülke
        countries = data.get("countryOfOrigin") or []
        if isinstance(countries, dict):
            countries = [countries]
        detail.countries = [c.get("name") for c in countries if c.get("name")]

    # --- Süre: <p class="text-link text-footer"> 169&nbsp;mins ... ---
    footer = soup.select_one("p.text-link.text-footer, p.text-footer")
    if footer:
        m = _RUNTIME_RE.search(footer.get_text(" ", strip=True))
        if m:
            detail.runtime_minutes = int(m.group(1))

    # --- Yıl fallback ---
    if detail.year is None:
        year_tag = soup.select_one("small.number a, .releaseyear a")
        if year_tag and year_tag.text.strip().isdigit():
            detail.year = int(year_tag.text.strip())

    # --- Açıklama (tagline/synopsis) ---
    synopsis = soup.select_one("div.review.body-text div p, section.film-header-group p")
    if synopsis:
        detail.description = synopsis.get_text(" ", strip=True)

    return detail


def scrape_film_detail(slug: str, session) -> Optional[FilmDetail]:
    """Bir film slug'ı için detay sayfasını çeker ve parse eder."""
    url = f"{BASE_URL}/film/{slug}/"
    print(f"[DETAY] {slug}")
    html = fetch(url, session)
    if not html:
        return None
    try:
        return parse_film_detail(html, slug, url)
    except Exception as exc:
        print(f"[HATA] Parse {slug}: {exc}")
        return None


# ---------------------------------------------------------------------------
# Ana akış
# ---------------------------------------------------------------------------

def save_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print(f"[KAYIT] {path.name} ({len(data)} kayıt)")


def main(
    popular_pages: int = 1,
    genres: tuple[str, ...] = ("comedy", "drama", "horror", "romance", "thriller"),
    genre_pages: int = 1,
    detail_limit: int = 30,
) -> None:
    session = make_session()
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    # 1) Popüler filmler
    popular = scrape_popular_films(session, pages=popular_pages)
    save_json(DATA_DIR / "popular_films.json", [asdict(f) for f in popular])

    # 2) Türe göre filmler
    all_by_genre: dict[str, list[FilmSummary]] = {}
    for genre in genres:
        films = scrape_genre_films(session, genre, pages=genre_pages)
        all_by_genre[genre] = films
        save_json(DATA_DIR / f"genre_{genre}.json", [asdict(f) for f in films])

    # 3) Benzersiz slug havuzu → detay çek
    seen: set[str] = set()
    slug_pool: list[FilmSummary] = []
    for f in popular:
        if f.slug not in seen:
            seen.add(f.slug)
            slug_pool.append(f)
    for films in all_by_genre.values():
        for f in films:
            if f.slug not in seen:
                seen.add(f.slug)
                slug_pool.append(f)

    slug_pool = slug_pool[:detail_limit]
    print(f"\n[DETAY] {len(slug_pool)} filmin detay sayfası çekilecek...\n")

    details: list[FilmDetail] = []
    for i, f in enumerate(slug_pool, 1):
        print(f"  ({i}/{len(slug_pool)})", end=" ")
        d = scrape_film_detail(f.slug, session)
        if d:
            details.append(d)
        time.sleep(REQUEST_DELAY)

    save_json(DATA_DIR / "films_detail.json", [asdict(d) for d in details])
    print("\n[TAMAM] Aşama 1 veri toplama bitti.")


if __name__ == "__main__":
    main(
        popular_pages=1,
        genres=("comedy", "drama", "horror", "romance", "thriller"),
        genre_pages=1,
        detail_limit=30,
    )
