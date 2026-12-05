// Draws the line work of a README diagram from the laid-out boxes: 1px connectors that
// start at a hollow port and end in an arrow, labels as boxed tags that break the line,
// filled dots at junctions, and a frame with square handles and dashed zone dividers.
// A page defines edges(); shot.js waits for body[data-ready].
const NS = 'http://www.w3.org/2000/svg';
const canvas = document.querySelector('.canvas');
let svg;
function at(sel) {
  const c = canvas.getBoundingClientRect();
  const r = (typeof sel === 'string' ? document.querySelector(sel) : sel).getBoundingClientRect();
  return { l: r.left - c.left, r: r.right - c.left, t: r.top - c.top, b: r.bottom - c.top,
           cx: (r.left + r.right) / 2 - c.left, cy: (r.top + r.bottom) / 2 - c.top };
}
function el(tag, attrs) {
  const e = document.createElementNS(NS, tag);
  for (const k in attrs) e.setAttribute(k, attrs[k]);
  svg.appendChild(e);
  return e;
}
function line(d, cls = 'n', arrow = true) {
  el('path', arrow ? { d, class: cls, 'marker-end': 'url(#ar)' } : { d, class: cls });
}
function port(x, y) { el('circle', { cx: x, cy: y, r: 3.5, class: 'port' }); }
function dot(x, y) { el('circle', { cx: x, cy: y, r: 2.5, class: 'dot' }); }
function square(x, y) { el('rect', { x: x - 3.5, y: y - 3.5, width: 7, height: 7, class: 'handle' }); }
function text(x, y, html, anchor = 'middle', cls = 'el') {
  const t = el('text', { x, y, 'text-anchor': anchor, class: cls });
  t.innerHTML = html;
  return t;
}
// A label in a 1px box centred on (x, y). Returns the half width of the box.
function tag(x, y, html) {
  const t = text(x, y + 4.5, html);
  const b = t.getBBox();
  el('rect', { x: b.x - 8, y: b.y - 4, width: b.width + 16, height: b.height + 8, class: 'handle' });
  return (b.width + 16) / 2;
}
// A horizontal connector from x1 to x2: a port at x1, an arrow at x2, an optional tag
// in the middle and dots where it crosses a zone divider.
function hconn(x1, x2, y, { label, cls = 'n', cross = [] } = {}) {
  const dir = Math.sign(x2 - x1);
  port(x1 + dir * 4, y);
  const s = x1 + dir * 7.5;
  cross.forEach(x => dot(x, y));
  if (!label) return line(`M${s} ${y} H${x2}`, cls);
  const mid = (s + x2) / 2, w = tag(mid, y, label);
  line(`M${s} ${y} H${mid - dir * w}`, cls, false);
  line(`M${mid + dir * w} ${y} H${x2}`, cls);
}
// The frame around the canvas, with handles at the corners and at each divider.
function frame(dividers = []) {
  const W = canvas.offsetWidth - 1, H = canvas.offsetHeight - 1, xs = [0.5, ...dividers, W];
  xs.forEach(x => { square(x, 0.5); square(x, H); });
  for (let i = 0; i < xs.length - 1; i++) {
    line(`M${xs[i] + 3.5} 0.5 H${xs[i + 1] - 3.5} M${xs[i] + 3.5} ${H} H${xs[i + 1] - 3.5}`, 'frame', false);
  }
  line(`M0.5 4 V${H - 3.5} M${W} 4 V${H - 3.5}`, 'frame', false);
  dividers.forEach(x => line(`M${x} 4 V${H - 3.5}`, 'frame dash', false));
}
document.fonts.ready.then(() => {
  svg = document.createElementNS(NS, 'svg');
  svg.setAttribute('class', 'edges');
  svg.setAttribute('aria-hidden', 'true');
  svg.setAttribute('width', canvas.offsetWidth);
  svg.setAttribute('height', canvas.offsetHeight);
  svg.innerHTML = '<defs><marker id="ar" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" ' +
    'markerHeight="8" orient="auto"><path d="M0 1 L10 5 L0 9 z" fill="context-stroke"/></marker></defs>';
  canvas.prepend(svg);
  if (window.edges) window.edges();
  document.body.dataset.ready = '1';
});
