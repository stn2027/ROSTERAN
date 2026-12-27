# Manual ROSTERAN

ROSTERAN menarik scan dari mesin absen, mencocokkannya dengan jadwal shift, lalu menghasilkan kehadiran dan laporan.

| Bagian | Untuk siapa |
|---|---|
| [1. Pemasangan](#1-pemasangan) | Yang memasang di server |
| [2. Masuk pertama kali](#2-masuk-pertama-kali) | Superadmin |
| [3. Menyiapkan data](#3-menyiapkan-data) | Superadmin dan Admin |
| [4. Pemakaian harian](#4-pemakaian-harian) | Semua pengguna |
| [5. Kode kehadiran](#5-kode-kehadiran) | Semua pengguna |
| [6. Peran pengguna](#6-peran-pengguna) | Superadmin |
| [7. API untuk aplikasi lain](#7-api-untuk-aplikasi-lain) | Pengembang |
| [8. Perawatan](#8-perawatan) | Yang memasang di server |
| [9. Keamanan](#9-keamanan) | Yang memasang di server |
| [10. Kalau ada masalah](#10-kalau-ada-masalah) | Semua pengguna |

Nama, NIK, dan alamat pada gambar adalah data karangan.

## 1. Pemasangan

Kebutuhan: Docker dengan Compose v2, dan server yang bisa menjangkau IP mesin absen.

**Langkah 1.** Salin berkas pengaturan.

```bash
cp .env.example .env
```

**Langkah 2.** Buat tiga nilai rahasia, lalu tempel hasilnya ke `.env` menggantikan baris yang kosong.

```bash
docker run --rm python:3.12-slim python -c "import base64,os,secrets; print('DB_PASSWORD='+secrets.token_hex(24)); print('SECRET_KEY='+secrets.token_hex(32)); print('ENCRYPTION_KEY='+base64.urlsafe_b64encode(os.urandom(32)).decode())"
```

**Langkah 3.** Jalankan.

```bash
docker compose up -d --build
```

**Langkah 4.** Buka <http://127.0.0.1:18171>.

### Pengaturan di `.env`

| Nama | Bawaan | Fungsi |
|---|---|---|
| `DB_PASSWORD` | wajib diisi | Password database |
| `SECRET_KEY` | wajib diisi | Menandatangani sesi login, minimal 32 karakter |
| `ENCRYPTION_KEY` | wajib diisi | Mengenkripsi password mesin. Jangan diganti setelah ada data mesin |
| `WEB_BIND` | `127.0.0.1` | Alamat yang dibuka. Isi IP LAN server supaya komputer lain bisa mengakses |
| `WEB_PORT` | `18171` | Port web |
| `COOKIE_SECURE` | `false` | Isi `true` bila diakses lewat HTTPS |
| `TRUSTED_PROXY` | `127.0.0.1` | IP reverse proxy di depan aplikasi, bila ada |
| `INITIAL_ADMIN_USERNAME`, `INITIAL_ADMIN_PASSWORD` | `superadmin`, `password` | Akun pertama, dibuat sekali saat belum ada pengguna |
| `POLL_INTERVAL_SECONDS` | `300` | Jarak tarikan log otomatis |
| `TOKEN_HOURS` | `12` | Lama sesi login |

Setelah mengubah `.env`, jalankan `docker compose up -d` lagi.

## 2. Masuk pertama kali

![Halaman masuk](gambar/masuk.png)

1. Masuk dengan username `superadmin` dan password `password`.
2. Aplikasi langsung meminta password baru: minimal 6 karakter dan berbeda dari yang lama.
3. Buat akun untuk orang lain di menu **Pengguna**. Password awal mereka juga wajib diganti saat pertama masuk.

Untuk mengganti password kapan saja, klik nama akun di kiri bawah, lalu pilih **Ganti Password**.

## 3. Menyiapkan data

Kerjakan berurutan. Panduan yang sama ada di dalam aplikasi, menu **Panduan Admin**.

### 3.1 Daftarkan mesin absen

Menu **Mesin Absen → Tambah mesin** (Superadmin).

![Formulir tambah mesin](gambar/tambah-mesin.png)

| Merek | Port | Yang diisi | Persiapan di mesin |
|---|---|---|---|
| ZKTeco / Solution | 4370 | Comm Key (bawaan mesin: 0) | Mesin punya IP tetap |
| Hikvision | 80, atau 443 untuk HTTPS | Username dan password halaman web mesin | ISAPI aktif, digest auth, jam dan zona waktu benar |

Setelah disimpan, buka mesin itu dan tekan **Cek koneksi**. Status harus **Online**.

ROSTERAN hanya membaca mesin. Mendaftarkan jari atau wajah, menghapus user, dan mengatur jam tetap dilakukan di mesin.

> Dukungan Hikvision baru diuji dengan simulator, belum dengan mesin fisik.

### 3.2 Isi master data

Menu **Master Data**: tambahkan **Site**, **Departemen**, dan **Kontraktor** yang dipakai.

Tab **Kelompok** sudah berisi dua kelompok:

| Kelompok | Untuk siapa | Jadwalnya |
|---|---|---|
| Office | Karyawan dengan jam kantor tetap | Otomatis, mengikuti jadwal mingguan |
| Field | Karyawan dengan roster | Diisi di Jadwal Kerja |

### 3.3 Masukkan karyawan

![Daftar karyawan](gambar/karyawan.png)

1. Buka **Karyawan → Impor dari mesin**. Nama yang terdaftar di mesin masuk ke daftar.
2. Lengkapi NIK, departemen, site, dan **Kelompok**.
3. Untuk banyak orang sekaligus: **Impor Excel → Unduh template**, isi, lalu unggah.

**PIN** adalah penghubung antara mesin dan karyawan. Di Hikvision namanya **Employee ID**. Orang yang absen di beberapa mesin harus memakai nomor yang sama di semuanya.

Karyawan yang keluar diubah menjadi **Nonaktif**, jangan dihapus, supaya laporan lama tetap utuh.

### 3.4 Atur shift

Menu **Jadwal Shift → Shift**.

![Daftar shift dan jadwal mingguan](gambar/shift.png)

1. Shift `K` (08:00–17:00) sudah ada. Sesuaikan jamnya bila perlu.
2. Tambahkan shift lapangan, misalnya `D` 06:00–18:00 dan `N` 18:00–06:00. Jam pulang yang lebih kecil dari jam masuk berarti pulang keesokan harinya.
3. Atur **Jadwal mingguan kelompok Office** di bawah daftar shift, lalu tekan **Simpan**.

| Isian | Arti |
|---|---|
| Toleransi telat | Kelonggaran sebelum dihitung terlambat |
| Toleransi pulang cepat | Kelonggaran sebelum dihitung pulang cepat |
| Scan diterima sebelum masuk / setelah pulang | Rentang scan yang masih dihitung untuk shift itu |
| Wajib scan pulang | Tanpa scan pulang, status menjadi Tidak lengkap |

Kode shift boleh diganti, maksimal 10 karakter. `OFF`, `C`, `CR`, `CT`, `R`, dan `ROS` tidak bisa dipakai karena berarti libur atau cuti.

Perubahan jam shift juga berlaku untuk tanggal yang sudah lewat. Bila jam kerja berubah mulai tanggal tertentu, buat shift baru.

### 3.5 Isi jadwal kerja

Menu **Jadwal Shift → Jadwal Kerja**, untuk kelompok Field. Isi sebelum bulan berganti.

![Lembar jadwal kerja](gambar/jadwal.png)

1. Pilih bulan dan saring kelompoknya.
2. Klik kode di atas tabel, lalu tarik di sel yang ingin diisi.
3. Cara lain: ketik kodenya langsung, atau salin dari Excel lalu tempel dengan **Ctrl+V**.
4. Tekan **Simpan**. Perubahan yang belum disimpan hilang saat pindah halaman.

| Kode | Arti |
|---|---|
| `D`, `N`, `K`, … | Masuk dengan shift itu |
| `OFF` | Libur |
| `C` | Cuti roster |
| `CT` | Cuti tahunan |

Tanggal merah di **Kalender** hanya penanda. Karyawan libur hanya bila jadwalnya `OFF`, `C`, atau `CT`.

## 4. Pemakaian harian

### Dashboard

![Dashboard](gambar/dashboard.png)

| Bagian | Isi |
|---|---|
| Baris status | Jumlah hadir, terlambat, alpa, libur. Klik untuk melihat orangnya |
| Shift hari ini | Shift yang berjalan, jumlah hadir, dan scan per jam |
| Mesin absen | Status koneksi dan tarikan terakhir |
| Perlu dicek | Orang yang terlambat, belum datang, atau scan-nya tidak lengkap |
| **Muat Data** | Menarik log dari mesin saat itu juga |

### Kehadiran

![Kehadiran harian](gambar/kehadiran.png)

- **Rencana** adalah jadwal, **Aktual** adalah yang terjadi. Tanda **dari scan** berarti shift ditentukan dari jam scan.
- Bila tebakannya salah, klik ikon pensil di kolom Aktual, pilih shift yang benar, lalu simpan.
- Tab **Rekap periode** menjumlahkan per karyawan. **Export Excel** mengunduh datanya.

### Sakit, izin, dan cuti

![Mencatat sakit, izin, atau cuti](gambar/catat-sia.png)

Tekan **Catat SIA**, pilih karyawan, jenis, dan rentang tanggal. Hari yang dicatat tidak dihitung alpa. Tanggal yang sudah lewat juga bisa dicatat.

### Laporan

![Laporan bulanan](gambar/laporan.png)

Pilih bulan atau rentang tanggal (maksimal 366 hari). Isinya tren, peringkat terlambat dan alpa, serta tabel per tanggal. **Export Excel** untuk rekap payroll.

### Tugas rutin

| Kapan | Yang dikerjakan |
|---|---|
| Setiap hari | Cek Dashboard, catat yang sakit, izin, atau cuti |
| Sebelum bulan baru | Isi Jadwal Kerja bulan berikutnya |
| Ada karyawan baru | Daftarkan di mesin, lalu **Impor dari mesin** dan lengkapi datanya |
| Akhir bulan | Periksa status A, TL, dan M di Laporan, lalu Export Excel |

## 5. Kode kehadiran

| Kode bawaan | Status | Kapan muncul |
|---|---|---|
| H | Hadir | Scan sesuai jadwal |
| T | Terlambat | Masuk setelah jam shift ditambah toleransi |
| P | Pulang cepat | Pulang sebelum jam selesai shift |
| TP | Terlambat dan pulang cepat | Keduanya di hari yang sama |
| TL | Tidak lengkap | Hanya ada satu scan, padahal scan pulang wajib |
| A | Alpa | Ada jadwal, tanpa scan dan tanpa catatan SIA |
| S / I / C | Sakit / Izin / Cuti | Dicatat di menu Sakit · Izin · Cuti |
| - | Libur | Dijadwalkan libur atau cuti roster |
| LM | Masuk hari libur | Ada scan di hari libur |
| M | Masuk tanpa jadwal | Ada scan, tetapi belum punya jadwal |
| B | Sedang bekerja | Shift belum selesai |

Aturan hitung:

- Shift malam dicatat pada tanggal mulai shift.
- Masuk = scan pertama, pulang = scan terakhir dalam rentang shift.
- Scan orang yang sama dalam 10 menit dihitung satu (bisa diubah di **Pengaturan**).

### Mengganti kode

Menu **Pengaturan → Kode status kehadiran** (Superadmin).

![Pengaturan kode status kehadiran](gambar/kode-status.png)

1. Ubah **Kode** (1–4 huruf atau angka) dan **Keterangan**-nya, misalnya `A` menjadi `TK`.
2. Tekan **Simpan kode**. Dua status tidak boleh memakai kode yang sama.
3. Untuk kembali seperti semula: **Isi dengan bawaan**, lalu **Simpan kode**.

Kode baru langsung tampil di Laporan, rincian karyawan, jadwal, dan Excel, termasuk untuk tanggal yang sudah lewat. Cara hitung, warna, dan API tidak berubah.

## 6. Peran pengguna

| Bisa melakukan | Superadmin | Admin | Viewer |
|---|:-:|:-:|:-:|
| Melihat semua data dan mengunduh Excel | ✔ | ✔ | ✔ |
| Mengubah karyawan, jadwal, SIA, master data | ✔ | ✔ | – |
| Cek koneksi dan tarik log mesin | ✔ | ✔ | – |
| Menambah, mengubah, menghapus mesin | ✔ | – | – |
| Pengguna, Pengaturan, Akses API, Log Aktivitas | ✔ | – | – |

**Masuk sebagai** (menu Pengguna) membuka aplikasi persis seperti pengguna lain, paling lama 2 jam. **Log Aktivitas** mencatat login, perubahan data, dan unduhan Excel beserta pelakunya.

## 7. API untuk aplikasi lain

Buat kunci di menu **Akses API** (Superadmin). Kunci hanya ditampilkan sekali dan hanya bisa membaca.

```bash
curl -H "X-API-Key: <kunci>" "http://127.0.0.1:18171/api/v1/attendance?date_from=2026-12-01&date_to=2026-12-31"
```

| Endpoint | Parameter | Isi |
|---|---|---|
| `GET /api/v1/attendance` | `date_from`, `date_to` (maks. 31 hari), `pin`, `crew`, `page`, `page_size` | Kehadiran per karyawan per tanggal |
| `GET /api/v1/scans` | `after_id`, `date_from`, `date_to`, `pin`, `limit` (maks. 5000) | Scan mentah. Kirim `next_after_id` sebagai `after_id` untuk melanjutkan |
| `GET /api/v1/employees` | `pin`, `crew`, `include_inactive` | Daftar karyawan |

Dokumentasi lengkapnya ada di `/api/docs`.

## 8. Perawatan

### Cadangkan

Cadangkan **database** dan **`.env`**. Tanpa `ENCRYPTION_KEY` yang sama, password mesin di database tidak bisa dibuka.

```bash
docker exec rosteran-db pg_dump -U absen -Fc -f /tmp/rosteran.dump absen
docker cp rosteran-db:/tmp/rosteran.dump ./rosteran.dump
```

### Pulihkan

Langkah ini menimpa data yang ada sekarang.

```bash
docker compose stop api worker
docker cp ./rosteran.dump rosteran-db:/tmp/rosteran.dump
docker exec rosteran-db pg_restore -U absen -d absen --clean --if-exists /tmp/rosteran.dump
docker compose start api worker
```

### Perbarui versi

Cadangkan dulu. Struktur database diperbarui otomatis saat aplikasi mulai.

```bash
git pull
docker compose up -d --build
```

### Lupa password superadmin

Bila masih ada superadmin lain, minta reset lewat menu **Pengguna**. Bila tidak ada, jalankan ini di server. Password sementaranya `GantiSegera1` dan wajib diganti saat masuk.

```bash
docker exec rosteran-api python -c "from app.db import SessionLocal; from app.models import User; from app.security import hash_password; db=SessionLocal(); u=db.query(User).filter_by(email='superadmin').one(); u.password_hash=hash_password('GantiSegera1'); u.must_change_password=True; u.is_active=True; u.token_version+=1; db.commit(); print('ok')"
```

### Cadangan data jari (opsional, hanya ZKTeco / Solution)

Isi `BIOMETRIC_KEY` dengan kunci baru yang dibuat seperti `ENCRYPTION_KEY`, lalu set `FINGERPRINT_SYNC_ENABLED=true`. Data jari disimpan terenkripsi. Pengembalian ke mesin belum tersedia.

## 9. Keamanan

- Ganti password `superadmin` segera setelah pemasangan, sebelum aplikasi dibuka ke jaringan.
- Jangan pernah menaruh `.env` di Git. Berkas itu sudah masuk `.gitignore`.
- Aplikasi menolak (403) klien di luar jaringan privat. Jangan buka portnya langsung ke internet; pakai VPN.
- Bila memakai reverse proxy, isi `TRUSTED_PROXY` dengan IP proxy itu. Tanpa ini, semua orang terlihat datang dari IP proxy, sehingga pembatasan jaringan privat tidak berlaku.
- Di Docker Desktop (Windows/Mac), IP asli klien tidak terlihat oleh aplikasi. Batasi aksesnya lewat firewall komputer. Untuk pemakaian tetap, gunakan server Linux.
- Batasi port mesin absen (4370, 80, 443) supaya hanya bisa dijangkau server ini dan pengelola mesin. Protokol ZK tidak dienkripsi.
- Data karyawan dan data jari adalah data pribadi. Pastikan penyimpanannya sesuai aturan yang berlaku di tempat Anda.

## 10. Kalau ada masalah

| Gejala | Yang dilakukan |
|---|---|
| `SECRET_KEY wajib diisi` saat menjalankan | Lengkapi `.env` (bagian 1, langkah 2) |
| Halaman 403 | Anda di luar jaringan privat. Sambungkan ke jaringan kantor atau VPN |
| Login selalu kembali ke halaman masuk | `COOKIE_SECURE=true` hanya untuk HTTPS. Isi `false` bila memakai HTTP |
| Login diblokir | 5 kali salah dalam 5 menit. Tunggu 5 menit |
| Mesin Offline atau Terputus | Pastikan server bisa menjangkau IP dan port mesin, lalu tekan **Cek koneksi** |
| Login Hikvision ditolak | Perbarui password di **Mesin Absen → Ubah**, lalu **Cek koneksi**. Tarikan otomatis berhenti supaya akun mesin tidak terkunci |
| Scan hari ini belum muncul | Tunggu tarikan berikutnya atau tekan **Muat Data** |
| Nama karyawan tidak muncul | Buka **Karyawan → Impor dari mesin** |
| Banyak status M | Isi kelompok karyawan, atau isi Jadwal Kerja |
| Alpa padahal cuti | Catat di **Sakit · Izin · Cuti** |
| Semua orang tiba-tiba terlambat | Periksa jam di mesin dan jam masuk shift |

Melihat catatan aplikasi:

```bash
docker compose logs --tail 100 api worker
```
