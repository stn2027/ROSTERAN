# ROSTERAN

Aplikasi jadwal kerja (roster) dan absensi. ROSTERAN menarik scan dari mesin absen ZKTeco, Solution, dan Hikvision, mencocokkannya dengan jadwal shift, lalu menghasilkan kehadiran dan laporan.

![Dashboard ROSTERAN](docs/gambar/dashboard.png)

**Cara pakai lengkap: [docs/MANUAL.md](docs/MANUAL.md)** · [versi PDF](docs/Manual-ROSTERAN.pdf)

## Fitur

- **Kehadiran** harian dan rekap periode, termasuk shift malam yang melewati tengah malam.
- **Jadwal kerja** seperti lembar Excel: tarik, ketik, atau tempel dari Excel.
- **Laporan** tren, peringkat, dan tabel per tanggal, dengan ekspor Excel.
- **Sakit, izin, cuti** per rentang tanggal; alpa dihitung otomatis.
- **Tiga peran** (Superadmin, Admin, Viewer) dan log aktivitas.
- **API baca saja** untuk aplikasi lain.

## Mulai cepat

Butuh Docker dengan Compose v2.

```bash
cp .env.example .env
```

Isi `DB_PASSWORD`, `SECRET_KEY`, dan `ENCRYPTION_KEY` di `.env`. Perintah ini membuatkan nilainya:

```bash
docker run --rm python:3.12-slim python -c "import base64,os,secrets; print('DB_PASSWORD='+secrets.token_hex(24)); print('SECRET_KEY='+secrets.token_hex(32)); print('ENCRYPTION_KEY='+base64.urlsafe_b64encode(os.urandom(32)).decode())"
```

```bash
docker compose up -d --build
```

Buka <http://127.0.0.1:18171>, lalu masuk dengan `superadmin` / `password`. Password wajib diganti saat pertama masuk.

## Mesin yang didukung

| Merek | Cara terhubung | Port | Status |
|---|---|---|---|
| ZKTeco / Solution (X-100C, X302-S) | Protokol ZK | 4370 | Dipakai dengan mesin asli |
| Hikvision (terminal akses/absensi, mis. DS-K1T) | ISAPI, digest auth | 80 / 443 | Diuji dengan simulator, belum dengan mesin fisik |

**Mesin hanya dibaca.** Setiap perintah melewati daftar izin di `backend/app/zkreadonly.py` dan `backend/app/hikreadonly.py`; perintah tulis ditolak sebelum dikirim.

## Susunan

| Service | Isi |
|---|---|
| `web` | Nginx + React, satu-satunya yang membuka port |
| `api` | FastAPI |
| `worker` | Menarik log mesin tiap 5 menit. Jalankan tepat satu |
| `db` | PostgreSQL 16 |

Aturan perhitungan ada di `backend/app/attendance.py`.

## Tes

```bash
docker compose build api
docker run --rm rosteran-backend:latest python -m pytest -q -p no:cacheprovider
```

Mencoba Hikvision tanpa mesin: `python tests/hik_simulator.py 0.0.0.0 8085` dari folder `backend`.

## Lisensi

Copyright (C) 2026 stn2027

Kode ROSTERAN berlisensi [GNU General Public License v2](LICENSE) (GPL v2): boleh dipakai, diubah, dan disebarkan. Versi ubahan yang disebarkan wajib memakai GPL v2 dan menyertakan kode sumbernya. Tanpa jaminan apa pun.

Pustaka pihak ketiga memakai lisensinya masing-masing, termasuk [`pyzk`](https://github.com/fananimi/pyzk) untuk mesin ZKTeco (GPLv2), yang dipasang saat image dibangun.

ZKTeco, Solution, dan Hikvision adalah merek milik pemiliknya masing-masing. Proyek ini tidak berafiliasi dengan mereka.
