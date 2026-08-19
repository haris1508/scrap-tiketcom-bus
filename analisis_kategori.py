"""
Analisis harga bus tiket.com. Menggabungkan semua file *-hasil_bus_tiket.csv.

Kategori (5):  Ekonomi/Reguler, Shuttle, Eksekutif, VIP, Suite/Sleeper
Output:
  - analisis_harga_semua_per_tanggal.csv / .xlsx   (harga rata-rata per tanggal)
  - analisis_rpkm_per_bulan_mom.csv                (Rp/km per bulan + pertumbuhan MoM)
  - analisis_rpkm_per_tanggal.csv                  (Rp/km per tanggal keberangkatan)
"""

import sys
from pathlib import Path

import pandas as pd

DIR = Path(__file__).parent
URUTAN = ["Ekonomi/Reguler", "Shuttle", "Eksekutif", "VIP", "Suite/Sleeper"]

# Jarak tempuh jalan per rute (km) — untuk hitung Rp/km. Denpasar termasuk feri.
JARAK = {"Bandung": 150, "Yogyakarta": 562, "Surabaya": 782, "Denpasar": 1180}
BULAN_ID = {"01": "Jan", "02": "Feb", "03": "Mar", "04": "Apr", "05": "Mei",
            "06": "Jun", "07": "Jul", "08": "Agu", "09": "Sep",
            "10": "Okt", "11": "Nov", "12": "Des"}


def klasifikasi(tipe: str, kelas: str) -> str:
    # Semua moda SHUTTLE -> satu kategori, apa pun nama kelasnya.
    if tipe == "SHUTTLE":
        return "Shuttle"

    k = str(kelas).lower()

    # Premium / berbaring (paling mahal). Cek lebih dulu agar "Super Luxury" dll
    # tidak keburu tertangkap kata "executive".
    if any(w in k for w in [
        "suite", "sleeper", "luxury", "imperial", "president",
        "first class", "royal", "golden", "combi",
    ]):
        return "Suite/Sleeper"

    if "vip" in k:                       # mencakup SVIP
        return "VIP"

    if any(w in k for w in [
        "eksekutif", "executive", "business", "double decker",
        "dd -", "captain", "super",
    ]):
        return "Eksekutif"

    if any(w in k for w in [
        "ekonomi", "reguler", "regular", "patas", "big bus",
        "bisnis", "medium bus", "jumbo", "big benz",
    ]):
        return "Ekonomi/Reguler"

    return "LAINNYA"


def tabel_rpkm_mom(df: pd.DataFrame) -> None:
    """Rp/km per bulan keberangkatan (volume-weighted) + pertumbuhan MoM."""
    d = df.copy()
    d["km"] = d["Tujuan"].map(JARAK)
    d = d.dropna(subset=["km", "Harga Final (Rp)"])
    d["rpkm"] = d["Harga Final (Rp)"] / d["km"]
    d["Bulan"] = pd.to_datetime(d["Tanggal"]).dt.strftime("%Y-%m")

    piv = (d.pivot_table(index="Bulan", columns="Kategori", values="rpkm",
                         aggfunc="mean").reindex(columns=URUTAN))
    piv["SEMUA"] = d.groupby("Bulan")["rpkm"].mean()
    mom = piv.pct_change() * 100

    res = pd.DataFrame(index=[BULAN_ID.get(b[-2:], b) for b in piv.index])
    for c in list(URUTAN) + ["SEMUA"]:
        res[c] = [f"{v:,.0f}" for v in piv[c]]
        res[c + " MoM"] = ["—" if pd.isna(g) else f"{g:+.1f}%" for g in mom[c]]
    res.to_csv(DIR / "analisis_rpkm_per_bulan_mom.csv")

    print("\n✓ Rp/km per bulan + MoM → analisis_rpkm_per_bulan_mom.csv")
    print(res.to_string())


def tabel_rpkm_per_tanggal(df: pd.DataFrame) -> None:
    """Rp/km per tanggal keberangkatan (volume-weighted), diurutkan terlama dulu."""
    d = df.copy()
    d["km"] = d["Tujuan"].map(JARAK)
    d = d.dropna(subset=["km", "Harga Final (Rp)"])
    d["rpkm"] = d["Harga Final (Rp)"] / d["km"]

    piv = (d.pivot_table(index="Tanggal", columns="Kategori", values="rpkm",
                         aggfunc="mean").reindex(columns=URUTAN).round(0))
    piv["SEMUA"] = d.groupby("Tanggal")["rpkm"].mean().round(0)
    piv = piv.sort_index()
    piv.to_csv(DIR / "analisis_rpkm_per_tanggal.csv")

    print(f"\n✓ Rp/km per tanggal ({len(piv)} tanggal) → analisis_rpkm_per_tanggal.csv")


def main() -> None:
    files = sorted(DIR.glob("*-hasil_bus_tiket.csv"))
    if not files:
        sys.exit("Tidak ada file *-hasil_bus_tiket.csv")

    df = pd.concat([pd.read_csv(f) for f in files], ignore_index=True)
    df["Kategori"] = [klasifikasi(t, k) for t, k in zip(df["Tipe"], df["Kelas"])]

    # Jaga mutu: jangan biarkan ada kelas yang tak terklasifikasi.
    sisa = df.loc[df["Kategori"] == "LAINNYA", "Kelas"].unique()
    if len(sisa):
        sys.exit(f"⚠ Ada kelas belum terklasifikasi, lengkapi aturannya: {list(sisa)}")

    piv = (
        df.pivot_table(index="Tanggal", columns="Kategori",
                       values="Harga Final (Rp)", aggfunc="mean")
        .reindex(columns=URUTAN)
        .round(0)
    )
    piv.to_csv(DIR / "analisis_harga_semua_per_tanggal.csv")
    piv.to_excel(DIR / "analisis_harga_semua_per_tanggal.xlsx")

    print(f"✓ {len(files)} file digabung, {len(df):,} baris, 0 LAINNYA")
    print(f"✓ {len(piv)} tanggal keberangkatan ({piv.index.min()} → {piv.index.max()})")
    print(f"✓ Tersimpan: analisis_harga_semua_per_tanggal.csv / .xlsx\n")

    out = piv.reset_index()
    out["Tanggal"] = pd.to_datetime(out["Tanggal"]).dt.strftime("%d-%b-%y")
    for c in URUTAN:
        out[c] = out[c].map(lambda x: f"{x:,.0f}" if pd.notna(x) else "-")
    print(out.to_string(index=False))

    tabel_rpkm_mom(df)
    tabel_rpkm_per_tanggal(df)


if __name__ == "__main__":
    main()
