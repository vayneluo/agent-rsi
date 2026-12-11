/* AgentRSI Hero Halftone Cubic-Bezier Dot-Lattice SVG Arc */
(() => {
  const SVG_NS = "http://www.w3.org/2000/svg";

  function cubicPoint(p0, p1, p2, p3, t) {
    const u = 1 - t;
    const tt = t * t;
    const uu = u * u;
    const uuu = uu * u;
    const ttt = tt * t;
    return {
      x: uuu * p0.x + 3 * uu * t * p1.x + 3 * u * tt * p2.x + ttt * p3.x,
      y: uuu * p0.y + 3 * uu * t * p1.y + 3 * u * tt * p2.y + ttt * p3.y,
    };
  }

  function renderDotField(svg) {
    const rect = svg.getBoundingClientRect();
    const width = Math.max(320, Math.round(rect.width));
    const height = Math.max(280, Math.round(rect.height));

    svg.setAttribute("viewBox", `0 0 ${width} ${height}`);
    svg.setAttribute("width", String(width));
    svg.setAttribute("height", String(height));

    // Sweeping bottom-left to top-right cubic Bezier spine
    const p0 = { x: -width * 0.06, y: height * 0.96 };
    const p1 = { x: width * 0.28, y: height * 0.84 };
    const p2 = { x: width * 0.56, y: height * 0.16 };
    const p3 = { x: width * 1.06, y: height * 0.04 };

    const samples = [];
    const steps = 64;
    for (let i = 0; i <= steps; i++) {
      samples.push(cubicPoint(p0, p1, p2, p3, i / steps));
    }

    const spacing = width < 640 ? 18 : 16;
    const bandHalf = Math.min(width, height) * 0.31;
    const maxRadius = width < 640 ? 2.5 : 2.9;

    const frag = document.createDocumentFragment();
    const gPrimary = document.createElementNS(SVG_NS, "g");
    gPrimary.setAttribute("class", "field-dots-primary");
    const gAccent = document.createElementNS(SVG_NS, "g");
    gAccent.setAttribute("class", "field-dots-accent");

    for (let y = spacing * 0.5; y < height; y += spacing) {
      for (let x = spacing * 0.5; x < width; x += spacing) {
        let minDist = Infinity;
        let nearestIdx = 0;
        for (let i = 0; i < samples.length; i++) {
          const dx = x - samples[i].x;
          const dy = y - samples[i].y;
          const d = Math.hypot(dx, dy);
          if (d < minDist) {
            minDist = d;
            nearestIdx = i;
          }
        }
        if (minDist > bandHalf) continue;

        const norm = 1 - minDist / bandHalf;
        const t = nearestIdx / steps;
        // Subtle wave modulation along the ribbon so dots breathe organically
        const wave = 0.82 + 0.18 * Math.sin(t * Math.PI * 3.5 + (x + y) * 0.015);
        const radius = Math.pow(norm, 1.35) * maxRadius * wave;
        if (radius < 0.55) continue;

        const dot = document.createElementNS(SVG_NS, "circle");
        dot.setAttribute("cx", x.toFixed(1));
        dot.setAttribute("cy", y.toFixed(1));
        dot.setAttribute("r", radius.toFixed(2));
        dot.setAttribute("fill-opacity", (0.14 + norm * 0.62).toFixed(2));

        if (norm > 0.52 && t > 0.35 && t < 0.88) {
          gAccent.appendChild(dot);
        } else {
          gPrimary.appendChild(dot);
        }
      }
    }

    frag.append(gPrimary, gAccent);
    svg.replaceChildren(frag);
  }

  document.addEventListener("DOMContentLoaded", () => {
    const svg = document.getElementById("hero-dot-field");
    if (!svg) return;
    let rafId = null;
    const schedule = () => {
      if (rafId) cancelAnimationFrame(rafId);
      rafId = requestAnimationFrame(() => {
        rafId = null;
        renderDotField(svg);
      });
    };
    renderDotField(svg);
    if (typeof ResizeObserver !== "undefined") {
      const ro = new ResizeObserver(schedule);
      ro.observe(svg.parentElement || svg);
    } else {
      window.addEventListener("resize", schedule, { passive: true });
    }
  });
})();
