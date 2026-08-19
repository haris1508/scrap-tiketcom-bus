"""
Scraper harga bus/shuttle dari tiket.com
Rute: Jakarta -> Bandung, Surabaya, Denpasar, Yogyakarta
Tanggal: H+4, H+11, H+32, H+60
API: /ms-gateway/tix-bus-demand/v6/search
Bypass Cloudflare: curl_cffi (impersonate Chrome)
"""

import json
import random
import string
import time
import uuid
from datetime import date, timedelta
from pathlib import Path

from curl_cffi import requests as cffi_requests
import pandas as pd

# ── Konfigurasi ────────────────────────────────────────────────────────────────
H = date.today()
TANGGAL_LIST = [H + timedelta(days=d) for d in range(1, 91)]  # H+1 s/d H+90

RUTE = [
    {"asal": "Jakarta",   "tujuan": "Bandung",    "id_asal": "63d0b5bd2cbd5656536ba09f", "id_tujuan": "63d0b5be2cbd5656536ba167"},
    {"asal": "Jakarta",   "tujuan": "Surabaya",   "id_asal": "63d0b5bd2cbd5656536ba09f", "id_tujuan": "63d0b5bb2cbd5656536b9f28"},
    {"asal": "Jakarta",   "tujuan": "Denpasar",   "id_asal": "63d0b5bd2cbd5656536ba09f", "id_tujuan": "63d0b5be2cbd5656536ba1ac"},
    {"asal": "Jakarta",   "tujuan": "Yogyakarta", "id_asal": "63d0b5bd2cbd5656536ba09f", "id_tujuan": "63d0b5bb2cbd5656536b9ec4"},
]

OUT_DIR  = Path(__file__).parent
DATE_STR = H.strftime("%y%m%d")
OUT_XLSX = OUT_DIR / f"{DATE_STR}-hasil_bus_tiket.xlsx"
OUT_CSV  = OUT_DIR / f"{DATE_STR}-hasil_bus_tiket.csv"
OUT_JSON = OUT_DIR / f"{DATE_STR}-hasil_bus_tiket.json"

API_BASE       = "https://www.tiket.com/ms-gateway/tix-bus-demand/v6/search"
DEVICE_ID      = str(uuid.uuid4())
CORRELATION_ID = str(uuid.uuid4())

# ── Build URL ──────────────────────────────────────────────────────────────────
def build_url(id_asal: str, id_tujuan: str, tanggal: date) -> str:
    tgl = tanggal.strftime("%Y-%m-%d")
    return f"{API_BASE}?origin={id_asal}&destination={id_tujuan}&departureDate={tgl}&adult=1"

# ── Panggil API ────────────────────────────────────────────────────────────────
def call_api(session: cffi_requests.Session, id_asal: str, id_tujuan: str, tanggal: date) -> dict | None:
    url = build_url(id_asal, id_tujuan, tanggal)
    token = session.cookies.get("session_access_token", "")
    device = session.cookies.get("device_id", DEVICE_ID)
    headers = {
        "Accept":           "application/json, text/plain, */*",
        "Accept-Language":  "id-ID,id;q=0.9",
        "Referer":          f"https://www.tiket.com/en-id/bus-travel/search?origin={id_asal}&destination={id_tujuan}",
        "Origin":           "https://www.tiket.com",
        "lang":             "id",
        "x-currency":       "IDR",
        "deviceid":         device,
        "countrycode":      "id",
        "x-country-code":   "id",
        "x-request-id":     CORRELATION_ID,
        "x-correlation-id": "".join(random.choices(string.ascii_letters + string.digits, k=6)),
        "Authorization":    f"Bearer {token}",
    }
    try:
        r = session.get(url, headers=headers, timeout=30)
        if r.status_code == 200:
            return r.json()
        print(f"    HTTP {r.status_code}: {r.text[:120]}")
    except Exception as e:
        print(f"    Error: {e}")
    return None

# ── Parse response ─────────────────────────────────────────────────────────────
def parse_schedules(body: dict, kota_asal: str, kota_tujuan: str, tanggal: date) -> list[dict]:
    rows = []
    schedules = body.get("data", {}).get("schedules", [])
    for s in schedules:
        price    = s.get("price") or {}
        duration = s.get("travelDuration") or {}
        rating   = s.get("rating") or {}
        rows.append({
            "tanggal":          str(tanggal),
            "asal":             kota_asal,
            "tujuan":           kota_tujuan,
            "nama_operator":    s.get("vehicleName", ""),
            "tipe":             s.get("vehicleType", ""),
            "kelas":            s.get("vehicleClass", ""),
            "waktu_berangkat":  (s.get("departure") or {}).get("time", ""),
            "waktu_tiba":       (s.get("arrival") or {}).get("time", ""),
            "durasi_menit":     duration.get("inMinutes", ""),
            "harga_normal":     price.get("originalPrice", ""),
            "harga_final":      price.get("finalPrice", ""),
            "sisa_kursi":       s.get("availableSeats", ""),
            "rating":           rating.get("value", ""),
        })
    return rows

# ── Main ───────────────────────────────────────────────────────────────────────
def main():
    print("=" * 60)
    print("  Scraper Harga Bus — tiket.com")
    print(f"  H = {H}")
    for d, t in zip(range(1, 91), TANGGAL_LIST):
        print(f"  H+{d:2d} = {t}")
    print("  Rute: Jakarta → Bandung / Surabaya / Denpasar / Yogyakarta")
    print("=" * 60)

    session = cffi_requests.Session(impersonate="chrome124")

    # Buka halaman utama dulu untuk dapatkan Cloudflare cookies + session token
    print("\n  🌐 Warming up session (Cloudflare)...")
    session.get("https://www.tiket.com/", timeout=30)
    time.sleep(2)
    session.get("https://www.tiket.com/en-id/bus-travel", timeout=30)
    time.sleep(2)
    print("  ✓ Session siap\n")

    semua: list[dict] = []
    total = len(RUTE) * len(TANGGAL_LIST)
    n = 0

    for rute in RUTE:
        for tanggal in TANGGAL_LIST:
            n += 1
            print(f"\n{'─'*55}")
            print(f"  [{n}/{total}] {rute['asal']}→{rute['tujuan']} {tanggal}")

            body = call_api(session, rute["id_asal"], rute["id_tujuan"], tanggal)

            if body and body.get("code") == "SUCCESS":
                rows = parse_schedules(body, rute["asal"], rute["tujuan"], tanggal)
                semua.extend(rows)
                print(f"  ✓ {len(rows)} jadwal ditemukan")
            elif body:
                print(f"  ⚠ API code={body.get('code')}: {body.get('message','')}")
            else:
                print(f"  ✗ Tidak ada response")

            time.sleep(1.5)

    # ── Simpan ────────────────────────────────────────────────────────────────
    KOLOM = [
        "tanggal", "asal", "tujuan",
        "nama_operator", "tipe", "kelas",
        "waktu_berangkat", "waktu_tiba", "durasi_menit",
        "harga_normal", "harga_final", "sisa_kursi", "rating",
    ]

    if semua:
        df = pd.DataFrame(semua)[KOLOM]

        # OUT_JSON.write_text(json.dumps(semua, ensure_ascii=False, indent=2), encoding="utf-8")

        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
        from openpyxl.utils import get_column_letter

        wb = Workbook()
        ws = wb.active
        ws.title = "Harga Bus"

        HEADER_LABELS = {
            "tanggal":         "Tanggal",
            "asal":            "Asal",
            "tujuan":          "Tujuan",
            "nama_operator":   "Operator",
            "tipe":            "Tipe",
            "kelas":           "Kelas",
            "waktu_berangkat": "Berangkat",
            "waktu_tiba":      "Tiba",
            "durasi_menit":    "Durasi (mnt)",
            "harga_normal":    "Harga Normal (Rp)",
            "harga_final":     "Harga Final (Rp)",
            "sisa_kursi":      "Sisa Kursi",
            "rating":          "Rating",
        }

        header_fill = PatternFill("solid", fgColor="1F4E79")
        header_font = Font(bold=True, color="FFFFFF", size=11)
        center      = Alignment(horizontal="center", vertical="center", wrap_text=True)
        thin        = Side(style="thin", color="BFBFBF")
        border      = Border(left=thin, right=thin, top=thin, bottom=thin)

        for col_idx, key in enumerate(KOLOM, start=1):
            cell = ws.cell(row=1, column=col_idx, value=HEADER_LABELS[key])
            cell.font      = header_font
            cell.fill      = header_fill
            cell.alignment = center
            cell.border    = border

        fill_light = PatternFill("solid", fgColor="DCE6F1")
        fill_white = PatternFill("solid", fgColor="FFFFFF")

        for row_idx, row in enumerate(df.itertuples(index=False), start=2):
            fill = fill_light if row_idx % 2 == 0 else fill_white
            for col_idx, key in enumerate(KOLOM, start=1):
                val  = getattr(row, key)
                cell = ws.cell(row=row_idx, column=col_idx, value=val)
                cell.border    = border
                cell.fill      = fill
                cell.alignment = Alignment(vertical="center")
                if key in ("harga_normal", "harga_final") and isinstance(val, (int, float)):
                    cell.number_format = '#,##0'
                    cell.alignment = Alignment(horizontal="right", vertical="center")
                elif key in ("waktu_berangkat", "waktu_tiba", "durasi_menit", "sisa_kursi", "rating"):
                    cell.alignment = Alignment(horizontal="center", vertical="center")

        col_widths = {
            "tanggal": 14, "asal": 10, "tujuan": 13,
            "nama_operator": 35, "tipe": 10, "kelas": 30,
            "waktu_berangkat": 11, "waktu_tiba": 10, "durasi_menit": 13,
            "harga_normal": 18, "harga_final": 18, "sisa_kursi": 11, "rating": 8,
        }
        for col_idx, key in enumerate(KOLOM, start=1):
            ws.column_dimensions[get_column_letter(col_idx)].width = col_widths[key]

        ws.freeze_panes = "A2"
        ws.auto_filter.ref = f"A1:{get_column_letter(len(KOLOM))}1"
        ws.row_dimensions[1].height = 30

        wb.save(OUT_XLSX)

        # CSV dengan header berlabel sama seperti Excel (dibaca analisis_kategori.py)
        df.rename(columns=HEADER_LABELS).to_csv(OUT_CSV, index=False)

        print("\n" + "=" * 60)
        print(f"  ✅ Selesai! {len(df)} baris total")
        print(f"  📊 Excel → {OUT_XLSX.name}")
        print(f"  📄 CSV   → {OUT_CSV.name}")
        print("=" * 60)
        print(df.to_string(index=False))
    else:
        print("\n⚠  Tidak ada data berhasil diambil.")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
