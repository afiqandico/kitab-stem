# Akar proyek kitab STEM. Inti pekerjaan ada di _buku-ed2/.
# make test  -> uji kerangka (gerbang mutu + kompilasi main.tex)
# make check -> gerbang mutu 28 bab pada naskah asli
# make pdf   -> rakit PDF ke akar repo (Kitab-STEM-Kenapa-Mesin-Bisa-Salah.pdf)
# make rilis -> cek klaim CHANGELOG/README terhadap PDF yang benar-benar dirilis
BUKU := _buku-ed2
PY ?= python3

.PHONY: test check status pdf clean rilis rilis-uji

test check status pdf clean:
	$(MAKE) -C $(BUKU) $@

# Gate klaim rilis. Sengaja TIDAK memerlukan LaTeX: ia hanya membandingkan
# sha256/halaman/byte PDF yang ada di repo dengan angka yang diklaim CHANGELOG dan
# README, lalu (kalau `gh` tersedia) dengan aset GitHub Release v2.0.0.
rilis:
	$(PY) tools/cek_rilis.py

# Gerbang yang tidak pernah terbukti bisa gagal adalah hiasan. Target ini menjalankan
# kontrol negatif (klaim halaman/byte/sha sengaja dirusak di salinan sementara) dan
# gagal bila salah satunya lolos — jadi CI merah juga bila gate berhenti memeriksa.
rilis-uji:
	$(PY) tools/uji-cek-rilis.py
