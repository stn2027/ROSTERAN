/* Satu set ikon garis: grid 24, tebal 1.75, ujung bulat. */
const P = {
  home: 'M4 11l8-7 8 7M6 9.5V20h12V9.5M10 20v-6h4v6',
  check: 'M8 12.5l3 3 5.5-6.5M5 4h14a1 1 0 0 1 1 1v14a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1z',
  chart: 'M4 4v16h16M8 15l3.5-4 3 2.5L20 8',
  list: 'M9 6h11M9 12h11M9 18h11M4.5 6h.01M4.5 12h.01M4.5 18h.01',
  medical: 'M9 3h6v3H9zM9 4.5H7a2 2 0 0 0-2 2V19a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V6.5a2 2 0 0 0-2-2h-2M12 10.5v6M9 13.5h6',
  calendar: 'M8 3v4M16 3v4M4 10h16M5.5 5h13A1.5 1.5 0 0 1 20 6.5v12a1.5 1.5 0 0 1-1.5 1.5h-13A1.5 1.5 0 0 1 4 18.5v-12A1.5 1.5 0 0 1 5.5 5z',
  people: 'M15.5 19v-1a3.5 3.5 0 0 0-3.5-3.5H6.5A3.5 3.5 0 0 0 3 18v1M9.2 11a3.2 3.2 0 1 0 0-6.4 3.2 3.2 0 0 0 0 6.4zM21 19v-1a3.5 3.5 0 0 0-2.6-3.4M15.6 4.8a3.2 3.2 0 0 1 0 6',
  book: 'M5 19a2 2 0 0 1 2-2h12V4H7a2 2 0 0 0-2 2v13zM5 19a2 2 0 0 0 2 2h12v-4M9 8h6M9 11.5h4',
  tag: 'M20 13l-7 7a1.6 1.6 0 0 1-2.3 0L4 13.3V4h9.3l6.7 6.7a1.6 1.6 0 0 1 0 2.3zM8.3 8.3h.01',
  device: 'M7.5 3h9A1.5 1.5 0 0 1 18 4.5v15a1.5 1.5 0 0 1-1.5 1.5h-9A1.5 1.5 0 0 1 6 19.5v-15A1.5 1.5 0 0 1 7.5 3zM9 6.5h6M12 17.5v-3M9.5 16v-1.5a2.5 2.5 0 0 1 5 0V16',
  sliders: 'M4 7h8M16 7h4M4 17h4M12 17h8M14 9.2a2.2 2.2 0 1 0 0-4.4 2.2 2.2 0 0 0 0 4.4zM10 19.2a2.2 2.2 0 1 0 0-4.4 2.2 2.2 0 0 0 0 4.4z',
  shield: 'M12 21s7-3.5 7-9V5.5L12 3 5 5.5V12c0 5.5 7 9 7 9z',
  key: 'M15.5 13a4.5 4.5 0 1 0-4.3-3.2L4 17v3h3l1.5-1.5V16.5h2l1.7-1.7A4.5 4.5 0 0 0 15.5 13zM16.5 7.5h.01',
  history: 'M4 12a8 8 0 1 0 2.6-5.9L4 8.5M4 4v4.5h4.5M12 8v4.3l3 1.7',
  logout: 'M10 20H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h4M15.5 16.5L20 12l-4.5-4.5M20 12H9.5',
  menu: 'M4 7h16M4 12h16M4 17h16',
  close: 'M6 6l12 12M18 6L6 18',
  left: 'M14.5 6L8.5 12l6 6',
  right: 'M9.5 6l6 6-6 6',
  updown: 'M8.5 9.5L12 6l3.5 3.5M8.5 14.5L12 18l3.5-3.5',
  up: 'M7 14l5-5 5 5',
  down: 'M7 10l5 5 5-5',
  pencil: 'M4 20h4L19 9l-4-4L4 16v4zM13 7l4 4',
  download: 'M12 4v11M7.5 11L12 15.5 16.5 11M5 20h14',
  refresh: 'M20 11a8 8 0 0 0-14.5-3.5L4 9M4 4.5V9h4.5M4 13a8 8 0 0 0 14.5 3.5L20 15M20 19.5V15h-4.5',
  plus: 'M12 5v14M5 12h14',
  search: 'M10.5 17a6.5 6.5 0 1 0 0-13 6.5 6.5 0 0 0 0 13zM20 20l-4.8-4.8',
  alert: 'M12 9v4.5M12 17h.01M10.7 4.3L2.9 18a1.5 1.5 0 0 0 1.3 2.2h15.6a1.5 1.5 0 0 0 1.3-2.2L13.3 4.3a1.5 1.5 0 0 0-2.6 0z',
  info: 'M12 11v5.5M12 7.5h.01M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z',
  ok: 'M8 12.3l2.8 2.8L16 9.5M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z',
  inbox: 'M4 13l2.5-8h11L20 13v6H4v-6zM4 13h4.5l1.5 2.5h4l1.5-2.5H20',
}

export default function Icon({ name, size = 18, className = '' }) {
  return (
    <svg viewBox="0 0 24 24" width={size} height={size} fill="none" stroke="currentColor" strokeWidth="1.75"
      strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" className={`icon ${className}`}>
      <path d={P[name]} />
    </svg>
  )
}
