/* Halftone arc — a dot lattice whose density and colour follow one explicit
   cubic Bézier. Plain SVG geometry only (no masks, filters or blend modes),
   so it renders in browsers and in DOM snapshot pipelines alike.

   The viewBox takes the host's aspect ratio, which keeps every dot perfectly
   round without any stretching. */

(function () {
  'use strict';

  const NS = 'http://www.w3.org/2000/svg';

  function el(name, attrs) {
    const n = document.createElementNS(NS, name);
    if (attrs) for (const k in attrs) n.setAttribute(k, attrs[k]);
    return n;
  }

  const rnd = i => {
    const x = Math.sin(i * 127.1 + 311.7) * 43758.5453;
    return x - Math.floor(x);
  };

  const bez = (t, a, b, c, d) => {
    const m = 1 - t;
    return m * m * m * a + 3 * m * m * t * b + 3 * m * t * t * c + t * t * t * d;
  };

  const GROUPS = ['b0', 'b1', 'b2', 'a0', 'a1'];

  class Field {
    constructor(host, opts = {}) {
      this.host = host;
      this.o = Object.assign({
        cols: 100,
        // the arc: bottom-left → top-right, like the reference site
        curve: [[-0.16, 0.98], [0.34, 1.04], [0.66, 0.4], [1.1, -0.12]],
        band: 0.09,
        reach: 0.4,
      }, opts);

      this.svg = el('svg', {
        class: 'field-svg',
        'aria-hidden': 'true',
        viewBox: '0 0 1000 600',
        preserveAspectRatio: 'none',
      });
      host.appendChild(this.svg);
      this.build();

      const reflow = () => { clearTimeout(this._t); this._t = setTimeout(() => this.build(), 180); };
      window.addEventListener('resize', reflow);
      if (window.ResizeObserver) {
        let lw = 0, lh = 0;
        new ResizeObserver(en => {
          const r = en[0].contentRect;
          if (Math.abs(r.width - lw) > 6 || Math.abs(r.height - lh) > 6) {
            lw = r.width; lh = r.height; reflow();
          }
        }).observe(host);
      }
    }

    build() {
      const host = this.host;
      const rect = host.getBoundingClientRect();
      const w = rect.width || host.clientWidth || window.innerWidth || 1200;
      const h = rect.height || host.clientHeight || Math.max(360, Math.round(w * 0.6));

      const W = 1000;
      const H = Math.max(220, Math.min(1800, Math.round(W * (h / w))));
      this.svg.setAttribute('viewBox', `0 0 ${W} ${H}`);
      this.svg.innerHTML = '';

      const o = this.o;
      const [p0, p1, p2, p3] = o.curve;
      const N = 40;
      const pts = [];
      for (let i = 0; i <= N; i++) {
        const t = i / N;
        pts.push([bez(t, p0[0], p1[0], p2[0], p3[0]) * W, bez(t, p0[1], p1[1], p2[1], p3[1]) * H]);
      }

      const bandPx = o.band * W;
      const reachPx = o.reach * W;

      const g = el('g');
      this.svg.appendChild(g);

      // ribbon: stacked translucent strokes riding the same curve
      const d = pts.map((p, i) => (i ? 'L' : 'M') + p[0].toFixed(1) + ' ' + p[1].toFixed(1)).join(' ');
      [[0.26, 0.013], [0.13, 0.018], [0.05, 0.028]].forEach(([wd, op]) => {
        g.appendChild(el('path', {
          d, fill: 'none', stroke: 'var(--accent)',
          'stroke-width': (W * wd).toFixed(0), opacity: op.toFixed(3),
          'stroke-linecap': 'round',
        }));
      });
      g.appendChild(el('path', {
        d, fill: 'none', stroke: 'var(--accent-2)', 'stroke-width': (W * 0.0022).toFixed(2),
        opacity: '0.5', 'stroke-linecap': 'round',
      }));

      const cols = o.cols;
      const step = W / cols;
      const rows = Math.ceil(H / step);
      const bins = {};
      GROUPS.forEach(k => { bins[k] = []; });

      let i = 0;
      for (let ry = 0; ry < rows; ry++) {
        for (let cx = 0; cx < cols; cx++) {
          i++;
          const x = (cx + 0.5 + (rnd(i) - 0.5) * 0.8) * step;
          const y = (ry + 0.5 + (rnd(i + 7.13) - 0.5) * 0.8) * step;

          let best = 1e9, at = 0;
          for (let k = 0; k < pts.length; k++) {
            const dx = x - pts[k][0], dy = y - pts[k][1];
            const dd = dx * dx + dy * dy;
            if (dd < best) { best = dd; at = k; }
          }
          const dist = Math.sqrt(best);
          const near = Math.exp(-Math.pow(dist / bandPx, 2));
          const spread = Math.exp(-Math.pow(dist / reachPx, 2));

          const j = rnd(i * 3.17);
          if (j > 0.012 + spread * 0.988) continue;

          const a = Math.min(1, (0.24 + near * 0.9) * (0.6 + j * 0.5));
          const rad = (0.4 + a * 0.8) * (step / 10);

          let key;
          if (near > 0.58) key = at / N > 0.5 ? 'a1' : 'a0';
          else if (a > 0.48) key = 'b2';
          else if (a > 0.26) key = 'b1';
          else key = 'b0';

          bins[key].push([x, y, rad]);
        }
      }

      GROUPS.forEach(k => {
        const arr = bins[k];
        if (!arr.length) return;
        const grp = el('g', { class: 'f' + k });
        for (let n = 0; n < arr.length; n++) {
          const p = arr[n];
          grp.appendChild(el('circle', { cx: p[0].toFixed(1), cy: p[1].toFixed(1), r: p[2].toFixed(2) }));
        }
        g.appendChild(grp);
      });
    }
  }

  window.Field = Field;
})();
