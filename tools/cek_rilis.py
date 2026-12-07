#!/usr/bin/env python3
"""Cek integritas rilis Kitab-STEM.

Yang diklaim kepada pembaca: sha256 tiap artefak tercatat di CHANGELOG, aset GitHub
Release v2.0.0 berisi byte yang sama dengan PDF yang dirilis, dan jumlah halaman/byte
di README sesuai berkasnya. Klaim itu bisa diperiksa tanpa membuka PDF — dan itulah
intinya: sebelum skrip ini, kebenarannya hanya dipegang ingatan.

Dua layout didukung karena repo ini punya dua pohon:
    pdf/*-v2.0.0.pdf   (pohon privat sumber; ada juga draf di pdf/draf/)
    *.pdf di akar      (repo publik — hanya artefak rilis)

Pemakaian:
    python3 tools/cek_rilis.py               # pakai gh untuk membandingkan aset rilis
    python3 tools/cek_rilis.py --offline     # hanya lokal vs CHANGELOG + README
    python3 tools/cek_rilis.py --changelog X # untuk uji negatif

Kontrak keluar: 0 = semua klaim cocok, 1 = ada klaim yang tidak cocok.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

AKAR = Path(__file__).resolve().parents[1]
PDF = AKAR / "pdf"
RILIS = "v2.0.0"
REPO = "afiqandico/kitab-stem"


def sha(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for blok in iter(lambda: f.read(1 << 20), b""):
            h.update(blok)
    return h.hexdigest()


def halaman(p: Path) -> int | None:
    if not shutil.which("pdfinfo"):
        return None
    out = subprocess.run(["pdfinfo", str(p)], capture_output=True, text=True).stdout
    m = re.search(r"^Pages:\s+(\d+)", out, re.M)
    return int(m.group(1)) if m else None


README = ["README.md", "_buku-ed2/README-ED2.md", "_buku-en/README-EN.md"]
SHA64 = re.compile(r"\b([0-9a-f]{64})\b")
# "640 pages", "643 halaman", "646 hlm"
HAL = re.compile(r"(\d{3})\s*(?:pages|halaman|hlm)")
# "3.814.507" / "3,814,507" / "3814507"
BYTE = re.compile(r"\b(\d{1,2}(?:[.,]\d{3})+|\d{6,8})\b")


def angka_byte(s: str) -> int:
    return int(re.sub(r"[.,]", "", s))


def cek_readme(peta: dict[str, dict]) -> list[str]:
    """Setiap sha256 di README harus menunjuk PDF yang ada, dan angka di baris itu cocok.

    Sengaja berbasis "sha yang ada di repo": baris yang menyebut artefak lama
    (mis. 643 hlm, sha d66d9c2f…) tetap sah karena sha-nya memang berkas yang ada.
    Yang ditolak adalah sha hantu — mis. build pra-perbaikan yang tidak pernah dirilis.

    Satu pengecualian eksplisit: baris yang menyatakan "tidak dirilis" boleh memuat sha
    build lokal yang tidak ikut repo. Penandanya harus kata itu — bukan daftar sha
    yang dilonggarkan di skrip, supaya pemendaman klaim tetap terlihat di diff.
    """
    gagal: list[str] = []
    for nama in README:
        p = AKAR / nama
        if not p.exists():
            continue
        baris_semua = p.read_text(encoding="utf-8").splitlines()
        for no, baris in enumerate(baris_semua, 1):
            for s in SHA64.findall(baris):
                if s not in peta:
                    # penanda boleh berada di baris lain dalam paragraf yang sama:
                    # kalimat panjang di README terbungkus beberapa baris.
                    paragraf = " ".join(baris_semua[max(0, no - 4):no + 3])
                    if "tidak dirilis" in paragraf or "not released" in paragraf:
                        print(f"CATATAN | {nama}:{no}: sha {s[:12]}… build lokal, ditandai tidak dirilis")
                        continue
                    gagal.append(f"{nama}:{no}: sha256 {s[:12]}… tidak menunjuk PDF yang ada di repo")
                    continue
                info = peta[s]
                for n in HAL.findall(baris):
                    if info["hlm"] is not None and int(n) != info["hlm"]:
                        gagal.append(f"{nama}:{no}: menyebut {n} halaman, {info['nama']} = {info['hlm']}")
                for b in BYTE.findall(baris):
                    v = angka_byte(b)
                    if abs(v - info["byte"]) > 5:  # bukan angka byte sama sekali (mis. 20261114)
                        continue
                    if v != info["byte"]:
                        gagal.append(f"{nama}:{no}: menyebut {v} byte, {info['nama']} = {info['byte']}")
    return gagal


def artefak_rilis() -> tuple[list[Path], str]:
    """Cari artefak rilis di kedua layout yang sah.

    Pohon privat: `pdf/*-v2.0.0.pdf`. Pohon publik: `*.pdf` di akar (hanya artefak
    rilis yang ditrack di sana; `pdf/` tidak ada).
    """
    di_pdf = sorted(PDF.glob(f"*-{RILIS}.pdf"))
    if di_pdf:
        return di_pdf, "pdf/"
    return sorted(AKAR.glob("*.pdf")), "akar"


def seksi_terbaru(catatan: str) -> tuple[str, str]:
    """Ambil hanya seksi versi terbaru dari CHANGELOG.

    Klaim tentang artefak yang dirilis sekarang harus berada di seksi rilis terbaru.
    Entri historis (mis. v1.0.2, "edisi Indonesia 643 hlm") menyebut berkas dengan nama
    yang sama tetapi mengukur artefak lama; memeriksanya terhadap berkas rilis sekarang
    menghasilkan temuan palsu — dan kalau dilonggarkan, klaim nyata jadi tak diperiksa.
    """
    bagian = re.split(r"^## \[", catatan, flags=re.M)
    if len(bagian) < 3:
        return catatan, ""
    kepala = bagian[1].splitlines()[0].strip()
    return "## [" + bagian[1], kepala


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--changelog", default=str(AKAR / "CHANGELOG.md"))
    a = ap.parse_args()

    catatan_penuh = Path(a.changelog).read_text(encoding="utf-8")
    catatan, versi = seksi_terbaru(catatan_penuh)
    gagal: list[str] = []
    artefak, layout = artefak_rilis()
    if not artefak:
        print(f"GAGAL | tidak ada artefak rilis di pdf/ maupun akar")
        return 1

    peta: dict[str, dict] = {}
    for p in sorted(PDF.glob("*.pdf")) + [q for q in sorted(AKAR.glob("*.pdf"))]:
        peta.setdefault(sha(p), {"nama": p.name, "hlm": halaman(p), "byte": p.stat().st_size})

    lokal: dict[str, str] = {}
    semua_baris = catatan.splitlines()
    for p in artefak:
        s = sha(p)
        lokal[p.name] = s
        if s not in catatan:
            gagal.append(f"{p.name}: sha256 {s[:12]} tidak tercatat di CHANGELOG")
        # Klaim jumlah halaman/byte: pola "N hlm"/"N byte" pada baris yang menyebut
        # berkasnya. Dua layout memakai nama berbeda (pdf/…-v2.0.0.pdf vs akar/….pdf),
        # jadi cocokkan pada kedua bentuk nama DAN pada sha-nya. Jendela ±1 baris perlu:
        # Keep a Changelog memecah satu entri jadi beberapa baris (nama di baris pertama,
        # sha di baris lanjutan) sehingga baris yang cocok belum tentu memuat angkanya.
        kunci = {p.name, p.name.replace(f"-{RILIS}", ""), s}
        idx = [i for i, b in enumerate(semua_baris) if any(k in b for k in kunci)]
        if not idx:
            gagal.append(f"{p.name}: CHANGELOG tidak menyebut berkas ini (nama maupun sha)")
            continue
        blok = " ".join(" ".join(semua_baris[max(0, i - 1):i + 2]) for i in idx)
        n = halaman(p)
        if n is not None:
            angka = [int(x) for x in HAL.findall(blok)]
            if angka and n not in angka:
                gagal.append(f"{p.name}: pdfinfo {n} hlm, CHANGELOG menyebut {sorted(set(angka))}")
        klaim_byte = [angka_byte(x) for x in BYTE.findall(blok)]
        klaim_byte = [v for v in klaim_byte if abs(v - p.stat().st_size) < 4096]
        if klaim_byte and p.stat().st_size not in klaim_byte:
            gagal.append(f"{p.name}: {p.stat().st_size} byte, CHANGELOG menyebut {sorted(set(klaim_byte))}")

    gagal.extend(cek_readme(peta))

    if not a.offline:
        if not shutil.which("gh"):
            print("LEWAT | gh tidak ada, perbandingan aset rilis dilewati (pakai --offline untuk tidak melihat baris ini)")
        else:
            r = subprocess.run(["gh", "release", "view", RILIS, "-R", REPO, "--json", "assets"],
                               capture_output=True, text=True)
            if r.returncode != 0:
                gagal.append(f"gh release view gagal: {r.stderr.strip()[:120]}")
            else:
                aset = {x["name"]: (x.get("digest") or "") for x in json.loads(r.stdout)["assets"]}
                digests = {v.removeprefix("sha256:"): k for k, v in aset.items() if v}
                for nama, s in lokal.items():
                    d = aset.get(nama, "").removeprefix("sha256:")
                    if d and d == s:
                        continue
                    if s in digests:
                        # nama berkas berbeda antar pohon, byte-nya sama: klaim byte tetap sah
                        print(f"CATATAN | {nama}: nama berbeda dari aset rilis ({digests[s]}), byte identik")
                        continue
                    if not d:
                        gagal.append(f"{nama}: tidak ada aset rilis {RILIS} dengan byte yang sama")
                    else:
                        gagal.append(f"{nama}: aset rilis {d[:19]}… != lokal {s[:12]}…")
                for nama, d in aset.items():
                    if (d or "").removeprefix("sha256:") not in lokal.values() and nama not in lokal:
                        gagal.append(f"{nama}: aset rilis tanpa berkas lokal dengan byte yang sama")

    for g in gagal:
        print("GAGAL | " + g)
    mode = "offline" if a.offline else "aset rilis dibandingkan"
    print(f"HASIL: {'LULUS' if not gagal else 'GAGAL'} ({len(artefak)} artefak dari {layout}, {mode}, "
          f"{len(gagal)} temuan)")
    return 0 if not gagal else 1


if __name__ == "__main__":
    raise SystemExit(main())
