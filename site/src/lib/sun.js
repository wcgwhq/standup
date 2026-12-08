// The sun dial's sky in WebGL: the sun (or tonight's moon) on the arc, the day so far as a trail
// of light behind it, and the rest of the day dotted ahead. The DOM underneath keeps working as
// before (dragging the sun, the rail, the range input, the time label); this only draws, into a
// canvas a little taller than the dial so the sun's glow has room. With it running, .sun-dial gets
// the class gl and its SVG drawings are hidden.
//
// The sun: a churning disc, darker at the limb, inside a corona and a bloom, with faint spikes of
// light. It is redder and larger-glowing low on the arc, white-gold at noon, and veiled by the
// weather. The moon: a photograph of the full moon (public/moon.webp), lit to its real phase.

import { FULLSCREEN_VS, createProgram, fullscreen } from './gl.js';
import { weatherNow } from './sky.js';

const FS = `#version 300 es
precision highp float;
in vec2 vUv;
out vec4 o;
uniform vec2 uRes, uC, uSun, uEnds;
uniform float uDpr, uR, uRail, uRadius, uTime, uNight, uE, uHover, uVeil, uFlash, uHeat, uMoonLit, uMoonRoll, uMoonOn;
uniform vec3 uMuted, uMoonL;
uniform sampler2D uMoon;

float hash(vec3 p) { p = fract(p * 0.3183099 + 0.1); p *= 17.0; return fract(p.x * p.y * p.z * (p.x + p.y + p.z)); }
float noise(vec3 x) {
  vec3 i = floor(x), f = fract(x);
  f = f * f * (3.0 - 2.0 * f);
  return mix(mix(mix(hash(i), hash(i + vec3(1, 0, 0)), f.x), mix(hash(i + vec3(0, 1, 0)), hash(i + vec3(1, 1, 0)), f.x), f.y),
             mix(mix(hash(i + vec3(0, 0, 1)), hash(i + vec3(1, 0, 1)), f.x), mix(hash(i + vec3(0, 1, 1)), hash(i + vec3(1, 1, 1)), f.x), f.y), f.z);
}
float fbm(vec3 p) { float v = 0.0, a = 0.5; for (int i = 0; i < 4; i++) { v += a * noise(p); p *= 2.03; a *= 0.5; } return v; }
vec4 over(vec4 top, vec4 under) { return top + under * (1.0 - top.a); }

void main() {
  // CSS px, y down.
  vec2 p = vec2(gl_FragCoord.x, uRes.y - gl_FragCoord.y) / uDpr;
  // Heat makes the air over the horizon swim.
  p.x += sin(p.y * 0.35 + uTime * 7.0) * 0.7 * uHeat * smoothstep(uRail - 90.0, uRail, p.y);

  float day = 1.0 - uNight;
  float low = 1.0 - smoothstep(0.0, 0.4, uE);
  vec3 warm = mix(vec3(1.0, 0.72, 0.28), vec3(1.0, 0.45, 0.12), low);
  vec3 tint = mix(vec3(0.78, 0.83, 0.95), warm, day);
  vec4 c = vec4(0.0);

  // The arc: a segment of the circle through both ends of the rail.
  float dc = length(p - uC) - uR;
  float inside = step(p.y, uRail + 0.5) * smoothstep(uEnds.x - 1.0, uEnds.x + 1.0, p.x) * smoothstep(uEnds.y + 1.0, uEnds.y - 1.0, p.x);
  float past = smoothstep(uSun.x + 1.0, uSun.x - 1.0, p.x);
  float k = clamp((p.x - uEnds.x) / max(uSun.x - uEnds.x, 1.0), 0.0, 1.0);
  if (inside > 0.0) {
    // The day so far: light pooled under the arc, brightest near the sun.
    // It fades out under the sun or the moon, so it has no edge of its own beside them.
    float under = step(dc, 0.0) * smoothstep(uSun.x + uRadius, uSun.x - 48.0, p.x);
    float wash = under * (0.05 + 0.16 * exp(dc / 26.0)) * (0.35 + 0.65 * k);
    c = over(vec4(tint * wash, wash), c);
    // Its edge, a thread of light that thickens and brightens toward the sun, like a comet's tail.
    float line = abs(dc);
    float w = mix(0.55, 1.05, k);
    float core = exp(-line * line / (w * w));
    float glow = exp(-line / (3.0 + 5.0 * k)) * k * k;
    // The thread stops at the sun, under its disc; its glow fades out across the disc, so it leaves
    // no straight edge in the air above and below.
    float fade = smoothstep(uSun.x + uRadius, uSun.x - uRadius * 2.0, p.x);
    float trail = past * core * (0.5 + 0.5 * k) + fade * glow * 0.45;
    c = over(vec4(mix(tint, vec3(1.0), core * k * 0.35) * trail, clamp(trail, 0.0, 1.0)), c);
    // The rest of the day, dotted.
    float s = atan(p.x - uC.x, uC.y - p.y) * uR;
    float along = (fract(s / 7.0) - 0.5) * 7.0;
    float dot = smoothstep(1.15, 0.55, length(vec2(along, dc))) * (1.0 - past) * 0.75;
    c = over(vec4(uMuted * dot, dot), c);
  }

  vec2 d = (p - uSun) / uRadius;
  float rr = length(d);
  float scale = 1.0 + 0.12 * uHover;
  vec2 q = d / scale;
  float r = rr / scale;

  // Nothing behind the sun or the moon shows through it: not the day's trail, not the dots. Weather
  // veils them toward the sky behind the canvas, never toward the line.
  float body = smoothstep(1.0 + 1.5 / (uRadius * scale), 1.0 - 1.5 / (uRadius * scale), r);
  c *= 1.0 - body;

  if (uNight < 0.5) {
    // The sun. Light first: a wide bloom, the corona close in, and faint spikes.
    float veil = uVeil;
    float bloom = (exp(-rr * mix(0.5, 0.32, low)) * mix(0.55, 0.8, low) + exp(-rr * 1.6) * 0.5) * (1.0 - veil * 0.45);
    float an = atan(q.y, q.x);
    // The corona's flicker only shows within a few radii; beyond them it is under one level of 255.
    float flick = r < 6.0 ? fbm(vec3(an * 3.0, r * 0.6 - uTime * 0.25, uTime * 0.1)) : 0.5;
    float corona = exp(-max(r - 1.0, 0.0) * mix(2.4, 1.6, uHover)) * (0.55 + 0.6 * flick) * (1.0 - veil * 0.7);
    float spikes = 0.0;
    for (int i = 0; i < 3; i++) {
      float a = float(i) * 1.0472 + 0.35 + uTime * 0.01;
      vec2 dir = vec2(cos(a), sin(a));
      float along = abs(dot(q, dir)), across = abs(dot(q, vec2(-dir.y, dir.x)));
      spikes += exp(-across * across * 90.0) * exp(-along * 0.3) * smoothstep(1.0, 2.2, along);
    }
    spikes *= 0.22 * (1.0 - veil) * (1.0 + uHover);
    float light = bloom + corona * step(1.0, r) + spikes;
    vec3 lc = mix(warm, vec3(1.0, 0.88, 0.55), 0.4 * (1.0 - low));
    c = over(vec4(lc * light, clamp(light, 0.0, 1.0) * 0.85), c);
    // The disc: a boiling surface, darker toward its edge.
    if (r < 1.06) {
      float mu = sqrt(max(1.0 - r * r, 0.0));
      vec3 n = vec3(q, mu);
      float gran = fbm(n * 7.0 + vec3(0.0, 0.0, uTime * 0.18)) * 0.6 + fbm(n * 19.0 - uTime * 0.3) * 0.4;
      vec3 core = mix(vec3(1.0, 0.93, 0.62), vec3(1.0, 0.74, 0.38), low);
      vec3 limb = mix(vec3(1.0, 0.52, 0.06), vec3(0.88, 0.24, 0.04), low);
      // Limb darkening is a shift to deeper colour at the edge; the centre runs hot.
      vec3 sc = mix(limb, core, pow(mu, 0.35)) * (0.9 + 0.2 * gran);
      sc += vec3(1.0, 0.96, 0.82) * pow(mu, 3.0) * 0.3 * (1.0 - low * 0.5);
      sc = mix(sc, vec3(1.0, 0.98, 0.95), 0.25 * uHover * mu);
      float edge = 1.5 / (uRadius * scale);
      float disc = smoothstep(1.0 + edge, 1.0 - edge, r) * (1.0 - veil * 0.55);
      sc = mix(sc, lc * 1.1, veil * 0.6);
      c = over(vec4(sc * disc, disc), c);
    }
  } else {
    // The moon, lit to its real astronomical phase and tilted for the visitor's location.
    float halo = exp(-rr * 0.44) * (0.20 + 0.30 * uMoonLit) * (1.0 - uVeil * 0.55) * (1.0 + 0.45 * uHover);
    c = over(vec4(vec3(0.76, 0.83, 0.96) * halo, halo * 0.85), c);
    if (r < 1.06) {
      float mu = sqrt(max(1.0 - r * r, 0.0));
      vec3 n = vec3(q.x, -q.y, mu);
      float ndl = dot(n, uMoonL);
      float sun = smoothstep(-0.02, 0.07, ndl);
      // Rotate the lunar texture by the local parallactic angle so maria match the visitor's hemisphere.
      float cr = cos(uMoonRoll), sr = sin(uMoonRoll);
      vec2 mq = vec2(q.x * cr - q.y * sr, q.x * sr + q.y * cr);
      float albedo = mix(0.62 + 0.25 * fbm(vec3(mq * 5.0, 1.0)), texture(uMoon, mq * 0.5 + 0.5).r * 1.25, uMoonOn);
      // Solid opaque sphere so the dark side blocks stars or textured scenes behind it, lit by
      // cool earthshine and a subtle lunar limb rim so thin crescents and new moons stay legible.
      vec3 darkSide = vec3(0.07, 0.08, 0.11) + vec3(0.14, 0.16, 0.21) * albedo;
      float rim = pow(1.0 - mu, 2.5) * (0.28 + 0.22 * uHover);
      darkSide += vec3(0.66, 0.72, 0.84) * rim;
      vec3 litSide = vec3(1.0, 0.99, 0.95) * (0.24 + 0.90 * albedo) * (0.88 + 0.28 * max(ndl, 0.0));
      vec3 mc = clamp(mix(darkSide, litSide, sun), 0.0, 1.0);
      float a = body * mix(0.95, 1.0, sun) * (1.0 - uVeil * 0.28);
      c = over(vec4(mc * a, a), c);
    }
  }
  c.rgb += vec3(0.85, 0.88, 1.0) * uFlash * 0.15 * c.a;
  // The canvas is premultiplied: no colour may be brighter than its own alpha. Chrome forgives
  // it; Safari on a 3x screen turns the excess into lime and cyan.
  c.a = clamp(c.a, 0.0, 1.0);
  o = vec4(clamp(c.rgb, vec3(0.0), vec3(c.a)), c.a);
}`;

const rgb = (value, fallback) => {
  const m = String(value).match(/[\d.]+/g);
  return m && m.length >= 3 ? m.slice(0, 3).map((v) => Number(v) / 255) : fallback;
};
const RAD = Math.PI / 180;
const OBL = 23.4397 * RAD;

// Real lunar phase and local sky orientation for today at dial minute m and location (lat, lon):
// Meeus/SunCalc solar & lunar equatorial coordinates give exact elongation, bright-limb angle chi
// and observer parallactic angle pa (Northern vs Southern hemisphere flip and local sky tilt).
const moonState = (minute, latDeg, lonDeg) => {
  const now = new Date();
  const date = new Date(now.getFullYear(), now.getMonth(), now.getDate(), 0, minute, 0);
  const d = date.getTime() / 86400000 - 10957.5;
  const Ms = RAD * (357.5291 + 0.98560028 * d);
  const Cs = RAD * (1.9148 * Math.sin(Ms) + 0.02 * Math.sin(2 * Ms) + 0.0003 * Math.sin(3 * Ms));
  const Ls = Ms + Cs + RAD * 102.9372 + Math.PI;
  const raS = Math.atan2(Math.sin(Ls) * Math.cos(OBL), Math.cos(Ls));
  const decS = Math.asin(Math.sin(OBL) * Math.sin(Ls));

  const Lm = RAD * (218.316 + 13.176396 * d);
  const Mm = RAD * (134.963 + 13.064993 * d);
  const Fm = RAD * (93.272 + 13.22935 * d);
  const lonM = Lm + RAD * 6.289 * Math.sin(Mm);
  const latM = RAD * 5.128 * Math.sin(Fm);
  const raM = Math.atan2(Math.sin(lonM) * Math.cos(OBL) - Math.tan(latM) * Math.sin(OBL), Math.cos(lonM));
  const decM = Math.asin(Math.sin(latM) * Math.cos(OBL) + Math.cos(latM) * Math.sin(OBL) * Math.sin(lonM));

  const cosPsi = Math.sin(decS) * Math.sin(decM) + Math.cos(decS) * Math.cos(decM) * Math.cos(raS - raM);
  const psi = Math.acos(Math.max(-1, Math.min(1, cosPsi)));
  const chi = Math.atan2(
    Math.cos(decS) * Math.sin(raS - raM),
    Math.sin(decS) * Math.cos(decM) - Math.cos(decS) * Math.sin(decM) * Math.cos(raS - raM),
  );
  const phi = latDeg * RAD;
  const lst = RAD * (280.16 + 360.9856235 * d) + lonDeg * RAD;
  const H = lst - raM;
  const sinAlt = Math.sin(phi) * Math.sin(decM) + Math.cos(phi) * Math.cos(decM) * Math.cos(H);
  // While the moon is up, tilt with its real sky hour angle; while below the horizon, hold its
  // local culmination orientation (preserving Northern/Southern hemisphere flip cleanly).
  const hUse = sinAlt > -0.1 ? H : 0;
  const pa = Math.atan2(Math.sin(hUse), Math.tan(phi) * Math.cos(decM) - Math.sin(decM) * Math.cos(hUse));
  const alpha = chi - pa;
  const s = Math.sin(psi);
  return {
    L: [-Math.sin(alpha) * s, Math.cos(alpha) * s, -Math.cos(psi)],
    lit: (1 - cosPsi) * 0.5,
    roll: pa,
  };
};

export function startSun() {
  const root = document.documentElement;
  const dial = document.getElementById('sun-dial');
  const canvas = dial?.querySelector('.sun-dial-gl');
  const field = dial?.querySelector('.sun-dial-field');
  const body = document.getElementById('sun-dial-body');
  if (!canvas || !field) return;
  const gl = canvas.getContext('webgl2', { alpha: true, premultipliedAlpha: true, antialias: false });
  if (!gl) return;
  const prog = createProgram(gl, FULLSCREEN_VS, FS, 'sun');
  if (!prog) return;
  const draw = fullscreen(gl);
  const still = matchMedia('(prefers-reduced-motion: reduce)');

  const moon = gl.createTexture();
  let moonOn = 0;
  const img = new Image();
  img.onload = () => {
    gl.bindTexture(gl.TEXTURE_2D, moon);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, img);
    gl.generateMipmap(gl.TEXTURE_2D);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    moonOn = 1;
    run();
  };

  let dpr = 1;
  let box = null;
  const measure = () => {
    dpr = Math.min(2, devicePixelRatio || 1);
    const r = canvas.getBoundingClientRect();
    canvas.width = Math.max(1, Math.round(r.width * dpr));
    canvas.height = Math.max(1, Math.round(r.height * dpr));
    const f = field.getBoundingClientRect();
    // The arc is the SVG's: a segment of a circle of radius 0.78444 of the chord, its centre
    // 0.78444 of the chord below the arc's top.
    box = { left: r.left, top: r.top, f, R: f.width * 0.78444, ball: body ? body.offsetWidth * 0.27 : 12.5 };
  };

  let hover = 0;
  let hovering = false;
  body?.addEventListener('pointerenter', () => ((hovering = true), run()));
  body?.addEventListener('pointerleave', () => ((hovering = false), run()));

  let raf = 0;
  let last = 0;
  const t0 = performance.now();
  const render = (ms) => {
    raf = 0;
    const moving = !still.matches;
    const dt = Math.min(0.05, last ? (ms - last) / 1000 : 0.016);
    last = ms;
    const goal = hovering || dial.classList.contains('is-dragging') ? 1 : 0;
    hover += (goal - hover) * (moving ? 1 - Math.exp(-dt / 0.12) : 1);

    const t = Number.parseFloat(dial.style.getPropertyValue('--t'));
    const h = Number.parseFloat(dial.style.getPropertyValue('--h'));
    const { f, left, top, R, ball } = box;
    const sx = f.left - left + (Number.isFinite(t) ? t : 0.5) * f.width;
    const sy = f.bottom - top - (Number.isFinite(h) ? h : 1) * f.height;
    const m = (Number.isFinite(t) ? t : 0.5) * 1440;
    const w = weatherNow;
    const veil = Math.min(0.92, w.cover * 0.55 + w.dark * 0.35 + w.fog * 0.5 + w.snow * 0.15);
    const ink = rgb(getComputedStyle(root).getPropertyValue('--color-muted'), [0.45, 0.45, 0.45]);

    gl.viewport(0, 0, canvas.width, canvas.height);
    gl.clearColor(0, 0, 0, 0);
    gl.clear(gl.COLOR_BUFFER_BIT);
    gl.useProgram(prog.program);
    const u = prog.u;
    gl.uniform2f(u.uRes, canvas.width, canvas.height);
    gl.uniform1f(u.uDpr, dpr);
    gl.uniform2f(u.uC, f.left - left + f.width / 2, f.top - top + R);
    gl.uniform1f(u.uR, R);
    gl.uniform1f(u.uRail, f.bottom - top);
    gl.uniform2f(u.uEnds, f.left - left, f.right - left);
    gl.uniform2f(u.uSun, sx, sy);
    gl.uniform1f(u.uRadius, ball);
    gl.uniform1f(u.uTime, moving ? (ms - t0) / 1000 : 20);
    gl.uniform1f(u.uNight, dial.dataset.sky === 'night' ? 1 : 0);
    const se = Number.parseFloat(dial.style.getPropertyValue('--e'));
    gl.uniform1f(u.uE, Number.isFinite(se) ? se : Math.sin((Math.PI * (m - 405)) / 750));
    gl.uniform1f(u.uHover, hover);
    gl.uniform1f(u.uVeil, veil);
    gl.uniform1f(u.uFlash, w.flash || 0);
    gl.uniform1f(u.uHeat, moving ? w.heat : 0);
    const lat = Number.parseFloat(dial.dataset.lat);
    const lon = Number.parseFloat(dial.dataset.lon);
    const lunar = moonState(
      m,
      Number.isFinite(lat) ? lat : 45,
      Number.isFinite(lon) ? lon : (-new Date().getTimezoneOffset() / 60) * 15,
    );
    gl.uniform3fv(u.uMoonL, lunar.L);
    gl.uniform1f(u.uMoonLit, lunar.lit);
    gl.uniform1f(u.uMoonRoll, lunar.roll);
    gl.uniform1f(u.uMoonOn, moonOn);
    gl.uniform3fv(u.uMuted, ink);
    gl.activeTexture(gl.TEXTURE0);
    gl.bindTexture(gl.TEXTURE_2D, moon);
    gl.uniform1i(u.uMoon, 0);
    draw();

    if (moving && !document.hidden) raf = requestAnimationFrame(render);
  };
  const run = () => {
    if (!raf) raf = requestAnimationFrame(render);
  };

  canvas.hidden = false;
  dial.classList.add('gl');
  measure();
  img.src = '/moon.webp';
  addEventListener('resize', () => {
    measure();
    run();
  });
  document.addEventListener('visibilitychange', () => {
    last = 0;
    if (!document.hidden) run();
  });
  still.addEventListener('change', run);
  // A still frame is redrawn whenever the dial moves.
  new MutationObserver(() => still.matches && run()).observe(dial, { attributes: true });
  canvas.addEventListener('webglcontextlost', (e) => {
    e.preventDefault();
    cancelAnimationFrame(raf);
    raf = 0;
    dial.classList.remove('gl');
    canvas.hidden = true;
  });
  run();
}
