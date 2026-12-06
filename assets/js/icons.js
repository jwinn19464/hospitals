// Inline SVG icons (no icon font, no network).
const svg = (body, { w = 2, fill = "none", cls = "" } = {}) =>
  `<svg${cls ? ` class="${cls}"` : ""} viewBox="0 0 24 24" fill="${fill}" stroke="currentColor" stroke-width="${w}" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">${body}</svg>`;

export const ICONS = {
  ext: svg('<path d="M14 4h6v6M20 4l-9 9M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5"/>'),
  x: svg('<path d="M6 6l12 12M18 6 6 18"/>', { w: 2.2 }),
  arrow: svg('<path d="M12 19V5m0 0-6 6m6-6 6 6"/>', { w: 2.4, cls: "arr" }),
  chevLeft: svg('<path d="m15 6-6 6 6 6"/>'),
  chevRight: svg('<path d="m9 6 6 6-6 6"/>'),
  copy: svg('<rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15V5a1 1 0 0 1 1-1h9"/>'),
  download: svg('<path d="M12 3v12m0 0-4-4m4 4 4-4M4 21h16"/>'),
  pass: svg('<path d="m5 12 5 5 9-10"/>', { w: 3 }),
  amber: svg('<path d="M12 7v6M12 17h.01"/>', { w: 2.6 }),
  fail: svg('<path d="M7 7l10 10M17 7 7 17"/>', { w: 3 }),
  exempt: svg('<path d="M6 12h12"/>', { w: 3 }),
  file: svg('<path d="M14 3H6a1 1 0 0 0-1 1v16a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V8z"/><path d="M14 3v5h5"/>', { w: 1.8 }),
  folder: svg('<path d="M3 6a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>', { w: 0, fill: "currentColor" }),
};
