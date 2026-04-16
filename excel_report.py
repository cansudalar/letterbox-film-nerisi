"""
Letterboxd Excel Raporu Üretici - Aşama 4 (Bonus)
--------------------------------------------------
films_detail.json'u 6 sayfalık şık bir Excel raporuna çevirir.

Sayfalar:
  1. Özet              - KPI'lar, formüllerle hesaplanan istatistikler
  2. Tüm Filmler       - 100 film, sıralanabilir tablo
  3. Türler            - tür frekansı + her türün ortalama puanı
  4. En İyiler         - en yüksek puanlı 20 film
  5. Yıllara Göre      - yıl bazlı film sayısı + ortalama puan
  6. Ruh Hali Önerileri- 10 ruh hali için top 5 film

Çıktı: data/letterboxd_rapor.xlsx
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo

from recommender import MOODS, recommend, load_films as load_recommender_df


DATA_DIR = Path(__file__).parent / "data"
OUTPUT = DATA_DIR / "letterboxd_rapor.xlsx"


# ---------------------------------------------------------------------------
# Tema (Letterboxd renkleri)
# ---------------------------------------------------------------------------

LETTERBOXD_GREEN = "00C030"
LETTERBOXD_ORANGE = "FFA030"
LETTERBOXD_BLUE = "40A0E0"
DARK_NAVY = "14181C"
LIGHT_GRAY = "F4F4F4"
WHITE = "FFFFFF"

FONT_NAME = "Arial"

HEADER_FONT = Font(name=FONT_NAME, size=11, bold=True, color=WHITE)
HEADER_FILL = PatternFill("solid", start_color=DARK_NAVY)
TITLE_FONT = Font(name=FONT_NAME, size=18, bold=True, color=DARK_NAVY)
SUBTITLE_FONT = Font(name=FONT_NAME, size=11, italic=True, color="555555")
BODY_FONT = Font(name=FONT_NAME, size=10)
BOLD_FONT = Font(name=FONT_NAME, size=10, bold=True)

THIN_BORDER = Border(
    left=Side(style="thin", color="CCCCCC"),
    right=Side(style="thin", color="CCCCCC"),
    top=Side(style="thin", color="CCCCCC"),
    bottom=Side(style="thin", color="CCCCCC"),
)

CENTER = Alignment(horizontal="center", vertical="center")
LEFT = Alignment(horizontal="left", vertical="center", wrap_text=False)
RIGHT = Alignment(horizontal="right", vertical="center")


# ---------------------------------------------------------------------------
# Veri yükleme
# ---------------------------------------------------------------------------

def load_films() -> pd.DataFrame:
    path = DATA_DIR / "films_detail.json"
    if not path.exists():
        raise FileNotFoundError(f"{path} bulunamadı. Önce scraper.py'yi çalıştırın.")
    records = json.loads(path.read_text(encoding="utf-8"))
    df = pd.DataFrame(records)
    df["rating"] = pd.to_numeric(df.get("rating"), errors="coerce")
    df["year"] = pd.to_numeric(df.get("year"), errors="coerce").astype("Int64")
    df["runtime_minutes"] = pd.to_numeric(df.get("runtime_minutes"), errors="coerce").astype("Int64")
    df["rating_count"] = pd.to_numeric(df.get("rating_count"), errors="coerce").astype("Int64")
    for col in ("genres", "cast", "countries"):
        if col in df.columns:
            df[col] = df[col].apply(lambda x: x if isinstance(x, list) else [])
    return df


# ---------------------------------------------------------------------------
# Yardımcılar
# ---------------------------------------------------------------------------

def style_header_row(ws, row: int, n_cols: int) -> None:
    for c in range(1, n_cols + 1):
        cell = ws.cell(row=row, column=c)
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL
        cell.alignment = CENTER
        cell.border = THIN_BORDER
    ws.row_dimensions[row].height = 22


def autosize_columns(ws, min_w: int = 10, max_w: int = 50) -> None:
    widths: dict[int, int] = {}
    for row in ws.iter_rows():
        for cell in row:
            if cell.value is None:
                continue
            # Skip merged cells (they don't have a real column index in the same way)
            if not hasattr(cell, "column") or cell.column is None:
                continue
            l = len(str(cell.value))
            if l > widths.get(cell.column, 0):
                widths[cell.column] = l
    for col_idx, longest in widths.items():
        col_letter = get_column_letter(col_idx)
        ws.column_dimensions[col_letter].width = max(min_w, min(max_w, longest + 2))


def write_title(ws, row: int, text: str, subtitle: str | None = None, span_cols: int = 8) -> int:
    ws.cell(row=row, column=1, value=text).font = TITLE_FONT
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=span_cols)
    ws.row_dimensions[row].height = 28
    if subtitle:
        ws.cell(row=row + 1, column=1, value=subtitle).font = SUBTITLE_FONT
        ws.merge_cells(start_row=row + 1, start_column=1, end_row=row + 1, end_column=span_cols)
        return row + 3
    return row + 2


# ---------------------------------------------------------------------------
# 1) Özet sayfası
# ---------------------------------------------------------------------------

def build_summary_sheet(wb: Workbook, df: pd.DataFrame) -> None:
    ws = wb.active
    ws.title = "Özet"

    r = write_title(
        ws, 1,
        "Letterboxd Film Veri Raporu",
        f"Toplam {len(df)} film | Veri kaynağı: letterboxd.com",
        span_cols=4,
    )

    # KPI başlıkları
    kpis = [
        ("Toplam film", "COUNTA('Tüm Filmler'!B2:B1000)", "0"),
        ("Ortalama puan", "AVERAGE('Tüm Filmler'!D2:D1000)", "0.00"),
        ("Medyan puan", "MEDIAN('Tüm Filmler'!D2:D1000)", "0.00"),
        ("En yüksek puan", "MAX('Tüm Filmler'!D2:D1000)", "0.00"),
        ("En düşük puan", "MIN('Tüm Filmler'!D2:D1000)", "0.00"),
        ("Ortalama süre (dk)", "AVERAGE('Tüm Filmler'!E2:E1000)", "0"),
        ("En uzun film (dk)", "MAX('Tüm Filmler'!E2:E1000)", "0"),
        ("En kısa film (dk)", "MIN('Tüm Filmler'!E2:E1000)", "0"),
        ("En eski yıl", "MIN('Tüm Filmler'!C2:C1000)", "0"),
        ("En yeni yıl", "MAX('Tüm Filmler'!C2:C1000)", "0"),
        ("Toplam oy sayısı", "SUM('Tüm Filmler'!F2:F1000)", "#,##0"),
        ("Ortalama oy", "AVERAGE('Tüm Filmler'!F2:F1000)", "#,##0"),
    ]

    ws.cell(row=r, column=1, value="Metrik").value = "Metrik"
    ws.cell(row=r, column=2, value="Değer")
    style_header_row(ws, r, 2)

    for i, (label, formula, fmt) in enumerate(kpis, start=r + 1):
        c1 = ws.cell(row=i, column=1, value=label)
        c1.font = BOLD_FONT
        c1.alignment = LEFT
        c1.border = THIN_BORDER

        c2 = ws.cell(row=i, column=2, value=f"={formula}")
        c2.font = BODY_FONT
        c2.alignment = RIGHT
        c2.border = THIN_BORDER
        c2.number_format = fmt

        # Zebra
        if i % 2 == 0:
            c1.fill = PatternFill("solid", start_color=LIGHT_GRAY)
            c2.fill = PatternFill("solid", start_color=LIGHT_GRAY)

    # Açıklama bölümü
    note_row = r + len(kpis) + 3
    ws.cell(row=note_row, column=1, value="📋 Bu rapor hakkında").font = Font(name=FONT_NAME, size=12, bold=True, color=DARK_NAVY)
    ws.merge_cells(start_row=note_row, start_column=1, end_row=note_row, end_column=4)

    notes = [
        "Bu Excel raporu Python ile Letterboxd'dan çekilmiş veriden otomatik olarak üretilmiştir.",
        "Tüm değerler formüllerle hesaplanır — 'Tüm Filmler' sayfasındaki veriyi düzenlerseniz",
        "özet sayfası otomatik güncellenir.",
        "",
        "Sayfalar:",
        "  • Tüm Filmler        - 100 filmin tam detay listesi",
        "  • Türler             - tür bazlı dağılım ve ortalama puan",
        "  • En İyiler          - en yüksek puanlı 20 film",
        "  • Yıllara Göre       - yıl bazlı film sayısı ve ortalama puan",
        "  • Ruh Hali Önerileri - 10 ruh hali için kişiselleştirilmiş öneriler",
    ]
    for i, line in enumerate(notes, start=note_row + 1):
        ws.cell(row=i, column=1, value=line).font = BODY_FONT
        ws.merge_cells(start_row=i, start_column=1, end_row=i, end_column=4)

    ws.column_dimensions["A"].width = 28
    ws.column_dimensions["B"].width = 22
    ws.column_dimensions["C"].width = 18
    ws.column_dimensions["D"].width = 18


# ---------------------------------------------------------------------------
# 2) Tüm Filmler sayfası
# ---------------------------------------------------------------------------

def build_all_films_sheet(wb: Workbook, df: pd.DataFrame) -> None:
    ws = wb.create_sheet("Tüm Filmler")
    write_title(ws, 1, "Tüm Filmler", f"{len(df)} film", span_cols=9)

    headers = ["Başlık", "Slug", "Yıl", "Puan", "Süre (dk)", "Oy Sayısı", "Yönetmen", "Türler", "Letterboxd URL"]
    for c, h in enumerate(headers, start=1):
        ws.cell(row=4, column=c, value=h)
    style_header_row(ws, 4, len(headers))

    sorted_df = df.sort_values("rating", ascending=False, na_position="last")

    for i, row in enumerate(sorted_df.itertuples(), start=5):
        ws.cell(row=i, column=1, value=row.title)
        ws.cell(row=i, column=2, value=row.slug)
        ws.cell(row=i, column=3, value=int(row.year) if pd.notna(row.year) else None)
        ws.cell(row=i, column=4, value=float(row.rating) if pd.notna(row.rating) else None)
        ws.cell(row=i, column=5, value=int(row.runtime_minutes) if pd.notna(row.runtime_minutes) else None)
        ws.cell(row=i, column=6, value=int(row.rating_count) if pd.notna(row.rating_count) else None)
        ws.cell(row=i, column=7, value=row.director or "")
        ws.cell(row=i, column=8, value=", ".join(row.genres) if row.genres else "")
        ws.cell(row=i, column=9, value=row.url)

        for c in range(1, 10):
            cell = ws.cell(row=i, column=c)
            cell.font = BODY_FONT
            cell.border = THIN_BORDER
            if c in (3, 4, 5, 6):
                cell.alignment = CENTER
            else:
                cell.alignment = LEFT
        ws.cell(row=i, column=4).number_format = "0.00"
        ws.cell(row=i, column=6).number_format = "#,##0"

        if i % 2 == 1:
            for c in range(1, 10):
                ws.cell(row=i, column=c).fill = PatternFill("solid", start_color=LIGHT_GRAY)

    ws.freeze_panes = "A5"
    autosize_columns(ws, min_w=8, max_w=55)


# ---------------------------------------------------------------------------
# 3) Türler sayfası
# ---------------------------------------------------------------------------

def build_genres_sheet(wb: Workbook, df: pd.DataFrame) -> None:
    ws = wb.create_sheet("Türler")
    write_title(ws, 1, "Tür Analizi", "Tür frekansı ve ortalama puan", span_cols=4)

    counter = Counter()
    rating_sum: dict[str, float] = {}
    rating_n: dict[str, int] = {}
    for _, row in df.iterrows():
        for g in row["genres"] or []:
            counter[g] += 1
            if pd.notna(row["rating"]):
                rating_sum[g] = rating_sum.get(g, 0.0) + float(row["rating"])
                rating_n[g] = rating_n.get(g, 0) + 1

    headers = ["Tür", "Film Sayısı", "Ortalama Puan", "Toplam Filmin %'si"]
    for c, h in enumerate(headers, start=1):
        ws.cell(row=4, column=c, value=h)
    style_header_row(ws, 4, len(headers))

    items = sorted(counter.items(), key=lambda kv: kv[1], reverse=True)
    total_films = len(df)

    for i, (genre, count) in enumerate(items, start=5):
        ws.cell(row=i, column=1, value=genre)
        ws.cell(row=i, column=2, value=count)
        avg = rating_sum.get(genre, 0.0) / rating_n[genre] if rating_n.get(genre) else None
        ws.cell(row=i, column=3, value=avg)
        # Yüzde formülü
        ws.cell(row=i, column=4, value=f"=B{i}/{total_films}")

        for c in range(1, 5):
            cell = ws.cell(row=i, column=c)
            cell.font = BODY_FONT
            cell.border = THIN_BORDER
            cell.alignment = CENTER if c > 1 else LEFT

        ws.cell(row=i, column=3).number_format = "0.00"
        ws.cell(row=i, column=4).number_format = "0.0%"

        if i % 2 == 1:
            for c in range(1, 5):
                ws.cell(row=i, column=c).fill = PatternFill("solid", start_color=LIGHT_GRAY)

    # Toplam satırı
    total_row = 5 + len(items)
    ws.cell(row=total_row, column=1, value="TOPLAM").font = BOLD_FONT
    ws.cell(row=total_row, column=2, value=f"=SUM(B5:B{total_row - 1})").font = BOLD_FONT
    ws.cell(row=total_row, column=2).number_format = "0"
    for c in range(1, 5):
        cell = ws.cell(row=total_row, column=c)
        cell.fill = PatternFill("solid", start_color=DARK_NAVY)
        cell.font = Font(name=FONT_NAME, size=10, bold=True, color=WHITE)
        cell.border = THIN_BORDER
        cell.alignment = CENTER if c > 1 else LEFT

    autosize_columns(ws, min_w=14, max_w=24)


# ---------------------------------------------------------------------------
# 4) En İyiler sayfası
# ---------------------------------------------------------------------------

def build_top_films_sheet(wb: Workbook, df: pd.DataFrame, top_n: int = 20) -> None:
    ws = wb.create_sheet("En İyiler")
    write_title(ws, 1, f"En Yüksek Puanlı {top_n} Film", "Letterboxd ortalama puanına göre", span_cols=6)

    headers = ["Sıra", "Başlık", "Yıl", "Puan", "Yönetmen", "Türler"]
    for c, h in enumerate(headers, start=1):
        ws.cell(row=4, column=c, value=h)
    style_header_row(ws, 4, len(headers))

    top = df.dropna(subset=["rating"]).sort_values("rating", ascending=False).head(top_n)
    for i, row in enumerate(top.itertuples(), start=5):
        rank = i - 4
        ws.cell(row=i, column=1, value=rank)
        ws.cell(row=i, column=2, value=row.title)
        ws.cell(row=i, column=3, value=int(row.year) if pd.notna(row.year) else None)
        ws.cell(row=i, column=4, value=float(row.rating))
        ws.cell(row=i, column=5, value=row.director or "")
        ws.cell(row=i, column=6, value=", ".join(row.genres) if row.genres else "")

        for c in range(1, 7):
            cell = ws.cell(row=i, column=c)
            cell.font = BODY_FONT
            cell.border = THIN_BORDER
            cell.alignment = CENTER if c in (1, 3, 4) else LEFT

        ws.cell(row=i, column=4).number_format = "0.00"

        # İlk 3 sıraya altın/gümüş/bronz
        if rank == 1:
            color = "FFD700"
        elif rank == 2:
            color = "C0C0C0"
        elif rank == 3:
            color = "CD7F32"
        else:
            color = LIGHT_GRAY if i % 2 == 1 else WHITE
        for c in range(1, 7):
            ws.cell(row=i, column=c).fill = PatternFill("solid", start_color=color)

    autosize_columns(ws, min_w=8, max_w=60)


# ---------------------------------------------------------------------------
# 5) Yıllara Göre sayfası
# ---------------------------------------------------------------------------

def build_year_sheet(wb: Workbook, df: pd.DataFrame) -> None:
    ws = wb.create_sheet("Yıllara Göre")
    write_title(ws, 1, "Yıllara Göre Dağılım", "Yapım yılına göre film sayısı ve ortalama puan", span_cols=3)

    headers = ["Yıl", "Film Sayısı", "Ortalama Puan"]
    for c, h in enumerate(headers, start=1):
        ws.cell(row=4, column=c, value=h)
    style_header_row(ws, 4, len(headers))

    yr_groups = df.dropna(subset=["year"]).groupby("year").agg(
        count=("title", "count"),
        avg_rating=("rating", "mean"),
    ).sort_index()

    for i, (year, row) in enumerate(yr_groups.iterrows(), start=5):
        ws.cell(row=i, column=1, value=int(year)).number_format = "0"
        ws.cell(row=i, column=2, value=int(row["count"]))
        ws.cell(row=i, column=3, value=float(row["avg_rating"]) if pd.notna(row["avg_rating"]) else None)
        ws.cell(row=i, column=3).number_format = "0.00"

        for c in range(1, 4):
            cell = ws.cell(row=i, column=c)
            cell.font = BODY_FONT
            cell.border = THIN_BORDER
            cell.alignment = CENTER

        if i % 2 == 1:
            for c in range(1, 4):
                ws.cell(row=i, column=c).fill = PatternFill("solid", start_color=LIGHT_GRAY)

    autosize_columns(ws, min_w=14, max_w=22)


# ---------------------------------------------------------------------------
# 6) Ruh Hali Önerileri sayfası
# ---------------------------------------------------------------------------

def build_mood_sheet(wb: Workbook) -> None:
    ws = wb.create_sheet("Ruh Hali Önerileri")
    write_title(
        ws, 1,
        "Ruh Haline Göre Film Önerileri",
        "Her ruh hali profili için en uygun 5 film",
        span_cols=5,
    )

    rec_df = load_recommender_df()
    row = 4

    for mood_key, mood in MOODS.items():
        # Bölüm başlığı
        title_cell = ws.cell(row=row, column=1, value=f"🎭  {mood.key.upper()}  —  {mood.description}")
        title_cell.font = Font(name=FONT_NAME, size=12, bold=True, color=WHITE)
        title_cell.fill = PatternFill("solid", start_color=LETTERBOXD_GREEN)
        title_cell.alignment = LEFT
        ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=5)
        ws.row_dimensions[row].height = 22
        row += 1

        # Tablo başlıkları
        sub_headers = ["#", "Başlık", "Yıl", "Puan", "Türler"]
        for c, h in enumerate(sub_headers, start=1):
            cell = ws.cell(row=row, column=c, value=h)
            cell.font = Font(name=FONT_NAME, size=10, bold=True, color=DARK_NAVY)
            cell.fill = PatternFill("solid", start_color=LIGHT_GRAY)
            cell.alignment = CENTER
            cell.border = THIN_BORDER
        row += 1

        picks = recommend(rec_df, mood, limit=5)

        if picks.empty:
            cell = ws.cell(row=row, column=1, value="(Bu profil için film bulunamadı)")
            cell.font = Font(name=FONT_NAME, size=10, italic=True, color="888888")
            ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=5)
            row += 2
            continue

        for i, pick in enumerate(picks.itertuples(), start=1):
            ws.cell(row=row, column=1, value=i)
            ws.cell(row=row, column=2, value=pick.title)
            ws.cell(row=row, column=3, value=int(pick.year) if pd.notna(pick.year) else None)
            ws.cell(row=row, column=4, value=float(pick.rating) if pd.notna(pick.rating) else None)
            ws.cell(row=row, column=5, value=", ".join(pick.genres[:3]) if pick.genres else "")

            for c in range(1, 6):
                cell = ws.cell(row=row, column=c)
                cell.font = BODY_FONT
                cell.border = THIN_BORDER
                cell.alignment = CENTER if c in (1, 3, 4) else LEFT
            ws.cell(row=row, column=4).number_format = "0.00"
            row += 1

        row += 1  # bölümler arası boşluk

    # Sütun genişlikleri
    ws.column_dimensions["A"].width = 6
    ws.column_dimensions["B"].width = 50
    ws.column_dimensions["C"].width = 8
    ws.column_dimensions["D"].width = 10
    ws.column_dimensions["E"].width = 40


# ---------------------------------------------------------------------------
# Ana akış
# ---------------------------------------------------------------------------

def main() -> None:
    df = load_films()
    print(f"[YÜKLE] {len(df)} film")

    wb = Workbook()
    build_summary_sheet(wb, df)
    print("[SAYFA] Özet")
    build_all_films_sheet(wb, df)
    print("[SAYFA] Tüm Filmler")
    build_genres_sheet(wb, df)
    print("[SAYFA] Türler")
    build_top_films_sheet(wb, df)
    print("[SAYFA] En İyiler")
    build_year_sheet(wb, df)
    print("[SAYFA] Yıllara Göre")
    build_mood_sheet(wb)
    print("[SAYFA] Ruh Hali Önerileri")

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    wb.save(OUTPUT)
    print(f"\n[KAYIT] {OUTPUT}")
    print(f"        Boyut: {OUTPUT.stat().st_size / 1024:.1f} KB")


if __name__ == "__main__":
    main()
