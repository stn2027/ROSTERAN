export const ROLES = [
  { value: 'superadmin', label: 'Superadmin', hint: 'Semua akses: pengguna, pengaturan, Log Aktivitas, konfigurasi mesin, data jari' },
  { value: 'admin', label: 'Admin', hint: 'Kelola karyawan, jadwal, SIA, master data, tarik log' },
  { value: 'viewer', label: 'Viewer', hint: 'Hanya melihat' },
]
export const roleLabel = (r) => ROLES.find((x) => x.value === r)?.label || r
