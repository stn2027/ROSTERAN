const NAVY = '#0B1F3A'

const lum = (hex) => {
  const n = parseInt(hex.slice(1), 16)
  const ch = [n >> 16, (n >> 8) & 255, n & 255].map((v) => {
    const s = v / 255
    return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4
  })
  return 0.2126 * ch[0] + 0.7152 * ch[1] + 0.0722 * ch[2]
}

/** Warna tulisan (navy / putih) dengan kontras tertinggi di atas warna shift pilihan admin. */
export function inkOn(hex) {
  if (!/^#[0-9a-f]{6}$/i.test(hex || '')) return undefined
  const l = lum(hex)
  return 1.05 / (l + 0.05) >= (l + 0.05) / (lum(NAVY) + 0.05) ? '#FFFFFF' : NAVY
}
