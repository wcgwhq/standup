// The sky outside the window, drawn behind the page with WebGL2.
//
// SunDial.astro sets data-weather on <html> (from /weather, or ?weather= to preview) and keeps the
// page's light in CSS: --sun-x, --sun-y (where the sun or moon is), data-sky (day or night) and the
// dial's --t (the time of day). Each frame this renders, in order:
//   1. the air, at low resolution: clouds raymarched through a slab of noise and lit from the sun,
//      ground fog the eye looks into, high cirrus. Each frame starts its rays at a new offset and
//      blends with the last, so a few cheap frames add up to a clean one.
//   2. light shafts: the gaps in the cloud seen from the sun, blurred along its rays.
//   3. the sky at full resolution: its gradient for the hour, the sun's glow, stars, lightning in
//      the cloud, fog drifting close by, the heat over the horizon, snow settling on the rail.
//   4. what falls through it: rain streaks and snow in depth, as instanced particles; the bolt.
//   5. the glass: drops that run down it and leave a wet trail, or frost grown in from the edges,
//      each refracting the sky behind.
// The horizon haze in front of the page (#sky-haze-weather) gets the same band near the dial.
// Without WebGL2 nothing is drawn and the CSS sky (glow, rays, stars) stays. Reduced motion draws
// one still frame; a hidden tab stops. The eye turns a degree or two toward the mouse.

import { FULLSCREEN_VS, bindTex, createProgram, dropTarget, fullscreen, target } from './gl.js';

// Each kind of weather as numbers the shaders read. A change of kind eases from one set to the next.
const BASE = {
  cover: 0, // how much of the sky the cloud covers
  puff: 0.5, // 1: heaped cumulus; 0: a flat layer
  base: 1.3, // cloud base and thickness, in the scene's units (about a kilometre)
  thick: 1.6,
  dense: 1, // how much light the cloud stops
  dark: 0, // storm grey
  wind: 0.2,
  gust: 0,
  fog: 0,
  rain: 0,
  snow: 0,
  glass: 0,
  frost: 0,
  heat: 0,
  cirrus: 0,
  blue: 1, // how much clear sky shows between clouds
  motes: 0,
};
const KINDS = {
  clear: { cirrus: 0.35 },
  cloudy: { cover: 0.38, puff: 1, base: 1.6, thick: 1.4, dense: 1, wind: 0.35, cirrus: 0.45 },
  overcast: {
    cover: 0.84,
    puff: 0.42,
    base: 1.0,
    thick: 1.3,
    dense: 0.85,
    dark: 0.16,
    blue: 0.1,
    wind: 0.25,
  },
  fog: { fog: 1, cover: 0.7, puff: 0.1, base: 0.9, thick: 1.2, dense: 0.4, blue: 0.15, wind: 0.12 },
  drizzle: {
    cover: 0.9,
    puff: 0.3,
    thick: 1.4,
    dense: 0.7,
    dark: 0.35,
    blue: 0.05,
    rain: 0.3,
    glass: 0.55,
    wind: 0.3,
  },
  rain: {
    cover: 0.97,
    puff: 0.35,
    thick: 1.8,
    dense: 0.9,
    dark: 0.6,
    blue: 0,
    rain: 0.75,
    glass: 1,
    wind: 0.45,
  },
  thunder: {
    cover: 0.95,
    puff: 0.75,
    thick: 2.6,
    dense: 1.2,
    dark: 0.85,
    blue: 0,
    rain: 0.8,
    glass: 1,
    wind: 0.5,
  },
  storm: {
    cover: 1,
    puff: 0.5,
    thick: 2.2,
    dense: 1.1,
    dark: 0.9,
    blue: 0,
    rain: 1,
    glass: 1,
    wind: 1.8,
    gust: 1,
  },
  snow: {
    cover: 0.93,
    puff: 0.2,
    thick: 1.4,
    dense: 0.6,
    dark: 0.15,
    blue: 0.05,
    snow: 0.6,
    frost: 0.6,
    wind: 0.2,
  },
  snowstorm: {
    cover: 1,
    puff: 0.3,
    thick: 1.6,
    dense: 0.8,
    dark: 0.3,
    blue: 0,
    snow: 1,
    fog: 0.9,
    frost: 1,
    wind: 2.2,
    gust: 1,
  },
  heatwave: { heat: 1, cirrus: 0.15, motes: 1 },
};
const BOLTS = { thunder: [4, 11], storm: [7, 16] };
const KEYS = Object.keys(BASE);
const params = (kind) => ({ ...BASE, ...(KINDS[kind] || KINDS.clear) });

// The sky's colours by the sun's height (-1 midnight, 0 on the horizon, 1 noon):
// [height, zenith, horizon, sunlight].
const LIGHT = [
  [-1, [0.02, 0.03, 0.07], [0.05, 0.06, 0.11], [0.5, 0.58, 0.78]],
  [-0.16, [0.03, 0.04, 0.1], [0.09, 0.09, 0.17], [0.5, 0.58, 0.78]],
  [-0.06, [0.09, 0.11, 0.27], [0.5, 0.3, 0.38], [0.9, 0.4, 0.3]],
  [0, [0.2, 0.27, 0.52], [0.98, 0.56, 0.36], [1, 0.45, 0.2]],
  [0.12, [0.27, 0.42, 0.74], [1, 0.76, 0.56], [1, 0.66, 0.4]],
  [0.35, [0.24, 0.47, 0.84], [0.72, 0.83, 0.95], [1, 0.9, 0.76]],
  [1, [0.2, 0.45, 0.86], [0.68, 0.81, 0.95], [1, 0.97, 0.93]],
];
const lerp = (a, b, t) => a + (b - a) * t;
const mix3 = (a, b, t) => a.map((v, i) => lerp(v, b[i], t));
const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
const smooth = (a, b, v) => {
  const t = clamp((v - a) / (b - a), 0, 1);
  return t * t * (3 - 2 * t);
};
const lightAt = (e) => {
  for (let i = 1; i < LIGHT.length; i++) {
    if (e <= LIGHT[i][0]) {
      const [e0, z0, h0, s0] = LIGHT[i - 1];
      const [e1, z1, h1, s1] = LIGHT[i];
      const t = (e - e0) / (e1 - e0);
      return [mix3(z0, z1, t), mix3(h0, h1, t), mix3(s0, s1, t)];
    }
  }
  return LIGHT[LIGHT.length - 1].slice(1);
};

const HEADER = `#version 300 es
precision highp float;
precision highp sampler2D;
in vec2 vUv;
out vec4 o;
float hash12(vec2 p) { vec3 q = fract(vec3(p.xyx) * 0.1031); q += dot(q, q.yzx + 33.33); return fract((q.x + q.y) * q.z); }
vec2 hash22(vec2 p) { vec3 q = fract(vec3(p.xyx) * vec3(0.1031, 0.103, 0.0973)); q += dot(q, q.yzx + 33.33); return fract((q.xx + q.yz) * q.zy); }
vec3 hash32(vec2 p) { vec3 q = fract(vec3(p.xyx) * vec3(0.1031, 0.103, 0.0973)); q += dot(q, q.yxz + 33.33); return fract((q.xxy + q.yzz) * q.zyx); }
float ign(vec2 p) { return fract(52.9829189 * fract(dot(p, vec2(0.06711056, 0.00583715)))); }
`;

// Value noise from a 256² texture: R is random, G is R shifted by (37, 239), so one bilinear fetch
// gives two z-slices of 3D noise.
const NOISE = `
uniform sampler2D uNoise;
float noise(vec3 x) {
  vec3 p = floor(x), f = fract(x);
  f = f * f * (3.0 - 2.0 * f);
  vec2 uv = (p.xy + vec2(37.0, 239.0) * p.z) + f.xy;
  vec2 rg = textureLod(uNoise, (uv + 0.5) / 256.0, 0.0).rg;
  return mix(rg.x, rg.y, f.z);
}
float noise2(vec2 x) { vec2 i = floor(x), f = fract(x); return textureLod(uNoise, (i + f * f * (3.0 - 2.0 * f) + 0.5) / 256.0, 0.0).b; }
float fbm2(vec2 p) { float v = 0.0, a = 0.5; for (int i = 0; i < 5; i++) { v += a * noise2(p); p = mat2(1.6, 1.2, -1.2, 1.6) * p; a *= 0.5; } return v; }
`;

// 1. The air: clouds, fog and cirrus, premultiplied, at low resolution, accumulated over frames.
const AIR_FS = `${HEADER}${NOISE}
uniform sampler2D uPrev;
uniform vec2 uRes;
uniform float uAsp, uH, uK, uTime, uFrame, uBlend, uSteps;
uniform vec2 uLook;
uniform vec3 uSunDir, uSunCol, uAmbTop, uAmbBot, uHaze, uFogCol, uWind;
uniform float uCover, uPuff, uBase, uThick, uDense, uDark, uFog, uCirrus, uSunI;

float shape(float h) {
  // Heaped cumulus: a flat base, then a dome. A layer: thin top and bottom.
  float cu = smoothstep(0.0, 0.1, h) * smoothstep(1.0, 0.35, h);
  float st = smoothstep(0.0, 0.25, h) * smoothstep(1.0, 0.45, h);
  return mix(st, cu, uPuff);
}
float cloud(vec3 p, bool fine) {
  float h = (p.y - uBase) / uThick;
  if (h <= 0.0 || h >= 1.0) return 0.0;
  vec3 q = p + uWind;
  q.y += uTime * 0.004;
  float b = noise(q * vec3(0.36, 0.5, 0.36)) * 0.56 + noise(q * 0.85 + 3.1) * 0.29 + noise(q * 1.83 + 7.7) * 0.15;
  // A layer breaks into cells and rolls (stratocumulus), not one smooth sheet.
  float layer = (1.0 - uPuff) * 0.85;
  if (layer > 0.001) b = mix(b, b * 0.62 + noise(q * vec3(1.25, 0.8, 1.25) + 11.0) * 0.38, layer);
  b = clamp((b - 0.5) * 1.9 + 0.5, 0.0, 1.0);
  float c = uCover * shape(h);
  float d = (b - (1.0 - c)) / max(c, 0.04);
  if (d <= 0.0) return 0.0;
  d = clamp(d, 0.0, 1.0);
  if (fine) {
    vec3 r = q * 4.4 + vec3(0.0, uTime * 0.04, 0.0);
    float n = noise(r) * 0.55 + noise(r * 2.13) * 0.3 + noise(r * 4.31) * 0.15;
    // Billows on the tops, wisps at the base.
    n = mix(n, 1.0 - n, smoothstep(0.1, 0.4, h));
    float m = 0.42 * (0.55 + 0.45 * uPuff);
    d = clamp((d - n * m) / (1.0 - n * m), 0.0, 1.0);
  }
  return d * smoothstep(0.0, 0.05, h);
}
float hg(float mu, float g) { float g2 = g * g; return (1.0 - g2) / pow(1.0 + g2 - 2.0 * g * mu, 1.5); }

void main() {
  vec2 uv = vUv;
  vec3 rd = normalize(vec3((uv.x - 0.5) * uAsp * uK + uLook.x, (uv.y - uH) * uK + uLook.y, 1.0));
  vec3 ro = vec3(0.0, 0.03, 0.0);
  float jit = fract(ign(gl_FragCoord.xy) + uFrame * 0.618034);
  float mu = dot(rd, uSunDir);
  vec3 col = vec3(0.0);
  float T = 1.0;

  // Ground fog: the eye is in it. Steps grow with distance.
  if (uFog > 0.001) {
    float t = 0.0;
    float ph = 0.55 + 1.4 * hg(mu, 0.55) * 0.25;
    for (int i = 0; i < 26; i++) {
      float dt = 0.07 * pow(1.16, float(i));
      vec3 p = ro + rd * (t + dt * jit);
      float lift = exp(-max(p.y, 0.0) / (0.22 + 0.25 * uFog));
      vec3 q = p * vec3(0.55, 1.6, 0.55) + uWind * vec3(0.9, 0.0, 0.5);
      float n = noise(q) * 0.62 + noise(q * 2.3 + 5.0) * 0.38;
      float dens = uFog * lift * (0.04 + 1.5 * smoothstep(0.4, 0.85, n));
      float ts = exp(-dens * dt);
      // Banks are lit on top and grey in their folds.
      vec3 L = uFogCol * (0.7 + 0.75 * n * n) + uSunCol * uSunI * ph * 0.15;
      col += T * L * (1.0 - ts);
      T *= ts;
      t += dt;
      if (T < 0.02 || t > 40.0) break;
    }
  }

  // The clouds: a slab of noise from uBase up, marched from where the ray enters it.
  if (rd.y > 0.003 && uCover > 0.002 && T > 0.02) {
    float t0 = (uBase - ro.y) / rd.y;
    float t1 = (uBase + uThick - ro.y) / rd.y;
    float far = 60.0;
    if (t0 < far) {
      t1 = min(min(t1, t0 + 9.0 * uThick), far);
      // Seen through fog the deck shows no fine shape, and half the steps draw the same picture.
      float n = floor(uSteps * (1.0 - 0.5 * uFog));
      float dt = (t1 - t0) / n;
      float t = t0 + dt * jit;
      float ph = mix(mix(hg(mu, 0.62), hg(mu, -0.2), 0.55), 0.9, 0.75 * smoothstep(0.75, 1.0, uCover));
      float sig = 15.0 * uDense * (1.0 + uDark);
      for (int i = 0; i < 96; i++) {
        if (float(i) >= n || T < 0.015) break;
        vec3 p = ro + rd * t;
        float d = cloud(p, true);
        if (d > 0.002) {
          float fade = 1.0 - smoothstep(far * 0.45, far, t);
          float s = d * sig * fade;
          // Light from the sun: four samples toward it, further apart each time.
          float od = 0.0;
          for (int j = 1; j <= 4; j++) {
            float lj = float(j * j) * 0.07 * uThick;
            od += cloud(p + uSunDir * lj, false) * lj;
          }
          od *= sig * 0.8;
          float beer = exp(-od) + 0.45 * exp(-od * 0.22);
          float powder = 1.0 - 0.6 * exp(-s * 0.9);
          float h = clamp((p.y - uBase) / uThick, 0.0, 1.0);
          vec3 amb = mix(uAmbBot, uAmbTop, smoothstep(0.0, 1.0, h));
          // Thick grey weather keeps the sun out; only its edges let a little through.
          vec3 L = uSunCol * uSunI * (1.0 - 0.6 * smoothstep(0.8, 1.0, uCover)) * (1.0 - 0.85 * uDark) * beer * ph * powder + amb;
          float ts = exp(-s * dt);
          vec3 c = L * (1.0 - ts);
          // Far cloud fades into the haze along the horizon.
          float air = 1.0 - exp(-t * 0.045);
          c = mix(c, uHaze * (1.0 - ts), air * 0.85);
          col += T * c;
          T *= ts;
        }
        t += dt;
      }
    }
  }

  // Cirrus: thin strands high up, combed by the wind, lit through.
  if (rd.y > 0.01 && uCirrus > 0.001 && T > 0.05) {
    float t = 7.0 / rd.y;
    vec2 p = (rd.xz * t) * 0.05 + uWind.xz * 0.02;
    vec2 w = vec2(fbm2(p * 1.3), fbm2(p * 1.3 + 4.7));
    float s = fbm2(vec2(p.x * 1.4 + w.x * 1.6, p.y * 5.5 + w.y * 1.2));
    float a = smoothstep(0.52, 0.78, s) * uCirrus * (1.0 - smoothstep(25.0, 120.0, t)) * 0.55;
    vec3 c = mix(uAmbTop * 1.4 + 0.15, uSunCol * uSunI * (0.6 + 1.2 * hg(mu, 0.7) * 0.15), 0.6);
    col += T * c * a;
    T *= 1.0 - a;
  }

  vec4 cur = vec4(col, 1.0 - T);
  vec4 prev = texture(uPrev, uv);
  o = mix(prev, cur, uBlend);
}`;

// 2. Light shafts: how much open sky lies between each point and the sun.
const RAYS_FS = `${HEADER}
uniform sampler2D uAir;
uniform vec2 uSun;
uniform float uAsp, uFrame;
void main() {
  vec2 uv = vUv;
  vec2 d = (uSun - uv) / 48.0;
  float jit = fract(ign(gl_FragCoord.xy) + uFrame * 0.618034);
  vec2 p = uv + d * jit;
  float acc = 0.0, w = 1.0;
  for (int i = 0; i < 48; i++) {
    float a = textureLod(uAir, p, 0.0).a;
    float r = length((p - uSun) * vec2(uAsp, 1.0));
    acc += (1.0 - a) * exp(-r * 3.2) * w;
    w *= 0.982;
    p += d;
  }
  o = vec4(acc / 48.0);
}`;

// 3. The sky at full resolution, with the air and the shafts laid in.
const SKY_FS = `${HEADER}${NOISE}
uniform sampler2D uAir, uRays;
uniform vec2 uRes, uSun, uFlashP;
uniform float uAsp, uH, uTime, uDpr, uNight, uSunI, uFlash, uBlue, uSkyA, uRayI, uHeat, uFog, uSettle, uHorizonPx, uGlow, uDark, uFloor, uCeil;
uniform float uK, uBase, uThick, uCover, uPuff;
uniform vec2 uLook;
uniform vec3 uWind;
uniform vec3 uZenith, uHorizon, uSunCol, uFogCol, uGrey;

vec4 over(vec4 top, vec4 under) { return top + under * (1.0 - top.a); }

float star(vec2 px, float cell, float seed, float bright) {
  vec2 id = floor(px / cell);
  vec3 h = hash32(id + seed);
  if (h.z < 0.86) return 0.0;
  vec2 c = (id + 0.15 + h.xy * 0.7) * cell;
  float r = length(px - c) / uDpr;
  float mag = pow((h.z - 0.86) / 0.14, 3.0);
  float tw = 0.65 + 0.35 * sin(uTime * (1.5 + 4.0 * h.x) + h.y * 40.0);
  return exp(-r * r * (1.6 - mag * 0.9)) * (0.12 + 0.88 * mag) * tw * bright;
}

void main() {
  vec2 uv = vUv;
  vec2 px = gl_FragCoord.xy;
  float up = clamp((uv.y - uH) / (1.0 - uH), 0.0, 1.0);
  float sd = length((uv - uSun) * vec2(uAsp, 1.0));

  // The heat bends the light over the horizon.
  vec2 suv = uv;
  if (uHeat > 0.0) {
    float band = exp(-max(uv.y - uH, 0.0) * 9.0);
    suv.x += (noise2(vec2(px.x * 0.02 / uDpr, px.y * 0.12 / uDpr - uTime * 3.0)) - 0.5) * 0.004 * uHeat * band;
    suv.y += (noise2(vec2(px.x * 0.015 / uDpr + 40.0, px.y * 0.09 / uDpr - uTime * 2.4)) - 0.5) * 0.006 * uHeat * band;
  }

  // The open sky: deep overhead, pale toward the horizon; grey in bad weather.
  vec3 zen = mix(uGrey, uZenith, uBlue);
  vec3 hor = mix(uGrey * 1.08, uHorizon, uBlue);
  vec3 sky = mix(hor, zen, pow(up, 0.55));
  sky = mix(sky, vec3(1.0, 0.97, 0.9), uHeat * 0.6 * (1.0 - 0.55 * up));
  float skyA = uSkyA * mix(0.5, 1.0, pow(up, 0.7));
  vec4 o2 = vec4(sky * skyA, skyA);

  // Stars, then the sun's (or moon's) glow.
  if (uNight > 0.0) {
    // They turn with the eye, as the clouds do.
    vec2 turn = uLook / uK;
    vec2 sp = px + turn * uRes.y;
    vec2 suv2 = uv + turn * vec2(1.0 / uAsp, 1.0);
    float s = star(sp, 7.0 * uDpr, 0.0, 1.0) + star(sp, 13.0 * uDpr, 17.0, 1.0) + star(sp, 3.5 * uDpr, 41.0, 0.45);
    float band = exp(-pow(dot(suv2 - vec2(0.5, 0.7), normalize(vec2(0.6, -1.0))) * 3.2, 2.0));
    float milky = band * fbm2(sp / uDpr * 0.012) * 0.22;
    s += star(sp, 2.5 * uDpr, 93.0, 0.5) * band;
    float a = (s + milky) * uNight * smoothstep(0.0, 0.25, up) * uBlue;
    o2 = over(vec4(vec3(0.92, 0.95, 1.0) * a, a * 0.9), o2);
  }
  float glow = uSunI * uGlow * (0.55 * exp(-sd * 2.4) + 0.5 * exp(-sd * 9.0) + 0.6 * exp(-sd * 30.0));
  // In fog the sun is a wide pale halo.
  glow += uSunI * uFog * (1.0 - uNight) * 0.35 * exp(-sd * 3.5);
  glow *= mix(1.0, 2.8, uHeat);
  vec3 gc = mix(uSunCol, vec3(1.0), 0.25 * uHeat);
  o2 = over(vec4(gc * glow, clamp(glow, 0.0, 1.0) * 0.6), o2);

  // The air laid over it. The clouds are marched at low resolution; here, at full resolution,
  // the same moving air gives their edges and undersides fine relief, so they stay sharp on a
  // phone's dense screen. It fades with distance, where it would only shimmer.
  vec4 air = texture(uAir, suv);
  if (air.a > 0.004 && uCover > 0.01) {
    vec3 rd = normalize(vec3((uv.x - 0.5) * uAsp * uK + uLook.x, (uv.y - uH) * uK + uLook.y, 1.0));
    if (rd.y > 0.004) {
      float t = (uBase + 0.2 * uThick - 0.03) / rd.y;
      vec3 q = rd * t + uWind;
      q.y += uTime * 0.004;
      // Far away the relief is coarser, so it keeps about the same size on screen and never
      // shimmers; each pixel keeps its own scale, so the wind moves it smoothly.
      vec3 r = (q * 4.4 + vec3(0.0, uTime * 0.04, 0.0)) * clamp(9.0 / t, 0.22, 1.0);
      float n = noise(r * 1.7) * 0.5 + noise(r * 3.6 + 2.3) * 0.3 + noise(r * 7.9 + 5.1) * 0.2;
      float near = 1.0 - 0.6 * smoothstep(8.0, 50.0, t);
      // Edges fray and fill in; the body takes light and shade in its folds.
      float edge = 1.0 - smoothstep(0.5, 0.99, air.a);
      float a = clamp(air.a + (n - 0.5) * 1.1 * edge * near * (0.5 + 0.5 * air.a), 0.0, 1.0);
      vec3 col = air.rgb / air.a;
      col *= 1.0 + (n - 0.5) * (0.32 + 0.08 * (1.0 - uPuff)) * near;
      air = vec4(col * a, a);
    }
  }
  // Lightning inside the cloud: brightest where it struck, filling the thick cloud around.
  if (uFlash > 0.0) {
    float fd = length((uv - uFlashP) * vec2(uAsp, 1.0));
    float n = 0.6 + 0.8 * noise2(px / uDpr * 0.02 + uTime);
    vec3 fl = vec3(0.82, 0.86, 1.0) * uFlash * (0.25 + 2.2 * exp(-fd * 4.0) * n);
    air.rgb += fl * air.a * air.a;
    o2.rgb += fl * 0.2 * o2.a;
  }
  vec4 c = over(air, o2);

  // Shafts of light through the gaps, strongest with the sun low.
  float rays = texture(uRays, uv).r;
  float ra = rays * uRayI * smoothstep(0.0, 0.08, up + 0.04);
  c.rgb += uSunCol * ra;
  c.a = clamp(c.a + ra * 0.25, 0.0, 1.0);

  // Fog close by: banks drifting past at three distances, bright where they billow and grey in
  // the gaps between them.
  if (uFog > 0.0) {
    vec2 q = px / uDpr;
    float lit = 0.0, gap = 0.0;
    for (int i = 0; i < 3; i++) {
      float fi = float(i);
      float s = 0.0014 * (1.0 + fi * 0.9);
      vec2 p = vec2(q.x * s + uTime * (0.012 + 0.02 * fi), q.y * s * 2.4 + fi * 3.7);
      float n = fbm2(p + vec2(fbm2(p * 0.7 + fi), fbm2(p * 0.5 - fi)) * 1.1);
      float band = exp(-max(uv.y - uH, 0.0) * (1.6 - fi * 0.4));
      lit += smoothstep(0.46, 0.8, n) * band * (0.4 + 0.15 * fi);
      gap += smoothstep(0.42, 0.2, n) * band * 0.16;
    }
    gap = clamp(gap * uFog, 0.0, 0.35);
    c = over(vec4(uFogCol * 0.8 * gap, gap), c);
    lit = clamp(lit * uFog, 0.0, 0.9);
    c = over(vec4(min(uFogCol * 1.32, vec3(0.97)) * lit, lit), c);
  }

  // A heatwave's mirage: a shimmering strip along the horizon.
  if (uHeat > 0.0) {
    float y = (uHorizonPx - (uRes.y - px.y)) / uDpr;
    float band = exp(-max(y, 0.0) / 26.0) * step(0.0, y);
    float n = noise2(vec2(px.x / uDpr * 0.05 + uTime * 0.4, y * 0.6 - uTime * 3.0));
    float a = band * uHeat * (0.25 + 0.45 * n);
    c = over(vec4(mix(uHorizon, vec3(1.0), 0.6) * a, a), c);
  }

  // Snow settling along the rail.
  if (uSettle > 0.0) {
    float y = (uHorizonPx - (uRes.y - px.y)) / uDpr;
    float x = px.x / uDpr;
    float h = uSettle * (3.0 + 2.5 * noise2(vec2(x * 0.03, 3.0)) + 1.5 * noise2(vec2(x * 0.11, 9.0)));
    float a = smoothstep(h + 0.8, h - 0.4, y) * step(-1.0, y);
    vec3 s = mix(vec3(0.86, 0.89, 0.95), vec3(1.0), smoothstep(h - 2.5, h, y));
    c = over(vec4(s * a, a), c);
  }

  c.rgb += vec3(0.9, 0.92, 1.0) * uFlash * 0.06;
  // Bright cloud and glare roll off gently instead of clipping to white. The roll-off starts
  // early and runs long: sunlit cloud is two or three times brighter than the sky, and a short
  // one turned every sunlit top into the same flat white. A heatwave keeps its glare.
  vec3 u = c.rgb / max(c.a, 1e-4);
  float knee = mix(0.6, 0.78, uHeat);
  u = mix(u, knee + (1.0 - knee) * (1.0 - exp(-(u - knee) / (1.0 - knee))), step(knee, u));
  // The page's text must stay readable: by day no cloud is darker than a mid grey, by night
  // none brighter than one.
  float lum = dot(u, vec3(0.2126, 0.7152, 0.0722));
  float l = uNight > 0.5 ? uCeil * (1.0 - exp(-lum / uCeil)) : uFloor + (1.0 - uFloor) * lum;
  u *= l / max(lum, 1e-3);
  o = vec4(u * c.a, c.a);
}`;

// 4a. Rain: streaks as long as the drop travels in the eye's blink, far ones fine and faint.
// Nothing falls in step: big drops fall faster than small ones, gusts sweep across in bands
// (stronger here, weaker there), each drop catches the wind a little differently, and in a
// storm the rain comes in sheets.
const RAIN_VS = `#version 300 es
precision highp float;
uniform vec2 uView;
uniform float uTime, uAmount, uWindV, uWindS, uWindX, uHorizon, uLen;
out vec2 vQ;
out float vA;
float h(float n) { return fract(sin(n) * 43758.5453123); }
float vn(vec2 p) {
  vec2 i = floor(p), f = fract(p);
  f = f * f * (3.0 - 2.0 * f);
  float n = dot(i, vec2(1.0, 57.0));
  return mix(mix(h(n), h(n + 1.0), f.x), mix(h(n + 57.0), h(n + 58.0), f.x), f.y);
}
void main() {
  float id = float(gl_InstanceID);
  vec2 corner = vec2(float(gl_VertexID & 1), float(gl_VertexID >> 1)) * 2.0 - 1.0;
  float h1 = h(id * 1.137 + 0.3), h2 = h(id * 7.31 + 1.7), h3 = h(id * 3.71 + 4.2), h4 = h(id * 9.17 + 2.3);
  float h5 = h(id * 5.71 + 3.9), h6 = h(id * 2.93 + 6.1);
  if (h4 > uAmount) { gl_Position = vec4(2.0, 2.0, 2.0, 1.0); return; }
  float z = pow(h1, 1.7);
  float drop = mix(0.78, 1.22, h5);
  float vy = mix(700.0, 2100.0, z) * drop;
  float len = mix(10.0, 64.0, z) * uLen * drop;
  float wid = mix(0.55, 1.6, z);
  float soft = smoothstep(0.82, 1.0, z);
  wid *= 1.0 + soft * 1.8;
  float period = uHorizon + len + 40.0;
  float y = mod(h2 * period + uTime * vy, period) - len;
  float span = uView.x + 400.0;
  float bx = h3 * span + uWindX * mix(0.45, 1.25, z);
  float dir0 = uWindS < 0.0 ? -1.0 : 1.0;
  float gust = 0.55 + 0.9 * vn(vec2(bx * 0.0016 - uTime * 0.35 * dir0, y * 0.0009 + uTime * 0.1));
  float vx = uWindS * mix(0.45, 1.25, z) * gust * mix(0.85, 1.15, h6) + (h6 - 0.5) * 40.0;
  float x = mod(bx + vx * (y + len) / vy, span) - 200.0;
  vec2 dir = normalize(vec2(vx, vy));
  vec2 side = vec2(-dir.y, dir.x);
  vec2 head = vec2(x, y);
  vec2 p = head - dir * len * (0.5 - 0.5 * corner.y) + side * corner.x * (wid + 1.0);
  vQ = vec2(corner.x * (wid + 1.0) / wid, corner.y);
  float storm = clamp(abs(uWindS) / 350.0, 0.0, 1.0) * 0.8;
  float sheet = vn(vec2(bx * 0.0009 - uTime * 0.25 * dir0, uTime * 0.05 + 3.0));
  vA = mix(0.16, 0.42, z) * (1.0 - soft * 0.55) * step(p.y, uHorizon) * mix(1.0, 0.35 + 1.1 * sheet, storm);
  vec2 c = p / uView * 2.0 - 1.0;
  gl_Position = vec4(c.x, -c.y, 0.0, 1.0);
}`;
const RAIN_FS = `#version 300 es
precision highp float;
in vec2 vQ;
in float vA;
out vec4 o;
uniform vec3 uCol;
uniform float uFlash;
void main() {
  float across = exp(-vQ.x * vQ.x * 2.2);
  float along = smoothstep(-1.0, -0.2, vQ.y) * smoothstep(1.0, 0.75, vQ.y);
  float a = vA * across * along * (1.0 + uFlash * 1.8);
  o = vec4(mix(uCol, vec3(1.0), uFlash * 0.5) * a, a);
}`;

// 4b. Snow, and in a heatwave dust: far flakes sharp and small, near ones large and out of focus.
const FLAKE_VS = `#version 300 es
precision highp float;
uniform vec2 uView;
uniform float uTime, uAmount, uWindV, uWindS, uWindX, uHorizon, uMode, uStreak;
out vec2 vQ;
out float vA, vSoft, vStretch, vSeed, vSpin;
float h(float n) { return fract(sin(n) * 43758.5453123); }
float vn(vec2 p) {
  vec2 i = floor(p), f = fract(p);
  f = f * f * (3.0 - 2.0 * f);
  float n = dot(i, vec2(1.0, 57.0));
  return mix(mix(h(n), h(n + 1.0), f.x), mix(h(n + 57.0), h(n + 58.0), f.x), f.y);
}
void main() {
  float id = float(gl_InstanceID);
  vec2 corner = vec2(float(gl_VertexID & 1), float(gl_VertexID >> 1)) * 2.0 - 1.0;
  float h1 = h(id * 1.137 + 0.3), h2 = h(id * 7.31 + 1.7), h3 = h(id * 3.71 + 4.2), h4 = h(id * 9.17 + 2.3), h5 = h(id * 4.13 + 8.1);
  if (h4 > uAmount) { gl_Position = vec4(2.0, 2.0, 2.0, 1.0); return; }
  float z = pow(h1, 1.6);
  float dust = uMode;
  float size = mix(1.8, 7.0, z);
  float bokeh = smoothstep(0.86, 1.0, z) * (1.0 - dust);
  size = mix(size, mix(12.0, 30.0, h5), bokeh);
  size *= mix(1.0, 0.7, dust);
  float h6 = h(id * 2.93 + 6.1);
  // Flakes fall at their own pace: a dense clump drops, a loose star drifts.
  float vy = mix(24.0, 95.0, z) * mix(0.6, 1.4, h6) * (1.0 + abs(uWindV) * 0.0012) * (1.0 - dust * 1.15);
  // Each flake is born and lost well beyond the window, further than an eddy can carry it.
  float period = uHorizon + 200.0;
  float y = mod(h2 * period + uTime * vy, period) - 100.0;
  float span = uView.x + 400.0;
  float bx = h3 * span + uWindX * mix(0.35, 1.2, z);
  // The air turns in slow eddies, and flakes near each other turn together, sometimes lifting.
  vec2 q = vec2(bx, y) * 0.0035 + vec2(-uTime * 0.07, uTime * 0.05);
  vec2 eddy = (vec2(vn(q), vn(q + 17.3)) - 0.5) * mix(30.0, 90.0, z) * (1.0 + abs(uWindS) * 0.002);
  // Gusts sweep across in bands; each flake also flutters on its own, never quite repeating.
  float dir0 = uWindS < 0.0 ? -1.0 : 1.0;
  float gust = vn(vec2(bx * 0.0014 - uTime * 0.3 * dir0, uTime * 0.07 + 5.0)) - 0.5;
  float sway = (sin(uTime * mix(0.5, 1.3, h5) + h2 * 6.283) * 0.6 + sin(uTime * mix(1.7, 2.9, h6) + h3 * 9.0) * 0.4) * mix(4.0, 22.0, z);
  float x = mod(bx + sway + eddy.x + uWindS * gust * mix(0.35, 1.2, z) * 1.2, span) - 200.0;
  y += eddy.y * 0.6;
  vec2 vel = vec2(uWindV * mix(0.35, 1.2, z) * (1.0 + gust), vy);
  float st = uStreak * length(vel) * 0.022 * (1.0 - bokeh);
  vec2 dir = normalize(vel + vec2(0.0, 0.001));
  vec2 side = vec2(-dir.y, dir.x);
  vec2 p = vec2(x, y) + side * corner.x * size + dir * corner.y * (size + st);
  vQ = corner;
  vSeed = h5 * 40.0;
  // And it tumbles as it falls.
  vSpin = uTime * mix(-1.6, 1.6, h6);
  vStretch = (size + st) / size;
  vSoft = mix(mix(0.55, 0.8, h3), 0.95, bokeh);
  vA = mix(mix(0.5, 0.95, z) * mix(0.7, 1.0, h2), 0.22, bokeh) * step(p.y, uHorizon);
  if (dust > 0.5) vA = 0.5 + 0.5 * sin(uTime * (1.0 + 2.0 * h5) + h3 * 30.0);
  vec2 c = p / uView * 2.0 - 1.0;
  gl_Position = vec4(c.x, -c.y, 0.0, 1.0);
}`;
const FLAKE_FS = `#version 300 es
precision highp float;
in vec2 vQ;
in float vA, vSoft, vStretch, vSeed, vSpin;
out vec4 o;
uniform vec3 uCol;
uniform float uMode;
uniform vec2 uSunPx;
void main() {
  float a;
  if (vStretch > 1.05) {
    // Blurred by its own speed: a soft streak, fading at both ends, its light spread along it.
    float across = 1.0 - smoothstep(0.0, 1.0, abs(vQ.x));
    float along = 1.0 - smoothstep(0.2, 1.0, abs(vQ.y));
    a = across * along * inversesqrt(vStretch) * 0.8;
  } else {
    // A flake is a ragged clump of crystals, not a dot.
    float an = atan(vQ.y, vQ.x) + vSpin;
    float rag = 1.0 + 0.14 * sin(an * 3.0 + vSeed) + 0.08 * sin(an * 5.0 + vSeed * 1.7);
    a = 1.0 - smoothstep(1.0 - vSoft, 1.0, length(vQ) * rag);
    a *= a;
  }
  float r = length(vQ);
  // An out-of-focus flake is a disc with a faint brighter rim.
  a *= mix(1.0, 0.75 + 0.35 * smoothstep(0.5, 0.95, r), step(0.9, vSoft));
  a *= vA;
  if (uMode > 0.5) {
    float near = exp(-length(gl_FragCoord.xy - uSunPx) / 420.0);
    a *= 0.25 + 1.6 * near;
  }
  o = vec4(uCol * a, a);
}`;

// 4c. Lightning: each segment a quad, brightest along its spine.
const BOLT_VS = `#version 300 es
precision highp float;
in vec2 p;
in vec2 q;
uniform vec2 uView;
out vec2 vQ;
void main() {
  vQ = q;
  vec2 c = p / uView * 2.0 - 1.0;
  gl_Position = vec4(c.x, -c.y, 0.0, 1.0);
}`;
const BOLT_FS = `#version 300 es
precision highp float;
in vec2 vQ;
out vec4 o;
uniform float uA, uCore;
void main() {
  float x = abs(vQ.x);
  float core = exp(-x * x * uCore);
  float a = uA * vQ.y * core;
  o = vec4(mix(vec3(0.62, 0.68, 1.0), vec3(1.0), core) * a, a * 0.9);
}`;

// 5. The glass: drops running down it with their wet trails, or frost, refracting the sky behind.
const GLASS_FS = `${HEADER}${NOISE}
uniform sampler2D uScene;
uniform vec2 uRes;
uniform float uDpr, uTime, uGlass, uFrost, uFrostGrow, uLightPaper, uAsp, uColW, uHorizonPx;
uniform vec2 uSunPx;

// One layer of drops. p is in CSS px, y down. Each column of cells scrolls slowly down; in each
// cell one drop sits, then gives way and slides, so it moves in fits. Behind it a wet streak and
// a line of droplets it left. Returns (refraction offset in px, drop mask, trail mask).
vec4 runLayer(vec2 p, vec2 cell, float rate, float rMin, float rMax, float seed, float amount) {
  float col = floor(p.x / cell.x);
  // Each column of the pane runs at its own pace, so no two streams keep step.
  rate *= mix(0.5, 1.6, hash12(vec2(col, seed + 3.7)));
  float stride = 0.55;
  float scroll = uTime * rate * stride;
  vec2 q = vec2(p.x / cell.x, p.y / cell.y - scroll + hash12(vec2(col, seed)) * 7.0);
  vec2 id = floor(q);
  vec2 f = fract(q) - 0.5;
  vec3 r = hash32(id + seed);
  if (r.x > amount) return vec4(0.0);
  // A drop that sits creeps down a little, never up.
  float tau = uTime * rate * (0.75 + 0.25 * r.y) + r.z * 7.0;
  float fr = fract(tau);
  float slide = smoothstep(0.55, 1.0, fr);
  float yl = stride * (slide - fr + 0.3);
  float R = mix(rMin, rMax, r.y);
  // The path wanders a little, the same way each time down.
  float wob = (r.z - 0.5) * 0.5 + 0.045 * sin(q.y * 4.0 + r.x * 6.0) + 0.012 * sin(q.y * 13.0 + r.y * 3.0);
  vec2 d = vec2(f.x - wob, f.y - yl) * cell;
  float moving = smoothstep(0.55, 0.7, fr) * (1.0 - smoothstep(0.92, 1.0, fr));
  vec2 dd = d / vec2(1.0, 1.0 + 0.35 * moving);
  float rr = R * (1.0 + 0.2 * clamp(dd.y / R, -1.0, 1.0));
  float dist = length(dd) / rr;
  float drop = smoothstep(1.0, 0.86, dist);
  vec2 off = drop * (dd / rr) * R * 1.6;
  // The trail above: the streak it wets, and droplets left along it.
  float up = -d.y;
  float trail = 0.0;
  if (up > 0.0) {
    float len = cell.y * stride * 1.1;
    float fade = 1.0 - smoothstep(len * 0.2, len, up);
    float w = R * 0.45 * fade;
    float streak = smoothstep(w, w * 0.3, abs(d.x)) * fade * 0.8;
    float sp = R * 1.7;
    float k = floor(up / sp);
    vec3 b = hash32(vec2(k, id.x * 13.0 + id.y) + seed);
    vec2 bc = vec2((b.x - 0.5) * R * 0.5, (fract(up / sp) - 0.5) * sp);
    float br = R * mix(0.22, 0.48, b.y) * fade * step(0.2, b.z);
    float bead = smoothstep(br, br * 0.6, length(vec2(d.x, 0.0) - vec2(bc.x, -bc.y)));
    trail = max(streak, bead);
    off += bead * (vec2(d.x, 0.0) - vec2(bc.x, -bc.y)) * 1.4 + vec2(d.x, 0.0) * streak * 0.3;
  }
  return vec4(off, drop, trail);
}

// How far into the pane frost has reached: 0 at the frame, 1 at its growing edge and beyond.
// It starts in the corners and along the bottom, where the glass is coldest.
float frostDepth(vec2 uv) {
  vec2 e = min(uv, 1.0 - uv) * vec2(uAsp, 1.0);
  e.y = min(uv.y * 2.4, (1.0 - uv.y) * 0.85);
  e.x *= 1.3;
  float k = 0.08;
  float h = clamp(0.5 + 0.5 * (e.y - e.x) / k, 0.0, 1.0);
  float d = mix(e.y, e.x, h) - k * h * (1.0 - h);
  vec2 s = uv * vec2(uAsp, 1.0);
  d += (fbm2(s * 2.6 + 11.0) - 0.5) * 0.16 + (fbm2(s * 9.0) - 0.5) * 0.05;
  return d / max(uFrostGrow, 1e-3);
}

// Frost on a pane is flat and thin: feathers of ice, each a straight stem with barbs set at
// the same angle toward its tip, crossing one another. p is from the feather's root in CSS px.
float feather(vec2 p, vec2 dir, float len, float sp, float seed) {
  float s = dot(p, dir);
  if (s < 0.0 || s > len) return 0.0;
  float t = abs(dot(p, vec2(-dir.y, dir.x)));
  float k = s / len;
  float w = len * 0.34 * smoothstep(0.0, 0.12, k) * pow(1.0 - k, 0.75);
  if (t > w + 1.5) return 0.0;
  float stem = 1.0 - smoothstep(0.35, 1.1 - 0.5 * k, t);
  float u = s - t * 0.6;
  float i = floor(u / sp + seed);
  float f = fract(u / sp + seed);
  float d = min(f, 1.0 - f) * sp * 0.857;
  float reach = w * mix(0.45, 1.0, hash12(vec2(i, seed * 91.0)));
  float barb = (1.0 - smoothstep(0.25, 0.85, d)) * (1.0 - smoothstep(0.7, 1.0, t / max(reach, 0.01)));
  return max(stem, barb * 0.75) * (1.0 - 0.5 * smoothstep(0.8, 1.0, k));
}
// A layer of feathers, one rooted in each cell, growing in from the frame and fanning out.
float lace(vec2 px, float ang, float cell, float seed) {
  vec2 id = floor(px / cell);
  float v = 0.0;
  for (int j = -1; j <= 1; j++) for (int i = -1; i <= 1; i++) {
    vec2 c = id + vec2(float(i), float(j));
    vec3 r = hash32(c + seed);
    vec2 root = (c + r.xy) * cell;
    float an = ang + (r.z - 0.5) * 2.2;
    float len = cell * mix(0.6, 0.98, fract(r.z * 7.3));
    v = max(v, feather(px - root, vec2(cos(an), sin(an)), len, mix(2.6, 4.2, r.x), r.y));
  }
  return v;
}

void main() {
  vec2 uv = vUv;
  vec2 px = vec2(gl_FragCoord.x, uRes.y - gl_FragCoord.y) / uDpr;
  vec2 res = uRes / uDpr;
  vec4 base = texture(uScene, uv);
  vec4 c = base;
  float horizon = uHorizonPx;

  if (uGlass > 0.0 && px.y < horizon) {
    // Fewer drops over the column of text.
    float colm = smoothstep(uColW * 0.5 - 60.0, uColW * 0.5 + 120.0, abs(px.x - res.x * 0.5));
    float amt = uGlass * mix(0.45, 1.0, colm);
    vec4 a = runLayer(px, vec2(58.0, 230.0), 0.16, 3.0, 5.4, 0.0, 0.75 * amt);
    vec4 b = runLayer(px + vec2(31.0, 0.0), vec2(38.0, 150.0), 0.22, 1.8, 3.4, 9.0, 0.65 * amt);
    vec4 l = a.z + a.w >= b.z + b.w ? a : b;
    float m = max(l.z, l.w);
    if (m > 0.0) {
      // A drop is a little lens: the sky behind it, turned over and drawn in.
      // The sky seen through it is turned over: bright below, darker above, with a dark rim
      // where the light bends away, a hard highlight where it comes in, and a lit crescent opposite.
      vec2 off = l.xy;
      vec2 n = off / max(length(off), 0.001) * min(length(off) / 5.0, 1.0);
      vec2 suv = uv + vec2(off.x, -off.y) * 2.5 / res;
      vec4 seen = textureLod(uScene, suv, 1.5);
      vec3 paper = uLightPaper > 0.5 ? vec3(0.95) : vec3(0.08);
      vec3 behind = seen.rgb + paper * (1.0 - seen.a);
      float lens = l.z;
      behind *= mix(1.0, 0.82 + 0.4 * smoothstep(-0.8, 0.8, n.y), lens);
      float rim = smoothstep(0.5, 1.0, length(n)) * lens;
      behind *= 1.0 - rim * (0.35 + 0.15 * smoothstep(0.0, -1.0, n.y));
      float spec = smoothstep(0.32, 0.05, length(n - vec2(-0.38, -0.5))) * lens;
      float crescent = smoothstep(0.25, 0.0, abs(length(n - vec2(0.0, 0.25)) - 0.62)) * step(0.2, n.y) * lens * 0.4;
      // The wet trail: a faint darker edge with a line of light along it.
      float wet = l.w * (1.0 - lens);
      behind *= 1.0 - wet * 0.11;
      behind += vec3(spec * 1.1 + crescent * 0.6);
      vec4 d = vec4(min(behind, vec3(1.2)), 1.0);
      c = mix(c, d, m * 0.92);
    }
  }

  if (uFrost > 0.0) {
    float depth = frostDepth(vec2(px.x / res.x, px.y / res.y));
    if (depth < 1.35) {
      // Near the frame the ice is a frosted crust of fine grains; past it feathers reach in,
      // only their tips at the growing edge.
      float crust = 1.0 - smoothstep(0.15, 0.85, depth);
      float reach = 1.0 - smoothstep(0.7, 1.35, depth);
      vec2 e = vec2(frostDepth(vec2((px.x + 4.0) / res.x, px.y / res.y)), frostDepth(vec2(px.x / res.x, (px.y + 4.0) / res.y))) - depth;
      float ang = atan(e.y, e.x);
      float big = reach > 0.0 ? lace(px, ang, 74.0, 3.0) * reach : 0.0;
      float small = lace(px + 17.0, ang + 0.4, 31.0, 11.0) * max(crust, reach * 0.6);
      float tiny = crust > 0.0 ? lace(px + 5.0, ang - 0.5, 12.0, 23.0) * crust : 0.0;
      float grain = smoothstep(0.55, 0.95, hash12(floor(px / 1.5))) * crust;
      float line = max(max(big, small * 0.85), tiny * 0.7);
      float mk = clamp(crust * 0.5 + line * 0.9 + grain * 0.25, 0.0, 1.0) * uFrost;
      vec4 blur = vec4(0.0);
      for (int i = 0; i < 6; i++) {
        float an = float(i) * 1.0472 + 0.5;
        blur += textureLod(uScene, uv + vec2(cos(an), sin(an)) * 6.0 / res, 3.0 + crust);
      }
      blur /= 6.0;
      vec3 ice = uLightPaper > 0.5 ? vec3(0.96, 0.975, 1.0) : vec3(0.5, 0.55, 0.64);
      float milk = mk * (0.45 + 0.55 * line);
      vec4 f = vec4(mix(blur.rgb, ice * max(blur.a, 0.7), milk), max(blur.a, milk * 0.92));
      // Against a pale sky the crystals show by a faint grey line where the light bends.
      if (uLightPaper > 0.5) f.rgb *= 1.0 - 0.07 * line * (1.0 - crust) * uFrost;
      float fern = line;
      vec2 cell = floor(px / 3.0);
      float sp = hash12(cell);
      float glit = step(0.992, sp) * pow(0.5 + 0.5 * sin(uTime * (1.0 + sp * 3.0) + sp * 80.0), 16.0) * (fern + crust) * uFrost;
      f.rgb += vec3(glit);
      f.a = max(f.a, glit);
      c = mix(c, f, smoothstep(0.0, 0.25, mk));
    }
  }
  // The canvas is premultiplied: no colour may be brighter than its own alpha. Chrome forgives
  // it; Safari on a 3x screen turns the excess into lime and cyan.
  c.a = clamp(c.a, 0.0, 1.0);
  o = vec4(clamp(c.rgb, vec3(0.0), vec3(c.a)), c.a);
}`;

// The weather as it stands this frame, for the sun on the dial (sun.js) to dim behind.
export const weatherNow = { ...BASE, flash: 0 };

export function startSky() {
  const root = document.documentElement;
  const canvas = document.getElementById('sky-layer-weather');
  const haze = document.getElementById('sky-haze-weather');
  const dial = document.getElementById('sun-dial');
  if (!canvas) return;
  // One WebGL context draws the sky offscreen and hands each frame to both canvases, the sky behind
  // the page and the haze in front of it, without copying it. Copying a WebGL canvas into a 2D one
  // every frame cost Chrome more than drawing the sky. Where WebGL can't draw offscreen (Safari
  // before 17), it draws into the sky's canvas and the haze copies the band near the dial.
  const opts = { alpha: true, premultipliedAlpha: true, antialias: false, depth: false };
  const off = typeof OffscreenCanvas === 'function' ? new OffscreenCanvas(1, 1) : null;
  let gl = off && off.getContext('webgl2', opts);
  const out = gl ? off : canvas;
  if (!gl) gl = canvas.getContext('webgl2', opts);
  if (!gl) return;
  const skyShow = out === off ? canvas.getContext('bitmaprenderer') : null;
  const hazeShow = out === off && haze ? haze.getContext('bitmaprenderer') : null;
  const hazeCtx = out === canvas && haze ? haze.getContext('2d') : null;
  const still = matchMedia('(prefers-reduced-motion: reduce)');

  const programs = {
    air: createProgram(gl, FULLSCREEN_VS, AIR_FS, 'air'),
    rays: createProgram(gl, FULLSCREEN_VS, RAYS_FS, 'rays'),
    sky: createProgram(gl, FULLSCREEN_VS, SKY_FS, 'sky'),
    rain: createProgram(gl, RAIN_VS, RAIN_FS, 'rain'),
    flake: createProgram(gl, FLAKE_VS, FLAKE_FS, 'flake'),
    bolt: createProgram(gl, BOLT_VS, BOLT_FS, 'bolt'),
    glass: createProgram(gl, FULLSCREEN_VS, GLASS_FS, 'glass'),
  };
  if (Object.values(programs).some((p) => !p)) return;
  const draw = fullscreen(gl);
  const empty = gl.createVertexArray();

  // The noise every shader reads. Seeded, so the sky looks the same from one visit to the next.
  const noiseTex = (() => {
    let s = 0x2f6b1d;
    const rand = () => {
      s = (s + 0x6d2b79f5) | 0;
      let t = Math.imul(s ^ (s >>> 15), 1 | s);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
    const N = 256;
    const r = new Uint8Array(N * N);
    for (let i = 0; i < r.length; i++) r[i] = (rand() * 256) | 0;
    const data = new Uint8Array(N * N * 4);
    for (let y = 0; y < N; y++)
      for (let x = 0; x < N; x++) {
        const i = y * N + x;
        data[i * 4] = r[i];
        data[i * 4 + 1] = r[((y + 239) & 255) * N + ((x + 37) & 255)];
        data[i * 4 + 2] = (rand() * 256) | 0;
        data[i * 4 + 3] = 255;
      }
    const tex = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, tex);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, N, N, 0, gl.RGBA, gl.UNSIGNED_BYTE, data);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.REPEAT);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.REPEAT);
    return tex;
  })();

  // The bolt's quads, rebuilt for each strike.
  const boltVao = gl.createVertexArray();
  const boltBuf = gl.createBuffer();
  gl.bindVertexArray(boltVao);
  gl.bindBuffer(gl.ARRAY_BUFFER, boltBuf);
  const boltProg = programs.bolt.program;
  const locP = gl.getAttribLocation(boltProg, 'p');
  const locQ = gl.getAttribLocation(boltProg, 'q');
  gl.enableVertexAttribArray(locP);
  gl.vertexAttribPointer(locP, 2, gl.FLOAT, false, 16, 0);
  gl.enableVertexAttribArray(locQ);
  gl.vertexAttribPointer(locQ, 2, gl.FLOAT, false, 16, 8);
  gl.bindVertexArray(null);

  let W = 0;
  let H = 0;
  let dpr = 1;
  // Phones have few CSS pixels and many device pixels: march more of them there.
  let airScale = innerWidth < 800 ? 0.85 : 0.6;
  let air = [null, null];
  let rays = null;
  let scene = null;
  let horizon = 0;
  let colW = 720;
  let hazeTop = 0;

  const measure = () => {
    W = innerWidth;
    H = innerHeight;
    dpr = Math.min(1.5, devicePixelRatio || 1);
    if (W * H * dpr * dpr > 3.4e6) dpr = Math.sqrt(3.4e6 / (W * H));
    const cw = Math.max(1, Math.round(W * dpr));
    const ch = Math.max(1, Math.round(H * dpr));
    out.width = cw;
    out.height = ch;
    if (hazeCtx) {
      haze.width = cw;
      haze.height = ch;
    }
    // The haze's picture is the sky's height, pinned to the bottom of its band (SunDial.astro).
    if (haze) {
      haze.style.height = `${canvas.getBoundingClientRect().height}px`;
      hazeTop = haze.parentElement.getBoundingClientRect().top;
    }
    const frost = document.querySelector('.sun-dial-frost');
    horizon = frost ? frost.getBoundingClientRect().bottom + 1 : H - 32;
    const main = document.querySelector('main');
    colW = main ? Math.min(main.getBoundingClientRect().width, 760) : 720;
    allocate();
  };
  const allocate = () => {
    for (const t of [...air, rays, scene]) dropTarget(gl, t);
    const aw = Math.max(16, Math.round(W * airScale));
    const ah = Math.max(16, Math.round(H * airScale));
    air = [target(gl, aw, ah), target(gl, aw, ah)];
    rays = target(gl, Math.max(8, aw >> 1), Math.max(8, ah >> 1));
    scene = target(gl, out.width, out.height, { mip: true });
    blend = 1;
  };

  // Where things stand, eased toward the kind asked for.
  let kind = null;
  let goal = params('clear');
  const now = { ...goal };
  let windOff = [0, 0, 0];
  let windX = 0;
  let settle = 0;
  let frostGrow = 0;
  let blend = 1;
  let frame = 0;
  let raf = 0;
  let last = 0;
  const t0 = performance.now();
  let slow = 0;
  let bolt = null;
  let nextBolt = Infinity;
  let flash = 0;
  let flashP = [0.5, 0.8];

  const set = () => {
    const next = root.dataset.weather || 'clear';
    if (next === kind) return;
    kind = next;
    goal = params(next);
    const b = BOLTS[next];
    nextBolt = b ? (performance.now() - t0) / 1000 + 1.5 + Math.random() * 2.5 : Infinity;
    if (still.matches) Object.assign(now, goal);
    run();
  };

  // The light of the hour, from the dial.
  const light = () => {
    const t = Number.parseFloat(dial?.style.getPropertyValue('--t'));
    const m = Number.isFinite(t) ? t * 1440 : 720;
    // How high the sun is, 0 at sunrise and 1 at noon, for today here (SunDial.astro sets it).
    const se = Number.parseFloat(dial?.style.getPropertyValue('--e'));
    const e = Number.isFinite(se) ? se : Math.sin((Math.PI * (m - 405)) / 750);
    const night = root.dataset.sky === 'night';
    const [zen, hor, sunC] = lightAt(clamp(e, -1, 1));
    const sx = Number.parseFloat(root.style.getPropertyValue('--sun-x'));
    const sy = Number.parseFloat(root.style.getPropertyValue('--sun-y'));
    const sun = [Number.isFinite(sx) ? sx / W : 0.5, Number.isFinite(sy) ? 1 - sy / H : 0.1];
    const lightPaper = !night;
    return { e, night, zen, hor, sunC, sun, lightPaper };
  };

  // Wind over the clouds and across the window: a steady push, gusting in a storm.
  const gusting = (time) =>
    now.gust > 0
      ? 1 + now.gust * (0.4 * Math.sin(time * 0.7) * Math.sin(time * 0.23 + 1) + 0.15 * Math.sin(time * 2.3))
      : 1;

  const makeBolt = () => {
    const x0 = (0.1 + Math.random() * 0.8) * W;
    const y0 = H * (0.05 + Math.random() * 0.18);
    const ground = Math.random() < 0.6;
    const x1 = x0 + (Math.random() - 0.5) * W * 0.25;
    const y1 = ground ? horizon : H * (0.35 + Math.random() * 0.25);
    const split = (a, b, spread, depth, out) => {
      if (!depth) return void out.push(b);
      const m = [
        (a[0] + b[0]) / 2 + (Math.random() - 0.5) * spread * 2,
        (a[1] + b[1]) / 2 + (Math.random() - 0.5) * spread * 0.5,
      ];
      split(a, m, spread / 1.9, depth - 1, out);
      split(m, b, spread / 1.9, depth - 1, out);
    };
    const main = [[x0, y0]];
    split([x0, y0], [x1, y1], Math.abs(y1 - y0) * 0.2, 8, main);
    const lines = [{ pts: main, w: 1 }];
    for (let i = 6; i < main.length - 12; i++) {
      if (Math.random() < 0.045) {
        const [bx, by] = main[i];
        const len = (0.1 + Math.random() * 0.3) * (y1 - y0);
        const end = [bx + (Math.random() - 0.5) * len * 1.4, by + len];
        const pts = [[bx, by]];
        split([bx, by], end, len * 0.22, 6, pts);
        lines.push({ pts, w: 0.45 });
      }
    }
    // Two strips per line: a wide glow and a hot core, as quads of (x, y, across, strength).
    const quads = (width) => {
      const out = [];
      for (const { pts, w } of lines) {
        for (let i = 0; i < pts.length - 1; i++) {
          const [ax, ay] = pts[i];
          const [bx, by] = pts[i + 1];
          const dx = bx - ax;
          const dy = by - ay;
          const l = Math.hypot(dx, dy) || 1;
          const nx = (-dy / l) * width * w;
          const ny = (dx / l) * width * w;
          const s = w * (1 - (i / pts.length) * 0.35);
          out.push(ax - nx, ay - ny, -1, s, ax + nx, ay + ny, 1, s, bx - nx, by - ny, -1, s);
          out.push(ax + nx, ay + ny, 1, s, bx + nx, by + ny, 1, s, bx - nx, by - ny, -1, s);
        }
      }
      return out;
    };
    const glow = quads(26);
    const core = quads(2.2);
    const data = new Float32Array([...glow, ...core]);
    gl.bindBuffer(gl.ARRAY_BUFFER, boltBuf);
    gl.bufferData(gl.ARRAY_BUFFER, data, gl.DYNAMIC_DRAW);
    flashP = [x0 / W, 1 - y0 / H];
    return { at: performance.now() / 1000, ground, glowN: glow.length / 4, coreN: core.length / 4 };
  };
  // Strike, dim, strike again, fade.
  const boltLight = (age) => {
    if (age < 0.05) return 1;
    if (age < 0.11) return 0.3;
    if (age < 0.17) return 0.9;
    if (age < 0.22) return 0.4;
    return Math.max(0, 0.75 * (1 - (age - 0.22) / 0.4));
  };

  const uni = (p, values) => {
    gl.useProgram(p.program);
    for (const [name, v] of Object.entries(values)) {
      const loc = p.u[name];
      if (loc === undefined || loc === null) continue;
      if (typeof v === 'number') gl.uniform1f(loc, v);
      else if (v.length === 2) gl.uniform2fv(loc, v);
      else gl.uniform3fv(loc, v);
    }
  };

  // Where the mouse is, from -1 to 1 across the window (up is positive). Touch leaves it centred.
  const aim = [0, 0];
  const look = [0, 0];
  addEventListener(
    'pointermove',
    (e) => {
      if (e.pointerType !== 'mouse') return;
      aim[0] = (e.clientX / innerWidth) * 2 - 1;
      aim[1] = 1 - (e.clientY / innerHeight) * 2;
    },
    { passive: true },
  );

  const render = (ms) => {
    raf = 0;
    const moving = !still.matches;
    // Weather this slow looks the same at 60 frames a second as at 120: on a faster screen
    // (a 120 Hz laptop, a 144 Hz monitor) every other frame is skipped, which halves the work.
    if (moving && last && ms - last < 9.5) {
      raf = requestAnimationFrame(render);
      return;
    }
    const time = moving ? (ms - t0) / 1000 : 30;
    const dt = Math.min(0.05, last ? (ms - last) / 1000 : 0.016);
    last = ms;
    frame++;

    // The eye turns a degree or two toward the mouse, slowly, so the clouds shift against the page.
    const m = moving ? 1 - Math.exp(-dt / 0.8) : 1;
    look[0] = lerp(look[0], moving ? aim[0] * 0.035 : 0, m);
    look[1] = lerp(look[1], moving ? aim[1] * 0.018 : 0, m);
    // Ease toward the weather asked for, about three seconds from one kind to the next.
    const k = moving ? 1 - Math.exp(-dt / 0.9) : 1;
    for (const key of KEYS) now[key] = lerp(now[key], goal[key], k);
    const gust = gusting(time);
    const wind = now.wind * gust;
    if (moving) {
      windOff[0] += wind * 0.1 * dt;
      windOff[2] += wind * 0.035 * dt;
      windX += wind * 260 * dt;
      settle = clamp(settle + (now.snow > 0.3 ? dt / 40 : -dt / 6), 0, 1);
      frostGrow = clamp(frostGrow + (now.frost > 0.05 ? dt / 18 : -dt / 4), 0, 1);
    } else {
      settle = now.snow > 0.3 ? 1 : 0;
      frostGrow = now.frost > 0.05 ? 1 : 0;
    }

    const L = light();
    const day = smooth(-0.08, 0.12, L.e);
    const sunI = L.night ? 0.32 : 0.4 + 1.5 * smooth(-0.08, 0.3, L.e);
    // The light comes from the sun on the dial, lifted toward where the real one would be.
    const sx = (L.sun[0] - 0.5) * (W / H) * 1.25;
    const sy = (L.sun[1] - horizon / H) * 1.25 + 0.05;
    const lift = L.night ? 0.35 : Math.max(0, L.e) * 1.4;
    const sd = [sx, sy + lift, 1];
    const sl = Math.hypot(...sd);
    const sunDir = sd.map((v) => v / sl);
    const sunCol = L.night ? [0.6, 0.68, 0.86] : L.sunC;
    const grey = L.night
      ? mix3([0.08, 0.085, 0.1], [0.04, 0.045, 0.055], now.dark)
      : mix3([0.68, 0.71, 0.75], [0.36, 0.39, 0.44], now.dark);
    const zen = L.night ? mix3(L.zen, [0.05, 0.06, 0.12], 0.3) : L.zen;
    const skyLight = mix3(grey, zen, now.blue);
    const ambTop = L.night
      ? mix3([0.06, 0.07, 0.11], [0.04, 0.045, 0.06], now.dark)
      : mix3(skyLight, [1, 1, 1], 0.45).map((v) => v * (0.78 - 0.38 * now.dark));
    const ambBot = L.night
      ? [0.11, 0.075, 0.05]
      : mix3(ambTop, [0.52, 0.5, 0.48], 0.3).map((v) => v * (0.62 - 0.2 * now.dark));
    const hazeC = mix3(L.hor, grey, 1 - now.blue);
    const fogC = L.night ? [0.13, 0.14, 0.17] : mix3([0.66, 0.69, 0.73], L.hor, 0.25 * (1 - day * 0.6));

    // Lightning
    if (moving && kind && BOLTS[kind] && time > nextBolt) {
      bolt = makeBolt();
      const [a, b] = BOLTS[kind];
      nextBolt = time + a + Math.random() * (b - a);
    }
    const age = bolt ? ms / 1000 - bolt.at : 99;
    flash = moving && bolt ? boltLight(age) * (bolt.ground ? 1 : 0.6) : 0;
    if (age > 0.7) bolt = null;
    Object.assign(weatherNow, now, { flash });

    gl.disable(gl.BLEND);
    gl.bindVertexArray(null);

    // 1. Air
    const [prev, cur] = frame % 2 ? [air[0], air[1]] : [air[1], air[0]];
    gl.bindFramebuffer(gl.FRAMEBUFFER, cur.fb);
    gl.viewport(0, 0, cur.w, cur.h);
    const pa = programs.air;
    uni(pa, {
      uRes: [cur.w, cur.h],
      uAsp: W / H,
      uH: 1 - horizon / H,
      uK: 1.25,
      uLook: look,
      uTime: time,
      uFrame: frame % 64,
      uBlend: blend,
      uSteps: slow > 1 ? 36 : 56,
      uSunDir: sunDir,
      uSunCol: sunCol,
      uSunI: sunI,
      uAmbTop: ambTop,
      uAmbBot: ambBot,
      uHaze: hazeC.map((v) => v * (L.night ? 1 : 0.95)),
      uFogCol: fogC,
      uWind: windOff,
      uCover: now.cover,
      uPuff: now.puff,
      uBase: now.base,
      uThick: now.thick,
      uDense: now.dense,
      uDark: now.dark,
      uFog: now.fog,
      uCirrus: now.cirrus * (L.night ? 0.4 : 1),
    });
    bindTex(gl, 0, noiseTex, pa.u.uNoise);
    bindTex(gl, 1, prev.tex, pa.u.uPrev);
    draw();
    blend = moving ? (now.gust > 0.5 ? 0.45 : 0.3) : Math.max(blend * 0.7, 1 / frame);

    // 2. Rays
    gl.bindFramebuffer(gl.FRAMEBUFFER, rays.fb);
    gl.viewport(0, 0, rays.w, rays.h);
    uni(programs.rays, { uSun: L.sun, uAsp: W / H, uFrame: frame % 64 });
    bindTex(gl, 0, cur.tex, programs.rays.u.uAir);
    draw();

    // 3. Sky
    gl.bindFramebuffer(gl.FRAMEBUFFER, scene.fb);
    gl.viewport(0, 0, scene.w, scene.h);
    const skyA = L.night ? 0.75 : 0.62;
    uni(programs.sky, {
      uRes: [scene.w, scene.h],
      uSun: L.sun,
      uFlashP: flashP,
      uAsp: W / H,
      uH: 1 - horizon / H,
      uTime: time,
      uDpr: dpr,
      uNight: L.night ? 1 : 0,
      uSunI: sunI,
      uGlow: L.night ? 0.25 : 0.55 * (1 - now.cover * 0.5),
      uFlash: flash,
      uBlue: now.blue,
      uSkyA: skyA,
      uRayI:
        (L.night ? 0.15 : 0.5 + 1.6 * (1 - smooth(0.1, 0.7, L.e))) *
        (1 - now.dark * 0.7) *
        (0.35 + now.cover),
      uHeat: now.heat,
      uFog: now.fog,
      uSettle: settle,
      uHorizonPx: horizon * dpr,
      uDark: now.dark,
      uFloor: 0.38,
      uCeil: 0.42,
      uK: 1.25,
      uLook: look,
      uBase: now.base,
      uThick: now.thick,
      uCover: now.cover,
      uPuff: now.puff,
      uWind: windOff,
      uZenith: zen,
      uHorizon: L.hor,
      uSunCol: sunCol,
      uFogCol: fogC,
      uGrey: grey,
    });
    bindTex(gl, 0, noiseTex, programs.sky.u.uNoise);
    bindTex(gl, 1, cur.tex, programs.sky.u.uAir);
    bindTex(gl, 2, rays.tex, programs.sky.u.uRays);
    draw();

    // 4. What falls
    gl.enable(gl.BLEND);
    gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
    gl.bindVertexArray(empty);
    const view = [W, H];
    const area = (W * H) / 1e6;
    // The wind's speed, and the same without the gusts: what moves things sideways over seconds
    // (how far a drop has drifted, how wide the eddies turn) follows the steady wind, so a gust
    // never shifts every drop and flake at once.
    const windS = (0.45 + 0.55 * smooth(0.5, 0.7, now.wind)) * now.wind * 260;
    const windV = windS * gust;
    if (now.rain > 0.01 && moving) {
      const count = Math.round(5200 * area + 400);
      uni(programs.rain, {
        uView: view,
        uTime: time,
        uAmount: now.rain,
        uWindV: windV,
        uWindS: windS,
        uWindX: windX,
        uHorizon: horizon,
        uLen: 0.6 + 0.4 * now.rain,
        uCol: L.lightPaper ? mix3(grey, [1, 1, 1], 0.55) : [0.62, 0.66, 0.74],
        uFlash: flash,
      });
      gl.viewport(0, 0, scene.w, scene.h);
      gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, 4, count);
    }
    const flakes = now.snow > 0.01 ? now.snow : now.motes > 0.01 ? now.motes : 0;
    if (flakes) {
      const dust = now.motes > now.snow ? 1 : 0;
      const count = Math.round((dust ? 380 : 2950) * area + 100);
      uni(programs.flake, {
        uView: view,
        uTime: time,
        uAmount: flakes,
        uWindV: windV,
        uWindS: windS,
        uWindX: windX,
        uHorizon: horizon,
        uMode: dust,
        uStreak: moving ? smooth(0.8, 2, now.wind) : 0,
        uCol: dust ? [1, 0.9, 0.7] : L.night ? [0.8, 0.83, 0.9] : [1, 1, 1],
        uSunPx: [L.sun[0] * scene.w, L.sun[1] * scene.h],
      });
      gl.viewport(0, 0, scene.w, scene.h);
      gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, 4, count);
    }
    if (bolt && flash > 0 && bolt.ground) {
      gl.bindVertexArray(boltVao);
      uni(programs.bolt, { uView: view, uA: flash * 0.35, uCore: 3.5 });
      gl.drawArrays(gl.TRIANGLES, 0, bolt.glowN);
      uni(programs.bolt, { uView: view, uA: flash, uCore: 2.5 });
      gl.drawArrays(gl.TRIANGLES, bolt.glowN, bolt.coreN);
    }
    gl.disable(gl.BLEND);
    gl.bindVertexArray(null);

    // 5. Glass, to the window.
    const glass = now.glass > 0.01;
    const frostOn = now.frost > 0.01;
    // The glass blurs what is behind it by reading smaller copies of the scene.
    gl.bindTexture(gl.TEXTURE_2D, scene.tex);
    if (glass || frostOn) gl.generateMipmap(gl.TEXTURE_2D);
    gl.texParameteri(
      gl.TEXTURE_2D,
      gl.TEXTURE_MIN_FILTER,
      glass || frostOn ? gl.LINEAR_MIPMAP_LINEAR : gl.LINEAR,
    );
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    gl.viewport(0, 0, out.width, out.height);
    uni(programs.glass, {
      uRes: [out.width, out.height],
      uDpr: dpr,
      uTime: time,
      uGlass: now.glass,
      uFrost: now.frost,
      uFrostGrow: 0.01 + 0.1 * frostGrow * now.frost,
      uLightPaper: L.lightPaper ? 1 : 0,
      uAsp: W / H,
      uColW: colW,
      uHorizonPx: horizon,
      uSunPx: [L.sun[0] * W, L.sun[1] * H],
    });
    bindTex(gl, 0, noiseTex, programs.glass.u.uNoise);
    bindTex(gl, 1, scene.tex, programs.glass.u.uScene);
    draw();

    // The haze in front of the page carries on the same sky near the dial: the glass drawn again,
    // only in that band, into a fresh frame.
    const top = Math.max(0, Math.floor(hazeTop * dpr));
    const band = out.height - top;
    if (skyShow) {
      skyShow.transferFromImageBitmap(off.transferToImageBitmap());
      if (hazeShow && band > 0) {
        gl.enable(gl.SCISSOR_TEST);
        gl.scissor(0, 0, out.width, band);
        draw();
        gl.disable(gl.SCISSOR_TEST);
        hazeShow.transferFromImageBitmap(off.transferToImageBitmap());
      }
    } else if (hazeCtx) {
      hazeCtx.clearRect(0, 0, haze.width, haze.height);
      if (band > 0) hazeCtx.drawImage(canvas, 0, top, out.width, band, 0, top, out.width, band);
    }

    // Keep up: if frames run long, march fewer steps at a lower resolution.
    if (moving && dt > 0) {
      slow = slow * 0.95 + (dt > 0.024 ? 1 : 0) * 0.05 * 3;
      if (slow > 2 && airScale > 0.3) {
        airScale = Math.max(0.3, airScale - 0.08);
        slow = 0;
        allocate();
      }
    }

    if (moving) {
      if (!document.hidden) raf = requestAnimationFrame(render);
    } else if (blend > 0.04 && frame < 40) raf = requestAnimationFrame(render);
  };

  const run = () => {
    if (raf) return;
    if (still.matches) {
      frame = 0;
      blend = 1;
    }
    raf = requestAnimationFrame(render);
  };

  canvas.hidden = false;
  if (haze) haze.hidden = false;
  root.dataset.gl = '';
  measure();
  out.addEventListener('webglcontextlost', (e) => {
    e.preventDefault();
    cancelAnimationFrame(raf);
    raf = 0;
    delete root.dataset.gl;
    canvas.hidden = true;
    if (haze) haze.hidden = true;
  });
  new MutationObserver(set).observe(root, { attributes: true, attributeFilter: ['data-weather'] });
  new MutationObserver(() => still.matches && run()).observe(root, {
    attributes: true,
    attributeFilter: ['data-sky', 'style'],
  });
  addEventListener('resize', () => {
    measure();
    run();
  });
  document.addEventListener('visibilitychange', () => {
    last = 0;
    if (!document.hidden) run();
  });
  still.addEventListener('change', run);
  set();
  run();
}
