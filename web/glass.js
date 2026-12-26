/* Draws the glass of the clock, to scale after a photo with all segments on. Used by the installation page. */
const GLASS = (() => {
  const ON = 'var(--ink)', digit = (x, y, w, h, t, skew = 0) => {        // seven segments a-g as polygons
    const m = y + h / 2, k = t / 2, r = x + w, b = y + h, j = 1.6, p = (...q) => q.map(([u, v]) => `${(u - (v - y) * skew).toFixed(1)},${v.toFixed(1)}`).join(' ');
    return {
      a: p([x + j, y], [r - j, y], [r - t, y + t], [x + t, y + t]), d: p([x + j, b], [r - j, b], [r - t, b - t], [x + t, b - t]),
      f: p([x, y + j], [x + t, y + t + j], [x + t, m - k - j], [x + k, m - j], [x, m - k - j]), b: p([r, y + j], [r - t, y + t + j], [r - t, m - k - j], [r - k, m - j], [r, m - k - j]),
      e: p([x, b - j], [x + t, b - t - j], [x + t, m + k + j], [x + k, m + j], [x, m + k + j]), c: p([r, b - j], [r - t, b - t - j], [r - t, m + k + j], [r - k, m + j], [r, m + k + j]),
      g: p([x + k + j, m], [x + t + j, m - k], [r - t - j, m - k], [r - k - j, m], [r - t - j, m + k], [x + t + j, m + k]) };
  };
  const big = x => digit(x, 167, 208, 365, 34), small = (x, w = 51) => digit(x, 576, w, 84, 9);
  const CELLS = { h1: big(150), h2: big(445), m1: big(838), m2: big(1148), s: digit(1397, 470, 46, 70, 8), l1: small(190), l2: small(249), l3: small(308), c1: small(543), c2: small(603), t1: small(861), t2: small(921), t3: small(1001) };
  const SHAPES = { ' ': '', 0: 'abcdef', 1: 'bc', 2: 'abdeg', 3: 'abcdg', 4: 'bcfg', 5: 'acdfg', 6: 'acdefg', 7: 'abc', 8: 'abcdefg', 9: 'abcdfg', S: 'acdfg', U: 'bcdef', n: 'ceg', M: 'abcef', o: 'cdeg', t: 'defg', E: 'adefg', h: 'cefg', F: 'aefg', r: 'eg', i: 'c', A: 'abcefg' };
  const LEFT = ['SUn', 'MMo', 'tUE', 'UUE', 'thU', 'Fri', 'SAt'], MIDDLE = ['SU', 'Mo', 'tU', 'UE', 'th', 'Fr', 'SA'];

  /** The same rules as show_date() in date.c. layout: 0, 1, 2, or -1 for the original with humidity */
  function fields(date, layout) {
    const D = date.getDate(), M = date.getMonth() + 1, W = date.getDay(), two = n => String(n).padStart(2, ' ');
    const time = String(date.getHours()).padStart(2, '0') + String(date.getMinutes()).padStart(2, '0');
    if (layout === 0) return { time, left: ' ' + LEFT[W], middle: two(D), small: ' ' };
    if (layout === 1) return { time, left: two(M) + two(D), middle: MIDDLE[W], small: ' ' };
    if (layout === 2) return { time, left: '  ' + two(D), middle: two(M), small: String(W || 7) };
    return { time, left: '    ', middle: '64', small: ' ', percent: true };
  }
  function svg(f, title = '') {
    const out = [], cell = (name, ch) => { for (const s of SHAPES[ch]) out.push(`<polygon points="${CELLS[name][s]}"/>`); };
    const one = (x) => out.push(`<polygon points="${x},580 ${x + 7},588 ${x + 7},612 ${x},616"/><polygon points="${x},620 ${x + 7},624 ${x + 7},648 ${x},656"/>`);
    ['h1', 'h2', 'm1', 'm2'].forEach((c, i) => cell(c, f.time[i]));
    out.push('<rect x="733" y="281" width="23" height="23" rx="5"/><rect x="733" y="398" width="23" height="23" rx="5"/>');
    if (f.left[0] === '1') one(173);
    cell('l1', f.left[1]); cell('l2', f.left[2]); cell('l3', f.left[3]); cell('c1', f.middle[0]); cell('c2', f.middle[1]); cell('s', f.small);
    cell('t1', '2'); cell('t2', '1'); cell('t3', '4'); out.push('<rect x="982" y="651" width="10" height="10" rx="3"/>');
    if (f.percent) out.push('<text x="662" y="660" font-size="30">%</text>');
    out.push('<text x="1058" y="664" font-size="30">°C</text>');
    out.push('<g fill="none" stroke="var(--ink)" stroke-width="8" stroke-linecap="round"><path d="M1156 586q-20 40 0 80M1346 586q20 40 0 80M1187 612l18-16 20 16M1278 612l18-16 20 16M1226 657h50"/></g>');
    return `<svg viewBox="0 0 1600 832" role="img" aria-label="${title}"><rect class="case" x="3" y="3" width="1594" height="826" rx="70"/><rect class="glass" x="36" y="136" width="1516" height="554" rx="12"/><g fill="${ON}">${out.join('')}</g></svg>`;
  }
  return { fields, svg, LEFT, MIDDLE };
})();
if (typeof module !== 'undefined') module.exports = GLASS;
