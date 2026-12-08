/**
 * Tactile GSAP micro-interactions for /wrapped/ (src/pages/[...locale]/wrapped.astro).
 *
 * Keeps the Swiss poster-sheet grammar intact while making every interactive surface respond like
 * real printed ink and mechanical type:
 * - `@raduceuca` handle in section 02: staggered letterpress wave, double-arrow slot launch, and
 *   a magnetic floating `x.com/raduceuca` tag pill.
 * - Hero `STANDUP` / `WRAPPED` letter cells: stationary clipped Swiss cells with 14 bespoke live
 *   weather/season dioramas & 3D pointer-tracked turns strictly inside each cell (wrapped-cells.ts).
 * - Step 1 agent tabs & command panels: crisp icon hop and smooth panel settle.
 * - Fact cells (`17`, `61`, `9:16`): one-shot mechanical counter roll-up on scroll into view.
 * - 53-poster contact sheet: 3D print tilt toward the pointer with a live specular paper sheen.
 * - Copy keys, reads rows, footer links, and the room scroll cue: subtle magnetic detent motion.
 *
 * Everything runs inside `gsap.matchMedia()` for `(prefers-reduced-motion: no-preference)` and
 * uses pointer-fine checks for hover physics. Under reduced motion or without JS, nothing runs.
 */
import gsap from 'gsap';
import { initWeatherCells } from './wrapped-cells';

const SETTLE = 'expo.out';
const SNAP = 'power3.out';

const CELESTIAL_GLYPHS = ['☀', '☾', '✦', '×', '○'];

function initHandle(root: HTMLElement, fine: boolean) {
  const link = root.querySelector<HTMLAnchorElement>('.wr-handle');
  if (!link) return;
  const chars = [...link.querySelectorAll<HTMLElement>('.wr-handle-char')];
  const originals = chars.map((el) => el.dataset.char ?? el.textContent ?? '');
  const bar = link.querySelector<HTMLElement>('.wr-handle-bar');
  const arrows = [...link.querySelectorAll<HTMLElement>('.wr-handle-arrow')];
  const pill = link.querySelector<HTMLElement>('.wr-handle-pill');
  const orbitSvg = link.querySelector<SVGSVGElement>('.wr-handle-orbit');
  const sunOrb = link.querySelector<HTMLElement>('.wr-orb-sun');
  const moonOrb = link.querySelector<HTMLElement>('.wr-orb-moon');

  if (bar) gsap.set(bar, { scaleX: 0, transformOrigin: 'left center' });
  if (arrows[1]) gsap.set(arrows[1], { xPercent: -115, yPercent: 115, opacity: 0 });
  if (pill) gsap.set(pill, { autoAlpha: 0, scale: 0.84, y: -32, rotation: -3 });
  if (orbitSvg) gsap.set(orbitSvg, { opacity: 0, scale: 0.92, transformOrigin: '50% 50%' });
  if (sunOrb) gsap.set(sunOrb, { opacity: 0, scale: 0.25 });
  if (moonOrb) gsap.set(moonOrb, { opacity: 0, scale: 0.25 });

  const pillX = pill ? gsap.quickTo(pill, 'x', { duration: 0.28, ease: SNAP }) : null;
  const pillY = pill ? gsap.quickTo(pill, 'y', { duration: 0.28, ease: SNAP }) : null;
  const pillRot = pill ? gsap.quickTo(pill, 'rotation', { duration: 0.35, ease: SNAP }) : null;
  let lastClientX = 0;

  // Live 3D elliptical orbit state: sun & crescent moon chase each other around and through the
  // handle (front z=4, back z=0), illuminating and subtly leaning each glyph as they sweep past.
  const orbitState = { angle: -0.35, radius: 0, spin: 0 };
  let orbitTween: gsap.core.Tween | null = null;
  let decodeTimers: number[] = [];
  let charCenters: number[] = [];

  const measureChars = () => {
    const linkBox = link.getBoundingClientRect();
    charCenters = chars.map((el) => {
      const b = el.getBoundingClientRect();
      return b.left - linkBox.left + b.width * 0.5;
    });
  };

  const renderOrbit = () => {
    const box = link.getBoundingClientRect();
    const w = box.width || 1;
    const h = box.height || 1;
    const cx = w * 0.48;
    const cy = h * 0.48;
    const rx = w * 0.53 * orbitState.radius;
    const ry = h * 0.58 * orbitState.radius;
    const tilt = -0.09; // ~-5deg tilted orbital plane matching the SVG dotted ellipse
    const cosT = Math.cos(tilt);
    const sinT = Math.sin(tilt);

    const place = (orb: HTMLElement | null, theta: number, isSun: boolean) => {
      if (!orb) return { x: cx, depth: 0 };
      const lx = rx * Math.cos(theta);
      const ly = ry * Math.sin(theta);
      const x = cx + lx * cosT - ly * sinT;
      const y = cy + lx * sinT + ly * cosT;
      const depth = Math.sin(theta); // > 0 passes in front of letters; < 0 passes behind
      const scale = (0.94 + depth * 0.34) * (0.25 + 0.75 * orbitState.radius);
      const alpha = orbitState.radius * (depth >= 0 ? 1 : 0.66 + (depth + 1) * 0.16);
      gsap.set(orb, {
        x,
        y,
        scale,
        opacity: alpha,
        zIndex: depth >= 0 ? 4 : 0,
        rotation: isSun ? orbitState.spin * 180 : Math.cos(theta) * 18,
      });
      return { x, depth };
    };

    const night = document.documentElement.dataset.sky === 'night';
    const sunPos = place(sunOrb, orbitState.angle, true);
    const moonPos = place(moonOrb, orbitState.angle + Math.PI, false);

    // Whichever orb is currently sweeping across the front of the handle lights and skews the
    // letters right beneath it, like sunlight or moonlight gliding across metal type.
    const front =
      sunPos.depth >= moonPos.depth ? { x: sunPos.x, isSun: true } : { x: moonPos.x, isSun: false };
    // Keep daylight blue ink luminous (deep royal contrast + warm solar halo) instead of muddy brown.
    const tint = front.isSun ? (night ? '#ffe28a' : '#0b2ca8') : night ? '#e6f1ff' : '#3b82f6';
    const glow = front.isSun ? (night ? '#ffd369' : '#ff9f1c') : night ? '#cfe3ff' : '#60a5fa';
    const spread = Math.max(w * 0.19, 64);

    for (let i = 0; i < chars.length; i++) {
      const el = chars[i];
      const dx = (charCenters[i] ?? cx) - front.x;
      const lit = orbitState.radius * Math.exp(-(dx * dx) / (2 * spread * spread));
      el.style.setProperty('--lit', lit.toFixed(3));
      el.style.setProperty('--orb-tint', tint);
      el.style.setProperty('--orb-glow', glow);
      gsap.set(el, {
        skewX: (dx / spread) * lit * -7.5,
        scaleX: 1 + lit * 0.075,
        scaleY: 1 - lit * 0.03,
      });
    }
  };

  const clearDecode = () => {
    for (const id of decodeTimers) window.clearTimeout(id);
    decodeTimers = [];
    chars.forEach((el, i) => {
      el.textContent = originals[i];
    });
  };

  const runDecode = () => {
    clearDecode();
    // Rapid left-to-right celestial split-flap flash before snapping back to each real glyph.
    chars.forEach((el, i) => {
      const orig = originals[i];
      if (!orig.trim() || orig === "'") return;
      const t1 = window.setTimeout(() => {
        el.textContent = CELESTIAL_GLYPHS[i % CELESTIAL_GLYPHS.length];
      }, i * 24);
      const t2 = window.setTimeout(
        () => {
          el.textContent = orig;
        },
        i * 24 + 92,
      );
      decodeTimers.push(t1, t2);
    });
  };

  const enter = (event?: PointerEvent) => {
    gsap.killTweensOf([bar, ...arrows, orbitSvg, orbitState].filter(Boolean));
    measureChars();
    runDecode();

    // Start the sun in front on day, moon in front at night, then orbit smoothly forever while hovered.
    const night = document.documentElement.dataset.sky === 'night';
    orbitState.angle = night ? Math.PI * 1.15 : 0.15;
    orbitState.spin = 0;

    gsap.to(orbitState, {
      radius: 1,
      duration: 0.62,
      ease: SETTLE,
      onUpdate: renderOrbit,
    });

    orbitTween?.kill();
    orbitTween = gsap.to(orbitState, {
      angle: `+=${Math.PI * 2}`,
      spin: '+=2',
      duration: 3.1,
      ease: 'none',
      repeat: -1,
      onUpdate: renderOrbit,
    });

    if (orbitSvg) {
      gsap.to(orbitSvg, { opacity: 1, scale: 1, duration: 0.55, ease: SETTLE });
    }
    if (bar) {
      gsap.to(bar, { scaleX: 1, duration: 0.42, ease: SETTLE });
    }

    // Slot-swap the diagonal arrow out top-right and bring a fresh one in from bottom-left.
    if (arrows.length >= 2) {
      gsap
        .timeline()
        .to(arrows[0], { xPercent: 115, yPercent: -115, opacity: 0, duration: 0.26, ease: 'power2.in' }, 0)
        .fromTo(
          arrows[1],
          { xPercent: -115, yPercent: 115, opacity: 0 },
          { xPercent: 0, yPercent: 0, opacity: 1, duration: 0.36, ease: SETTLE },
          0.12,
        );
    }

    if (pill && fine) {
      if (event) {
        const box = link.getBoundingClientRect();
        lastClientX = event.clientX;
        gsap.set(pill, {
          x: Math.min(Math.max(event.clientX - box.left - 56, 0), Math.max(0, box.width - 132)),
          y: -38,
        });
      }
      gsap.to(pill, { autoAlpha: 1, scale: 1, rotation: 0, duration: 0.36, ease: SETTLE, overwrite: 'auto' });
    }
  };

  const leave = () => {
    clearDecode();
    orbitTween?.kill();
    orbitTween = null;

    gsap.to(orbitState, {
      radius: 0,
      angle: '+=0.85',
      duration: 0.48,
      ease: 'power2.inOut',
      onUpdate: renderOrbit,
      onComplete() {
        for (const el of chars) {
          el.style.setProperty('--lit', '0');
          gsap.set(el, { clearProps: 'transform' });
        }
      },
    });

    if (orbitSvg) gsap.to(orbitSvg, { opacity: 0, scale: 0.94, duration: 0.32, ease: 'power2.in' });
    if (bar) gsap.to(bar, { scaleX: 0, duration: 0.32, ease: 'power2.inOut', overwrite: 'auto' });
    if (arrows.length >= 2) {
      gsap.to(arrows[1], {
        xPercent: -115,
        yPercent: 115,
        opacity: 0,
        duration: 0.22,
        ease: 'power2.in',
        overwrite: 'auto',
      });
      gsap.to(arrows[0], {
        xPercent: 0,
        yPercent: 0,
        opacity: 1,
        duration: 0.34,
        ease: SETTLE,
        delay: 0.08,
        overwrite: 'auto',
      });
    }
    if (pill) {
      gsap.to(pill, {
        autoAlpha: 0,
        scale: 0.88,
        rotation: -3,
        duration: 0.24,
        ease: 'power2.in',
        overwrite: 'auto',
      });
    }
  };

  link.addEventListener('pointerenter', (event) => {
    if (event.pointerType === 'touch') return;
    enter(event);
  });
  link.addEventListener('pointermove', (event) => {
    if (!pill || !fine || event.pointerType === 'touch') return;
    const box = link.getBoundingClientRect();
    const targetX = Math.min(Math.max(event.clientX - box.left - 56, -6), Math.max(0, box.width - 124));
    const targetY = Math.min(Math.max(event.clientY - box.top - 72, -46), -30);
    const vx = Math.max(-6, Math.min(6, (event.clientX - lastClientX) * 0.35));
    lastClientX = event.clientX;
    pillX?.(targetX);
    pillY?.(targetY);
    pillRot?.(vx);
  });
  link.addEventListener('pointerleave', leave);
  link.addEventListener('focus', () => enter());
  link.addEventListener('blur', leave);
}

function initHeroLetters(root: HTMLElement, fine: boolean) {
  initWeatherCells(root, fine);
}

function initAgentTabs(root: HTMLElement) {
  const fieldset = root.querySelector<HTMLElement>('.wr-agents');
  const body = root.querySelector<HTMLElement>('.wr-install-body');
  if (!fieldset || !body) return;

  fieldset.addEventListener('change', (event) => {
    const input = event.target;
    if (!(input instanceof HTMLInputElement)) return;
    const label = input.closest('label');
    const icon = label?.querySelector<HTMLElement>('.agent-icon');
    const text = label?.querySelector<HTMLElement>('span');
    const panel = body.querySelector<HTMLElement>(`[data-agent="${input.value}"]`);
    // Animate only the inner icon & label text so the tab's hairline grid borders stay locked.
    if (icon) {
      gsap
        .timeline()
        .to(icon, { y: -3, rotation: -10, duration: 0.14, ease: 'power2.out' })
        .to(icon, { y: 0, rotation: 0, duration: 0.38, ease: SETTLE, clearProps: 'transform' });
    }
    if (text) {
      gsap.fromTo(text, { y: 2 }, { y: 0, duration: 0.32, ease: SETTLE, clearProps: 'transform' });
    }
    if (panel) {
      gsap.fromTo(
        panel,
        { opacity: 0, y: 7 },
        { opacity: 1, y: 0, duration: 0.32, ease: SETTLE, clearProps: 'transform,opacity' },
      );
    }
  });
}

function initFacts(root: HTMLElement, fine: boolean) {
  const list = root.querySelector<HTMLElement>('.wr-facts');
  if (!list) return;
  const figures = [...list.querySelectorAll<HTMLElement>('.wr-figure')];
  if (!figures.length) return;

  const observer = new IntersectionObserver(
    (entries) => {
      if (!entries.some((entry) => entry.isIntersecting)) return;
      observer.disconnect();
      figures.forEach((el, index) => {
        const raw = (el.textContent ?? '').trim();
        const numeric = /^\d[\d,]*$/.test(raw) ? Number(raw.replaceAll(',', '')) : null;
        if (numeric !== null && numeric > 1) {
          const counter = { value: 0 };
          gsap.to(counter, {
            value: numeric,
            duration: 0.95,
            delay: index * 0.08,
            ease: SETTLE,
            onUpdate() {
              el.textContent = Math.round(counter.value).toLocaleString();
            },
            onComplete() {
              el.textContent = raw;
            },
          });
        } else {
          gsap.from(el, {
            y: 12,
            opacity: 0,
            duration: 0.65,
            delay: index * 0.08,
            ease: SETTLE,
            clearProps: 'transform,opacity',
          });
        }
      });
    },
    { threshold: 0.35 },
  );
  observer.observe(list);

  if (!fine) return;
  for (const item of list.querySelectorAll<HTMLElement>('li')) {
    const fig = item.querySelector<HTMLElement>('.wr-figure');
    if (!fig) continue;
    item.addEventListener('pointerenter', () => {
      gsap.to(fig, { y: -4, duration: 0.3, ease: SNAP, overwrite: 'auto' });
    });
    item.addEventListener('pointerleave', () => {
      gsap.to(fig, { y: 0, duration: 0.45, ease: SETTLE, overwrite: 'auto' });
    });
  }
}

function initPosterWall(root: HTMLElement, fine: boolean) {
  const wall = root.querySelector<HTMLElement>('.wr-wall');
  if (!wall || !fine) return;

  const cards = [...wall.querySelectorAll<HTMLAnchorElement>('a')];
  for (const card of cards) {
    const rx = gsap.quickTo(card, 'rotationX', { duration: 0.32, ease: SNAP });
    const ry = gsap.quickTo(card, 'rotationY', { duration: 0.32, ease: SNAP });

    card.addEventListener('pointerenter', (event) => {
      if (event.pointerType === 'touch') return;
      card.dataset.tilting = '';
      gsap.to(card, {
        y: -6,
        scale: 1.028,
        z: 18,
        duration: 0.36,
        ease: SETTLE,
        overwrite: 'auto',
      });
    });

    card.addEventListener('pointermove', (event) => {
      if (event.pointerType === 'touch') return;
      const box = card.getBoundingClientRect();
      const px = (event.clientX - box.left) / box.width;
      const py = (event.clientY - box.top) / box.height;
      rx((0.5 - py) * 9);
      ry((px - 0.5) * 9);
      card.style.setProperty('--mx', `${(px * 100).toFixed(1)}%`);
      card.style.setProperty('--my', `${(py * 100).toFixed(1)}%`);
    });

    card.addEventListener('pointerdown', () => {
      gsap.to(card, { scale: 0.985, duration: 0.12, ease: 'power2.out', overwrite: 'auto' });
    });

    const reset = () => {
      delete card.dataset.tilting;
      gsap.to(card, {
        y: 0,
        scale: 1,
        z: 0,
        rotationX: 0,
        rotationY: 0,
        duration: 0.55,
        ease: SETTLE,
        overwrite: 'auto',
      });
    };
    card.addEventListener('pointerleave', reset);
    card.addEventListener('pointercancel', reset);
  }
}

function initReadsAndFooter(root: HTMLElement, fine: boolean) {
  if (!fine) return;

  // Reads list rows: icon + label glide right slightly on hover.
  for (const row of root.querySelectorAll<HTMLElement>('.wr-reads li')) {
    const icon = row.querySelector<HTMLElement>('.agent-icon');
    const link = row.querySelector<HTMLElement>('a, :scope > span:not(.wr-kind)');
    row.addEventListener('pointerenter', () => {
      if (icon) gsap.to(icon, { x: 4, scale: 1.12, duration: 0.28, ease: SNAP, overwrite: 'auto' });
      if (link) gsap.to(link, { x: 5, duration: 0.3, ease: SNAP, overwrite: 'auto' });
    });
    row.addEventListener('pointerleave', () => {
      if (icon) gsap.to(icon, { x: 0, scale: 1, duration: 0.42, ease: SETTLE, overwrite: 'auto' });
      if (link) gsap.to(link, { x: 0, duration: 0.42, ease: SETTLE, overwrite: 'auto' });
    });
  }

  // Magnetic subtle pull on buttons (copy keys, read prompt, room scroll cue, footer links).
  const magnetics = [
    ...root.querySelectorAll<HTMLElement>('.code-copy, .room-cue, .wr-foot-links a'),
    ...document.querySelectorAll<HTMLElement>('.wr-foot .room-cue, .wr-foot .wr-foot-links a'),
  ];
  const seen = new Set<HTMLElement>();
  for (const el of magnetics) {
    if (seen.has(el)) continue;
    seen.add(el);
    const mx = gsap.quickTo(el, 'x', { duration: 0.28, ease: SNAP });
    const my = gsap.quickTo(el, 'y', { duration: 0.28, ease: SNAP });
    el.addEventListener('pointermove', (event) => {
      if (event.pointerType === 'touch') return;
      const box = el.getBoundingClientRect();
      const dx = ((event.clientX - box.left) / box.width - 0.5) * 6;
      const dy = ((event.clientY - box.top) / box.height - 0.5) * 4;
      mx(dx);
      my(dy);
    });
    el.addEventListener('pointerdown', () => {
      gsap.to(el, { scale: 0.96, duration: 0.1, ease: 'power2.out', overwrite: 'auto' });
    });
    el.addEventListener('pointerup', () => {
      gsap.to(el, { scale: 1, duration: 0.34, ease: SETTLE, overwrite: 'auto' });
    });
    el.addEventListener('pointerleave', () => {
      gsap.to(el, { x: 0, y: 0, scale: 1, duration: 0.45, ease: SETTLE, overwrite: 'auto' });
    });
  }

  // Tactile pop when any copy key flips to its copied state.
  for (const btn of root.querySelectorAll<HTMLButtonElement>('.code-copy')) {
    btn.addEventListener('click', () => {
      gsap.fromTo(btn, { scale: 0.94 }, { scale: 1, duration: 0.42, ease: SETTLE, overwrite: 'auto' });
    });
  }
}

export function livenWrappedPage(root: HTMLElement) {
  const mm = gsap.matchMedia();
  mm.add('(prefers-reduced-motion: no-preference)', () => {
    const fine = matchMedia('(pointer: fine)').matches;
    initHandle(root, fine);
    initHeroLetters(root, fine);
    initAgentTabs(root);
    initFacts(root, fine);
    initPosterWall(root, fine);
    initReadsAndFooter(root, fine);
  });
}
