#!/usr/bin/env python3
"""Uji negatif untuk tools/cek_rilis.py.

Gerbang yang tidak pernah terbukti bisa gagal adalah hiasan. Skrip ini menyalin
susunan minimum (PDF rilis + CHANGELOG + README + tools/) ke direktori sementara,
lalu:

    positif   susunan apa adanya                      -> harus LULUS
    negatif 1 CHANGELOG menyebut 638 hlm (PDF 640)     -> harus GAGAL
    negatif 2 CHANGELOG menyebut byte yang salah       -> harus GAGAL
    negatif 3 entri rilis hilang dari CHANGELOG        -> harus GAGAL
    negatif 4 sha256 hantu di README (tanpa penanda)   -> harus GAGAL

Kalau salah satu negatif lolos, skrip ini keluar dengan status 1 — jadi CI merah
saat gerbangnya berhenti memeriksa sesuatu. Semua mutasi terjadi di salinan
sementara; pohon kerja tidak disentuh.

Pemakaian: python3 tools/uji-cek-rilis.py
"""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

AKAR = Path(__file__).resolve().parents[1]
SKRIP = AKAR / "tools" / "cek_rilis.py"


def salin(tujuan: Path) -> None:
    (tujuan / "tools").mkdir(parents=True)
    shutil.copy2(SKRIP, tujuan / "tools" / "cek_rilis.py")
    shutil.copy2(AKAR / "CHANGELOG.md", tujuan / "CHANGELOG.md")
    shutil.copy2(AKAR / "README.md", tujuan / "README.md")
    for sub in ("_buku-ed2", "_buku-en"):
        if (AKAR / sub).is_dir():
            (tujuan / sub).mkdir()
            for md in (AKAR / sub).glob("README*.md"):
                shutil.copy2(md, tujuan / sub / md.name)
    # PDF: layout mana pun yang ada di pohon ini
    if (AKAR / "pdf").is_dir():
        (tujuan / "pdf").mkdir()
        for p in (AKAR / "pdf").glob("*.pdf"):
            shutil.copy2(p, tujuan / "pdf" / p.name)
    for p in AKAR.glob("*.pdf"):
        shutil.copy2(p, tujuan / p.name)


def jalankan(direktori: Path) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "tools/cek_rilis.py", "--offline"],
                          cwd=direktori, capture_output=True, text=True)


def main() -> int:
    # Direktori sementara mengikuti TMPDIR lingkungan (default /tmp). JANGAN
    # hardcode ke ~/.hermes/cache/scratch: jalur itu tidak ada di runner CI, dan
    # gerbang yang hanya jalan di laptop penulisnya adalah gerbang yang rapuh.
    with tempfile.TemporaryDirectory(prefix="uji-rilis-") as tmp:
        akar = Path(tmp)
        salin(akar)
        hasil: list[tuple[str, bool, str]] = []

        p = jalankan(akar)
        hasil.append(("positif", p.returncode == 0, p.stdout.strip().splitlines()[-1]))

        catatan = (akar / "CHANGELOG.md").read_text(encoding="utf-8")
        dasar = (akar / "README.md").read_text(encoding="utf-8")

        def mutasi(nama: str, berkas: Path, baru: str, harus_gagal: bool = True) -> None:
            (berkas).write_text(baru, encoding="utf-8")
            q = jalankan(akar)
            gagal = q.returncode != 0
            pesan = [l for l in q.stdout.splitlines() if l.startswith(("GAGAL", "HASIL"))]
            hasil.append((nama, gagal == harus_gagal, " || ".join(pesan)[:150] or q.stderr.strip()[:150]))
            (berkas).write_text(catatan if berkas.name == "CHANGELOG.md" else dasar, encoding="utf-8")

        # 1: klaim halaman salah (butuh angka "N hlm|halaman|pages" di CHANGELOG)
        m = re.search(r"\*\*(\d{3})\s*(hlm|halaman|pages)\*\*", catatan)
        if not m:
            print("LEWAT | CHANGELOG tidak punya klaim halaman berformat **N hlm**")
        else:
            nomor = int(m.group(1))
            salah = f"{nomor + 2:03d}"
            mutasi("negatif-1 halaman salah",
                   akar / "CHANGELOG.md",
                   catatan[:m.start()] + f"**{salah} {m.group(2)}**" + catatan[m.end():])

        # 2: klaim byte salah
        mb = re.search(r"([0-9]{1,3}(?:[.,][0-9]{3}){1,2})\s*(byte|bytes)", catatan)
        if not mb:
            print("LEWAT | CHANGELOG tidak punya klaim byte")
        else:
            asli = mb.group(1)
            angka = int(re.sub(r"[.,]", "", asli))
            mutasi("negatif-2 byte salah",
                   akar / "CHANGELOG.md",
                   catatan.replace(asli, f"{angka + 2:,}".replace(",", ".") if "." in asli else str(angka + 2), 1),
                   harus_gagal=True)

        # 3: entri rilis dihapus dari CHANGELOG
        sha = re.search(r"\b([0-9a-f]{64})\b", catatan)
        if sha:
            mutasi("negatif-3 sha rilis dilenyapkan",
                   akar / "CHANGELOG.md", catatan.replace(sha.group(1), "0" * 64, 1))

        # 4: sha hantu di README tanpa penanda "tidak dirilis"
        mutasi("negatif-4 sha hantu di README",
               akar / "README.md", dasar + "\nsha256 `" + "a" * 64 + "`.\n")

        lebar = max(len(n) for n, _, _ in hasil)
        for nama, lulus, pesan in hasil:
            print(f"{'LULUS' if lulus else 'GAGAL'} | {nama:<{lebar}} | {pesan}")
        buruk = [n for n, ok, _ in hasil if not ok]
        print(f"HASIL: {'LULUS' if not buruk else 'GAGAL'} ({len(hasil)} uji, "
              f"{len(buruk)} tidak sesuai harapan)")
        return 0 if not buruk else 1


if __name__ == "__main__":
    raise SystemExit(main())
