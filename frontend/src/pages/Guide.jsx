import { Link } from 'react-router-dom'
import { api } from '../api.js'
import { useAuth } from '../App.jsx'
import Icon from '../components/icons.jsx'
import { Loading, useLoad } from '../components/ui.jsx'

function Steps({ items }) {
  return <ol className="guide-steps">{items.map((s, i) => <li key={i}>{s}</li>)}</ol>
}

function Tip({ kind = 'info', children }) {
  return <div className={`alert alert-${kind} guide-tip`}><Icon name={kind === 'warn' ? 'alert' : 'info'} size={18} /><div>{children}</div></div>
}

function Section({ id, n, title, who, children }) {
  return (
    <section id={id} className="card guide-sec">
      <h2>{n && <span className="guide-n">{n}</span>}{title}{who && <span className="guide-who">{who}</span>}</h2>
      {children}
    </section>
  )
}

function ShiftTable() {
  const shifts = useLoad(() => api('/roster/shifts'), [])
  const rows = (shifts.data || []).filter((s) => s.is_active)
  if (!shifts.data) return <Loading rows={3} label="Memuat daftar shift…" />
  if (!rows.length) return <p className="muted">Belum ada shift aktif. Buat dulu di Jadwal Shift → Shift.</p>
  return (
    <div className="table-wrap">
      <table>
        <thead><tr><th>Kode</th><th>Nama</th><th>Jam kerja</th><th className="num">Istirahat</th><th className="num">Kelonggaran telat</th></tr></thead>
        <tbody>
          {rows.map((s) => (
            <tr key={s.id}>
              <td className="mono"><b>{s.code}</b></td>
              <td>{s.name}</td>
              <td className="nowrap">{s.start_time}–{s.end_time}{s.overnight && ' (pulang besoknya)'}</td>
              <td className="num">{s.break_minutes} menit</td>
              <td className="num">{s.late_tolerance} menit</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export default function Guide() {
  const { isSuper } = useAuth()
  const codes = useLoad(() => api('/settings/status-codes'), [])
  const kode = (status) => <b>{codes.data?.items.find((i) => i.status === status)?.code ?? '…'}</b>

  const toc = [
    ['gambaran', 'Gambaran: organisasi Anda di dalam sistem'],
    ['siapkan', 'Siapkan data dulu'],
    ['mesin', '1. Pastikan mesin absen tersambung'],
    ['master', '2. Masukkan struktur organisasi'],
    ['karyawan', '3. Masukkan karyawan'],
    ['shift', '4. Atur jam kerja (shift)'],
    ['libur', '5. Kalender nasional (informasi)'],
    ['jadwal', '6. Isi jadwal kerja tim lapangan'],
    ['sia', '7. Catat sakit, izin, dan cuti'],
    ['cek', '8. Cek hasilnya'],
    ['perubahan', 'Saat organisasi berubah'],
    ['rutin', 'Tugas rutin'],
    ...(isSuper ? [['akun', 'Akun pengguna aplikasi']] : []),
    ['faq', 'Kalau ada masalah'],
  ]

  return (
    <div className="page guide">
      <div className="page-head">
        <div>
          <h1>Panduan Admin</h1>
          <p className="muted">Delapan langkah, dari struktur organisasi sampai jadwal kerja.</p>
        </div>
      </div>

      <div className="guide-layout">
        <nav className="guide-toc card" aria-label="Daftar isi panduan">
          <div className="guide-toc-title">Daftar isi</div>
          <ol>
            {toc.map(([id, label]) => (
              <li key={id}>
                <a href={`#${id}`} onClick={(e) => { e.preventDefault(); document.getElementById(id)?.scrollIntoView({ behavior: 'smooth', block: 'start' }) }}>{label}</a>
              </li>
            ))}
          </ol>
        </nav>

        <div className="guide-body">
          <Section id="gambaran" title="Gambaran: organisasi Anda di dalam sistem">
            <p>Sistem ini menilai kehadiran dengan mencocokkan <b>absen sidik jari</b> dengan <b>jadwal kerja</b> setiap karyawan. Supaya hasilnya benar, sistem perlu tahu bentuk organisasi Anda:</p>
            <div className="table-wrap">
              <table>
                <thead><tr><th>Di organisasi Anda</th><th>Di sistem</th><th>Diatur di menu</th></tr></thead>
                <tbody>
                  <tr><td>Lokasi kerja (kantor, tambang, pelabuhan)</td><td><b>Site</b></td><td>Master Data</td></tr>
                  <tr><td>Bagian/divisi (HRGA, Produksi, Maintenance)</td><td><b>Departemen</b></td><td>Master Data</td></tr>
                  <tr><td>Perusahaan mitra/subkon</td><td><b>Kontraktor</b></td><td>Master Data</td></tr>
                  <tr><td>Pola kerja: kantor atau roster lapangan</td><td><b>Kelompok</b> (Office / Field)</td><td>Master Data</td></tr>
                  <tr><td>Orang</td><td><b>Karyawan</b> (terhubung ke sidik jari lewat PIN mesin)</td><td>Karyawan</td></tr>
                  <tr><td>Jam kerja</td><td><b>Shift</b></td><td>Jadwal Shift → Shift</td></tr>
                  <tr><td>Siapa kerja kapan</td><td><b>Jadwal kerja</b></td><td>Jadwal Shift → Jadwal Kerja</td></tr>
                  <tr><td>Tanggal merah (sebagai informasi)</td><td><b>Kalender</b></td><td>Jadwal Shift → Kalender</td></tr>
                  <tr><td>Sakit, izin, cuti</td><td><b>SIA</b></td><td>Sakit · Izin · Cuti</td></tr>
                </tbody>
              </table>
            </div>
            <p>Ikuti langkah 1 sampai 8 secara berurutan saat pertama kali menyiapkan sistem. Setelah itu, cukup kerjakan tugas rutin.</p>
            <Tip kind="warn">Sistem ini <b>hanya membaca</b> mesin absen. Pendaftaran sidik jari, penghapusan user, dan pengaturan jam mesin tetap dilakukan langsung di mesin oleh petugasnya.</Tip>
          </Section>

          <Section id="siapkan" title="Siapkan data dulu">
            <p>Sebelum mulai, kumpulkan dari HR atau atasan site:</p>
            <ul>
              <li>Daftar <b>site</b>, <b>departemen</b>, dan <b>kontraktor</b> yang dipakai.</li>
              <li>Daftar karyawan: nama, NIK, departemen, site, kontraktor (bila ada).</li>
              <li>Siapa saja yang kerja <b>kantor</b> (jam tetap) dan siapa yang kerja <b>roster</b> lapangan.</li>
              <li>Jam kerja setiap shift dan berapa menit kelonggaran terlambat.</li>
              <li>Jadwal roster tim lapangan untuk bulan ini dan bulan depan (paling mudah dalam Excel).</li>
              <li>Tanggal-tanggal karyawan diliburkan, bila ada.</li>
            </ul>
          </Section>

          <Section id="mesin" n="1" title="Pastikan mesin absen tersambung">
            <Steps items={[
              <>Buka <Link to="/mesin">Mesin Absen</Link>. Status mesin harus <b>Online</b>.</>,
              <>Merek yang didukung: <b>ZKTeco / Solution</b> dan <b>Hikvision</b>. Penambahan mesin dilakukan Superadmin.</>,
              <>Klik nama mesin → <b>Cek koneksi</b> untuk melihat jumlah user dan catatan absen di mesin.</>,
              <>Pastikan <b>jam mesin</b> benar. Jam mesin yang salah membuat jam masuk dan pulang ikut salah. Bila salah, minta petugas mesin membetulkannya langsung di mesin.</>,
            ]} />
            <p>Data absen diambil otomatis beberapa menit sekali. Untuk mengambil saat itu juga, tekan <b>Muat Data</b> di Dashboard.</p>
          </Section>

          <Section id="master" n="2" title="Masukkan struktur organisasi">
            <Steps items={[
              <>Buka <Link to="/master">Master Data</Link>.</>,
              <>Di tab <b>Site</b>, tambahkan setiap lokasi kerja. Isi <b>Kode</b> singkat (misalnya TB) dan <b>Nama</b> lengkap.</>,
              <>Ulangi di tab <b>Departemen</b> dan <b>Kontraktor</b>.</>,
              <>Tab <b>Kelompok</b> sudah berisi <b>Office</b> dan <b>Field</b>. Jangan dihapus atau diganti kodenya, karena jadwal otomatis Office terhubung ke kelompok ini.</>,
            ]} />
            <Tip>Data yang sudah tidak dipakai sebaiknya diubah menjadi <b>Nonaktif</b>, bukan dihapus, supaya laporan lama tetap utuh.</Tip>
          </Section>

          <Section id="karyawan" n="3" title="Masukkan karyawan">
            <p>Setiap orang yang terdaftar di mesin punya nomor <b>PIN</b>. PIN inilah yang menghubungkan sidik jari atau wajah dengan data karyawan. Di mesin Hikvision namanya <b>Employee ID</b>. Orang yang absen di dua mesin harus memakai nomor yang sama di keduanya.</p>
            <Steps items={[
              <>Buka <Link to="/karyawan">Karyawan</Link>, tekan <b>Impor dari mesin</b>. Semua nama yang terdaftar di mesin masuk ke daftar karyawan.</>,
              <>Lengkapi data setiap karyawan: <b>NIK</b>, <b>Departemen</b>, <b>Site</b>, <b>Kontraktor</b>, dan yang paling penting <b>Kelompok</b>.</>,
              <>Untuk banyak karyawan sekaligus: tekan <b>Impor Excel</b> → <b>Unduh template</b>, isi di Excel (kolom PIN, NIK, Nama, Departemen, Site, Kontraktor, Kelompok, Aktif), lalu unggah.</>,
            ]} />
            <div className="table-wrap">
              <table>
                <thead><tr><th>Kelompok</th><th>Untuk siapa</th><th>Jadwalnya</th></tr></thead>
                <tbody>
                  <tr><td><b>Office</b></td><td>Karyawan kantor dengan jam tetap</td><td><b>Otomatis</b> mengikuti jadwal mingguan yang diatur admin (langkah 4), misalnya Senin–Jumat OFC, Sabtu OFS, Minggu OFF. Tanggal merah tetap dihitung kerja.</td></tr>
                  <tr><td><b>Field</b></td><td>Karyawan lapangan dengan sistem roster</td><td><b>Diisi admin</b> setiap bulan di Jadwal Kerja (langkah 6).</td></tr>
                </tbody>
              </table>
            </div>
            <Tip kind="warn">Karyawan tanpa kelompok tidak punya jadwal, sehingga absennya tercatat <b>M</b> (masuk tanpa jadwal) dan tidak bisa dinilai terlambat atau alpa.</Tip>
            <p>Karyawan yang keluar: ubah statusnya menjadi <b>Nonaktif</b>. Jangan dihapus.</p>
          </Section>

          <Section id="shift" n="4" title="Atur jam kerja (shift)">
            <p>Shift yang berlaku saat ini (diambil langsung dari pengaturan):</p>
            <ShiftTable />
            <p>Untuk mengubah atau menambah shift: buka <Link to="/jadwal">Jadwal Shift</Link> → tab <b>Shift</b>, lalu <b>Ubah</b> atau <b>Tambah shift</b>.</p>
            <div className="table-wrap">
              <table>
                <thead><tr><th>Isian</th><th>Artinya</th></tr></thead>
                <tbody>
                  <tr><td className="nowrap">Kode</td><td>Singkatan yang dipakai di jadwal, misalnya D. Pendek dan mudah diingat.</td></tr>
                  <tr><td className="nowrap">Jam masuk / Jam pulang</td><td>Jam kerja. Bila jam pulang lebih kecil dari jam masuk (misalnya 18:00–06:00), sistem tahu pulangnya besok pagi.</td></tr>
                  <tr><td className="nowrap">Istirahat</td><td>Lama istirahat, dipotong dari total jam kerja.</td></tr>
                  <tr><td className="nowrap">Toleransi telat</td><td>Kelonggaran sebelum dianggap terlambat. Contoh: 5 menit berarti absen 08:05 masih tepat waktu.</td></tr>
                  <tr><td className="nowrap">Toleransi pulang cepat</td><td>Kelonggaran sebelum dianggap pulang cepat.</td></tr>
                  <tr><td className="nowrap">Scan diterima sebelum masuk / setelah pulang</td><td>Rentang waktu absen yang masih dihitung untuk shift ini. Biasanya tidak perlu diubah.</td></tr>
                  <tr><td className="nowrap">Wajib scan pulang</td><td>Bila dicentang, karyawan yang tidak absen pulang tercatat {kode('tidak_lengkap')} (tidak lengkap).</td></tr>
                </tbody>
              </table>
            </div>
            <Tip>Perubahan jam shift langsung berlaku ke perhitungan kehadiran, termasuk tanggal-tanggal yang sudah lewat. Bila jam kerja tim lapangan berubah mulai tanggal tertentu, lebih aman <b>buat shift baru</b> dan pakai di Jadwal Kerja mulai tanggal itu. </Tip>
            <p><b>Hari kerja karyawan Office</b> diatur di bagian <b>Jadwal mingguan kelompok Office</b>, di bawah daftar shift. Untuk setiap hari Senin sampai Minggu, pilih shift-nya atau <b>OFF</b>, lalu tekan <b>Simpan</b>. Semua karyawan Office langsung mengikuti jadwal ini.</p>
          </Section>

          <Section id="libur" n="5" title="Kalender nasional (hanya informasi)">
            <Tip kind="warn">Di tambang, tanggal merah, Sabtu, dan Minggu <b>tidak</b> berarti karyawan libur. Sistem tidak meliburkan siapa pun berdasarkan kalender. Masuk atau libur <b>hanya</b> ditentukan oleh Jadwal Kerja.</Tip>
            <p>Kalender di <Link to="/jadwal?tab=kalender">Jadwal Shift → Kalender</Link> membantu Anda melihat tanggal penting saat menyusun jadwal: merah = libur nasional, kuning = cuti bersama, ungu = hari peringatan (misalnya Hari K3 Nasional). Tanggal ini juga ditandai di kepala kolom Jadwal Kerja.</p>
            
            <p>Bila karyawan memang diliburkan pada tanggal tertentu, isi <b>OFF</b> di Jadwal Kerja untuk karyawan dan tanggal itu.</p>
          </Section>

          <Section id="jadwal" n="6" title="Isi jadwal kerja tim lapangan">
            <p>Langkah ini hanya untuk karyawan kelompok <b>Field</b>. Isi sebelum bulan berganti.</p>
            <div className="table-wrap"><table>
              <thead><tr><th>Kode</th><th>Artinya</th></tr></thead>
              <tbody>
                <tr><td className="mono"><b>D, N, …</b></td><td>Masuk kerja dengan shift tersebut (daftar shift ada di langkah 4)</td></tr>
                <tr><td className="mono"><b>OFF</b></td><td>Libur</td></tr>
                <tr><td className="mono"><b>C</b></td><td>Cuti roster: hari off sesuai siklus roster</td></tr>
                <tr><td className="mono"><b>CT</b></td><td>Cuti tahunan</td></tr>
              </tbody>
            </table></div>
            <Steps items={[
              <>Buka <Link to="/jadwal">Jadwal Shift</Link> → tab <b>Jadwal Kerja</b>, pilih bulan. Saring kelompok <b>Field</b> agar hanya tim lapangan yang tampil.</>,
              <>Baris berisi karyawan, kolom berisi tanggal, seperti Excel. Kolom <b>Kelompok</b> menunjukkan apakah orang itu Office atau Field. Tulisan <b>Belum</b> berarti kelompoknya belum diisi di menu Karyawan.</>,
              <>Kepala kolom <b>coral</b> = hari ini, <b>abu-abu</b> = Sabtu, Minggu, atau libur nasional. Ini hanya penanda: hari itu tetap kerja bila jadwalnya diisi shift.</>,
              <>Klik salah satu pilihan di atas tabel: kode shift (misalnya D, N), <b>OFF</b> untuk libur, <b>C</b> untuk cuti roster (hari off sesuai siklus roster), atau <b>CT</b> untuk cuti tahunan.</>,
              <>Tekan dan geser (drag) mouse di tabel untuk mengisi banyak kotak sekaligus.</>,
              <>Pilih <b>Hapus isi</b> untuk mengosongkan kotak. Tekan <b>Simpan</b> bila selesai.</>,
            ]} />
            <Tip>Sudah punya jadwal roster di Excel? Blok kotaknya di Excel → <b>Ctrl+C</b> → klik kotak awal di aplikasi → <b>Ctrl+V</b>. Urutan baris dan kolom harus sama (karyawan × tanggal).</Tip>
            <p>Karyawan Office juga tampil di sini dengan jadwal otomatisnya. Bila satu orang Office perlu jadwal berbeda di hari tertentu (misalnya lembur Minggu), isi kotak tanggal itu. Isian manual selalu mengalahkan jadwal otomatis.</p>
          </Section>

          <Section id="sia" n="7" title="Catat sakit, izin, dan cuti">
            <Steps items={[
              <>Buka <Link to="/sia">Sakit · Izin · Cuti</Link>, tekan <b>Catat SIA</b>.</>,
              <>Pilih karyawan dan jenisnya, isi tanggal <b>Dari</b> dan <b>Sampai</b>, lalu <b>Simpan</b>.</>,
            ]} />
            <p>Hari-hari tersebut tidak lagi dihitung alpa. Catatan bisa dibuat untuk tanggal yang sudah lewat.</p>
          </Section>

          <Section id="cek" n="8" title="Cek hasilnya">
            <p>Buka <Link to="/kehadiran">Kehadiran</Link> atau <Link to="/laporan">Laporan</Link>. Bila pengaturannya sudah benar, sebagian besar karyawan berstatus {kode('hadir')} (hadir). Status yang perlu diperhatikan:</p>
            <div className="table-wrap">
              <table>
                <thead><tr><th>Status</th><th>Biasanya karena</th><th>Yang dilakukan admin</th></tr></thead>
                <tbody>
                  <tr><td className="nowrap">{kode('tanpa_jadwal_masuk')} masuk tanpa jadwal</td><td>Karyawan belum punya kelompok, atau jadwal Field belum diisi</td><td>Isi kelompok di Karyawan, atau isi Jadwal Kerja</td></tr>
                  <tr><td className="nowrap">{kode('alpa')} alpa</td><td>Sakit/izin/cuti belum dicatat, atau jadwalnya salah</td><td>Catat SIA, atau betulkan jadwal</td></tr>
                  <tr><td className="nowrap">{kode('tidak_lengkap')} tidak lengkap</td><td>Karyawan lupa absen masuk atau pulang</td><td>Cek di Log Scan, konfirmasi ke karyawan</td></tr>
                  <tr><td className="nowrap">{kode('terlambat')} terlambat (terlalu banyak)</td><td>Jam masuk atau kelonggaran shift tidak sesuai kenyataan</td><td>Periksa shift di langkah 4</td></tr>
                  <tr><td className="nowrap">{kode('libur_masuk')} masuk di hari libur</td><td>Karyawan memang lembur, atau jadwalnya salah OFF</td><td>Betulkan jadwal bila salah</td></tr>
                </tbody>
              </table>
            </div>
            <h3 className="guide-h3">Rencana dan aktual</h3>
            <p>Jadwal Kerja adalah <b>rencana</b>. Kenyataannya bisa berbeda: tukar shift, dipanggil masuk saat OFF, atau cuti mendadak. Sistem menyimpan keduanya, dan rencana tidak pernah ditimpa.</p>
            <div className="table-wrap"><table>
              <thead><tr><th>Aktual berasal dari</th><th>Artinya</th></tr></thead>
              <tbody>
                <tr><td className="nowrap">Sesuai rencana</td><td>Jam scan cocok dengan rencana. Tidak ada yang perlu dilakukan.</td></tr>
                <tr><td className="nowrap"><span className="src-tag">dari scan</span></td><td>Jam scan jauh lebih cocok dengan shift lain, atau orang itu scan di hari OFF / tanpa rencana. Sistem memakai shift yang paling cocok, lalu menghitung telat dari shift itu.</td></tr>
                <tr><td className="nowrap"><span className="src-tag is-fix">koreksi</span></td><td>Admin menetapkan aktualnya sendiri. Selalu dipakai, mengalahkan deteksi dari scan.</td></tr>
              </tbody>
            </table></div>
            <Steps items={[
              <>Buka <Link to="/kehadiran">Kehadiran</Link> → Harian. Tekan <b>Beda rencana</b> untuk melihat yang tukar shift atau masuk saat libur.</>,
              <>Bila tebakan sistem salah, klik kolom <b>Aktual</b> orang itu, pilih shift atau OFF / C / CT, isi keterangan (misalnya "tukar dengan Budi"), lalu <b>Simpan</b>.</>,
              <>Pilih <b>Ikuti otomatis</b> untuk membatalkan koreksi.</>,
            ]} />
            <Tip>Karyawan yang belum punya rencana tetap dideteksi shift-nya dari jam scan, tapi di Dashboard dihitung <b>Hadir (tanpa jadwal)</b>, tidak dinilai terlambat. Semua koreksi tercatat di Log Aktivitas.</Tip>
          </Section>

          <Section id="perubahan" title="Saat organisasi berubah">
            <div className="table-wrap">
              <table>
                <thead><tr><th>Kejadian</th><th>Yang dilakukan</th></tr></thead>
                <tbody>
                  <tr><td><b>Karyawan baru</b></td><td>Petugas mesin mendaftarkan sidik jarinya di mesin. Setelah itu, di Karyawan tekan <b>Impor dari mesin</b>, lalu lengkapi NIK, departemen, site, dan kelompoknya.</td></tr>
                  <tr><td><b>Karyawan keluar</b></td><td>Ubah statusnya menjadi Nonaktif di Karyawan.</td></tr>
                  <tr><td><b>Pindah dari kantor ke lapangan</b> (atau sebaliknya)</td><td>Ganti Kelompoknya. Bila pindah ke Field, isi jadwalnya di Jadwal Kerja.</td></tr>
                  <tr><td><b>Pindah departemen atau site</b></td><td>Ubah data karyawannya.</td></tr>
                  <tr><td><b>Departemen atau site baru</b></td><td>Tambahkan di Master Data, lalu pasang ke karyawan.</td></tr>
                  <tr><td><b>Jam kerja berubah</b></td><td>Lihat langkah 4. Bila berlaku mulai tanggal tertentu, buat shift baru.</td></tr>
                  <tr><td><b>Ada hari libur bersama</b></td><td>Isi OFF di Jadwal Kerja untuk karyawan dan tanggal yang diliburkan. Kalender tidak meliburkan siapa pun.</td></tr>
                </tbody>
              </table>
            </div>
          </Section>

          <Section id="rutin" title="Tugas rutin">
            <div className="table-wrap">
              <table>
                <thead><tr><th>Kapan</th><th>Yang dikerjakan</th></tr></thead>
                <tbody>
                  <tr><td className="nowrap"><b>Setiap hari</b></td><td>Lihat Dashboard. Catat karyawan yang sakit, izin, atau cuti.</td></tr>
                  <tr><td className="nowrap"><b>Sebelum bulan baru</b></td><td>Isi Jadwal Kerja bulan depan untuk semua karyawan Field.</td></tr>
                  <tr><td className="nowrap"><b>Akhir bulan</b></td><td>Buka Laporan, betulkan yang berstatus {kode('tanpa_jadwal_masuk')}, {kode('alpa')}, dan {kode('tidak_lengkap')}, lalu <b>Export Excel</b>.</td></tr>
                </tbody>
              </table>
            </div>
          </Section>

          {isSuper && (
            <Section id="akun" title="Akun pengguna aplikasi" who="Superadmin">
              <ul>
                <li><Link to="/pengguna">Pengguna</Link>: buat akun untuk HR/admin site. Pilih peran <b>Viewer</b> (hanya melihat) atau <b>Admin</b> (bisa mengatur semua yang ada di panduan ini). Password awal wajib diganti saat pertama masuk.</li>
                <li><b>Masuk sebagai</b> (di menu Pengguna): melihat aplikasi persis seperti pengguna lain untuk membantu mereka, maksimal 2 jam.</li>
                <li><Link to="/pengaturan">Pengaturan</Link>: nilai awal untuk shift baru, seberapa sering data diambil dari mesin, dan kode status kehadiran.</li>
                <li><Link to="/log-aktivitas">Log Aktivitas</Link>: siapa mengubah apa dan kapan.</li>
              </ul>
            </Section>
          )}

          <Section id="faq" title="Kalau ada masalah">
            {[
              ['Nama karyawan tidak muncul', 'Sidik jarinya belum didaftarkan di mesin, atau belum diimpor. Tekan Impor dari mesin di menu Karyawan.'],
              ['Absen hari ini belum masuk', 'Tunggu beberapa menit atau tekan Muat Data di Dashboard. Bila mesin Offline, hubungi petugas jaringan/mesin.'],
              ['Login ke mesin Hikvision ditolak', 'Password mesin berubah atau akunnya terkunci. Superadmin memperbarui password di Mesin Absen → Ubah, lalu tekan Cek koneksi.'],
              ['Jadwal Office tidak muncul untuk seseorang', 'Pastikan Kelompok karyawan itu Office dan statusnya Aktif.'],
              ['Jadwal yang saya isi hilang', 'Jadwal belum disimpan. Kotak yang berubah harus disimpan dengan tombol Simpan sebelum pindah halaman.'],
              ['Semua orang tiba-tiba terlambat', 'Periksa jam di mesin absen dan jam masuk shift di Jadwal Shift → Shift.'],
            ].map(([q, a]) => (
              <details key={q} className="guide-faq">
                <summary>{q}</summary>
                <p>{a}</p>
              </details>
            ))}
          </Section>
        </div>
      </div>
    </div>
  )
}
