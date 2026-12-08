/**
 * Living miniature weather & season dioramas inside the 14 stationary hero letter cells
 * (`STANDUP` / `WRAPPED` on src/pages/[...locale]/wrapped.astro).
 *
 * The outer grid cell (`overflow: hidden`) never moves or scales, so the 1.5px Swiss hairline grid
 * stays razor-sharp and unbroken. On hover (or tap burst), the letter turns cleanly in 3D inside
 * its box while a bespoke GSAP-choreographed atmosphere plays strictly within the cell bounds.
 */
import gsap from 'gsap';

const SVG_NS = 'http://www.w3.org/2000/svg';
const SETTLE = 'expo.out';
const SNAP = 'power3.out';

interface CellSpec {
  id: string;
  tag: string;
  bg: string;
  ink: string;
  tagColor?: string;
  turnAxis: 'y' | 'x';
  leanX?: number;
  build: (svg: SVGSVGElement, fx: HTMLElement, glyph: HTMLElement) => gsap.core.Timeline;
}

function el<K extends keyof SVGElementTagNameMap>(
  tag: K,
  attrs: Record<string, string | number>,
  parent: Element,
): SVGElementTagNameMap[K] {
  const node = document.createElementNS(SVG_NS, tag);
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, String(v));
  parent.appendChild(node);
  return node;
}

const SPECS: CellSpec[] = [
  // Row 1: S T A N D U P (a day & its sky / weather)
  {
    id: 'sun',
    tag: 'SUN',
    bg: 'linear-gradient(160deg, #c9580e 0%, #e7961e 100%)',
    ink: '#fffdf5',
    tagColor: 'rgba(255, 252, 240, 0.85)',
    turnAxis: 'y',
    build(svg) {
      const g = el('g', { opacity: 0.9 }, svg);
      const halo = el('circle', { cx: 50, cy: 65, r: 30, fill: 'rgba(255, 236, 168, 0.24)' }, g);
      const rays = el('g', { transform: 'translate(50 65)' }, g);
      for (let i = 0; i < 12; i++) {
        const a = (i * Math.PI) / 6;
        el(
          'line',
          {
            x1: (Math.cos(a) * 20).toFixed(1),
            y1: (Math.sin(a) * 20).toFixed(1),
            x2: (Math.cos(a) * 58).toFixed(1),
            y2: (Math.sin(a) * 58).toFixed(1),
            stroke: 'rgba(255, 245, 200, 0.42)',
            'stroke-width': i % 2 === 0 ? 2.2 : 1.1,
            'stroke-linecap': 'round',
          },
          rays,
        );
      }
      el('circle', { cx: 50, cy: 65, r: 16, fill: '#ffe58f', opacity: 0.9 }, g);
      const tl = gsap.timeline({ paused: true });
      tl.to(rays, { rotation: 360, duration: 14, ease: 'none', repeat: -1, svgOrigin: '50 65' }, 0);
      tl.to(
        halo,
        { attr: { r: 42 }, opacity: 0.1, duration: 1.8, ease: 'sine.inOut', repeat: -1, yoyo: true },
        0,
      );
      return tl;
    },
  },
  {
    id: 'storm',
    tag: 'STORM',
    bg: 'linear-gradient(170deg, #0b1326 0%, #1c2e52 100%)',
    ink: '#f0f6ff',
    tagColor: 'rgba(205, 224, 255, 0.8)',
    turnAxis: 'x',
    build(svg, fx, glyph) {
      const flash = document.createElement('span');
      flash.className = 'wr-fx-flash';
      fx.appendChild(flash);

      const rain: SVGLineElement[] = [];
      for (let i = 0; i < 12; i++) {
        const x = 10 + i * 9;
        rain.push(
          el(
            'line',
            {
              x1: x,
              y1: -16,
              x2: x - 9,
              y2: 4,
              stroke: 'rgba(180, 212, 255, 0.45)',
              'stroke-width': 1.1,
              'stroke-linecap': 'round',
            },
            svg,
          ),
        );
      }
      const bolt = el(
        'polyline',
        {
          points: '62,4 44,54 57,54 38,118 68,46 54,46 70,4',
          fill: '#fef08a',
          opacity: 0,
        },
        svg,
      );

      const tl = gsap.timeline({ paused: true });
      rain.forEach((drop, i) => {
        tl.fromTo(
          drop,
          { x: 14, y: -22, opacity: 0.7 },
          {
            x: -24,
            y: 148,
            opacity: 0.15,
            duration: 0.52 + (i % 3) * 0.1,
            ease: 'none',
            repeat: -1,
            delay: (i * 0.08) % 0.55,
          },
          0,
        );
      });
      const strike = gsap
        .timeline({ repeat: -1, repeatDelay: 1.35 })
        .set(bolt, { opacity: 0.95 })
        .set(flash, { opacity: 0.36 })
        .to(glyph, { x: 2.5, duration: 0.04 })
        .to(glyph, { x: -2, duration: 0.04 })
        .to(glyph, { x: 0, duration: 0.05 })
        .to([bolt, flash], { opacity: 0, duration: 0.18, ease: 'power2.out' }, 0.08)
        .set(bolt, { opacity: 0.75 }, 0.28)
        .set(flash, { opacity: 0.18 }, 0.28)
        .to([bolt, flash], { opacity: 0, duration: 0.28, ease: 'power2.out' }, 0.34);
      tl.add(strike, 0.12);
      return tl;
    },
  },
  {
    id: 'aurora',
    tag: 'AURORA',
    bg: 'linear-gradient(175deg, #061320 0%, #0e243a 100%)',
    ink: '#f2fff9',
    tagColor: 'rgba(130, 245, 205, 0.85)',
    turnAxis: 'y',
    build(svg) {
      const defs = el('defs', {}, svg);
      const flt = el(
        'filter',
        { id: 'wr-aurora-blur', x: '-30%', y: '-30%', width: '160%', height: '160%' },
        defs,
      );
      el('feGaussianBlur', { stdDeviation: 7 }, flt);

      const ribbons = [
        { d: 'M-10,36 Q28,12 58,42 T116,32 L116,84 Q70,66 36,88 T-10,74 Z', fill: '#2ef2a4', op: 0.56 },
        { d: 'M-10,62 Q34,38 66,68 T116,56 L116,104 Q66,92 28,110 T-10,96 Z', fill: '#38bdf8', op: 0.48 },
        { d: 'M-10,20 Q42,46 74,24 T116,42 L116,70 Q70,54 32,68 T-10,48 Z', fill: '#a855f7', op: 0.42 },
      ].map((r) => el('path', { d: r.d, fill: r.fill, opacity: r.op, filter: 'url(#wr-aurora-blur)' }, svg));

      const tl = gsap.timeline({ paused: true });
      ribbons.forEach((ribbon, i) => {
        tl.to(
          ribbon,
          {
            y: i % 2 === 0 ? -14 : 14,
            x: i === 1 ? -10 : 10,
            scaleY: 1.18,
            duration: 2.1 + i * 0.45,
            ease: 'sine.inOut',
            repeat: -1,
            yoyo: true,
            transformOrigin: '50% 50%',
          },
          0,
        );
      });
      return tl;
    },
  },
  {
    id: 'night',
    tag: 'NIGHT',
    bg: 'linear-gradient(165deg, #070b1a 0%, #162044 100%)',
    ink: '#f6f8ff',
    tagColor: 'rgba(196, 212, 255, 0.8)',
    turnAxis: 'x',
    build(svg) {
      const stars: SVGElement[] = [];
      const coords = [
        [18, 22, 2.6],
        [78, 18, 2.2],
        [34, 48, 1.8],
        [84, 52, 2.8],
        [22, 92, 2.1],
        [66, 98, 2.4],
        [48, 16, 1.5],
        [14, 64, 1.5],
        [74, 76, 1.7],
      ];
      coords.forEach(([x, y, r]) => {
        stars.push(
          el(
            'path',
            {
              d: `M${x},${y - r * 1.8} L${x + r * 0.45},${y - r * 0.45} L${x + r * 1.8},${y} L${x + r * 0.45},${y + r * 0.45} L${x},${y + r * 1.8} L${x - r * 0.45},${y + r * 0.45} L${x - r * 1.8},${y} L${x - r * 0.45},${y - r * 0.45} Z`,
              fill: '#ffffff',
              opacity: 0.75,
            },
            svg,
          ),
        );
      });
      const comet1 = el(
        'line',
        {
          x1: 92,
          y1: 14,
          x2: 112,
          y2: -2,
          stroke: '#fff7d6',
          'stroke-width': 2,
          'stroke-linecap': 'round',
          opacity: 0,
        },
        svg,
      );
      const comet2 = el(
        'line',
        {
          x1: 68,
          y1: 42,
          x2: 86,
          y2: 28,
          stroke: '#cfe3ff',
          'stroke-width': 1.5,
          'stroke-linecap': 'round',
          opacity: 0,
        },
        svg,
      );

      const tl = gsap.timeline({ paused: true });
      stars.forEach((s, i) => {
        tl.to(
          s,
          {
            opacity: 0.18,
            scale: 0.55,
            duration: 0.9 + (i % 4) * 0.35,
            ease: 'sine.inOut',
            repeat: -1,
            yoyo: true,
            transformOrigin: '50% 50%',
            delay: i * 0.14,
          },
          0,
        );
      });
      tl.fromTo(
        comet1,
        { x: 18, y: -14, opacity: 0 },
        { x: -110, y: 88, opacity: 1, duration: 0.72, ease: 'power1.in', repeat: -1, repeatDelay: 1.2 },
        0.15,
      );
      tl.fromTo(
        comet2,
        { x: 24, y: -18, opacity: 0 },
        { x: -96, y: 76, opacity: 0.85, duration: 0.62, ease: 'power1.in', repeat: -1, repeatDelay: 1.7 },
        0.95,
      );
      return tl;
    },
  },
  {
    id: 'rain',
    tag: 'RAIN',
    bg: 'linear-gradient(170deg, #132539 0%, #2a4f70 100%)',
    ink: '#f2f8ff',
    tagColor: 'rgba(186, 224, 255, 0.82)',
    turnAxis: 'y',
    build(svg) {
      const drops: SVGLineElement[] = [];
      for (let i = 0; i < 14; i++) {
        const x = 4 + i * 7.6;
        drops.push(
          el(
            'line',
            {
              x1: x,
              y1: -18,
              x2: x - 6,
              y2: 2,
              stroke: i % 3 === 0 ? 'rgba(225, 244, 255, 0.68)' : 'rgba(170, 214, 255, 0.4)',
              'stroke-width': i % 3 === 0 ? 1.4 : 0.95,
              'stroke-linecap': 'round',
            },
            svg,
          ),
        );
      }
      const ripples = [26, 54, 80].map((cx) =>
        el(
          'ellipse',
          {
            cx,
            cy: 118,
            rx: 2,
            ry: 0.8,
            fill: 'none',
            stroke: 'rgba(210, 236, 255, 0.65)',
            'stroke-width': 1,
          },
          svg,
        ),
      );
      const tl = gsap.timeline({ paused: true });
      drops.forEach((d, i) => {
        tl.fromTo(
          d,
          { x: 10, y: -16, opacity: 0.85 },
          {
            x: -18,
            y: 146,
            opacity: 0.18,
            duration: 0.72 + (i % 4) * 0.14,
            ease: 'none',
            repeat: -1,
            delay: (i * 0.09) % 0.8,
          },
          0,
        );
      });
      ripples.forEach((r, i) => {
        tl.fromTo(
          r,
          { attr: { rx: 2, ry: 0.8 }, opacity: 0.75 },
          {
            attr: { rx: 16, ry: 4.2 },
            opacity: 0,
            duration: 0.95,
            ease: 'power1.out',
            repeat: -1,
            delay: i * 0.34,
          },
          0,
        );
      });
      return tl;
    },
  },
  {
    id: 'wind',
    tag: 'WIND',
    bg: 'linear-gradient(155deg, #16549a 0%, #5caae8 100%)',
    ink: '#ffffff',
    tagColor: 'rgba(235, 248, 255, 0.86)',
    turnAxis: 'x',
    leanX: -9,
    build(svg) {
      const streams = [
        'M-25,28 C12,28 24,18 52,22 C76,26 88,18 125,20',
        'M-25,62 C18,62 34,50 64,56 C90,60 100,52 125,54',
        'M-25,96 C14,96 32,84 62,90 C88,94 98,86 125,88',
        'M-25,44 C20,44 38,36 74,40 C98,42 108,36 125,38',
      ].map((d, i) =>
        el(
          'path',
          {
            d,
            fill: 'none',
            stroke: i % 2 === 0 ? 'rgba(255,255,255,0.68)' : 'rgba(218,242,255,0.42)',
            'stroke-width': i % 2 === 0 ? 1.8 : 1.1,
            'stroke-linecap': 'round',
            'stroke-dasharray': '36 130',
            'stroke-dashoffset': 166,
          },
          svg,
        ),
      );
      const clouds = [
        { x: -30, y: 16, w: 34, h: 7 },
        { x: -40, y: 102, w: 42, h: 8 },
      ].map((c) =>
        el(
          'rect',
          { x: c.x, y: c.y, width: c.w, height: c.h, rx: 4, fill: 'rgba(255, 255, 255, 0.24)' },
          svg,
        ),
      );
      const tl = gsap.timeline({ paused: true });
      streams.forEach((s, i) => {
        tl.to(
          s,
          {
            attr: { 'stroke-dashoffset': -166 },
            duration: 0.95 + i * 0.18,
            ease: 'none',
            repeat: -1,
            delay: i * 0.16,
          },
          0,
        );
      });
      clouds.forEach((c, i) => {
        tl.to(
          c,
          {
            x: 155,
            duration: 2.2 + i * 0.7,
            ease: 'none',
            repeat: -1,
            delay: i * 0.8,
          },
          0,
        );
      });
      return tl;
    },
  },
  {
    id: 'prism',
    tag: 'PRISM',
    bg: 'linear-gradient(165deg, #10121d 0%, #1d2236 100%)',
    ink: '#ffffff',
    tagColor: 'rgba(255, 255, 255, 0.8)',
    turnAxis: 'y',
    build(svg) {
      const colors = ['#ff6b6b', '#ffd166', '#4ade80', '#38bdf8', '#a78bfa'];
      const beam = el(
        'line',
        { x1: -10, y1: 72, x2: 44, y2: 58, stroke: 'rgba(255,255,255,0.85)', 'stroke-width': 2.2 },
        svg,
      );
      const fan = el('g', { opacity: 0.75 }, svg);
      const rays = colors.map((fill, i) =>
        el(
          'polygon',
          {
            points: `42,58 118,${12 + i * 22} 118,${28 + i * 22}`,
            fill,
            opacity: 0.62,
          },
          fan,
        ),
      );
      const tl = gsap.timeline({ paused: true });
      tl.fromTo(
        beam,
        { opacity: 0.45 },
        { opacity: 1, duration: 1.1, ease: 'sine.inOut', repeat: -1, yoyo: true },
        0,
      );
      rays.forEach((ray, i) => {
        tl.to(
          ray,
          {
            opacity: 0.95,
            y: (i - 2) * 3.5,
            duration: 1.25 + i * 0.12,
            ease: 'sine.inOut',
            repeat: -1,
            yoyo: true,
          },
          0,
        );
      });
      return tl;
    },
  },

  // Row 2: W R A P P E D (a year of seasons & agent craft)
  {
    id: 'snow',
    tag: 'SNOW',
    bg: 'linear-gradient(170deg, #163056 0%, #3b6ca8 100%)',
    ink: '#ffffff',
    tagColor: 'rgba(225, 240, 255, 0.86)',
    turnAxis: 'x',
    build(svg) {
      el('rect', { x: 0, y: 112, width: 100, height: 24, fill: 'rgba(235, 246, 255, 0.22)' }, svg);
      const flakes: SVGElement[] = [];
      for (let i = 0; i < 18; i++) {
        const cx = 6 + ((i * 17) % 88);
        if (i % 4 === 0) {
          const g = el('g', { transform: `translate(${cx} -10)`, opacity: 0.9 }, svg);
          for (let k = 0; k < 3; k++) {
            const a = (k * Math.PI) / 3;
            const dx = (Math.cos(a) * 4.2).toFixed(1);
            const dy = (Math.sin(a) * 4.2).toFixed(1);
            el(
              'line',
              {
                x1: `-${dx}`,
                y1: `-${dy}`,
                x2: dx,
                y2: dy,
                stroke: '#ffffff',
                'stroke-width': 1.1,
                'stroke-linecap': 'round',
              },
              g,
            );
          }
          flakes.push(g);
        } else {
          flakes.push(
            el(
              'circle',
              {
                cx,
                cy: -8,
                r: i % 3 === 0 ? 2.5 : 1.45,
                fill: '#ffffff',
                opacity: i % 3 === 0 ? 0.88 : 0.58,
              },
              svg,
            ),
          );
        }
      }
      const tl = gsap.timeline({ paused: true });
      flakes.forEach((f, i) => {
        const dur = 1.9 + (i % 5) * 0.4;
        tl.fromTo(
          f,
          { y: -14 },
          { y: 148, duration: dur, ease: 'none', repeat: -1, delay: (i * 0.18) % dur },
          0,
        );
        tl.to(
          f,
          {
            x: i % 2 === 0 ? 8 : -8,
            duration: 0.9 + (i % 3) * 0.25,
            ease: 'sine.inOut',
            repeat: -1,
            yoyo: true,
          },
          0,
        );
      });
      return tl;
    },
  },
  {
    id: 'radar',
    tag: 'RADAR',
    bg: 'linear-gradient(165deg, #061c20 0%, #0f383f 100%)',
    ink: '#e8fff9',
    tagColor: 'rgba(72, 245, 200, 0.85)',
    turnAxis: 'y',
    build(svg) {
      const defs = el('defs', {}, svg);
      const grad = el(
        'linearGradient',
        { id: 'wr-radar-grad', x1: '0%', y1: '0%', x2: '100%', y2: '100%' },
        defs,
      );
      el('stop', { offset: '0%', 'stop-color': '#34f5c5', 'stop-opacity': 0.55 }, grad);
      el('stop', { offset: '100%', 'stop-color': '#34f5c5', 'stop-opacity': 0 }, grad);

      [18, 34, 50].forEach((r) =>
        el(
          'circle',
          { cx: 50, cy: 65, r, fill: 'none', stroke: 'rgba(52, 245, 197, 0.24)', 'stroke-width': 1 },
          svg,
        ),
      );
      el(
        'line',
        { x1: 50, y1: 12, x2: 50, y2: 118, stroke: 'rgba(52, 245, 197, 0.16)', 'stroke-width': 0.8 },
        svg,
      );
      el(
        'line',
        { x1: 0, y1: 65, x2: 100, y2: 65, stroke: 'rgba(52, 245, 197, 0.16)', 'stroke-width': 0.8 },
        svg,
      );

      const sweep = el('g', {}, svg);
      el('path', { d: 'M50,65 L50,14 A51,51 0 0,1 96,42 Z', fill: 'url(#wr-radar-grad)' }, sweep);
      el('line', { x1: 50, y1: 65, x2: 50, y2: 14, stroke: '#5efce8', 'stroke-width': 1.4 }, sweep);

      const blips = [
        [68, 42, 0.2],
        [30, 78, 1.3],
        [72, 84, 0.7],
      ].map(([cx, cy, delay]) => ({
        node: el('circle', { cx, cy, r: 2.8, fill: '#6effdb', opacity: 0.15 }, svg),
        delay,
      }));

      const tl = gsap.timeline({ paused: true });
      tl.to(sweep, { rotation: 360, duration: 2.4, ease: 'none', repeat: -1, svgOrigin: '50 65' }, 0);
      blips.forEach(({ node, delay }) => {
        tl.fromTo(
          node,
          { opacity: 1, scale: 1.5 },
          {
            opacity: 0.1,
            scale: 0.8,
            duration: 1.4,
            ease: 'power2.out',
            repeat: -1,
            repeatDelay: 1.0,
            transformOrigin: '50% 50%',
          },
          delay,
        );
      });
      return tl;
    },
  },
  {
    id: 'autumn',
    tag: 'AUTUMN',
    bg: 'linear-gradient(165deg, #561f12 0%, #b54d1d 100%)',
    ink: '#fff7eb',
    tagColor: 'rgba(255, 226, 178, 0.86)',
    turnAxis: 'x',
    build(svg) {
      el('polygon', { points: '65,-10 110,-10 40,140 -5,140', fill: 'rgba(255, 220, 145, 0.12)' }, svg);
      const palette = ['#fbbf24', '#f97316', '#fde68a', '#fb7185'];
      const leaves: SVGPathElement[] = [];
      for (let i = 0; i < 14; i++) {
        const x = 10 + ((i * 19) % 82);
        leaves.push(
          el(
            'path',
            {
              d: `M${x},-12 Q${x + 6.5},-5 ${x},4 Q${x - 6.5},-5 ${x},-12 Z`,
              fill: palette[i % palette.length],
              opacity: 0.86,
            },
            svg,
          ),
        );
      }
      const tl = gsap.timeline({ paused: true });
      leaves.forEach((leaf, i) => {
        const dur = 2.0 + (i % 4) * 0.34;
        tl.fromTo(
          leaf,
          { y: -16, x: 0, rotation: 0 },
          {
            y: 152,
            x: i % 2 === 0 ? -20 : 18,
            rotation: i % 2 === 0 ? 240 : -220,
            duration: dur,
            ease: 'none',
            repeat: -1,
            delay: (i * 0.2) % dur,
            transformOrigin: '50% 50%',
          },
          0,
        );
      });
      return tl;
    },
  },
  {
    id: 'tokens',
    tag: 'TOKENS',
    bg: 'linear-gradient(170deg, #071a13 0%, #103828 100%)',
    ink: '#ecfff7',
    tagColor: 'rgba(110, 245, 185, 0.86)',
    turnAxis: 'y',
    build(svg) {
      const streams = ['01>✦01', '↗10·>1', '1✦0↗10', '>01·✦0', '10↗01>'];
      const cols: SVGTextElement[] = [];
      streams.forEach((chars, c) => {
        const x = 14 + c * 18;
        chars.split('').forEach((ch, r) => {
          const t = el(
            'text',
            {
              x,
              y: -12 - r * 14,
              fill: r === 0 ? '#86ffcb' : 'rgba(74, 222, 160, 0.5)',
              'font-family': 'monospace',
              'font-size': 9,
              'font-weight': 700,
              'text-anchor': 'middle',
            },
            svg,
          );
          t.textContent = ch;
          cols.push(t);
        });
      });
      const tl = gsap.timeline({ paused: true });
      cols.forEach((node, i) => {
        const col = Math.floor(i / 6);
        const dur = 1.65 + (col % 3) * 0.32;
        tl.fromTo(
          node,
          { y: 0 },
          { y: 210, duration: dur, ease: 'none', repeat: -1, delay: (col * 0.28) % dur },
          0,
        );
      });
      return tl;
    },
  },
  {
    id: 'eclipse',
    tag: 'ECLIPSE',
    bg: 'linear-gradient(165deg, #080a18 0%, #1d1638 100%)',
    ink: '#fff7e0',
    tagColor: 'rgba(255, 218, 130, 0.85)',
    turnAxis: 'x',
    build(svg) {
      const corona = el(
        'circle',
        { cx: 50, cy: 65, r: 27, fill: 'none', stroke: '#ffd166', 'stroke-width': 3.5, opacity: 0.72 },
        svg,
      );
      const glow = el('circle', { cx: 50, cy: 65, r: 34, fill: 'rgba(255, 200, 90, 0.22)' }, svg);
      el('circle', { cx: 50, cy: 65, r: 24, fill: '#ffe599' }, svg);
      const moon = el('circle', { cx: 50, cy: 65, r: 23.2, fill: '#0b0d1e' }, svg);

      const tl = gsap.timeline({ paused: true });
      tl.fromTo(
        moon,
        { x: -24, y: -4 },
        { x: 24, y: 4, duration: 2.6, ease: 'sine.inOut', repeat: -1, yoyo: true },
        0,
      );
      tl.to(
        glow,
        { attr: { r: 42 }, opacity: 0.42, duration: 1.3, ease: 'sine.inOut', repeat: -1, yoyo: true },
        0,
      );
      tl.to(
        corona,
        {
          opacity: 1,
          attr: { 'stroke-width': 5 },
          duration: 1.3,
          ease: 'sine.inOut',
          repeat: -1,
          yoyo: true,
        },
        0,
      );
      return tl;
    },
  },
  {
    id: 'embers',
    tag: 'EMBERS',
    bg: 'linear-gradient(170deg, #28100b 0%, #6d2614 100%)',
    ink: '#fff6ea',
    tagColor: 'rgba(255, 198, 135, 0.85)',
    turnAxis: 'y',
    build(svg) {
      const sparks: SVGCircleElement[] = [];
      for (let i = 0; i < 14; i++) {
        sparks.push(
          el(
            'circle',
            {
              cx: 10 + ((i * 19) % 82),
              cy: 132,
              r: i % 3 === 0 ? 2.4 : 1.4,
              fill: i % 2 === 0 ? '#ffd166' : '#fb923c',
              opacity: 0.9,
            },
            svg,
          ),
        );
      }
      const tl = gsap.timeline({ paused: true });
      sparks.forEach((s, i) => {
        const dur = 1.6 + (i % 4) * 0.35;
        tl.fromTo(
          s,
          { y: 4, opacity: 0.95 },
          { y: -144, opacity: 0, duration: dur, ease: 'power1.out', repeat: -1, delay: (i * 0.16) % dur },
          0,
        );
        tl.to(
          s,
          {
            x: i % 2 === 0 ? 8 : -8,
            duration: 0.75 + (i % 3) * 0.2,
            ease: 'sine.inOut',
            repeat: -1,
            yoyo: true,
          },
          0,
        );
      });
      return tl;
    },
  },
  {
    id: 'dusk',
    tag: 'DUSK',
    bg: 'linear-gradient(180deg, #1d1b4a 0%, #7d3664 52%, #e67c46 100%)',
    ink: '#fffaf2',
    tagColor: 'rgba(255, 228, 200, 0.86)',
    turnAxis: 'x',
    build(svg) {
      const sun = el('circle', { cx: 50, cy: 62, r: 22, fill: '#ffd685', opacity: 0.88 }, svg);
      const bands: SVGRectElement[] = [];
      for (let i = 0; i < 5; i++) {
        bands.push(
          el(
            'rect',
            {
              x: 0,
              y: 78 + i * 10,
              width: 100,
              height: 4.5 + i * 0.6,
              fill: i % 2 === 0 ? 'rgba(28, 22, 66, 0.42)' : 'rgba(255, 200, 130, 0.28)',
            },
            svg,
          ),
        );
      }
      const tl = gsap.timeline({ paused: true });
      tl.to(sun, { y: 20, duration: 2.8, ease: 'sine.inOut', repeat: -1, yoyo: true }, 0);
      bands.forEach((b, i) => {
        tl.to(
          b,
          {
            opacity: 0.2,
            x: i % 2 === 0 ? 4 : -4,
            duration: 1.4 + i * 0.2,
            ease: 'sine.inOut',
            repeat: -1,
            yoyo: true,
          },
          0,
        );
      });
      return tl;
    },
  },
];

export function initWeatherCells(root: HTMLElement, fine: boolean) {
  const words = [...root.querySelectorAll<HTMLElement>('.wr-word')];
  if (!words.length) return;
  const cells = words.flatMap((word) => [...word.querySelectorAll<HTMLElement>(':scope > span')]);
  if (!cells.length) return;

  const glyphs: HTMLElement[] = [];

  cells.forEach((cell, index) => {
    const letter = cell.textContent ?? '';
    const spec = SPECS[index % SPECS.length];

    cell.textContent = '';
    cell.style.setProperty('--fx-bg', spec.bg);
    cell.style.setProperty('--fx-ink', spec.ink);
    if (spec.tagColor) cell.style.setProperty('--fx-tag', spec.tagColor);

    const fx = document.createElement('span');
    fx.className = 'wr-fx';
    fx.setAttribute('aria-hidden', 'true');

    const svg = document.createElementNS(SVG_NS, 'svg');
    svg.setAttribute('class', 'wr-fx-svg');
    svg.setAttribute('viewBox', '0 0 100 130');
    svg.setAttribute('preserveAspectRatio', 'xMidYMid slice');
    fx.appendChild(svg);

    const tag = document.createElement('span');
    tag.className = 'wr-fx-tag';
    tag.setAttribute('aria-hidden', 'true');
    tag.textContent = spec.tag;

    const glyph = document.createElement('span');
    glyph.className = 'wr-glyph';
    glyph.textContent = letter;

    cell.append(fx, tag, glyph);
    glyphs.push(glyph);

    if (!fine) return;

    const weatherTl = spec.build(svg, fx, glyph);
    // Pre-seed steady-state particle loops so snow, rain, leaves, tokens & embers fill the frame
    // immediately on hover instead of waiting to drift in from off-edge.
    if (spec.id !== 'storm') weatherTl.totalTime(3.6, true);
    const tiltX = gsap.quickTo(glyph, 'rotateX', { duration: 0.34, ease: SNAP });
    const tiltY = gsap.quickTo(glyph, 'rotateY', { duration: 0.34, ease: SNAP });
    const shiftX = gsap.quickTo(glyph, 'x', { duration: 0.34, ease: SNAP });
    const shiftY = gsap.quickTo(glyph, 'y', { duration: 0.34, ease: SNAP });
    const bgX = gsap.quickTo(svg, 'x', { duration: 0.4, ease: SNAP });
    const bgY = gsap.quickTo(svg, 'y', { duration: 0.4, ease: SNAP });

    let active = false;
    let fadeOutTimer: number | null = null;

    const activate = () => {
      if (fadeOutTimer !== null) {
        window.clearTimeout(fadeOutTimer);
        fadeOutTimer = null;
      }
      active = true;
      cell.dataset.active = 'true';
      weatherTl.play();

      gsap.to(fx, { opacity: 1, duration: 0.28, ease: SNAP, overwrite: 'auto' });
      gsap.fromTo(
        tag,
        { opacity: 0, y: -4 },
        { opacity: 0.84, y: 0, duration: 0.34, ease: SETTLE, overwrite: 'auto' },
      );

      // Crisp 3D mechanical flip strictly inside the clipped stationary cell.
      const flipFrom = spec.turnAxis === 'y' ? { rotateY: -78, scale: 0.9 } : { rotateX: -72, scale: 0.9 };
      gsap.fromTo(glyph, flipFrom, {
        rotateX: 0,
        rotateY: 0,
        scale: 0.95,
        skewX: spec.leanX ?? 0,
        duration: 0.56,
        ease: 'back.out(1.35)',
        overwrite: 'auto',
      });
    };

    const deactivate = () => {
      active = false;
      delete cell.dataset.active;
      gsap.to(fx, { opacity: 0, duration: 0.42, ease: 'power2.out', overwrite: 'auto' });
      gsap.to(tag, { opacity: 0, y: -3, duration: 0.24, ease: 'power2.in', overwrite: 'auto' });
      gsap.to(glyph, {
        rotateX: 0,
        rotateY: 0,
        x: 0,
        y: 0,
        scale: 1,
        skewX: 0,
        duration: 0.52,
        ease: SETTLE,
        overwrite: 'auto',
      });
      gsap.to(svg, { x: 0, y: 0, duration: 0.48, ease: SETTLE, overwrite: 'auto' });
      fadeOutTimer = window.setTimeout(() => {
        if (!active) weatherTl.pause();
      }, 450);
    };

    cell.addEventListener('pointerenter', (event) => {
      if (event.pointerType === 'touch') return;
      activate();
    });
    cell.addEventListener('pointermove', (event) => {
      if (!active || event.pointerType === 'touch') return;
      const box = cell.getBoundingClientRect();
      const nx = (event.clientX - box.left) / (box.width || 1) - 0.5;
      const ny = (event.clientY - box.top) / (box.height || 1) - 0.5;
      tiltY(nx * 24);
      tiltX(-ny * 20);
      shiftX(nx * 6);
      shiftY(ny * 5);
      bgX(-nx * 7);
      bgY(-ny * 6);
    });
    cell.addEventListener('pointerleave', deactivate);
    cell.addEventListener('click', () => {
      // Clicking a cell executes a full 360° mechanical turn inside the box.
      gsap.fromTo(
        glyph,
        { [spec.turnAxis === 'y' ? 'rotateY' : 'rotateX']: 0 },
        {
          [spec.turnAxis === 'y' ? 'rotateY' : 'rotateX']: 360,
          duration: 0.68,
          ease: SETTLE,
          overwrite: 'auto',
        },
      );
      if (spec.id === 'storm') weatherTl.restart();
    });
  });

  // Crisp slit-reveal entrance strictly inside each clipped cell (zero border movement!).
  gsap.from(glyphs, {
    yPercent: 105,
    duration: 0.58,
    ease: SETTLE,
    stagger: 0.024,
    clearProps: 'transform',
  });
}
