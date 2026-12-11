/**
 * The room that ends /wrapped/, drawn as what it is: meshes, with their paint, lit and seen from a
 * camera that can turn. scripts/room/room.py builds the room in Blender and writes three things:
 * the meshes (meshes.bin.gz), the light that reaches every surface (light.webp: eight pictures laid
 * over the surfaces, from the sky, the lamps and the display, and what the moon and the sun at
 * five points of its day throw back), and which triangles wear which paint, with the photographs
 * each paint wears (wrapped-room.json).
 *
 * This file mixes those eight pictures for the sun dial's hour and adds what has to move with it:
 * the sun's or the moon's own light, with shadows drawn from two pictures of the place as that
 * light sees it (the room through its window, trees included, and the garden). Out of doors
 * nothing is baked: the sky, the land and its grass are worked out here, and the trees, the
 * fence and the walkers stand in the sun's and the sky's own light. The seat turns and the leaves
 * move. The display on the desk shows a picture of the page's last screenful, and the camera comes
 * into the room out of it: it starts so close to the glass that the picture fills the frame, shown
 * as the page itself looks, and draws back. The display glitches for a moment where the page and
 * its picture change places. Once in, the camera is a person standing in the room: a drag turns
 * the head, and a click on the floor, or the arrow keys, walks.
 *
 * Where the GPU can hold a frame in light's own numbers, the room is filmed: a lens set on what
 * the frame's middle holds, so what is nearer or farther goes soft; each frame laid over the ones
 * before it; then the lens's spread, a film's curve and its grain.
 */
import baked from '@/data/wrapped-room.json';
import { unpackMeshes } from '@/lib/room-meshes';

type Vec3 = [number, number, number];
interface Paint {
  colour: number[];
  rough: number;
  metal?: number;
  /** A photograph under /wrapped/, or "poster" for the poster the page names. */
  picture?: string;
  /** How the photograph goes on past its edges: over and over, or side by side with its reflection. */
  wrap?: string;
  tint?: number[];
  glow?: number[];
  power?: number;
  /** How bright a thing that glows is drawn, as a multiple of its glow. */
  shown?: number;
  /** How much light a sheet lets through: a leaf, a curtain. */
  thin?: number;
  /** How much of the room above it a floor gives back. */
  gloss?: number;
  /** A second picture of the same surface: its slopes in red and green, its roughness in blue. */
  relief?: string;
}
const PAINTS = baked.paints as Record<string, Paint>;
/** What grows in the garden: one mesh each, drawn at every one of its copies (x, y, z, a turn in degrees, how much larger). */
interface Plant {
  part: number;
  copies: number[][];
  /** Whether it is tall enough to shade the garden and the room. */
  shade?: boolean;
  /** How many of its copies, counted from the first, cast those shadows and show in the floor: the rest stand too far back. */
  casts: number;
  /** How far from its foot it reaches, in metres, before it is made larger. */
  reach: number;
}
const PLANTS = Object.values(baked.plants as Record<string, Plant>);
/** On a phone, the plants standing further from the glass wall (x = -2) than this are left out. */
const FRONT = -10;
const LAND = baked.land;
/** How high the land is at a place: the same sum as `ground` in scripts/room/room.py. */
const groundAt = (x: number, z: number) => {
  const ease = (a: number, b: number, v: number) => {
    const t = Math.min(1, Math.max(0, (v - a) / (b - a)));
    return t * t * (3 - 2 * t);
  };
  const [cx, cz] = LAND.middle;
  const r = Math.hypot(x - cx, z - cz);
  let h = LAND.foot - LAND.fall[0] * ease(LAND.fall[1], LAND.fall[2], Math.max(0, LAND.edge - x));
  for (const [kx, kz, phase, high, r0, r1] of LAND.waves)
    h += high * Math.sin(kx * x + kz * z + phase) * ease(r0, r1, r);
  const [kx, kz, high, wide] = LAND.knoll;
  h += high * Math.exp(-((x - kx) ** 2 + (z - kz) ** 2) / (2 * wide * wide));
  const [top, r0, r1] = LAND.ridge;
  return h + top * ease(r0, r1, r) * (0.55 + 0.45 * Math.sin(2.3 * Math.atan2(z - cz, cx - x) + 0.8));
};

// ---- where the camera stands ---------------------------------------------------------------------------

/** The eye, and how far left of square to the poster's wall it looks, in degrees. Level, so walls stay upright. */
const EYE = baked.eye as Vec3;
const STARS = new Float32Array(baked.starLights.flat());
const TURN = (baked.turn * Math.PI) / 180;
/**
 * What the eye may see, measured on a plane a metre ahead: `halfW` to each side, and from `top`
 * down as far again. Any canvas shows a piece of that, as large as its shape allows.
 */
const MASTER = { left: -0.6, bottom: -0.62, width: 1.2, height: 1.1 };
/** What must stay in a frame, on that plane: from the tree in the garden to the poster. */
const KEEP = { left: -0.42, right: 0.4, bottom: -0.32, top: 0.3 };
/** How far the head may tilt up or down, in radians. It turns all the way round. */
const TILT = 0.45;
/** Metres a second at a walk, and how close to a wall the eye may come. */
const WALK = 1.5;
const REACH = 0.45;

const frameFor = (aspect: number) => {
  const halfW = Math.min(MASTER.width / 2, (MASTER.height / 2) * aspect);
  const halfH = halfW / aspect;
  const within = (want: number, half: number, low: number, size: number) =>
    Math.min(low + size - half, Math.max(low + half, want));
  return {
    x: within((KEEP.left + KEEP.right) / 2, halfW, MASTER.left, MASTER.width),
    y: within((KEEP.bottom + KEEP.top) / 2, halfH, MASTER.bottom, MASTER.height),
    halfW,
    halfH,
  };
};

// ---- the light at an hour --------------------------------------------------------------------------------

const toward = (height: number, bearing: number): Vec3 => {
  const [h, a] = [(height * Math.PI) / 180, (bearing * Math.PI) / 180];
  return [-Math.cos(h) * Math.cos(a), Math.sin(h), Math.cos(h) * Math.sin(a)];
};
/** Toward the sun at a point of its day (the same line as `sun_toward` in scripts/room/room.py). */
const sunToward = (u: number) => toward(4 + 15 * Math.sin(Math.PI * u), 35 - 22 * u);
/** Which side of the sky the sun is on, seen from above. */
const sunSide = (u: number) => {
  const [x, , z] = sunToward(u);
  const long = Math.hypot(x, z);
  return [x / long, z / long];
};
/** Toward the moon, framed cleanly in the upper-left arch fanlight opening at night. */
const MOON = toward(12.2, -7.8);
const SUN_STOPS = baked.sunStops;

const mix = (a: number, b: number, t: number) => a + (b - a) * t;
const mix3 = (a: Vec3, b: Vec3, t: number): Vec3 => [
  mix(a[0], b[0], t),
  mix(a[1], b[1], t),
  mix(a[2], b[2], t),
];
const scale3 = (a: Vec3, k: number): Vec3 => [a[0] * k, a[1] * k, a[2] * k];
const smooth = (from: number, to: number, x: number) => {
  const t = Math.min(1, Math.max(0, (x - from) / (to - from)));
  return t * t * (3 - 2 * t);
};

/**
 * The light in the room at a minute of the day. The hours are the sun dial's: its page turns to
 * day near 6:50 and to night near 19:45, so the sun is up between those. It is a low sun that
 * crosses the window: on the poster in the morning, on the chair most of the day, on the desk by
 * evening. `tint` is the colour of each baked picture, in the order the bake wrote them.
 */
const lightAt = (minute: number) => {
  const u = Math.min(1, Math.max(0, (minute - 400) / 790));
  const up = smooth(0, 0.05, u) * smooth(1, 0.95, u);
  const day = smooth(330, 430, minute) * (1 - smooth(1140, 1230, minute));
  const low = (1 - Math.sin(Math.PI * u)) ** 1.6;
  // Whether the day is past its middle, and how golden the hour is: the low sun of evening is
  // deeper than morning's, and under either the sky's own light thins and the lamps count for more.
  const eve = smooth(0.4, 0.6, u);
  const gold = smooth(0.2, 0.65, low);
  const sunCol = scale3(
    mix3([1, 0.93, 0.81], mix3([1, 0.68, 0.38], [1, 0.42, 0.12], eve), low),
    11.0 * up * (1 - 0.14 * gold),
  );
  const moonCol = scale3([0.56, 0.72, 1], 0.66 * (1 - day));
  // What comes in from the sky: a touch cool in the morning and warm after noon, peach while the
  // sun is low, the blue of the hour either side of the day, and silvery-blue moonlight at night.
  const NIGHT: Vec3 = [0.032, 0.054, 0.112];
  const dusk = day * (1 - day) * 4;
  const hour = mix3([0.93, 0.99, 1.08], [1.05, 0.99, 0.92], smooth(0.15, 0.85, u));
  const air = mix3(
    mix3(hour, mix3([0.76, 0.88, 1.1], [0.84, 0.88, 1.04], eve), gold),
    [0.4, 0.54, 1],
    dusk * 0.65,
  );
  const meadow = mix3(NIGHT, scale3(air, mix(1.85, 0.95, gold)), day);
  // At night the room stays hushed and restful: quiet architectural mood glow while a focused
  // warm desk lamp pool illuminates the workspace and lets the moonlit garden read outside.
  const lampLit = mix(0.22, 0.36 + 0.95 * gold, day);
  const glow = scale3(mix3([0.92, 0.96, 1.06], [1, 1, 1], day), lampLit);
  const within = mix3(mix3([0.91, 0.98, 1.14], [1.0, 0.96, 0.92], gold), [0.4, 0.54, 1], dusk * 0.65);
  const fill = mix3([0.012, 0.022, 0.048], scale3(within, mix(2.65, 1.55, gold)), day);
  // The sky as the eye sees it: deep starry indigo at night, pale and bright at the horizon by day.
  const skyHigh = mix3([0.011, 0.024, 0.068], mix3([0.045, 0.135, 0.46], [0.05, 0.1, 0.3], gold), day);
  const horizon = mix3(
    mix3([0.3, 0.5, 0.88], mix3([0.6, 0.62, 0.7], [0.8, 0.5, 0.3], eve), gold),
    [0.3, 0.45, 0.85],
    dusk * 0.6,
  );
  const skyLow = mix3([0.022, 0.044, 0.095], horizon, day);
  const skyIrr: Vec3 = [0.6 * meadow[0], 0.74 * meadow[1], meadow[2]];
  // The sun's bounced light is baked at a few points of its day: fade between the two nearest.
  const last = SUN_STOPS.length - 1;
  const next = SUN_STOPS.findIndex((stop) => stop >= u);
  const after = next < 0 ? last : Math.max(1, next);
  const part =
    u >= SUN_STOPS[last]
      ? 1
      : Math.min(1, Math.max(0, (u - SUN_STOPS[after - 1]) / (SUN_STOPS[after] - SUN_STOPS[after - 1])));
  const tint = [
    fill,
    glow,
    moonCol,
    ...SUN_STOPS.map((_, i) => scale3(sunCol, 2.25 * (i === after ? part : i === after - 1 ? 1 - part : 0))),
  ];
  // One light casts shadows at a time. The sun and the moon are never both more than a trace.
  const sunny = sunCol[0] + sunCol[1] + sunCol[2] >= moonCol[0] + moonCol[1] + moonCol[2];
  return {
    key: sunny ? sunToward(u) : MOON,
    keyCol: sunny ? sunCol : moonCol,
    tint: tint.flatMap((colour, i) => scale3(colour, baked.scales[i])),
    skyHigh,
    skyLow,
    skyIrr,
    afterglow: scale3(mix3([1, 0.62, 0.4], [1, 0.42, 0.14], eve), gold * day),
    sunSide: sunSide(u),
    day,
    screen: 1.1,
    exposure: mix(1.42, mix(1.36, 1.46, gold), day),
    // Visible volumetric sun shafts by day (never moon god-rays at night) + subtle 35mm halation.
    haze: sunny ? mix(0.115, 0.21, gold) : 0,
    veil: mix(0.085, 0.085 + 0.055 * gold, day),
    // How much of what is seen a metre of the garden's air takes: more while the sun is low.
    mist: mix(1 / 300, mix(1 / 170, 1 / 210, eve), low) * day + (1 - day) / 320,
  };
};

// ---- shaders ----------------------------------------------------------------------------------------------

// A plant moves in the air: the whole of it leans a little, more the higher up, and its leaves flutter.
const SWAY = `
uniform float uSway, uFlutter, uTime;
vec3 swayed(vec3 at, vec3 own, float foot) {
  if (uSway == 0.0) return at;
  float high = max(at.y - foot, 0.0);
  float lean = sin(uTime * 1.1 + at.x * 0.31 + at.z * 0.23) + 0.5 * sin(uTime * 2.3 + at.x * 0.9 + at.y * 0.7);
  at.xz += 0.004 * high * lean * vec2(0.8, 0.6);
  at += uFlutter * 0.011 * vec3(sin(uTime * 2.9 + own.x * 13.0 + own.y * 7.0), sin(uTime * 2.3 + own.z * 11.0), sin(uTime * 3.4 + own.y * 9.0 + own.z * 5.0));
  return at;
}`;

const SHADE_VERT = `#version 300 es
in vec3 p;
in vec2 uv;
uniform mat4 uView, uModel;
${SWAY}
out vec2 vUv;
void main() {
  vUv = uv;
  gl_Position = uView * vec4(swayed((uModel * vec4(p, 1.0)).xyz, p, uModel[3].y), 1.0);
}`;
const SHADE_FRAG = `#version 300 es
precision mediump float;
in vec2 vUv;
uniform bool uCut;
uniform sampler2D uPicture;
void main() {
  if (uCut && texture(uPicture, vUv).a < 0.45) discard;
}`;

const VERT = `#version 300 es
in vec3 p;
in vec4 n;
in vec2 uv;
in vec2 lm;
uniform mat4 uView, uModel;
${SWAY}
out vec3 vP, vN;
out vec2 vUv, vLm;
void main() {
  vP = swayed((uModel * vec4(p, 1.0)).xyz, p, uModel[3].y);
  vN = mat3(uModel) * n.xyz;
  vUv = uv;
  vLm = lm;
  gl_Position = uView * vec4(vP, 1.0);
}`;

// Out of doors: the sky, the air between the eye and what is far, the sun's second picture, the
// ground's own colour, and how grass takes the light. Shared by everything drawn out there.
const OUT = `
uniform vec3 uEye;
uniform vec3 uKey, uKeyCol;  // toward the sun or the moon, and its colour
uniform vec3 uSkyHigh, uSkyLow, uSkyIrr;
uniform float uNight, uExposure, uMist, uDrift;
uniform vec3 uAfterglow;     // the colour low in the sky while the sun is near the horizon, and which way the sun is
uniform vec2 uSunSide;
uniform bool uFilmed;        // whether the frame goes on to be exposed, or straight to the screen
uniform float uTick;         // changes with every frame the camera gathers, so what is scattered scatters anew
uniform highp sampler2D uShadeOut;
uniform mat4 uOutView;       // a point of the garden in the sun's second picture
uniform vec4 uLawn;          // the lawn: from the fence to the house along x, then along z
uniform vec2 uMiddle;        // the doors' middle
float hash(vec2 at) { return fract(sin(dot(at, vec2(12.9898, 78.233))) * 43758.5453); }
float scatter(vec2 at) { return fract(52.9829189 * fract(dot(at, vec2(0.06711056, 0.00583715)))); }
float noise(vec2 at) {
  vec2 i = floor(at), f = fract(at);
  f = f * f * (3.0 - 2.0 * f);
  return mix(mix(hash(i), hash(i + vec2(1.0, 0.0)), f.x), mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0, 1.0)), f.x), f.y);
}
float fbm(vec2 at) {
  float sum = 0.0, share = 0.5;
  for (int i = 0; i < 4; i++) { sum += share * noise(at); at = at * 2.03 + 17.0; share *= 0.5; }
  return sum;
}

// Cloud over a point of the sky's ceiling: broad heaps, their edges eaten into by smaller ones.
float heaped(vec2 at, int fine) {
  float sum = 0.0, share = 0.5;
  for (int i = 0; i < fine; i++) { sum += share * noise(at); at = mat2(1.6, 1.2, -1.2, 1.6) * at + 11.0; share *= 0.5; }
  return sum;
}

// The sky along a line of sight: deep overhead and paling quickly toward the horizon, brighter
// round the sun (or the moon) and its disc, heaped cloud that the sun lights from its own side,
// and at night the stars.
vec3 sky(vec3 way) {
  float up = max(way.y, 0.0), near = max(dot(way, uKey), 0.0);
  vec3 col = mix(uSkyLow, uSkyHigh, 1.0 - pow(clamp(1.0 - up, 0.0, 1.0), 3.5));
  col += uAfterglow * exp(-up * 6.0) * (0.3 + 0.7 * pow(max(0.5 + 0.5 * dot(normalize(way.xz + 1e-4), uSunSide), 0.0), 2.0));
  col += uKeyCol * (0.023 * pow(near, 5.0) + 0.09 * pow(near, 40.0) + 0.7 * pow(near, 500.0));
  if (uNight > 0.01) {
    // Soft silvery-blue lunar atmospheric halo around the moon in the night sky.
    col += uNight * vec3(0.32, 0.48, 0.82) * (0.045 * pow(near, 10.0) + 0.14 * pow(near, 70.0) + 0.45 * pow(near, 380.0));
  }
  float cloud = 0.0;
  if (way.y > 0.0) {
    // The ceiling is curved a little, so the heaps low in the sky do not crowd into one band.
    vec2 out_ = normalize(way.xz + 1e-4);
    vec2 at = 2.6 * way.xz / (way.y + 0.35) + uDrift * vec2(0.004, 0.011) + 5.0;
    float thick = heaped(at, 5);
    cloud = smoothstep(0.5, 0.58, thick) * smoothstep(0.02, 0.14, way.y);
    // A heap is white on top and on the sun's side, and grey beneath and where it is deep.
    float behind = heaped(at + 0.34 * normalize(0.8 * normalize(uKey.xz + 1e-4) - out_), 3);
    float lit = exp(-9.0 * max(behind - 0.44, 0.0)) * (0.6 + 0.4 * smoothstep(0.72, 0.52, thick));
    vec3 shaded = uSkyLow * vec3(0.78, 0.66, 0.54);
    vec3 white = uSkyLow * 0.75 + uKeyCol * (0.15 + 0.19 * pow(near, 6.0)) + 0.5 * uAfterglow;
    col = mix(col, mix(shaded, white, lit), cloud * mix(0.94, 0.42, uNight));
    // The stars: crisp pinpoint starfield clearly visible through the arched windows at night.
    vec3 grid = way * 380.0, cell = floor(grid), within = fract(grid) - 0.5;
    float pick = hash(cell.xz + cell.y * 31.7);
    col += uNight * step(0.994, pick) * (0.28 + 0.95 * (pick - 0.994) / 0.006) * exp(-24.0 * dot(within, within)) * vec3(0.88, 0.96, 1.2) * (1.0 - cloud * 0.7);
  }
  // Daytime sun disc, or a luminous cratered moon disc framed in the night sky.
  vec3 sunDisc = uKeyCol * 50.0 * smoothstep(0.99988, 0.99996, near) * (1.0 - uNight) * (1.0 - cloud);
  vec3 moonDisc = vec3(0.0);
  if (uNight > 0.01 && near > 0.9985) {
    vec3 mRight = normalize(cross(vec3(0.0, 1.0, 0.0), uKey));
    vec3 mUp = cross(uKey, mRight);
    vec2 mUv = vec2(dot(way - uKey, mRight), dot(way - uKey, mUp)) / 0.024;
    float r2 = dot(mUv, mUv);
    float disc = 1.0 - smoothstep(0.88, 1.02, sqrt(r2));
    if (disc > 0.0) {
      float maria = fbm(mUv * 2.6 + vec2(3.4, 1.7));
      float limb = sqrt(max(1.0 - r2 * 0.82, 0.12));
      vec3 lunar = mix(vec3(0.70, 0.74, 0.80), vec3(1.04, 1.03, 0.99), smoothstep(0.32, 0.68, maria)) * (0.72 + 0.28 * limb);
      moonDisc = uNight * lunar * 3.2 * disc * (1.0 - cloud * 0.35);
    }
  }
  return col + sunDisc + moonDisc;
}

// What is far takes the colour of the air in between. The garden's air is thick with it near
// the ground, and bright with the sun when the eye looks its way.
vec3 hazed(vec3 col, vec3 p) {
  vec3 way = p - uEye;
  float far = length(way), toward = max(dot(way / far, uKey), 0.0);
  vec3 air = mix(uSkyLow, uSkyHigh, 0.35) * 0.55 + uKeyCol * (0.023 + 0.115 * pow(toward, 5.0));
  float low = exp(-max(0.5 * (uEye.y + p.y), 0.0) / 10.0);
  return mix(col, air, 1.0 - exp(-far * (1.0 / 700.0 + uMist * low)));
}

// How much of the sun reaches a point of the garden: the second picture, read softly.
float shadeOut(vec3 p, float bias) {
  vec4 s = uOutView * vec4(p, 1.0);
  if (s.x <= 0.0 || s.x >= 1.0 || s.y <= 0.0 || s.y >= 1.0 || s.z >= 1.0) return 1.0;
  float open = 0.0, turn = 6.2831853 * scatter(gl_FragCoord.xy + uTick);
  vec2 wide = 1.8 / vec2(textureSize(uShadeOut, 0));
  for (int i = 0; i < 8; i++) {
    float a = turn + 2.39996 * float(i), r = sqrt((float(i) + 0.5) / 8.0);
    open += step(s.z - bias, textureLod(uShadeOut, s.xy + wide * r * vec2(cos(a), sin(a)), 0.0).r);
  }
  return open / 8.0;
}

// The ground's own colour at a place: shaded garden grass and moss near the windows, deepening
// to woodland floor under the trees.
vec3 turf(vec2 at, out float lawn) {
  lawn = step(uLawn.x, at.x) * step(at.x, uLawn.y) * step(uLawn.z, at.y) * step(at.y, uLawn.w);
  float big = fbm(at * 0.045), mid = fbm(at * 0.31 + 9.0);
  vec3 meadow = mix(vec3(0.045, 0.075, 0.014), vec3(0.11, 0.135, 0.028), big);
  meadow = mix(meadow, vec3(0.14, 0.13, 0.045), 0.4 * smoothstep(0.5, 0.8, mid));
  float far = length(at - uMiddle);
  meadow = mix(meadow, vec3(0.012, 0.024, 0.008), smoothstep(0.5, 0.58, fbm(at * 0.011 + 3.0)) * smoothstep(110.0, 190.0, far));
  float past = max(max(uLawn.x - at.x, at.x - uLawn.y), max(uLawn.z - at.y, at.y - uLawn.w));
  meadow = mix(meadow, vec3(0.022, 0.027, 0.012) * (0.7 + 0.6 * mid), smoothstep(0.4, 4.5, past));
  vec3 garden = mix(vec3(0.036, 0.058, 0.013), vec3(0.058, 0.088, 0.020), big) * (0.76 + 0.46 * mid);
  float cover = 0.28 + 0.66 * smoothstep(0.35, 0.62, mid);
  return mix(mix(meadow, garden, lawn), vec3(0.67, 0.76, 0.83), cover);
}

// Grass in the light: the sky on it, darker toward the roots; the sun, which a low sun lays on
// the blades more than on the ground; and, looking toward the sun, the light that comes through.
vec3 grassLit(vec3 base, vec3 p, vec3 n, float tip, float open) {
  float sunny = clamp(0.3 + 2.0 * dot(n, uKey), 0.0, 1.3);
  float through = pow(max(dot(normalize(p - uEye), uKey), 0.0), 3.0);
  return base * (uSkyIrr * (0.45 + 0.55 * tip) + uKeyCol * open * (sunny * (0.5 + 0.6 * tip) + 0.9 * through * tip * vec3(1.0, 1.0, 0.5)));
}

// The colour as it leaves: in light's own numbers for the camera, or exposed here for the screen.
vec4 shown(vec3 col) {
  // What is not a number would stay in the gathered frames for good: it leaves as black.
  if (uFilmed) return vec4(mix(vec3(0.0), min(col, vec3(32.0)), greaterThanEqual(col, vec3(0.0))), 1.0);
  col *= uExposure;
  col = mix(col, vec3(dot(col, vec3(0.2126, 0.7152, 0.0722))), 0.1);
  col = clamp(col * (2.51 * col + 0.03) / (col * (2.43 * col + 0.59) + 0.14), 0.0, 1.0);
  return vec4(pow(col, vec3(1.0 / 2.2)) + (hash(gl_FragCoord.xy + 7.0) + hash(gl_FragCoord.yx + 3.0) - 1.0) * 0.012, 1.0);
}`;

const FRAG = `#version 300 es
precision highp float;
precision highp sampler2D;
in vec3 vP, vN;
in vec2 vUv, vLm;
uniform float uSpins;        // 1 on the seat, which turns: the camera has to know what moves
uniform bool uCut;           // whether the paint's photograph is leaves cut out of nothing
uniform vec4 uCrown;         // the middle of the crown a leaf belongs to and how far it reaches, or nothing
uniform int uKind;           // 0 a lit surface, 1 the display's glass, 2 a thing that glows, 4 a thing out of doors, 5 the land
uniform vec3 uColour;        // the paint, or the glow
uniform float uRough, uMetal;
uniform bool uPictured;      // whether the paint is a photograph
uniform vec3 uWash;          // a tint over the photograph
uniform float uThin;         // how much of the light behind a sheet comes through it
uniform bool uRelief;        // whether the paint has a second picture, of its slopes and its roughness
uniform sampler2D uPicture, uReliefPic, uLight, uGlass, uEnv;
uniform highp sampler2D uShadow;
uniform vec3 uTint[8];       // the colour of each baked picture of light at this hour
uniform float uGamma;
uniform mat4 uKeyView;       // a point of the room in the shadow picture: across, up, and how deep, 0 to 1
uniform vec4 uKeySpan;       // that picture's depth in metres, how wide a shadow's edge grows per metre, the widest, and what counts as in front
uniform float uOutside;      // past this x a point is out of doors
uniform vec3 uWindow;        // the middle of the doors, where most of the room's light comes from
uniform float uScreen;
uniform bool uUnder;         // whether this is the room as the floor reflects it
uniform float uGloss;        // how much of that reflection this paint gives back
uniform sampler2D uMirror;
uniform vec2 uPort;          // the frame's size in pixels
uniform vec4 uRing;          // where a click would walk to: x, z, how wide the ring, and how strong
uniform vec2 uGlitch;        // how hard the display glitches, 0 to 1, and a clock for it
uniform float uAlone;        // 1 while the display's picture fills the frame: nothing of the room shows on its glass
uniform float uClock;        // seconds, for gently swaying komorebi dappled leaf shadows
uniform vec3 uStars[3];      // the paper stars hung in the arches, each a warm light on what is near it
out vec4 outCol;
${OUT}

// Komorebi (木漏れ日): gently swaying dappled sunlight filtering through overhanging canopy leaves
// in the sun's projection plane so shadows and mid-air light shafts match 1:1 across the room.
float komorebi(vec2 uv, float t) {
  vec2 drift1 = vec2(sin(t * 0.45) * 0.022, cos(t * 0.35) * 0.014);
  vec2 drift2 = vec2(sin(t * 0.95 + 1.4) * 0.014, cos(t * 0.8 + 0.7) * 0.012);
  vec2 p1 = (uv + drift1) * vec2(8.5, 6.2);
  vec2 p2 = mat2(0.8, -0.6, 0.6, 0.8) * (uv + drift2) * vec2(19.0, 14.5);
  float bough = noise(p1);
  float leaves = 0.6 * noise(p2) + 0.4 * noise(p2 * 1.9 + 4.2);
  float canopy = 0.48 * bough + 0.52 * leaves;
  return mix(0.26, 1.18, smoothstep(0.30, 0.68, canopy));
}

// The baked light on this surface: eight pictures, two across and four down, in one sheet.
vec3 baked(vec2 m) {
  vec2 cell = vec2(0.5, 0.25), edge = 0.5 / vec2(textureSize(uLight, 0));
  vec3 sum = vec3(0.0);
  for (int i = 0; i < 8; i++) {
    if (uTint[i] == vec3(0.0)) continue;
    vec2 corner = vec2(float(i % 2), float(i / 2)) * cell;
    sum += uTint[i] * pow(textureLod(uLight, clamp(corner + m * cell, corner + edge, corner + cell - edge), 0.0).rgb, vec3(uGamma));
  }
  return sum;
}

// How much of the sun (or the moon) reaches a point: 1 in the open, 0 behind something. Light
// comes into the room by the glass alone, so the first shadow picture covers the glass, the deck
// before it and the trees beyond, and nothing else; out of doors, past its edges, the second
// picture answers. The further a point lies behind what shades it, the softer the shadow's edge:
// a leaf ten metres off throws a round soft spot, not its own shape.
float reached(vec3 p, vec3 n) {
  vec4 s = uKeyView * vec4(p + n * 0.004, 1.0);
  if (s.x <= 0.0 || s.x >= 1.0 || s.y <= 0.0 || s.y >= 1.0) return p.x < uOutside ? shadeOut(p + n * 0.03, 0.002) : 0.0;
  float turn = 6.2831853 * scatter(gl_FragCoord.xy + uTick), depth = 0.0, found = 0.0;
  if (uUnder) {
    // The floor blurs what it reflects: four points do for a shadow there.
    float open = 0.0;
    for (int i = 0; i < 4; i++) {
      float a = turn + 1.5707963 * float(i);
      open += step(s.z - uKeySpan.w, textureLod(uShadow, s.xy + 0.3 * uKeySpan.z * vec2(cos(a), sin(a)), 0.0).r);
    }
    return open * 0.25;
  }
  for (int i = 0; i < 12; i++) {
    float a = turn + 2.39996 * float(i), r = sqrt((float(i) + 0.5) / 12.0);
    float d = textureLod(uShadow, s.xy + uKeySpan.z * r * vec2(cos(a), sin(a)), 0.0).r;
    if (d < s.z - uKeySpan.w) { depth += d; found += 1.0; }
  }
  if (found < 0.5) return p.x >= uOutside ? komorebi(s.xy, uClock) : 1.0;
  float wide = clamp((s.z - depth / found) * uKeySpan.x * uKeySpan.y, 0.7 / float(textureSize(uShadow, 0).x), uKeySpan.z);
  float open = 0.0;
  for (int i = 0; i < 24; i++) {
    float a = turn + 2.39996 * float(i), r = sqrt((float(i) + 0.5) / 24.0);
    open += step(s.z - uKeySpan.w, textureLod(uShadow, s.xy + wide * r * vec2(cos(a), sin(a)), 0.0).r);
  }
  float lit = open / 24.0;
  // Indoors, modulate sunlit pools with gently swaying komorebi dappled canopy light.
  return p.x >= uOutside ? lit * komorebi(s.xy, uClock) : lit;
}

void main() {
  // The floor reflects what stands on it, not itself and not what lies below it. Keep walls,
  // baseboards and furniture solid all the way to y = 0 so no sliver leaks outdoor light under them.
  if (uUnder && ((vP.y < 0.005 && vN.y > 0.75) || vP.y < -0.002)) discard;
  vec3 col;
  if (uKind == 5) {
    // The land: its own colour with the grain of grass too small to draw, in the sun and the sky.
    float lawn;
    vec3 base = turf(vP.xz, lawn) * (0.72 + 0.56 * (0.5 * noise(vP.xz * vec2(23.0, 31.0)) + 0.5 * noise(vP.xz * 97.0)));
    vec3 n = normalize(vN);
    float far = length(vP - uEye);
    col = hazed(grassLit(base, vP, n, mix(0.3, 0.6, smoothstep(20.0, 70.0, far)), shadeOut(vP + n * 0.03, 0.0015)), vP);
  } else if (uKind == 4) {
    // Out of doors: the sky from above, the sun where the trees let it by, and through a leaf.
    vec3 paint = uColour;
    if (uPictured) {
      vec4 worn = texture(uPicture, vUv);
      if (uCut) {
        // Near, a leaf is cut to its own outline; far, where a pixel holds leaf and gap together, the card stays whole.
        vec2 px = vUv * vec2(textureSize(uPicture, 0));
        float coarse = 0.5 * log2(max(max(dot(dFdx(px), dFdx(px)), dot(dFdy(px), dFdy(px))), 1.0));
        if (worn.a < 0.5 * (1.0 - smoothstep(3.0, 4.5, coarse))) discard;
        if (worn.a < 0.995) {
          // What is not leaf takes the colour of the leaves round it, never black.
          vec4 about = textureLod(uPicture, vUv, coarse + 2.5);
          worn.rgb += (1.0 - worn.a) * about.rgb / max(about.a, 0.02);
        }
      }
      paint = pow(worn.rgb, vec3(2.2)) * uWash;
    }
    vec3 own = normalize(vN), eye = normalize(uEye - vP);
    if (dot(own, eye) < 0.0) own = -own;
    vec3 n = own;
    float deep = 1.0, lets = 1.0;
    if (uCrown.w > 0.0) {
      vec3 from = vP - uCrown.xyz;
      float out_ = length(from);
      // A leaf is lit as part of its crown, not as a card of its own.
      if (uCut) n = normalize(mix(from / max(out_, 1e-3), own, 0.35));
      // Deep in the crown less of the sky gets in,
      deep = mix(0.45, 1.0, smoothstep(0.25, 0.9, out_ / uCrown.w));
      // and less of the sun: by how much crown lies between this leaf and it.
      float along = dot(from, uKey), inside = uCrown.w * uCrown.w - out_ * out_ + along * along;
      lets = exp(-0.25 * max(sqrt(max(inside, 0.0)) - along, 0.0));
    }
    if (uCut) {
      // Snow rests on the tops of foliage, broken up by gaps between branches.
      float up = uCrown.w > 0.0 ? normalize(vP - uCrown.xyz).y : abs(normalize(vN).y);
      float cover = smoothstep(0.14, 0.74, up + 0.6 * (noise(vP.xz * 4.0) - 0.5));
      paint = mix(paint, vec3(0.64, 0.73, 0.80), 0.86 * cover);
    }
    float facing = dot(n, uKey), open = uKeyCol == vec3(0.0) ? 0.0 : shadeOut(vP + own * 0.05, 0.002);
    // A leaf between the eye and the sun is brighter than its lit face: the light comes on through it.
    float through = uThin * pow(max(dot(-eye, uKey), 0.0), 3.0), wrap = uCut ? 0.3 : 0.0;
    // The sky from above; from below, what the lawn gives back of the sky and the sun.
    vec3 ground = vec3(0.07, 0.1, 0.03) * (uSkyIrr + uKeyCol * max(uKey.y, 0.0));
    vec3 lit = mix(ground, uSkyIrr, 0.5 + 0.5 * n.y) * deep;
    vec3 sun = uKeyCol * mix(1.0, lets, 0.6) * (
      open * (max(facing + wrap, 0.0) / (1.0 + wrap) + uThin * (max(-facing, 0.0) + 0.7 * through) * vec3(1.0, 1.0, 0.55))
      // A leaf in another's shade still gets what the crown passes on, gone green on the way.
      + (1.0 - open) * 0.25 * uThin * lets * vec3(0.7, 1.0, 0.35));
    col = paint * (lit + sun);
    // A leaf's waxed face throws a glint of the sun back.
    if (uCut) col += uKeyCol * open * 0.06 * pow(max(dot(own, normalize(uKey + eye)), 0.0), 32.0);
    col = hazed(col, vP);
  } else if (uKind == 2) {
    // A shade lit from inside is brightest where it faces the eye, and dims as it turns away.
    // At night, keep the desk lamp bulb warmly bright and quiet down secondary room fixtures
    // into soft mood accents so the room stays restful and intimate.
    float faces = abs(dot(normalize(vN), normalize(uEye - vP)));
    float nearDesk = 1.0 - smoothstep(0.25, 0.70, length(vP - vec3(-0.60, 1.15, 3.77)));
    float isShelf = step(0.0, vP.x) * step(vP.z, 0.45) * step(0.85, vP.y);
    // The December lights at the arches stay lit: they are what the evening is for.
    float isArch = step(vP.x, -1.70) * step(1.4, vP.y);
    float nightDim = mix(1.0, max(max(mix(0.14, 0.95, nearDesk), 0.38 * isShelf), 0.9 * isArch), uNight);
    col = uColour * mix(0.55, 1.15, faces * faces) * nightDim;
  } else {
    vec3 paint = uColour;
    if (uPictured) paint = pow(texture(uPicture, vUv).rgb, vec3(2.2)) * uWash;
    vec3 n = normalize(vN), eye = normalize(uEye - vP);
    if (dot(n, eye) < 0.0) n = -n;
    vec3 level = n;
    float rough = uRough;
    vec2 slope = vec2(0.0);
    if (uRelief) {
      // The surface's own small slopes, laid over the mesh's: a frame worked out from how the
      // place and the picture change from one pixel to the next.
      vec3 relief = texture(uReliefPic, vUv).rgb;
      slope = relief.xy * 2.0 - 1.0;
      rough = relief.b;
      vec3 dp1 = dFdx(vP), dp2 = dFdy(vP), a = cross(dp2, n), b = cross(n, dp1);
      vec2 d1 = dFdx(vUv), d2 = dFdy(vUv);
      vec3 along = a * d1.x + b * d2.x, down = a * d1.y + b * d2.y;
      float fit = inversesqrt(max(max(dot(along, along), dot(down, down)), 1e-14));
      n = normalize(n * sqrt(max(1.0 - dot(slope, slope), 0.05)) + (along * slope.x - down * slope.y) * fit);
    }
    // The baked light knows nothing of those slopes. Most of it comes from the doors (out of
    // doors, from above): a slope turned that way is a little brighter, one turned away darker.
    vec3 source = vP.x < uOutside ? normalize(vec3(-0.3, 1.0, 0.0)) : normalize(uWindow - vP);
    vec3 lit = baked(vLm);
    float nv = max(dot(n, eye), 0.0);
    float fresnel = pow(1.0 - nv, 4.0);
    float metalFill = mix(1.0, 0.38 + 0.42 * fresnel, uMetal);
    col = paint * lit * metalFill * clamp(1.0 + 0.9 * (dot(n, source) - dot(level, source)), 0.4, 1.6);
    // Physically-based environment reflection probe (Cycles 360 IBL) with specular occlusion so
    // dark crevices, baseboards and pot undersides never pick up unoccluded grazing sky halos.
    vec3 refl = reflect(-eye, n);
    vec2 envUv = vec2(0.5 + atan(refl.x, -refl.z) / 6.2831853, 0.5 - asin(clamp(refl.y, -1.0, 1.0)) / 3.14159265);
    vec3 envCol = pow(textureLod(uEnv, envUv, rough * 6.0).rgb, vec3(2.2));
    float envLum = clamp(dot(lit, vec3(0.28, 0.52, 0.20)), 0.0, 2.0);
    vec3 F0 = mix(vec3(0.04), paint, uMetal);
    vec3 F = F0 + (max(vec3(1.0 - rough), F0) - F0) * pow(1.0 - nv, 5.0);
    vec3 envTint = mix(vec3(1.0), vec3(0.45, 0.54, 0.78), uNight * 0.7);
    float specOcc = mix(smoothstep(0.015, 0.24, envLum) * min(envLum * 1.35, 1.0), 0.18 + 0.82 * envLum, uMetal);
    float roughAtten = mix((1.0 - rough) * (1.0 - rough), 1.0 - 0.5 * rough * rough, uMetal);
    col += envCol * envTint * specOcc * F * mix(0.65, 1.45, uMetal) * roughAtten;
    // Soft overhead architectural skylight daylight wash by day, occluded strictly by local baked
    // irradiance so open surfaces brighten happily while contact corners stay deeply grounded.
    float skyOpen = (1.0 - uNight) * smoothstep(0.02, 0.22, envLum) * (0.45 + 0.55 * max(n.y, 0.0));
    col += paint * (1.0 - uMetal) * vec3(0.98, 0.995, 1.03) * 0.17 * skyOpen;
    // Focused late-night warm desk-lamp spotlight + subtle display glow: lights the desk, books,
    // keepsakes, chair and Persian rug beneath in an intimate pool while the rest of the room
    // stays hushed and restful so the moonlit garden and night sky read clearly through the arches.
    if (uNight > 0.01 && vP.x >= uOutside) {
      vec3 dPos = vec3(-0.60, 1.15, 3.77);
      vec3 toL = dPos - vP;
      float dLen = length(toL);
      if (dLen < 2.4 && vP.y < 1.24) {
        vec3 dDir = toL / max(dLen, 1e-4);
        vec3 aim = normalize(vec3(0.14, -0.92, -0.36));
        float cone = smoothstep(0.32, 0.84, dot(-dDir, aim));
        float fall = cone / (0.16 + dLen * dLen * 1.45) * (1.0 - smoothstep(1.35, 2.35, dLen));
        // Soft desk-shadow under the oak tabletop so light spills gently around the desk onto the rug.
        float underDesk = (vP.y < 0.72 && abs(vP.x + 0.48) < 0.36 && abs(vP.z - 3.18) < 0.82) ? 0.32 : 1.0;
        float ndl = max(dot(n, dDir), 0.0);
        vec3 warmDesk = vec3(1.0, 0.65, 0.30) * (1.68 * uNight * fall * underDesk);
        col += paint * (1.0 - uMetal) * warmDesk * ndl;
        vec3 dHalf = normalize(dDir + eye);
        float dSpec = pow(max(dot(n, dHalf), 0.0), mix(8.0, 48.0, 1.0 - rough)) * (1.0 - rough) * 0.45;
        col += warmDesk * mix(vec3(0.04), paint, uMetal) * dSpec * ndl;
      }
      // Subtle cool-white monitor spill right onto the keyboard, leather mat and desk front.
      vec3 mPos = vec3(-0.30, 1.04, 3.18);
      vec3 toM = mPos - vP;
      float mLen = length(toM);
      if (mLen < 1.15 && vP.x > -0.34) {
        vec3 mDir = toM / max(mLen, 1e-4);
        float mFall = max(dot(n, mDir), 0.0) / (0.20 + mLen * mLen * 2.8) * (1.0 - smoothstep(0.65, 1.15, mLen));
        col += paint * (1.0 - uMetal) * vec3(0.76, 0.86, 1.0) * (0.24 * uNight * mFall);
      }
    }
    // The paper stars glow on the plaster, oak and fir around them; more once the day has gone.
    if (vP.x >= uOutside) {
      for (int i = 0; i < 3; i++) {
        vec3 toS = uStars[i] - vP;
        float d2 = dot(toS, toS);
        if (d2 < 2.2) {
          float fall = max(dot(n, toS * inversesqrt(d2)), 0.0) / (0.05 + d2 * 3.2) * (1.0 - smoothstep(0.5, 2.2, d2));
          col += paint * (1.0 - uMetal) * vec3(1.0, 0.68, 0.38) * fall * mix(0.02, 0.16, uNight);
        }
      }
    }
    // And a smooth surface gives a little of that light back as a direct window sheen.
    float smooth_ = (1.0 - rough) * (1.0 - rough);
    float sheen = pow(max(dot(refl, source), 0.0), 2.0 + 40.0 * smooth_) * smooth_;
    col += lit * mix(vec3(0.04), paint, uMetal) * sheen * (0.85 + 1.1 * uMetal);
    float facing = dot(n, uKey);
    if (uKeyCol != vec3(0.0) && facing < 0.0 && uThin > 0.0) {
      // The light is behind this sheet: some of it comes through, in the sheet's colour.
      col += uKeyCol * reached(vP, -level) * -facing * paint * uThin;
    } else if (uKeyCol != vec3(0.0) && facing > 0.0) {
      float open = reached(vP, level);
      if (open > 0.0) {
        // The light itself, and the shine it leaves on a smooth surface.
        vec3 half_ = normalize(uKey + eye);
        float a = max(rough * rough, 0.002), nh = max(dot(n, half_), 0.0), k = nh * nh * (a * a - 1.0) + 1.0;
        float shine = a * a / (3.14159265 * k * k) * 0.25 / max(0.25, dot(n, eye));
        vec3 back = mix(vec3(0.04), paint, uMetal) + (1.0 - mix(vec3(0.04), paint, uMetal)) * pow(clamp(1.0 - dot(half_, eye), 0.0, 1.0), 5.0);
        col += uKeyCol * open * facing * (paint * (1.0 - uMetal) + back * min(shine, 40.0));
      }
    }
    if (uGloss > 0.0 && !uUnder) {
      // A sealed floor gives back the room above it: most at a glancing angle, blurred by its
      // finish, bent a little by each board's own slopes, occluded in wall/object contact crevices.
      float glance = 0.04 + 0.96 * pow(clamp(1.0 - dot(level, eye), 0.0, 1.0), 5.0);
      float floorOcc = smoothstep(0.015, 0.14, envLum);
      col += textureLod(uMirror, gl_FragCoord.xy / uPort + slope * 0.006, 1.0 + 4.5 * rough).rgb * glance * uGloss * floorOcc * (0.5 + paint.g);
    }
    if (uRing.w > 0.0 && level.y > 0.9 && vP.y < 0.03) {
      // Where a click would walk to: a hairline circle on the floor and a dot at its middle.
      float d = length(vP.xz - uRing.xy), fine = 0.0035 * length(uEye - vP);
      float mark = max(1.0 - smoothstep(fine, 2.0 * fine, abs(d - uRing.z)), 1.0 - smoothstep(2.0 * fine, 3.0 * fine, d));
      col = mix(col, vec3(1.1) / uExposure, mark * uRing.w);
    }
    if (uKind == 1) {
      // The display: its picture, over whatever the room leaves on its glass. Glitching, bands of
      // it slip sideways, its colours part, and a line here and there goes dim.
      vec2 at = vUv;
      float part = 0.0, dim = 1.0;
      if (uGlitch.x > 0.0) {
        float tick = floor(uGlitch.y * 28.0), band = floor(at.y * (10.0 + 32.0 * hash(vec2(tick, 3.0))));
        if (hash(vec2(band, tick)) > 1.0 - 0.55 * uGlitch.x) at.x += (hash(vec2(tick, band)) - 0.5) * 0.18 * uGlitch.x;
        part = 0.011 * uGlitch.x * (0.5 + hash(vec2(tick, 9.0)));
        dim = hash(vec2(floor(at.y * 220.0), tick)) > 1.0 - 0.14 * uGlitch.x ? 0.64 : 1.0;
      }
      vec3 page = vec3(texture(uGlass, at + vec2(part, 0.0)).r, texture(uGlass, at).g, texture(uGlass, at - vec2(part, 0.0)).b);
      col = col * (1.0 - uAlone) + pow(page, vec3(2.2)) * uScreen * dim;
    }
  }
  outCol = shown(col);
  outCol.a = 1.0 - uSpins;
}`;

// A shallow volume of snow beyond the window wall. The scene depth hides flakes behind
// mullions, furniture and foliage. Each seed follows the room clock, which stops in reduced motion.
const SNOW_VERT = `#version 300 es
uniform mat4 uView;
uniform float uTime, uHeight, uWindowX;
out float vLight;
float seed(uint value) {
  value ^= value >> 16;
  value *= 0x7feb352du;
  value ^= value >> 15;
  value *= 0x846ca68bu;
  value ^= value >> 16;
  return float(value & 65535u) / 65536.0;
}
void main() {
  uint id = uint(gl_VertexID) * 5u;
  float phase = seed(id + 1u), size = seed(id + 2u);
  float x = uWindowX - 0.30 - 7.0 * seed(id + 3u);
  float z = -4.0 + 17.0 * seed(id + 4u) + 0.20 * sin(uTime * 0.7 + phase * 25.0);
  float y = mod(7.0 * phase - uTime * (0.32 + 0.35 * size), 7.0) - 0.15;
  gl_Position = uView * vec4(x, y, z, 1.0);
  gl_PointSize = clamp(uHeight * (0.012 + 0.024 * size) / max(gl_Position.w, 0.1), 1.0, 7.0);
  vLight = 0.7 + 0.3 * size;
}`;
const SNOW_FRAG = `#version 300 es
precision mediump float;
in float vLight;
uniform vec3 uColour;
out vec4 outCol;
void main() {
  float r = length(gl_PointCoord * 2.0 - 1.0);
  if (r > 1.0) discard;
  outCol = vec4(uColour * vLight * (1.0 - 0.28 * r), 1.0);
}`;

// The sky, behind everything: one triangle over the whole frame, at the far end of the depth.
const SKY_VERT = `#version 300 es
out vec2 vAt;
void main() {
  vAt = vec2(float((gl_VertexID << 1) & 2), float(gl_VertexID & 2));
  gl_Position = vec4(vAt * 2.0 - 1.0, 1.0, 1.0);
}`;
const SKY_FRAG = `#version 300 es
precision highp float;
precision highp sampler2D;
in vec2 vAt;
uniform vec3 uRight, uUp, uAhead;
uniform vec4 uFrame;         // the frame on a plane a metre ahead: its middle, half its width and height
uniform float uFlip;         // -1 for the sky as the floor reflects it
uniform vec3 uDoors;         // the doors' plane along x, then where they begin and end along z
uniform float uHead;         // how high the doors are
out vec4 outCol;
${OUT}
void main() {
  vec3 way = normalize(uAhead + (uFrame.x + (vAt.x * 2.0 - 1.0) * uFrame.z) * uRight + (uFrame.y + (vAt.y * 2.0 - 1.0) * uFrame.w) * uUp);
  way.y *= uFlip;
  if (uFlip < 0.0) {
    // The floor can only give back the sky that the doors let in: any other way out of the
    // room is a wall, whatever sliver of it the reflection leaves undrawn at its foot.
    float t = (uDoors.x - uEye.x) / min(way.x, -1e-5);
    vec2 at = vec2(uEye.z + t * way.z, uEye.y + t * way.y);
    if (way.x >= 0.0 || at.x < uDoors.y || at.x > uDoors.z || at.y < 0.0 || at.y > uHead) { outCol = shown(vec3(0.0)); return; }
  }
  outCol = shown(min(sky(way), vec3(uFlip < 0.0 ? 6.0 : 64.0)));
}`;

// The grass: one blade drawn over and over, each copy with its own root, height, turn, lean,
// shade and width. A blade turns most of its flat to the eye and widens with distance, so the far
// ones do not flicker in and out; long grass moves in the air, a mown lawn does not.
const GRASS_VERT = `#version 300 es
layout(location = 0) in vec2 aAt;
layout(location = 1) in vec4 aRoot;
layout(location = 2) in vec4 aKind;
uniform mat4 uView;
uniform vec3 uFrom;
uniform float uTime;
out vec3 vP, vRoot;
out float vTip, vShade;
void main() {
  vec3 root = aRoot.xyz, toEye = uFrom - root;
  float tall = aRoot.w, turn = aKind.x * 6.2831853, far = length(toEye);
  vec3 own = vec3(cos(turn), 0.0, sin(turn)), flat_ = normalize(vec3(toEye.z, 0.0, -toEye.x));
  vec3 side = normalize(mix(own, flat_ * (dot(own, flat_) < 0.0 ? -1.0 : 1.0), 0.75));
  vec3 lean = vec3(cos(turn * 3.0 + 1.0), 0.0, sin(turn * 3.0 + 1.0)) * (0.1 + 0.45 * aKind.y);
  float air = sin(uTime * 1.6 + root.x * 0.4 + root.z * 0.3) + 0.4 * sin(uTime * 3.3 + root.x * 1.9);
  lean.xz += vec2(0.08, 0.05) * air * step(0.15, tall);
  float wide = (0.004 + 0.007 * aKind.w) * max(1.0, far / 8.0);
  vP = root + vec3(0.0, tall * aAt.y, 0.0) + lean * tall * aAt.y * aAt.y + side * aAt.x * wide * (1.0 - 0.9 * aAt.y * aAt.y);
  vRoot = root;
  vTip = aAt.y;
  vShade = aKind.z;
  gl_Position = uView * vec4(vP, 1.0);
}`;
const GRASS_FRAG = `#version 300 es
precision highp float;
precision highp sampler2D;
in vec3 vP, vRoot;
in float vTip, vShade;
out vec4 outCol;
${OUT}
void main() {
  float lawn;
  vec3 base = turf(vRoot.xz, lawn) * (0.8 + 0.5 * vShade);
  float open = uKeyCol == vec3(0.0) ? 0.0 : shadeOut(vRoot + vec3(0.0, 0.06, 0.0), 0.002);
  outCol = shown(hazed(grassLit(base, vP, vec3(0.0, 1.0, 0.0), vTip, open), vP));
}`;

// What a camera adds to a frame held in light's own numbers. Each fills the frame with one triangle.
const WHOLE_VERT = `#version 300 es
out vec2 vAt;
void main() {
  vAt = vec2(float((gl_VertexID << 1) & 2), float(gl_VertexID & 2));
  gl_Position = vec4(vAt * 2.0 - 1.0, 0.0, 1.0);
}`;

// The air: how many metres of sunlit air lie along each line of sight, weighed by how much of
// the light such air throws toward the eye (most when the eye looks toward the sun).
const BEAM_FRAG = `#version 300 es
precision highp float;
precision highp sampler2D;
in vec2 vAt;
uniform highp sampler2D uDepth, uShadow, uShadeOut;
uniform vec3 uEye, uRight, uUp, uAhead, uKey;
uniform vec4 uFrame;         // the frame on a plane a metre ahead: its middle, half its width and height
uniform vec2 uDeep;          // the two numbers that turn a stored depth back into metres ahead
uniform mat4 uKeyView, uOutView;
uniform float uBias, uOutBias, uOutside, uTick, uClock;
uniform vec2 uSteps;         // how many points of the room's air are read, and of the garden's
out vec4 outCol;
float scatter(vec2 at) { return fract(52.9829189 * fract(dot(at, vec2(0.06711056, 0.00583715)))); }
float bHash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
float bNoise(vec2 p) {
  vec2 i = floor(p), f = fract(p);
  f = f * f * (3.0 - 2.0 * f);
  return mix(mix(bHash(i), bHash(i + vec2(1.0, 0.0)), f.x), mix(bHash(i + vec2(0.0, 1.0)), bHash(i + vec2(1.0, 1.0)), f.x), f.y);
}
float beamKomorebi(vec2 uv, float t) {
  vec2 drift1 = vec2(sin(t * 0.45) * 0.022, cos(t * 0.35) * 0.014);
  vec2 drift2 = vec2(sin(t * 0.95 + 1.4) * 0.014, cos(t * 0.8 + 0.7) * 0.012);
  vec2 p1 = (uv + drift1) * vec2(8.5, 6.2);
  vec2 p2 = mat2(0.8, -0.6, 0.6, 0.8) * (uv + drift2) * vec2(19.0, 14.5);
  float canopy = 0.48 * bNoise(p1) + 0.52 * (0.6 * bNoise(p2) + 0.4 * bNoise(p2 * 1.9 + 4.2));
  return mix(0.22, 1.25, smoothstep(0.30, 0.68, canopy));
}
void main() {
  float seen = uDeep.y / (texture(uDepth, vAt).r * 2.0 - 1.0 - uDeep.x), ahead = min(seen, 18.0);
  vec3 way = uAhead + (uFrame.x + (vAt.x * 2.0 - 1.0) * uFrame.z) * uRight + (uFrame.y + (vAt.y * 2.0 - 1.0) * uFrame.w) * uUp;
  // The room's air first, as far as the glass: distinct komorebi light shafts + sunlit dust motes.
  float glass = way.x < 0.0 ? max((uOutside - uEye.x) / way.x, 0.0) : 1e6;
  ahead = min(ahead, glass);
  float lit = 0.0, start = scatter(gl_FragCoord.xy + uTick);
  for (int i = 0; i < int(uSteps.x); i++) {
    vec3 p = uEye + way * ahead * (float(i) + start) / uSteps.x;
    vec4 s = uKeyView * vec4(p, 1.0);
    if (s.x > 0.0 && s.x < 1.0 && s.y > 0.0 && s.y < 1.0) {
      float inSun = step(s.z - uBias, textureLod(uShadow, s.xy, 0.0).r);
      if (inSun > 0.5) {
        float k = beamKomorebi(s.xy, uClock);
        // Subtle atmospheric thickening near the arched windows + delicate suspended dust glints.
        float nearWin = 0.75 + 0.65 * exp(-max(p.x - uOutside, 0.0) * 0.45);
        vec3 mp = p * 7.5 + vec3(0.0, -uClock * 0.06, sin(uClock * 0.25) * 0.15);
        float mote = smoothstep(0.92, 0.995, bNoise(mp.xy + mp.z * 1.7)) * 0.75;
        lit += k * (nearWin + mote);
      }
    }
  }
  lit *= ahead / uSteps.x;
  // Then the garden's, a seventh as thick, out to the trees behind the fence: the sun's second
  // picture says where they and the trees on the lawn leave it dark.
  float reach = min(seen, 64.0 / length(way));
  if (reach > glass) {
    float open = 0.0;
    for (int i = 0; i < int(uSteps.y); i++) {
      vec3 p = uEye + way * mix(glass, reach, (float(i) + start) / uSteps.y);
      vec4 s = uOutView * vec4(p, 1.0);
      // It lies near the ground: above the trees there is almost none of it to light.
      if (s.x > 0.0 && s.x < 1.0 && s.y > 0.0 && s.y < 1.0 && s.z < 1.0) open += exp(-max(p.y, 0.0) / 5.0) * step(s.z - uOutBias, textureLod(uShadeOut, s.xy, 0.0).r);
    }
    lit += 0.08 * open / uSteps.y * (reach - glass);
  }
  float toward = dot(normalize(way), uKey), g = 0.56;
  float thrown = (1.0 - g * g) / (12.566 * pow(1.0 + g * g - 2.0 * g * toward, 1.5));
  outCol = vec4(lit * length(way) * thrown, 0.0, 0.0, 1.0);
}`;

// The lens: a bright thing spreads a little light round itself. The frame is made smaller five
// times over, then each size is laid back over the one above it.
const SMALLER_FRAG = `#version 300 es
precision highp float;
precision highp sampler2D;
in vec2 vAt;
uniform sampler2D uFrom;
uniform vec2 uStep;
uniform float uMost;
out vec4 outCol;
void main() {
  vec3 sum = vec3(0.0);
  for (int i = 0; i < 4; i++) sum += min(texture(uFrom, vAt + uStep * vec2(float(i % 2) * 2.0 - 1.0, float(i / 2) * 2.0 - 1.0)).rgb, vec3(uMost));
  outCol = vec4(sum * 0.25, 1.0);
}`;
const LARGER_FRAG = `#version 300 es
precision highp float;
precision highp sampler2D;
in vec2 vAt;
uniform sampler2D uFrom;
uniform vec2 uStep;
out vec4 outCol;
void main() {
  vec3 sum = vec3(0.0);
  for (int y = -1; y <= 1; y++)
    for (int x = -1; x <= 1; x++)
      sum += texture(uFrom, vAt + uStep * vec2(float(x), float(y))).rgb * float((2 - abs(x)) * (2 - abs(y)));
  outCol = vec4(sum / 16.0, 1.0);
}`;

// The lens. It is set on one distance, which the next program finds; what stands nearer or farther
// spreads into a disc, the wider the farther it is from that distance. The beams are laid on here
// too, so the frames gathered afterwards smooth both.
const LENS_FRAG = `#version 300 es
precision highp float;
precision highp sampler2D;
in vec2 vAt;
uniform sampler2D uScene, uBeams, uFocus, uSpread;
uniform highp sampler2D uDepth;
uniform vec3 uKeyCol;
uniform vec2 uBeamStep, uDeep, uPixel;
uniform vec3 uLens;          // the disc a point one dioptre out of focus makes, in pixels; the widest disc; how many points of it are read
uniform float uHaze, uTick;
out vec4 outCol;
float scatter(vec2 at) { return fract(52.9829189 * fract(dot(at, vec2(0.06711056, 0.00583715)))); }
float metres(vec2 at) { return uDeep.y / (textureLod(uDepth, at, 0.0).r * 2.0 - 1.0 - uDeep.x); }
float disc(float far, float focus) { return min(uLens.x * abs(focus - 1.0 / far), uLens.y); }
void main() {
  float focus = texture(uFocus, vec2(0.5)).r, deep = metres(vAt), mine = disc(deep, focus);
  vec4 here = texture(uScene, vAt);
  // How far anything round here spreads: this point's own disc, or a nearer thing's over it.
  float reach = max(mine, texture(uSpread, vAt).r);
  vec3 col = here.rgb;
  if (reach > 0.35) {
    bool nearer = 1.0 / deep > focus;
    float n = clamp(ceil(0.25 * reach * reach), 5.0, uLens.z), got = 0.0;
    float turn = 6.2831853 * scatter(gl_FragCoord.xy + uTick), shift = scatter(gl_FragCoord.yx + 0.618 * uTick + 19.0);
    vec3 sum = vec3(0.0);
    for (int i = 0; i < int(n); i++) {
      // The points fill the disc: each frame they stand elsewhere on it.
      float a = turn + 2.39996 * float(i), r = reach * sqrt((float(i) + shift) / n);
      vec2 at = vAt + r * vec2(cos(a), sin(a)) * uPixel;
      float far = metres(at), its = disc(far, focus);
      // What stands behind cannot spread over a sharp thing in front; a spread thing in front lets it through.
      if (far > deep) its = nearer ? max(its, mine) : min(its, mine * 2.0);
      // A point's light is shared over its own disc: a small disc gives each pixel it reaches more.
      float w = smoothstep(max(r, 0.75) - 0.5, max(r, 0.75) + 0.5, its) * min(reach * reach / max(its * its, 1.0), 4.0);
      sum += textureLod(uScene, at, 0.0).rgb * w;
      got += w;
    }
    // What no point reached is this pixel's own where it is sharp, and more of the same where it is spread.
    float left = max(n - got, 0.0), own = 1.0 - smoothstep(0.5, 1.5, mine);
    col = (sum + left * mix(got > 0.0 ? sum / got : here.rgb, here.rgb, own)) / max(got, n);
  }
  // The beams: four slanted reads, each already the mean of four points of the half-size sheet.
  float beam = 0.0;
  if (uHaze > 0.0)
    beam = 0.25 * (texture(uBeams, vAt + uBeamStep * vec2(-1.0, -0.33)).r + texture(uBeams, vAt + uBeamStep * vec2(0.33, -1.0)).r
      + texture(uBeams, vAt + uBeamStep * vec2(1.0, 0.33)).r + texture(uBeams, vAt + uBeamStep * vec2(-0.33, 1.0)).r);
  outCol = vec4(col + uKeyCol * uHaze * beam, here.a);
}`;

// How far the nearest things round a place spread: the widest disc of anything nearer than the
// lens is set, on a sheet a sixteenth the frame's size. The lens reads it to know where a near
// thing's blur reaches over what is sharp, and so where it need read nothing at all.
const SPREAD_FRAG = `#version 300 es
precision highp float;
precision highp sampler2D;
in vec2 vAt;
uniform highp sampler2D uDepth;
uniform sampler2D uFocus;
uniform vec2 uDeep, uPixel;
uniform vec3 uLens;
uniform float uTick;
out vec4 outCol;
float scatter(vec2 at) { return fract(52.9829189 * fract(dot(at, vec2(0.06711056, 0.00583715)))); }
void main() {
  float focus = texture(uFocus, vec2(0.5)).r, most = 0.0;
  vec2 shift = vec2(scatter(gl_FragCoord.xy + uTick), scatter(gl_FragCoord.yx + uTick + 19.0)) - 0.5;
  for (int y = -3; y <= 3; y++)
    for (int x = -3; x <= 3; x++) {
      vec2 at = vAt + (vec2(float(x), float(y)) + shift) * 0.45 * uLens.y * uPixel;
      most = max(most, uLens.x * ((texture(uDepth, at).r * 2.0 - 1.0 - uDeep.x) / uDeep.y - focus));
    }
  outCol = vec4(min(most, uLens.y), 0.0, 0.0, 1.0);
}`;

// Where the lens is set: on the display while it is near the frame's middle, and otherwise on
// what the middle holds. It is set on something that is there (the distance most of the middle
// stands at, the nearer on a tie, and not let go for a hair), never between two things, and it
// gets there over a moment, as a hand turns a focus ring. Kept in dioptres, in one pixel.
const FOCUS_FRAG = `#version 300 es
precision highp float;
precision highp sampler2D;
uniform highp sampler2D uDepth;
uniform sampler2D uWas;
uniform vec2 uDeep;
uniform vec4 uPull;          // how much of the way it goes in this frame; the display's distance in dioptres; the frame's height over its width; how much the display holds the lens
out vec4 outCol;
void main() {
  float near[25], was = texture(uWas, vec2(0.5)).r;
  for (int i = 0; i < 25; i++) {
    vec2 at = vec2(0.5) + 0.018 * vec2(float(i % 5 - 2) * uPull.z, float(i / 5 - 2));
    near[i] = (texture(uDepth, at).r * 2.0 - 1.0 - uDeep.x) / uDeep.y;
  }
  float most = -1.0, want = near[12];
  for (int i = 0; i < 25; i++) {
    float votes = 0.0, sum = 0.0;
    for (int j = 0; j < 25; j++) {
      float same = 1.0 - smoothstep(0.04, 0.08, abs(near[j] - near[i]));
      votes += same;
      sum += same * near[j];
    }
    float score = votes + 0.5 * near[i] + 4.0 * (1.0 - smoothstep(0.04, 0.08, abs(near[i] - was)));
    if (score > most) {
      most = score;
      want = sum / votes;
    }
  }
  outCol = vec4(mix(was, mix(want, uPull.y, uPull.w), uPull.x), 0.0, 0.0, 1.0);
}`;

// The frames gathered: each new one is laid a tenth over what the last ones left, found where
// the same point of the room stood then. Every frame looks from a hair to one side, so the ten
// of them hold more than one frame can: finer edges, and no grain from what is scattered.
const KEEP_FRAG = `#version 300 es
precision highp float;
precision highp sampler2D;
in vec2 vAt;
uniform sampler2D uNow, uWas;
uniform highp sampler2D uDepth;
uniform vec3 uEye, uRight, uUp, uAhead;
uniform vec4 uFrame;
uniform vec2 uDeep, uPixel;
uniform mat4 uBefore;        // a point of the room in the last frame
uniform float uKeep;         // how much of what was gathered stays
uniform vec3 uSpun;          // the seat's column, and how far it has turned since the last frame
out vec4 outCol;
// A bright point weighs no more than a pale one, or it would flicker.
vec3 squeezed(vec3 c) { return c / (1.0 + max(c.r, max(c.g, c.b))); }
void main() {
  vec4 mid = texture(uNow, vAt);
  vec3 now = squeezed(mid.rgb), low = now, high = now;
  for (int y = -1; y <= 1; y++)
    for (int x = -1; x <= 1; x++) {
      if (x == 0 && y == 0) continue;
      vec3 c = squeezed(texture(uNow, vAt + uPixel * vec2(float(x), float(y))).rgb);
      low = min(low, c);
      high = max(high, c);
    }
  float ahead = uDeep.y / (texture(uDepth, vAt).r * 2.0 - 1.0 - uDeep.x);
  vec3 way = uAhead + (uFrame.x + (vAt.x * 2.0 - 1.0) * uFrame.z) * uRight + (uFrame.y + (vAt.y * 2.0 - 1.0) * uFrame.w) * uUp;
  vec3 p = uEye + way * ahead;
  if (mid.a < 0.5) {
    // The seat was a little less far round.
    vec2 from = p.xz - uSpun.xy;
    p.xz = uSpun.xy + vec2(cos(uSpun.z) * from.x - sin(uSpun.z) * from.y, sin(uSpun.z) * from.x + cos(uSpun.z) * from.y);
  }
  vec4 was = uBefore * vec4(p, 1.0);
  vec2 at = was.xy / was.w * 0.5 + 0.5;
  float keep = was.w > 0.0 && at == clamp(at, 0.0, 1.0) ? uKeep : 0.0;
  // What was gathered may be of something that has since moved: it is held to what this frame shows round the point.
  vec3 old = squeezed(texture(uWas, at).rgb);
  old = mix(now, clamp(old, low, high), greaterThanEqual(old, vec3(0.0)));
  vec3 col = mix(now, old, keep);
  outCol = vec4(col / (1.0 - min(max(col.r, max(col.g, col.b)), 0.97)), 1.0);
}`;

// The film: the lens's spread, warmer than what it spreads from, its colours parting toward the
// corners and its corners darker; then the exposure, the film's curve and colours, and its grain.
const FILM_FRAG = `#version 300 es
precision highp float;
precision highp sampler2D;
in vec2 vAt;
uniform sampler2D uScene, uGlow;
uniform vec2 uPixel;
uniform float uVeil, uExposure, uTick, uGrain, uTall;
uniform vec3 uGrade;         // the contrast and the depth of colour laid over the curve, and how much an edge is given back
uniform vec2 uStraight;      // how much of the frame is shown as the display's own picture, untouched by the camera, and that picture's gain
out vec4 outCol;
float hash(vec2 at) { return fract(sin(dot(at, vec2(12.9898, 78.233))) * 43758.5453); }
vec3 squeezed(vec3 c) { return c / (1.0 + max(c.r, max(c.g, c.b))); }
// The film's curve (AgX, as Benjamin Wrensch fitted it): light's numbers, in stops, onto the screen's.
vec3 curve(vec3 x) {
  vec3 x2 = x * x, x4 = x2 * x2;
  return 15.5 * x4 * x2 - 40.14 * x4 * x + 31.96 * x4 - 6.868 * x2 * x + 0.4298 * x2 + 0.1191 * x - 0.00232;
}
void main() {
  vec3 plain = texture(uScene, vAt).rgb;
  vec2 off = vAt - 0.5;
  vec2 part = off * dot(off, off) * 0.0025;
  vec3 col = vec3(texture(uScene, vAt + part).r, plain.g, texture(uScene, vAt - part).b);
  // The gathered frames are a little soft: an edge gets back what gathering took.
  vec3 mid = squeezed(plain);
  vec3 a = squeezed(texture(uScene, vAt + vec2(uPixel.x, 0.0)).rgb), b = squeezed(texture(uScene, vAt - vec2(uPixel.x, 0.0)).rgb);
  vec3 c = squeezed(texture(uScene, vAt + vec2(0.0, uPixel.y)).rgb), d = squeezed(texture(uScene, vAt - vec2(0.0, uPixel.y)).rgb);
  // An edge is given back, but never past what stands either side of it: no ink line round a leaf.
  vec3 edged = clamp(mid + uGrade.z * (mid - 0.25 * (a + b + c + d)), min(mid, min(min(a, b), min(c, d))), max(mid, max(max(a, b), max(c, d))));
  col = clamp(squeezed(col) + edged - mid, 0.0, 0.97);
  col /= 1.0 - max(col.r, max(col.g, col.b));
  // Light spreads in the lens, and its red spreads farthest in the film behind it.
  col = mix(col, texture(uGlow, vAt).rgb / 5.0, uVeil * vec3(1.5, 1.0, 0.72));
  float out_ = off.x * off.x + off.y * off.y * uTall * uTall;
  col *= uExposure / ((1.0 + 0.75 * out_) * (1.0 + 0.75 * out_));
  col = mat3(0.842479062253094, 0.0423282422610123, 0.0423756549057051, 0.0784335999999992, 0.878468636469772, 0.0784336, 0.0792237451477643, 0.0791661274605434, 0.879142973793104) * col;
  col = curve((clamp(log2(max(col, 1e-8)), -12.47393, 4.026069) + 12.47393) / 16.5);
  // The grade: more contrast than the curve has alone, shade leaning cool and light warm.
  col = pow(max(col, 0.0), vec3(uGrade.x));
  float bright = dot(col, vec3(0.2126, 0.7152, 0.0722));
  col = bright + uGrade.y * (col - bright);
  col *= mix(vec3(0.96, 1.0, 1.05), vec3(1.005, 1.0, 0.995), smoothstep(0.05, 0.65, bright));
  col = mat3(1.19687900512017, -0.0528968517574562, -0.0529716355144438, -0.0980208811401368, 1.15190312990417, -0.0980434501171241, -0.0990297440797205, -0.0989611768448433, 1.15107367264116) * col;
  // Grain the size of a point of the page, new in every frame, and least where the frame is brightest.
  vec2 speck = floor(gl_FragCoord.xy * uGrain) + 61.0 * fract(uTick * 0.0731);
  col += (hash(speck + 7.0) + hash(speck.yx + 3.0) - 1.0) * max(0.005, mix(0.03, 0.01, bright) * smoothstep(0.0, 0.12, bright));
  // With the display filling the frame, the frame is the page: no lens, no film, its own colours.
  if (uStraight.x > 0.0) col = mix(col, pow(clamp(plain / uStraight.y, 0.0, 1.0), vec3(1.0 / 2.2)), uStraight.x);
  outCol = vec4(col, 1.0);
}`;

// ---- the room on a canvas ---------------------------------------------------------------------------------------

export interface Room {
  /** Minute of the day, 0 to 1439. */
  setMinute: (minute: number) => void;
  resize: () => void;
  /**
   * What the display shows: a canvas the page draws on, and says so when it has. The page may
   * make it any size, `glassTall` times as tall as it is wide.
   */
  glass: HTMLCanvasElement;
  glassTall: number;
  glassChanged: () => void;
  /** Where a window of this shape (width over height) sits on that canvas, as shares of its width and height. */
  windowOn: (aspect: number) => { x: number; y: number; w: number; h: number };
  /** How far into the room the camera has come: 0 with the display's window filling the frame, 1 standing in the room. */
  fly: (travel: number) => void;
  /** The display glitches for a moment. */
  glitch: () => void;
  /** Whether the room is near the screen. Away from it nothing is drawn. */
  setNear: (near: boolean) => void;
  /**
   * Whether the reader is far from the room. Far, it lets go of everything it holds on the GPU,
   * and takes it all up again from the files it keeps when they come back.
   */
  setAway: (away: boolean) => void;
  /** Whether the room moves by itself and glides: the seat turning, a walk taking its time. */
  setLively: (lively: boolean) => void;
  /** Turns the head: radians to the right, and up. */
  look: (right: number, up: number) => void;
  /** The pointer is over a point of the canvas, -1 to 1 across and up, or gone. Says whether a click there would walk. */
  point: (across: number | null, up?: number) => boolean;
  /** Walks to the floor under a point of the canvas. A point that is not floor walks nowhere. */
  go: (across: number, up: number) => boolean;
  /** Walks while held: forward (or back, below zero) and to the right (or left), each -1 to 1. */
  walk: (forward: number, right: number) => void;
  /** How wide the frame is, in radians a canvas width, so a drag can turn the head by what it covers. */
  wide: () => number;
}

/** The meshes and the sheet of baked light, under the folder the page hands over. */
const MESHES = 'room/meshes.bin.gz';
// Texture units: the sheet of light, the shadow picture, the display's glass, the paint being drawn,
// the room as the floor reflects it, and what the camera works on: the frame, its depth, the
// beams, the lens's spread. Then a paint's relief, and the sun's second picture, of the garden.
// Last, the frames gathered so far and where the lens is set.
const [
  LIGHT,
  SHADOW,
  GLASS,
  PICTURE,
  MIRROR,
  SCENE,
  DEPTH,
  BEAMS,
  GLOW,
  RELIEF,
  SHADE_OUT,
  KEPT,
  FOCUS,
  SPREAD,
  ENV,
] = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14];
/** The lens: the disc a point one dioptre out of focus makes and the widest disc, in pixels of a frame 900 tall; how fast the focus is pulled. */
const LENS = [4.2, 7.2];
const FOCUS_PULL = 5;
/** The film: its exposure over the light's own, its contrast, its depth of colour, and how much of an edge it gives back. */
const GRADE = [1.46, 1.42, 1.26, 0.65];
/** How many frames more the camera draws after the last change, for the picture to gather. */
const SETTLE = 32;
/** How dark a point of a leaf photograph is, of 255, before it counts as the black behind the leaves. */
const LEAF_DARK = 28;
/** How far to one side each frame looks, in pixels from end to end. */
const JITTER = 0.7;
const halton = (index: number, base: number) => {
  let [share, sum] = [1, 0];
  for (let i = index; i > 0; i = Math.floor(i / base)) {
    share /= base;
    sum += share * (i % base);
  }
  return sum;
};
const SHADOW_SIZE = 2048;
/** How far toward the sun from the doors a tree may stand and still shade them, in metres. */
const TREES_REACH = 46;
/** Half the sun's width in the sky, as the bake has it: how fast a shadow's edge softens with distance. */
const SUN_HALF = 0.0055;
/** Seconds the seat takes to go once round. */
const SEAT_TURN = 16;

const cross = (a: Vec3, b: Vec3): Vec3 => [
  a[1] * b[2] - a[2] * b[1],
  a[2] * b[0] - a[0] * b[2],
  a[0] * b[1] - a[1] * b[0],
];
const dot = (a: Vec3, b: Vec3) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const unit = (a: Vec3): Vec3 => scale3(a, 1 / Math.hypot(...a));
/** Four rows of (x, y, z, 1) as the columns WebGL wants. */
const columns = (rows: number[][]) =>
  new Float32Array([0, 1, 2, 3].flatMap((c) => rows.map((row) => row[c])));
const sub = (a: Vec3, b: Vec3): Vec3 => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
const add = (a: Vec3, b: Vec3): Vec3 => [a[0] + b[0], a[1] + b[1], a[2] + b[2]];
/** The display's glass: its middle, which way runs across it and up it, which way it faces, and its size in metres. */
const SCREEN = (() => {
  const [bl, br, tr, tl] = baked.screen as Vec3[];
  const [across, up] = [unit(sub(br, bl)), unit(sub(tl, bl))];
  return {
    middle: scale3(add(bl, tr), 0.5),
    across,
    up,
    out: cross(across, up),
    w: Math.hypot(...sub(br, bl)),
    h: Math.hypot(...sub(tl, bl)),
  };
})();
/** What a walker cannot see over: anything they go round is taken to stand this high. */
const STANDS = 0.75;
const IDENTITY = columns([
  [1, 0, 0, 0],
  [0, 1, 0, 0],
  [0, 0, 1, 0],
  [0, 0, 0, 1],
]);

export const mountRoom = (
  canvas: HTMLCanvasElement,
  /** The folder the room's files are under, and the poster on its wall: a picture in that folder, by name. */
  folder: string,
  poster: string,
  /** Called when the picture appears, and again if the browser takes the GPU away or gives it back. */
  onDrawn: (drawn: boolean) => void,
  /** Called after every frame drawn. */
  onFrame: () => void,
): Room | null => {
  const gl = canvas.getContext('webgl2', { antialias: true, alpha: false });
  if (!gl) return null;
  // Everything made on the GPU and not yet deleted, with what deletes it, so that `setAway` can
  // let all of it go at once.
  const made = new Map<object, (thing: object) => void>();
  const calls = gl as unknown as Record<string, (thing?: object) => object | null>;
  for (const kind of [
    'Texture',
    'Buffer',
    'Framebuffer',
    'Renderbuffer',
    'VertexArray',
    'Program',
    'Shader',
  ]) {
    const [create, drop] = [calls[`create${kind}`].bind(gl), calls[`delete${kind}`].bind(gl)];
    calls[`create${kind}`] = (...given) => {
      const thing = create(...given);
      if (thing) made.set(thing, drop);
      return thing;
    };
    calls[`delete${kind}`] = (thing) => {
      if (thing) made.delete(thing);
      return drop(thing);
    };
  }

  const glass = Object.assign(document.createElement('canvas'), {
    width: 1536,
    height: Math.round((1536 * SCREEN.h) / SCREEN.w),
  });
  // A phone has less memory than the room asks for. It gets the half sheet of light, its own small
  // pictures, smaller frames and shadows, and of the garden only what stands nearer the windows than FRONT.
  const phone = Math.min(screen.width, screen.height) < 700;
  const plants = phone
    ? PLANTS.map((plant) => {
        const kept = plant.copies.map((at, k) => [at, k] as const).filter(([at]) => at[0] > FRONT);
        return {
          ...plant,
          copies: kept.map(([at]) => at),
          casts: kept.filter(([, k]) => k < plant.casts).length,
        };
      })
    : PLANTS;
  // A paint the room still shows: one worn by something other than a plant left with no copies.
  const bare = new Set(plants.filter((plant) => !plant.copies.length).map((plant) => plant.part));
  const showing = new Set(baked.groups.filter((group) => !bare.has(group.part)).map((group) => group.paint));
  const worn = Object.entries(PAINTS).filter(([name]) => showing.has(name));
  // The whole sheet of light where the GPU can hold it and the screen is large enough to show it; half of it elsewhere.
  const whole = !phone && gl.getParameter(gl.MAX_TEXTURE_SIZE) >= baked.size * 4;
  const LIT = whole ? 'room/light.webp' : 'room/light-half.webp';
  const shadowSize = phone ? SHADOW_SIZE / 2 : SHADOW_SIZE;
  // The photograph each paint wears, by its file. The first frame waits for all of them.
  const fileOf = (paint: Paint) => (paint.picture === 'poster' ? `${poster}.webp` : paint.picture);
  // A paint's relief is read indoors alone: the garden's shading has no use for it, so what only the garden wears loads none.
  const indoors = new Set(baked.groups.filter((group) => group.part < 2).map((group) => group.paint));
  const reliefOf = (name: string, paint: Paint) => (indoors.has(name) ? paint.relief : undefined);
  const ENV_FILE = 'room/env.webp';
  const files = [
    ...new Set([
      LIT,
      ENV_FILE,
      ...worn.flatMap(([name, paint]) => [fileOf(paint) ?? [], reliefOf(name, paint) ?? []].flat()),
    ]),
  ];
  const loaded: Record<string, HTMLImageElement> = {};
  let geometry: ArrayBuffer | null = null;
  let minute = 720;
  let frame = frameFor(16 / 9);
  let near = true;
  let lively = true;
  let shown = false;
  let ready = false;
  let away = false;
  // Where the eye is, how far the head has turned and tilted, and where the feet are going.
  const eye: Vec3 = [...EYE];
  const head = { right: 0, up: 0 };
  let goal: [number, number] | null = null;
  const held = [0, 0];
  // How far in from the display the camera has come, and the floor under the pointer.
  let travel = 1;
  let aim: [number, number] | null = null;
  // When the display last began to glitch, and for how long it does.
  let glitched = -1e9;
  const GLITCH = 500;
  let seat = 0;
  let clock = 0;
  let frames = 0;
  let last = 0;
  let due = 0;
  // The camera's own count of frames, the seconds since the last, how many more it owes, and
  // where the room stood in the last one (nothing, when there is no last one to gather onto).
  let tick = 0;
  let pace = 0;
  // What each shadow picture was last drawn for, and the garden's, when.
  let roomShadeFor = '';
  let gardenShadeFor = '';
  let gardenShadeAt = -9;
  let seatWas = 0;
  let settle = 0;
  let before: Float32Array | null = null;
  // How many points of its disc the lens reads: fewer on a phone.
  const points = matchMedia('(pointer: coarse)').matches ? 8 : 10;

  let room: WebGLProgram, shade: WebGLProgram, heaven: WebGLProgram, grass: WebGLProgram;
  let snow: WebGLProgram | null = null;
  let meshes: WebGLVertexArrayObject | null = null;
  let blades: WebGLVertexArrayObject | null = null;
  let bladeCount = 0;
  let shadowsOut: WebGLFramebuffer | null = null;
  // Where each plant's copies stand, as the turn, growth and place the GPU wants.
  const copies: Record<number, Float32Array[]> = {};
  for (const plant of plants)
    copies[plant.part] = plant.copies.map(([x, y, z, turn, grow]) => {
      const [c, s_] = [grow * Math.cos((turn * Math.PI) / 180), grow * Math.sin((turn * Math.PI) / 180)];
      return columns([
        [c, 0, -s_, x],
        [0, grow, 0, y],
        [s_, 0, c, z],
        [0, 0, 0, 1],
      ]);
    });
  const shading = new Set(plants.filter((plant) => plant.shade).map((plant) => plant.part));
  const casting = Object.fromEntries(plants.map((plant) => [plant.part, plant.casts]));
  // Each copy as a ball about its foot, a little large for the wind: what a lens cannot see of them is not drawn.
  const balls = Object.fromEntries(
    plants.map((plant) => [
      plant.part,
      plant.copies.map(([x, y, z, , grow]) => [x, y, z, 1.1 * plant.reach * grow]),
    ]),
  );
  const hidden = (lens: Float32Array, [x, y, z, r]: number[]) => {
    // Behind the eye (a shadow picture has no such side), or off one of the frame's four.
    if (lens[3] * x + lens[7] * y + lens[11] * z + lens[15] < -r) return true;
    for (let axis = 0; axis < 2; axis++)
      for (let sign = -1; sign <= 1; sign += 2) {
        const [a, b] = [lens[3] + sign * lens[axis], lens[7] + sign * lens[4 + axis]];
        const [c, d] = [lens[11] + sign * lens[8 + axis], lens[15] + sign * lens[12 + axis]];
        if (a * x + b * y + c * z + d < -r * Math.hypot(a, b, c)) return true;
      }
    return false;
  };
  // The garden shows through the doors alone: their inner face, and from an eye in the room the
  // four planes through its edges, which a plant must reach past to be seen.
  const DOORS = (([, x, y0, y1, z0, z1]: number[]): Vec3[] => [
    [x, y0, z0],
    [x, y0, z1],
    [x, y1, z1],
    [x, y1, z0],
  ])(baked.opening);
  const through = (from: Vec3) => {
    const mid = scale3(add(DOORS[0], DOORS[2]), 0.5);
    return DOORS.map((corner, i) => {
      let n = unit(cross(sub(corner, from), sub(DOORS[(i + 1) % 4], from)));
      if (dot(n, sub(mid, from)) < 0) n = scale3(n, -1);
      return [...n, -dot(n, from)];
    });
  };
  const walled = (planes: number[][], [x, y, z, r]: number[]) =>
    planes.some(([a, b, c, d]) => a * x + b * y + c * z + d < -r);
  /** Whether a lens may see the doors at all: not when their four corners are off one side of its frame. */
  const doorsIn = (lens: Float32Array) => {
    const seen = DOORS.map(([x, y, z]) =>
      [0, 1, 3].map((row) => lens[row] * x + lens[4 + row] * y + lens[8 + row] * z + lens[12 + row]),
    );
    return !(
      seen.every(([, , w]) => w < 0) ||
      [0, 1].some((axis) => [-1, 1].some((sign) => seen.every((point) => point[2] + sign * point[axis] < 0)))
    );
  };
  // The room is drawn before the garden, so what a wall hides of the garden is never shaded. A phone
  // draws its own meshes, with the garden's plants in fewer, larger leaves (scripts/room/phone.py).
  const GROUPS = [...(phone ? baked.phone.groups : baked.groups)].sort(
    (a, b) => Number(a.part >= 2) - Number(b.part >= 2),
  );
  let beam: WebGLProgram, smaller: WebGLProgram, larger: WebGLProgram, film: WebGLProgram;
  let lensing: WebGLProgram, focusing: WebGLProgram, gathering: WebGLProgram, spreading: WebGLProgram;
  let shadows: WebGLFramebuffer | null = null;
  // The frame before the screen sees it, in light's own numbers, where the GPU can hold one.
  interface Sheet {
    into: WebGLFramebuffer;
    picture: WebGLTexture;
    w: number;
    h: number;
  }
  interface Stage {
    w: number;
    h: number;
    many: WebGLFramebuffer;
    stores: WebGLRenderbuffer[];
    depth: WebGLTexture;
    scene: Sheet;
    mirror: Sheet;
    beams: Sheet;
    glows: Sheet[];
    lensed: Sheet;
    kept: Sheet[];
    focus: Sheet[];
    spread: Sheet;
  }
  let filmed = false;
  let stage: Stage | null = null;
  let painted: Record<string, WebGLTexture> = {};
  // The photographs whose leaves are cut out of their black.
  let cut = new Set<string>();
  // Where each program keeps each of its numbers, asked once. A restored GPU builds new programs.
  const found = new WeakMap<WebGLProgram, Map<string, WebGLUniformLocation | null>>();
  const uniform = (program: WebGLProgram, name: string) => {
    let known = found.get(program);
    if (!known) found.set(program, (known = new Map()));
    let at = known.get(name);
    if (at === undefined) known.set(name, (at = gl.getUniformLocation(program, name)));
    return at;
  };

  const program = (vertex: string, fragment: string) => {
    const made = gl.createProgram()!;
    for (const [type, source] of [
      [gl.VERTEX_SHADER, vertex],
      [gl.FRAGMENT_SHADER, fragment],
    ] as const) {
      const shader = gl.createShader(type)!;
      gl.shaderSource(shader, source);
      gl.compileShader(shader);
      gl.attachShader(made, shader);
    }
    // Both programs read the corners the same way.
    ['p', 'n', 'uv', 'lm'].forEach((name, slot) => gl.bindAttribLocation(made, slot, name));
    gl.linkProgram(made);
    return gl.getProgramParameter(made, gl.LINK_STATUS) ? made : null;
  };

  const texture = (
    unit: number,
    source: TexImageSource | null,
    wrap: string | undefined,
    mipmaps: boolean,
  ) => {
    const made = gl.createTexture()!;
    gl.activeTexture(gl.TEXTURE0 + unit);
    gl.bindTexture(gl.TEXTURE_2D, made);
    // A reflected picture goes on sideways only: above and below it, its last row.
    const across = wrap === 'repeat' ? gl.REPEAT : wrap === 'mirror' ? gl.MIRRORED_REPEAT : gl.CLAMP_TO_EDGE;
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, across);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, wrap === 'repeat' ? gl.REPEAT : gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, mipmaps ? gl.LINEAR_MIPMAP_LINEAR : gl.LINEAR);
    if (source) {
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, source);
      if (mipmaps) gl.generateMipmap(gl.TEXTURE_2D);
    }
    return made;
  };

  const sheet = (w: number, h: number, levels = 1): Sheet => {
    const picture = gl.createTexture()!;
    gl.activeTexture(gl.TEXTURE0 + GLOW);
    gl.bindTexture(gl.TEXTURE_2D, picture);
    gl.texStorage2D(gl.TEXTURE_2D, levels, gl.RGBA16F, w, h);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, levels > 1 ? gl.LINEAR_MIPMAP_LINEAR : gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    const into = gl.createFramebuffer()!;
    gl.bindFramebuffer(gl.FRAMEBUFFER, into);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, picture, 0);
    return { into, picture, w, h };
  };

  /** The frames the camera works in, at the canvas's size: made again whenever that changes. */
  const staged = (w: number, h: number): Stage | null => {
    if (stage && stage.w === w && stage.h === h) return stage;
    if (stage) {
      for (const one of [
        stage.scene,
        stage.mirror,
        stage.beams,
        ...stage.glows,
        stage.lensed,
        stage.spread,
        ...stage.kept,
        ...stage.focus,
      ]) {
        gl.deleteFramebuffer(one.into);
        gl.deleteTexture(one.picture);
      }
      stage.stores.forEach((store) => gl.deleteRenderbuffer(store));
      gl.deleteTexture(stage.depth);
      gl.deleteFramebuffer(stage.many);
    }
    const stored = (format: number, sw: number, sh: number, samples: number, to: number) => {
      const store = gl.createRenderbuffer()!;
      gl.bindRenderbuffer(gl.RENDERBUFFER, store);
      gl.renderbufferStorageMultisample(gl.RENDERBUFFER, samples, format, sw, sh);
      gl.framebufferRenderbuffer(gl.FRAMEBUFFER, to, gl.RENDERBUFFER, store);
      return store;
    };
    // The room is drawn four samples to a pixel, so its edges are smooth, then gathered into one.
    const samples = Math.min(4, gl.getParameter(gl.MAX_SAMPLES));
    const many = gl.createFramebuffer()!;
    gl.bindFramebuffer(gl.FRAMEBUFFER, many);
    const stores = [
      stored(gl.RGBA16F, w, h, samples, gl.COLOR_ATTACHMENT0),
      stored(gl.DEPTH_COMPONENT24, w, h, samples, gl.DEPTH_ATTACHMENT),
    ];
    const whole = gl.checkFramebufferStatus(gl.FRAMEBUFFER) === gl.FRAMEBUFFER_COMPLETE;
    const scene = sheet(w, h);
    const depth = gl.createTexture()!;
    gl.activeTexture(gl.TEXTURE0 + DEPTH);
    gl.bindTexture(gl.TEXTURE_2D, depth);
    gl.texStorage2D(gl.TEXTURE_2D, 1, gl.DEPTH_COMPONENT24, w, h);
    for (const [key, value] of [
      [gl.TEXTURE_MIN_FILTER, gl.NEAREST],
      [gl.TEXTURE_MAG_FILTER, gl.NEAREST],
      [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE],
      [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE],
    ])
      gl.texParameteri(gl.TEXTURE_2D, key, value);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.TEXTURE_2D, depth, 0);
    // The reflection and the beams are soft things: half the size does for them.
    const [hw, hh] = [Math.max(1, w >> 1), Math.max(1, h >> 1)];
    const mirror = sheet(hw, hh, Math.floor(Math.log2(Math.max(hw, hh))) + 1);
    stores.push(stored(gl.DEPTH_COMPONENT24, hw, hh, 0, gl.DEPTH_ATTACHMENT));
    const beams = sheet(hw, hh);
    const glows = [1, 2, 3, 4, 5].map((k) => sheet(Math.max(1, w >> k), Math.max(1, h >> k)));
    const [lensed, kept, focus] = [sheet(w, h), [sheet(w, h), sheet(w, h)], [sheet(1, 1), sheet(1, 1)]];
    const spread = sheet(Math.max(1, w >> 4), Math.max(1, h >> 4));
    before = null;
    stage = { w, h, many, stores, depth, scene, mirror, beams, glows, lensed, kept, focus, spread };
    if (whole && gl.checkFramebufferStatus(gl.FRAMEBUFFER) === gl.FRAMEBUFFER_COMPLETE) return stage;
    filmed = false;
    return null;
  };

  // Everything the GPU holds. Made once the files are here, and again if the browser took the GPU
  // away and gave it back.
  const build = () => {
    if (!geometry || files.some((file) => !loaded[file])) return false;
    const [a, b, sky_, grass_] = [
      program(VERT, FRAG),
      program(SHADE_VERT, SHADE_FRAG),
      program(SKY_VERT, SKY_FRAG),
      program(GRASS_VERT, GRASS_FRAG),
    ];
    if (!a || !b || !sky_ || !grass_) return false;
    [room, shade, heaven, grass] = [a, b, sky_, grass_];

    snow = program(SNOW_VERT, SNOW_FRAG);

    // The grass first: one blade of seven corners, and where every copy of it grows.
    blades = gl.createVertexArray();
    gl.bindVertexArray(blades);
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(
      gl.ARRAY_BUFFER,
      new Float32Array([-1, 0, 1, 0, -0.85, 0.35, 0.85, 0.35, -0.55, 0.7, 0.55, 0.7, 0, 1]),
      gl.STATIC_DRAW,
    );
    gl.enableVertexAttribArray(0);
    gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
    const grown = sown();
    bladeCount = grown.byteLength / 20;
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, grown, gl.STATIC_DRAW);
    gl.enableVertexAttribArray(1);
    gl.vertexAttribPointer(1, 4, gl.FLOAT, false, 20, 0);
    gl.vertexAttribDivisor(1, 1);
    gl.enableVertexAttribArray(2);
    gl.vertexAttribPointer(2, 4, gl.UNSIGNED_BYTE, true, 20, 16);
    gl.vertexAttribDivisor(2, 1);

    const [corners, indices] = new Uint32Array(geometry, 0, 2);
    meshes = gl.createVertexArray();
    gl.bindVertexArray(meshes);
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, new Uint8Array(geometry, 8, corners * 28), gl.STATIC_DRAW);
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(
      gl.ELEMENT_ARRAY_BUFFER,
      new Uint32Array(geometry, 8 + corners * 28, indices),
      gl.STATIC_DRAW,
    );
    // A corner: where it is, which way it faces, where it falls on its paint and on the light.
    for (const [slot, size, type, normal, from] of [
      [0, 3, gl.FLOAT, false, 0],
      [1, 4, gl.BYTE, true, 12],
      [2, 2, gl.FLOAT, false, 16],
      [3, 2, gl.UNSIGNED_SHORT, true, 24],
    ] as const) {
      gl.enableVertexAttribArray(slot);
      gl.vertexAttribPointer(slot, size, type, normal, 28, from);
    }

    // The pictures hold numbers, not colours for a screen: the browser must not adjust them.
    gl.pixelStorei(gl.UNPACK_COLORSPACE_CONVERSION_WEBGL, gl.NONE);
    gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false);
    texture(LIGHT, loaded[LIT], undefined, false);
    texture(ENV, loaded[ENV_FILE], 'mirror', true);
    texture(GLASS, glass, undefined, true);
    const sharp = gl.getExtension('EXT_texture_filter_anisotropic');
    painted = {};
    cut = new Set();
    // What grows in the garden wears photographs of leaves on black. The black is not leaf: it
    // is marked as nothing, with the photograph's last, darkened ring of each leaf, so the page
    // can cut a leaf to its own outline. A sheet with little black on it is bark and stays whole.
    const cutOut = (picture: HTMLImageElement): ImageData | null => {
      const [w, h] = [picture.naturalWidth, picture.naturalHeight];
      const pen = Object.assign(document.createElement('canvas'), { width: w, height: h }).getContext('2d', {
        willReadFrequently: true,
      });
      if (!pen) return null;
      pen.drawImage(picture, 0, 0);
      const data = pen.getImageData(0, 0, w, h);
      const px = data.data;
      const leaf = new Uint8Array(w * h);
      let bare = 0;
      for (let i = 0; i < w * h; i++) {
        leaf[i] = Math.max(px[4 * i], px[4 * i + 1], px[4 * i + 2]) > LEAF_DARK ? 1 : 0;
        bare += 1 - leaf[i];
      }
      if (bare < 0.15 * w * h) return null;
      for (let i = 0; i < w * h; i++) {
        const whole = leaf[i] && leaf[i - 1] && leaf[i + 1] && leaf[i - w] && leaf[i + w];
        if (!whole) px[4 * i] = px[4 * i + 1] = px[4 * i + 2] = 0;
        px[4 * i + 3] = whole ? 255 : 0;
      }
      return data;
    };
    const outdoors = new Set(baked.groups.filter((group) => group.part >= 2).map((group) => group.paint));
    for (const [name, paint] of worn)
      for (const file of [fileOf(paint), reliefOf(name, paint)]) {
        if (!file || painted[file]) continue;
        const leaves =
          file !== paint.relief && paint.thin && outdoors.has(name) ? cutOut(loaded[file]) : null;
        if (leaves) cut.add(file);
        painted[file] = texture(PICTURE, leaves ?? loaded[file], paint.wrap, true);
        if (sharp) gl.texParameterf(gl.TEXTURE_2D, sharp.TEXTURE_MAX_ANISOTROPY_EXT, leaves ? 2 : 8);
      }

    // The shadow pictures: how deep the place is at each point, as the sun sees it. One of the
    // room through its window, one of the garden.
    const deepening = (unit: number) => {
      gl.activeTexture(gl.TEXTURE0 + unit);
      gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
      gl.texStorage2D(gl.TEXTURE_2D, 1, gl.DEPTH_COMPONENT24, shadowSize, shadowSize);
      for (const [key, value] of [
        [gl.TEXTURE_MIN_FILTER, gl.NEAREST],
        [gl.TEXTURE_MAG_FILTER, gl.NEAREST],
        [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE],
        [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE],
      ])
        gl.texParameteri(gl.TEXTURE_2D, key, value);
      const into = gl.createFramebuffer();
      gl.bindFramebuffer(gl.FRAMEBUFFER, into);
      gl.framebufferTexture2D(
        gl.FRAMEBUFFER,
        gl.DEPTH_ATTACHMENT,
        gl.TEXTURE_2D,
        gl.getParameter(gl.TEXTURE_BINDING_2D),
        0,
      );
      gl.drawBuffers([gl.NONE]);
      gl.readBuffer(gl.NONE);
      return into;
    };
    shadows = deepening(SHADOW);
    shadowsOut = deepening(SHADE_OUT);
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);

    gl.useProgram(shade);
    gl.uniform1i(uniform(shade, 'uPicture'), PICTURE);
    gl.useProgram(room);
    for (const [name, unit] of [
      ['uLight', LIGHT],
      ['uShadow', SHADOW],
      ['uGlass', GLASS],
      ['uPicture', PICTURE],
    ] as const)
      gl.uniform1i(uniform(room, name), unit);
    gl.uniform1i(uniform(room, 'uMirror'), MIRROR);
    gl.uniform1i(uniform(room, 'uReliefPic'), RELIEF);
    gl.uniform1i(uniform(room, 'uEnv'), ENV);
    gl.uniform1f(uniform(room, 'uGamma'), baked.gamma);
    for (const outside of [room, heaven, grass]) {
      gl.useProgram(outside);
      gl.uniform1i(uniform(outside, 'uShadeOut'), SHADE_OUT);
      gl.uniform4fv(uniform(outside, 'uLawn'), LAND.lawn);
      gl.uniform2fv(uniform(outside, 'uMiddle'), LAND.middle);
    }
    gl.enable(gl.DEPTH_TEST);
    gl.depthFunc(gl.LEQUAL); // the sky is drawn last, at the far end of the depth

    // The camera, where the GPU can hold a frame in light's own numbers. Elsewhere the room goes
    // straight to the screen, as it is.
    stage = null;
    roomShadeFor = gardenShadeFor = '';
    gardenShadeAt = -9;
    const held_ = gl.getExtension('EXT_color_buffer_float') || gl.getExtension('EXT_color_buffer_half_float');
    const [c, d, e, f, g, h, i, j] = held_
      ? [BEAM_FRAG, SMALLER_FRAG, LARGER_FRAG, FILM_FRAG, LENS_FRAG, FOCUS_FRAG, KEEP_FRAG, SPREAD_FRAG].map(
          (source) => program(WHOLE_VERT, source),
        )
      : [];
    filmed = !!(c && d && e && f && g && h && i && j);
    if (c && d && e && f && g && h && i && j) {
      [beam, smaller, larger, film, lensing, focusing, gathering, spreading] = [c, d, e, f, g, h, i, j];
      gl.useProgram(beam);
      gl.uniform1i(uniform(beam, 'uDepth'), DEPTH);
      gl.uniform1i(uniform(beam, 'uShadow'), SHADOW);
      gl.uniform1i(uniform(beam, 'uShadeOut'), SHADE_OUT);
      gl.useProgram(smaller);
      gl.uniform1i(uniform(smaller, 'uFrom'), GLOW);
      gl.useProgram(larger);
      gl.uniform1i(uniform(larger, 'uFrom'), GLOW);
      gl.useProgram(film);
      gl.uniform1i(uniform(film, 'uScene'), SCENE);
      gl.uniform1i(uniform(film, 'uGlow'), GLOW);
      gl.useProgram(lensing);
      gl.uniform1i(uniform(lensing, 'uScene'), SCENE);
      gl.uniform1i(uniform(lensing, 'uBeams'), BEAMS);
      gl.uniform1i(uniform(lensing, 'uDepth'), DEPTH);
      gl.uniform1i(uniform(lensing, 'uFocus'), FOCUS);
      gl.uniform1i(uniform(lensing, 'uSpread'), SPREAD);
      gl.useProgram(spreading);
      gl.uniform1i(uniform(spreading, 'uDepth'), DEPTH);
      gl.uniform1i(uniform(spreading, 'uFocus'), FOCUS);
      gl.useProgram(focusing);
      gl.uniform1i(uniform(focusing, 'uDepth'), DEPTH);
      gl.uniform1i(uniform(focusing, 'uWas'), FOCUS);
      gl.useProgram(gathering);
      gl.uniform1i(uniform(gathering, 'uNow'), SCENE);
      gl.uniform1i(uniform(gathering, 'uWas'), KEPT);
      gl.uniform1i(uniform(gathering, 'uDepth'), DEPTH);
    }
    ready = true;
    return true;
  };

  /**
   * Where the grass grows, a blade a row: its root and height, then its turn, lean, shade and
   * width, each 0 to 255. Thick near the doors and thinner with distance, so a screen's width
   * holds as many blades far off as near; short on the lawn, long past the fence.
   */
  const sown = () => {
    const count = matchMedia('(pointer: coarse)').matches ? 35_000 : 90_000;
    const rows = new ArrayBuffer(count * 20);
    const [places, kinds] = [new Float32Array(rows), new Uint8Array(rows)];
    let state = 20261207;
    const next = () => {
      state = (state + 0x6d2b79f5) | 0;
      let t = Math.imul(state ^ (state >>> 15), 1 | state);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
    const [cx, cz] = LAND.middle;
    const [fenceX, houseX, z0, z1] = LAND.lawn;
    const [deckX, deck0, deck1] = LAND.deck;
    let made = 0;
    for (let tries = 0; made < count && tries < count * 4; tries++) {
      const [r, a] = [1.8 * (75 / 1.8) ** next(), Math.PI * 0.49 * (2 * next() - 1)];
      const [x, z] = [cx - r * Math.cos(a), cz + r * Math.sin(a)];
      const lawn = x > fenceX && x < houseX && z > z0 && z < z1;
      // Keep grass clear of the stone ledge right below the arched windows.
      if (x > deckX - 0.14 && z > deck0 - 0.08 && z < deck1 + 0.08) continue;
      const patch = 0.5 + 0.5 * Math.sin(x * 0.37 + 1.3) * Math.sin(z * 0.29 + 0.4);
      places.set(
        [x, groundAt(x, z), z, lawn ? 0.08 + 0.12 * next() : 0.22 + 0.34 * next() * (0.5 + patch)],
        made * 5,
      );
      kinds.set([next() * 255, next() * 255, next() * 255, next() * 255], made * 20 + 16);
      made++;
    }
    return new Uint8Array(rows, 0, made * 20);
  };

  /** How much of the glass a window of this shape takes: its width and height in metres. */
  const windowSize = (aspect: number) => {
    const w = Math.min(SCREEN.w, SCREEN.h * aspect);
    return [w, w / aspect];
  };

  /**
   * Where the eye is, which way it faces (level ahead, to the right, ahead with its tilt, and up)
   * and its frame. In the room that is the walker's own head. On the way in it starts square to
   * the display, so close that the page's window on the glass fills the frame, and draws back
   * along a curve to where the walker stands, looking at the glass for most of the way.
   */
  const seen = () => {
    const facing = (yaw: number, tilt: number) => {
      const flat: Vec3 = [-Math.sin(yaw), 0, -Math.cos(yaw)];
      const right: Vec3 = [Math.cos(yaw), 0, -Math.sin(yaw)];
      const ahead: Vec3 = [flat[0] * Math.cos(tilt), Math.sin(tilt), flat[2] * Math.cos(tilt)];
      return { flat, right, ahead, up: cross(right, ahead) };
    };
    const [yaw, tilt] = [TURN - head.right, head.up];
    if (travel >= 1) return { at: eye, frame, ...facing(yaw, tilt) };
    const far = windowSize(canvas.width / canvas.height)[0] / 2 / frame.halfW;
    const from = add(SCREEN.middle, scale3(SCREEN.out, far));
    const back = add(SCREEN.middle, scale3(SCREEN.out, far + 1.4));
    const e = travel * travel * (3 - 2 * travel);
    const at = [0, 1, 2].map(
      (i) => (1 - e) * (1 - e) * from[i] + 2 * e * (1 - e) * back[i] + e * e * eye[i],
    ) as Vec3;
    const to = unit(sub(SCREEN.middle, at));
    const swing = smooth(0.4, 1, e);
    const yawTo = Math.atan2(-to[0], -to[2]);
    const round = ((((yaw - yawTo) % (2 * Math.PI)) + 3 * Math.PI) % (2 * Math.PI)) - Math.PI;
    return {
      at,
      frame: { x: frame.x * swing, y: frame.y * swing, halfW: frame.halfW, halfH: frame.halfH },
      ...facing(yawTo + round * swing, mix(Math.asin(to[1]), tilt, swing)),
    };
  };

  /**
   * The floor under a point of the canvas, as a place to stand: nothing where the point is a wall,
   * the garden, or something that stands in the way.
   */
  const floorUnder = (across: number, upward: number): [number, number] | null => {
    if (travel < 1) return null;
    const { right, ahead, up } = seen();
    const [fx, fy] = [frame.x + across * frame.halfW, frame.y + upward * frame.halfH];
    const ray = unit([0, 1, 2].map((i) => ahead[i] + fx * right[i] + fy * up[i]) as Vec3);
    if (ray[1] > -0.02) return null;
    const reach = -eye[1] / ray[1];
    const [x, z] = [eye[0] + ray[0] * reach, eye[2] + ray[2] * reach];
    const [x0, x1, , , z0, z1] = baked.room;
    if (x < x0 || x > x1 || z < z0 || z > z1) return null;
    for (const [ax, az, radius] of baked.avoid) {
      // The ray comes down toward the floor. If it is still below a thing's top where it leaves
      // that thing's ground, the thing is what the pointer is on.
      const body = Math.max(0.15, radius - 0.3);
      const [ox, oz] = [eye[0] - ax, eye[2] - az];
      const [a, b, c] = [
        ray[0] ** 2 + ray[2] ** 2,
        ox * ray[0] + oz * ray[2],
        ox * ox + oz * oz - body * body,
      ];
      const root = b * b - a * c;
      if (root <= 0) continue;
      const leaves = (-b + Math.sqrt(root)) / a;
      if (
        leaves > 0 &&
        (-b - Math.sqrt(root)) / a < reach &&
        eye[1] + ray[1] * Math.min(leaves, reach) < STANDS
      )
        return null;
    }
    return standing(x, z);
  };

  /** A place to stand as near to (x, z) as the walls and the furniture allow. */
  const standing = (x: number, z: number): [number, number] => {
    const [x0, x1, , , z0, z1] = baked.room;
    for (let pass = 0; pass < 2; pass++) {
      for (const [ax, az, radius] of baked.avoid) {
        const gap = Math.hypot(x - ax, z - az);
        if (gap >= radius) continue;
        const out = gap < 1e-6 ? [1, 0] : [(x - ax) / gap, (z - az) / gap];
        [x, z] = [ax + out[0] * radius, az + out[1] * radius];
      }
      x = Math.min(x1 - REACH, Math.max(x0 + REACH, x));
      z = Math.min(z1 - REACH, Math.max(z0 + REACH, z));
    }
    return [x, z];
  };

  /** The seat's turn about its column. */
  const turned = (angle: number) => {
    const [c, s] = [Math.cos(angle), Math.sin(angle)];
    const [x, z] = baked.chair;
    return columns([
      [c, 0, s, x - c * x - s * z],
      [0, 1, 0, 0],
      [-s, 0, c, z + s * x - c * z],
      [0, 0, 0, 1],
    ]);
  };

  /**
   * The groups `each` lets by: the seat with its turn, a plant once for each of its copies that
   * `lens` can see (for a shadow or the floor's reflection, `near` leaves out the copies that
   * stand too far back) and that `doors`, where given, do not wall off; the rest as it stands.
   */
  const meshesOf = (
    to: WebGLProgram,
    lens: Float32Array,
    each: (group: (typeof baked.groups)[number]) => boolean,
    near = false,
    doors: number[][] | null = null,
  ) => {
    const [model, sway, flutter] = ['uModel', 'uSway', 'uFlutter'].map((name) => uniform(to, name));
    const spun = turned(seat);
    const crown = uniform(to, 'uCrown'); // the shadow program has none, and the call is then ignored
    gl.uniform1f(uniform(to, 'uTime'), clock);
    for (const group of GROUPS) {
      if (!each(group)) continue;
      const stands = copies[group.part];
      gl.uniform1f(sway, stands ? 1 : 0);
      gl.uniform1f(flutter, stands && PAINTS[group.paint].thin ? 1 : 0);
      const most = stands && near ? casting[group.part] : Infinity;
      (stands ?? [group.part === 1 ? spun : IDENTITY]).forEach((place, k) => {
        if (stands && (k >= most || hidden(lens, balls[group.part][k]))) return;
        if (stands && doors && walled(doors, balls[group.part][k])) return;
        const ball = stands && shading.has(group.part) ? balls[group.part][k] : null;
        gl.uniform4f(
          crown,
          ball?.[0] ?? 0,
          ball ? ball[1] + 0.5 * ball[3] : 0,
          ball?.[2] ?? 0,
          ball ? 0.45 * ball[3] : 0,
        );
        gl.uniformMatrix4fv(model, false, place);
        gl.drawElements(gl.TRIANGLES, group.count, gl.UNSIGNED_INT, group.first * 4);
      });
    }
  };

  /**
   * The place as the sun or the moon sees it: across, up and depth, each 0 to 1. `room` is the
   * room through its window, with the deck before the doors and, back toward the sun, the trees
   * that shade them; indoors, whatever lies outside that view gets no light at all, because the
   * walls are in the way. `garden` is the garden whole.
   */
  const keyView = (key: Vec3) => {
    const ahead = scale3(key, -1);
    const right = unit(cross(ahead, [0, 1, 0]));
    const up = cross(right, ahead);
    const cornersOf = ([x0, x1, y0, y1, z0, z1]: number[]): Vec3[] =>
      [x0, x1].flatMap((x) => [y0, y1].flatMap((y) => [z0, z1].map((z): Vec3 => [x, y, z])));
    const span = (points: Vec3[], axis: Vec3, pad: number) => {
      const at = points.map((point) => dot(point, axis));
      return [Math.min(...at) - pad, Math.max(...at) + pad];
    };
    const row = (axis: Vec3, [low, high]: number[]) => [
      ...scale3(axis, 1 / (high - low)),
      -low / (high - low),
    ];
    const seen = (across: number[], tall: number[], deep: number[]) => ({
      view: columns([row(right, across), row(up, tall), row(ahead, deep), [0, 0, 0, 1]]),
      metres: deep[1] - deep[0],
      across: across[1] - across[0],
    });
    const lit = [...cornersOf(baked.opening), ...cornersOf(baked.porch)];
    const garden = cornersOf(baked.garden);
    return {
      room: seen(span(lit, right, 0.1), span(lit, up, 0.1), [
        span(lit, ahead, 0)[0] - TREES_REACH,
        span(cornersOf(baked.room), ahead, 0.2)[1],
      ]),
      garden: seen(span(garden, right, 0.5), span(garden, up, 0.5), span(garden, ahead, 0.5)),
    };
  };

  const draw = () => {
    if (!ready || (!near && shown) || gl.isContextLost()) return;
    const light = lightAt(minute);
    const lit = light.keyCol.some((part) => part > 0);
    const { room: key, garden } = keyView(light.key);
    gl.bindVertexArray(meshes);

    if (lit) {
      // First the shadow pictures. Their numbers run -1 to 1 on the way in, 0 to 1 when read.
      const sunAt = light.key.join();
      const roomStamp = `${sunAt}|${clock}|${seat}`;
      // Whether another frame is sure to come.
      const follows = lively || (filmed && settle > 0);
      frames++;
      gl.useProgram(shade);
      gl.viewport(0, 0, shadowSize, shadowSize);
      for (const [into, view, casts] of [
        // The room's: everything but what glows, the land, the walkers and the flowers at the fence.
        [shadows, key.view, (part: number) => part < 3 || shading.has(part)],
        // The garden's: the trees and the fence.
        [shadowsOut, garden.view, (part: number) => part === 2 || shading.has(part)],
      ] as const) {
        if (into === shadows) {
          // The room's: when the sun, the trees or the seat have moved.
          if (roomStamp === roomShadeFor) continue;
          roomShadeFor = roomStamp;
        } else {
          // The garden's is the larger job: when the sun has moved (while the dial is dragged,
          // every other frame), and every fourth frame for the sway of its trees.
          const since = frames - gardenShadeAt;
          const moved = sunAt !== gardenShadeFor && !(follows && since < 2);
          if (!moved && !(lively && since >= 4)) continue;
          gardenShadeFor = sunAt;
          gardenShadeAt = frames;
        }
        gl.bindFramebuffer(gl.FRAMEBUFFER, into);
        gl.clear(gl.DEPTH_BUFFER_BIT);
        const clip = view.slice();
        for (let column = 0; column < 4; column++)
          for (let rowAt = 0; rowAt < 3; rowAt++)
            clip[column * 4 + rowAt] = 2 * clip[column * 4 + rowAt] - (column === 3 ? 1 : 0);
        gl.uniformMatrix4fv(uniform(shade, 'uView'), false, clip);
        const shadeCut = uniform(shade, 'uCut');
        meshesOf(
          shade,
          clip,
          (group) => {
            const paint = PAINTS[group.paint];
            if (paint.glow || !casts(group.part)) return false;
            const file = fileOf(paint) ?? '';
            const isCut = cut.has(file);
            gl.uniform1i(shadeCut, isCut ? 1 : 0);
            if (isCut && painted[file]) {
              gl.activeTexture(gl.TEXTURE0 + PICTURE);
              gl.bindTexture(gl.TEXTURE_2D, painted[file]);
            }
            return true;
          },
          true,
        );
      }
    }

    const { right, ahead, up, at, frame: shot } = seen();
    const [close, far] = [0.1, 1200];
    const row = (axis: Vec3, extra = 0) => [...axis, -dot(at, axis) + extra];
    /** The room onto a frame whose middle is here, on the plane a metre ahead. */
    const lensOf = (x: number, y: number) => {
      const [l, r, b, t] = [x - shot.halfW, x + shot.halfW, y - shot.halfH, y + shot.halfH];
      return columns([
        row(
          scale3(
            [
              2 * right[0] - (r + l) * ahead[0],
              2 * right[1] - (r + l) * ahead[1],
              2 * right[2] - (r + l) * ahead[2],
            ],
            1 / (r - l),
          ),
        ),
        row(
          scale3(
            [2 * up[0] - (t + b) * ahead[0], 2 * up[1] - (t + b) * ahead[1], 2 * up[2] - (t + b) * ahead[2]],
            1 / (t - b),
          ),
        ),
        row(scale3(ahead, (far + close) / (far - close)), (-2 * far * close) / (far - close)),
        row(ahead),
      ]);
    };

    const on = filmed ? staged(canvas.width, canvas.height) : null;
    // The camera gathers its frames, and each looks from a hair to one side of the last: never
    // while the display fills the frame, where the page must stay as it is.
    const gathers = on ? smooth(0.1, 0.3, travel) : 0;
    if (on) tick++;
    const [sx, sy] = on
      ? [
          shot.x + (gathers * JITTER * (halton((tick % 16) + 1, 2) - 0.5) * 2 * shot.halfW) / on.w,
          shot.y + (gathers * JITTER * (halton((tick % 16) + 1, 3) - 0.5) * 2 * shot.halfH) / on.h,
        ]
      : [shot.x, shot.y];
    const view = lensOf(sx, sy);
    const scattered = on ? 5.588238 * (tick % 64) * gathers : 0;
    gl.useProgram(room);
    gl.uniform3fv(uniform(room, 'uTint'), light.tint);
    gl.uniformMatrix4fv(uniform(room, 'uKeyView'), false, key.view);
    gl.uniform4f(uniform(room, 'uKeySpan'), key.metres, SUN_HALF / key.across, 0.013, 0.004 / key.metres);
    gl.uniform1f(uniform(room, 'uClock'), clock);
    gl.uniform3fv(uniform(room, 'uStars'), STARS);
    gl.uniform1f(uniform(room, 'uOutside'), baked.opening[0] - 0.001);
    gl.uniform3f(
      uniform(room, 'uWindow'),
      baked.opening[0],
      (baked.opening[2] + baked.opening[3]) / 2,
      (baked.opening[4] + baked.opening[5]) / 2,
    );
    gl.uniform1f(uniform(room, 'uScreen'), light.screen);
    // What everything out of doors has to know, whichever program draws it.
    for (const outside of [room, heaven, grass]) {
      gl.useProgram(outside);
      gl.uniform1i(uniform(outside, 'uFilmed'), on ? 1 : 0);
      gl.uniform1f(uniform(outside, 'uTick'), scattered);
      gl.uniform1f(uniform(outside, 'uExposure'), light.exposure);
      gl.uniform3fv(uniform(outside, 'uKey'), light.key);
      gl.uniform3fv(uniform(outside, 'uKeyCol'), light.keyCol);
      gl.uniform3fv(uniform(outside, 'uSkyHigh'), light.skyHigh);
      gl.uniform3fv(uniform(outside, 'uSkyLow'), light.skyLow);
      gl.uniform3fv(uniform(outside, 'uAfterglow'), light.afterglow);
      gl.uniform2fv(uniform(outside, 'uSunSide'), light.sunSide);
      gl.uniform3fv(uniform(outside, 'uSkyIrr'), light.skyIrr);
      gl.uniform1f(uniform(outside, 'uNight'), 1 - light.day);
      gl.uniform1f(uniform(outside, 'uMist'), light.mist);
      gl.uniformMatrix4fv(uniform(outside, 'uOutView'), false, garden.view);
    }
    gl.useProgram(room);
    const spins = uniform(room, 'uSpins');
    const [kind, colour, rough, metal, pictured, relief, wash, thin, gloss] = [
      'uKind',
      'uColour',
      'uRough',
      'uMetal',
      'uPictured',
      'uRelief',
      'uWash',
      'uThin',
      'uGloss',
    ].map((name) => uniform(room, name));
    /** The room into whatever frame is bound: as the eye sees it, or as the floor reflects it. */
    const paintRoom = (w: number, h: number, lens: Float32Array, from: Vec3, under: boolean) => {
      gl.viewport(0, 0, w, h);
      gl.clearColor(0, 0, 0, 1);
      gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
      gl.useProgram(room);
      gl.bindVertexArray(meshes);
      gl.uniformMatrix4fv(uniform(room, 'uView'), false, lens);
      gl.uniform3fv(uniform(room, 'uEye'), from);
      gl.uniform1i(uniform(room, 'uUnder'), under ? 1 : 0);
      gl.uniform2f(uniform(room, 'uPort'), w, h);
      const alone = 1 - smooth(0, 0.12, travel);
      gl.uniform2f(
        uniform(room, 'uGlitch'),
        Math.max(0, 1 - (performance.now() - glitched) / GLITCH),
        (performance.now() / 1000) % 60,
      );
      gl.uniform1f(uniform(room, 'uAlone'), alone);
      // From inside the room the garden is what the doors show of it, and nothing when they are out of frame.
      const inside = from[0] > baked.opening[1] + 0.05;
      const garden = !inside || doorsIn(lens);
      const ring = under ? null : (aim ?? goal);
      gl.uniform4f(uniform(room, 'uRing'), ring?.[0] ?? 0, ring?.[1] ?? 0, 0.16, ring ? 0.85 : 0);
      meshesOf(
        room,
        lens,
        (group) => {
          // The walkers are out by day. The floor's reflection has no use for the flowers at the fence or the shrubs behind it.
          if (group.part === 4 && light.day < 0.5) return false;
          if (under && (group.part === 11 || group.part === 13)) return false;
          if (!garden && (group.part === 3 || group.part >= 10)) return false;
          const paint = PAINTS[group.paint];
          const [picture, slopes] = [painted[fileOf(paint) ?? ''], painted[paint.relief ?? '']];
          if (slopes) {
            gl.activeTexture(gl.TEXTURE0 + RELIEF);
            gl.bindTexture(gl.TEXTURE_2D, slopes);
          }
          gl.activeTexture(gl.TEXTURE0 + PICTURE);
          if (picture) gl.bindTexture(gl.TEXTURE_2D, picture);
          gl.uniform3fv(wash, paint.tint ?? [1, 1, 1]);
          gl.uniform1f(spins, group.part === 1 ? 1 : 0);
          gl.uniform1i(uniform(room, 'uCut'), cut.has(fileOf(paint) ?? '') ? 1 : 0);
          gl.uniform1f(thin, paint.thin ?? 0);
          gl.uniform1f(gloss, on && !under ? (paint.gloss ?? 0) : 0);
          gl.uniform1i(
            kind,
            group.part === 3 ? 5 : group.part >= 2 ? 4 : group.paint === 'screen' ? 1 : paint.glow ? 2 : 0,
          );
          gl.uniform3fv(
            colour,
            paint.glow && group.paint !== 'screen'
              ? scale3(paint.glow as Vec3, paint.shown ?? 1)
              : paint.colour,
          );
          gl.uniform1f(rough, paint.rough);
          gl.uniform1f(metal, paint.metal ?? 0);
          gl.uniform1i(pictured, picture ? 1 : 0);
          gl.uniform1i(relief, slopes && !under ? 1 : 0);
          return true;
        },
        under,
        inside ? through(from) : null,
      );
      // The grass, which the floor does not reflect: it lies below it.
      if (!under && garden) {
        gl.useProgram(grass);
        gl.bindVertexArray(blades);
        gl.uniformMatrix4fv(uniform(grass, 'uView'), false, lens);
        gl.uniform3fv(uniform(grass, 'uEye'), from);
        gl.uniform3fv(uniform(grass, 'uFrom'), from);
        gl.uniform1f(uniform(grass, 'uTime'), clock);
        gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, 7, bladeCount);
        gl.bindVertexArray(meshes);
      }
      if (snow && garden) {
        gl.useProgram(snow);
        gl.bindVertexArray(null);
        gl.uniformMatrix4fv(uniform(snow, 'uView'), false, lens);
        gl.uniform1f(uniform(snow, 'uWindowX'), baked.opening[0]);
        gl.uniform1f(uniform(snow, 'uTime'), clock);
        gl.uniform1f(uniform(snow, 'uHeight'), h);
        gl.uniform3fv(uniform(snow, 'uColour'), mix3([0.24, 0.31, 0.46], [1.4, 1.52, 1.62], light.day));
        gl.drawArrays(gl.POINTS, 0, 3800);
        gl.bindVertexArray(meshes);
      }
      // And behind it all, the sky.
      gl.useProgram(heaven);
      gl.uniform3fv(uniform(heaven, 'uEye'), from);
      gl.uniform3fv(uniform(heaven, 'uRight'), right);
      gl.uniform3fv(uniform(heaven, 'uUp'), up);
      gl.uniform3fv(uniform(heaven, 'uAhead'), ahead);
      gl.uniform4f(uniform(heaven, 'uFrame'), shot.x, shot.y, shot.halfW, shot.halfH);
      gl.uniform1f(uniform(heaven, 'uFlip'), under ? -1 : 1);
      gl.uniform3f(uniform(heaven, 'uDoors'), baked.opening[0], baked.opening[4], baked.opening[5]);
      gl.uniform1f(uniform(heaven, 'uHead'), baked.opening[3]);
      gl.uniform1f(uniform(heaven, 'uDrift'), clock);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
      gl.useProgram(room);
    };
    if (!on) {
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      paintRoom(canvas.width, canvas.height, view, at, false);
    } else {
      // The room under the floor first: the same room, seen by an eye as far below the boards.
      // Not when the frame's lower edge looks up: then no floor is in it to reflect anything.
      if (ahead[1] + (shot.y - shot.halfH) * up[1] < 0) {
        const below = view.slice();
        for (const k of [4, 5, 6, 7]) below[k] = -below[k];
        gl.activeTexture(gl.TEXTURE0 + MIRROR);
        gl.bindTexture(gl.TEXTURE_2D, null);
        gl.bindFramebuffer(gl.FRAMEBUFFER, on.mirror.into);
        paintRoom(on.mirror.w, on.mirror.h, below, [at[0], -at[1], at[2]], true);
        gl.activeTexture(gl.TEXTURE0 + MIRROR);
        gl.bindTexture(gl.TEXTURE_2D, on.mirror.picture);
        gl.generateMipmap(gl.TEXTURE_2D);
      }
      // Then the room, and its many samples gathered into one frame and one depth.
      gl.bindFramebuffer(gl.FRAMEBUFFER, on.many);
      paintRoom(on.w, on.h, view, at, false);
      gl.bindFramebuffer(gl.READ_FRAMEBUFFER, on.many);
      gl.bindFramebuffer(gl.DRAW_FRAMEBUFFER, on.scene.into);
      gl.blitFramebuffer(
        0,
        0,
        on.w,
        on.h,
        0,
        0,
        on.w,
        on.h,
        gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT,
        gl.NEAREST,
      );
      gl.disable(gl.DEPTH_TEST);

      // The beams: the sunlit air between the eye and what it sees.
      gl.bindFramebuffer(gl.FRAMEBUFFER, on.beams.into);
      gl.viewport(0, 0, on.beams.w, on.beams.h);
      if (lit && light.haze > 0) {
        gl.useProgram(beam);
        gl.activeTexture(gl.TEXTURE0 + DEPTH);
        gl.bindTexture(gl.TEXTURE_2D, on.depth);
        gl.uniform3fv(uniform(beam, 'uEye'), at);
        gl.uniform3fv(uniform(beam, 'uRight'), right);
        gl.uniform3fv(uniform(beam, 'uUp'), up);
        gl.uniform3fv(uniform(beam, 'uAhead'), ahead);
        gl.uniform3fv(uniform(beam, 'uKey'), light.key);
        gl.uniform4f(uniform(beam, 'uFrame'), sx, sy, shot.halfW, shot.halfH);
        gl.uniform1f(uniform(beam, 'uTick'), scattered);
        gl.uniform1f(uniform(beam, 'uClock'), clock);
        // Gathered frames smooth what fewer points leave rough.
        gl.uniform2f(uniform(beam, 'uSteps'), gathers >= 1 ? 32 : 48, gathers >= 1 ? 12 : 24);
        gl.uniform2f(
          uniform(beam, 'uDeep'),
          (far + close) / (far - close),
          (-2 * far * close) / (far - close),
        );
        gl.uniformMatrix4fv(uniform(beam, 'uKeyView'), false, key.view);
        gl.uniform1f(uniform(beam, 'uBias'), 0.004 / key.metres);
        gl.uniformMatrix4fv(uniform(beam, 'uOutView'), false, garden.view);
        gl.uniform1f(uniform(beam, 'uOutBias'), 0.05 / garden.metres);
        gl.uniform1f(uniform(beam, 'uOutside'), baked.opening[0] - 0.001);
        gl.drawArrays(gl.TRIANGLES, 0, 3);
      } else {
        gl.clearColor(0, 0, 0, 1);
        gl.clear(gl.COLOR_BUFFER_BIT);
      }

      const deep = [(far + close) / (far - close), (-2 * far * close) / (far - close)];
      // Where the lens is set: on the display all the way in, then on what the frame's middle holds.
      const [was, set] = [on.focus[tick % 2], on.focus[(tick + 1) % 2]];
      gl.useProgram(focusing);
      gl.bindFramebuffer(gl.FRAMEBUFFER, set.into);
      gl.viewport(0, 0, 1, 1);
      gl.activeTexture(gl.TEXTURE0 + DEPTH);
      gl.bindTexture(gl.TEXTURE_2D, on.depth);
      gl.activeTexture(gl.TEXTURE0 + FOCUS);
      gl.bindTexture(gl.TEXTURE_2D, was.picture);
      gl.uniform2f(uniform(focusing, 'uDeep'), deep[0], deep[1]);
      // The display holds the lens while it stands near the frame's middle, at every stage of the way in.
      const toGlass = sub(SCREEN.middle, at);
      const off = dot(toGlass, ahead);
      const aside = Math.max(
        Math.abs((dot(toGlass, right) / off - shot.x) / shot.halfW),
        Math.abs((dot(toGlass, up) / off - shot.y) / shot.halfH),
      );
      const holds = off > 0.2 && dot(SCREEN.out, toGlass) < 0 ? 1 - smooth(0.3, 0.55, aside) : 0;
      const snaps = !before || !lively || (travel < 1 && holds > 0.999);
      gl.uniform4f(
        uniform(focusing, 'uPull'),
        snaps ? 1 : 1 - Math.exp(-pace * FOCUS_PULL),
        1 / Math.max(0.2, off),
        on.h / on.w,
        holds,
      );
      gl.drawArrays(gl.TRIANGLES, 0, 3);

      // How far near things spread, on its small sheet.
      const lensIs = [(LENS[0] * on.h) / 900, (LENS[1] * on.h) / 900, points];
      gl.useProgram(spreading);
      gl.bindFramebuffer(gl.FRAMEBUFFER, on.spread.into);
      gl.viewport(0, 0, on.spread.w, on.spread.h);
      gl.activeTexture(gl.TEXTURE0 + SPREAD);
      gl.bindTexture(gl.TEXTURE_2D, null);
      gl.activeTexture(gl.TEXTURE0 + FOCUS);
      gl.bindTexture(gl.TEXTURE_2D, set.picture);
      gl.uniform2f(uniform(spreading, 'uDeep'), deep[0], deep[1]);
      gl.uniform2f(uniform(spreading, 'uPixel'), 1 / on.w, 1 / on.h);
      gl.uniform3fv(uniform(spreading, 'uLens'), lensIs);
      gl.uniform1f(uniform(spreading, 'uTick'), scattered);
      gl.drawArrays(gl.TRIANGLES, 0, 3);

      // The lens, and the beams with it.
      gl.useProgram(lensing);
      gl.bindFramebuffer(gl.FRAMEBUFFER, on.lensed.into);
      gl.viewport(0, 0, on.w, on.h);
      gl.activeTexture(gl.TEXTURE0 + SPREAD);
      gl.bindTexture(gl.TEXTURE_2D, on.spread.picture);
      gl.activeTexture(gl.TEXTURE0 + SCENE);
      gl.bindTexture(gl.TEXTURE_2D, on.scene.picture);
      gl.activeTexture(gl.TEXTURE0 + BEAMS);
      gl.bindTexture(gl.TEXTURE_2D, on.beams.picture);
      gl.uniform3fv(uniform(lensing, 'uKeyCol'), light.keyCol);
      gl.uniform2f(uniform(lensing, 'uBeamStep'), 1 / on.beams.w, 1 / on.beams.h);
      gl.uniform2f(uniform(lensing, 'uDeep'), deep[0], deep[1]);
      gl.uniform2f(uniform(lensing, 'uPixel'), 1 / on.w, 1 / on.h);
      gl.uniform3fv(uniform(lensing, 'uLens'), lensIs);
      gl.uniform1f(uniform(lensing, 'uHaze'), light.haze * smooth(0, 0.12, travel));
      gl.uniform1f(uniform(lensing, 'uTick'), scattered);
      gl.drawArrays(gl.TRIANGLES, 0, 3);

      // This frame onto what the last ones left.
      const [kept, gathered] = [on.kept[tick % 2], on.kept[(tick + 1) % 2]];
      const clean = lensOf(shot.x, shot.y);
      gl.useProgram(gathering);
      gl.bindFramebuffer(gl.FRAMEBUFFER, gathered.into);
      gl.activeTexture(gl.TEXTURE0 + SCENE);
      gl.bindTexture(gl.TEXTURE_2D, on.lensed.picture);
      gl.activeTexture(gl.TEXTURE0 + KEPT);
      gl.bindTexture(gl.TEXTURE_2D, kept.picture);
      gl.uniform3fv(uniform(gathering, 'uEye'), at);
      gl.uniform3fv(uniform(gathering, 'uRight'), right);
      gl.uniform3fv(uniform(gathering, 'uUp'), up);
      gl.uniform3fv(uniform(gathering, 'uAhead'), ahead);
      gl.uniform4f(uniform(gathering, 'uFrame'), shot.x, shot.y, shot.halfW, shot.halfH);
      gl.uniform2f(uniform(gathering, 'uDeep'), deep[0], deep[1]);
      gl.uniform2f(uniform(gathering, 'uPixel'), 1 / on.w, 1 / on.h);
      gl.uniformMatrix4fv(uniform(gathering, 'uBefore'), false, before ?? clean);
      gl.uniform3f(uniform(gathering, 'uSpun'), baked.chair[0], baked.chair[1], seat - seatWas);
      seatWas = seat;
      // A still room gathers longer than one that moves.
      gl.uniform1f(
        uniform(gathering, 'uKeep'),
        before ? gathers * (lively ? 0.9 : 0.9 + 0.07 * (1 - settle / SETTLE)) : 0,
      );
      gl.drawArrays(gl.TRIANGLES, 0, 3);
      gl.bindTexture(gl.TEXTURE_2D, null);
      before = clean;

      // The lens's spread: the frame made smaller five times, each laid back over the last.
      gl.activeTexture(gl.TEXTURE0 + GLOW);
      gl.useProgram(smaller);
      let source = gathered;
      for (const glow of on.glows) {
        gl.bindFramebuffer(gl.FRAMEBUFFER, glow.into);
        gl.viewport(0, 0, glow.w, glow.h);
        gl.bindTexture(gl.TEXTURE_2D, source.picture);
        gl.uniform2f(uniform(smaller, 'uStep'), 1 / source.w, 1 / source.h);
        gl.uniform1f(uniform(smaller, 'uMost'), source === gathered ? 16 : 1e6);
        gl.drawArrays(gl.TRIANGLES, 0, 3);
        source = glow;
      }
      gl.useProgram(larger);
      gl.enable(gl.BLEND);
      gl.blendFunc(gl.ONE, gl.ONE);
      for (let k = on.glows.length - 2; k >= 0; k--) {
        const [glow, wider] = [on.glows[k], on.glows[k + 1]];
        gl.bindFramebuffer(gl.FRAMEBUFFER, glow.into);
        gl.viewport(0, 0, glow.w, glow.h);
        gl.bindTexture(gl.TEXTURE_2D, wider.picture);
        gl.uniform2f(uniform(larger, 'uStep'), 1 / wider.w, 1 / wider.h);
        gl.drawArrays(gl.TRIANGLES, 0, 3);
      }
      gl.disable(gl.BLEND);

      // And the film, onto the screen.
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      gl.viewport(0, 0, canvas.width, canvas.height);
      gl.useProgram(film);
      gl.bindTexture(gl.TEXTURE_2D, on.glows[0].picture);
      gl.activeTexture(gl.TEXTURE0 + SCENE);
      gl.bindTexture(gl.TEXTURE_2D, gathered.picture);
      gl.uniform1f(uniform(film, 'uVeil'), light.veil);
      gl.uniform1f(uniform(film, 'uExposure'), light.exposure * GRADE[0]);
      gl.uniform3f(uniform(film, 'uGrade'), GRADE[1], GRADE[2], GRADE[3]);
      gl.uniform2f(uniform(film, 'uPixel'), 1 / on.w, 1 / on.h);
      gl.uniform1f(uniform(film, 'uTall'), on.h / on.w);
      gl.uniform1f(uniform(film, 'uGrain'), 1 / Math.max(1, Math.round(on.w / canvas.clientWidth)));
      gl.uniform1f(uniform(film, 'uTick'), lively ? tick % 4096 : 0);
      gl.uniform2f(uniform(film, 'uStraight'), 1 - smooth(0, 0.12, travel), light.screen);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
      gl.enable(gl.DEPTH_TEST);
    }
    if (!shown) {
      shown = true;
      onDrawn(true);
    }
    onFrame();
  };

  // One frame when something changed. While the room is lively, frames follow one another: the
  // seat turns, and the eye eases toward the pointer.
  const step = (now: number) => {
    due = 0;
    const passed = Math.min(0.1, (now - last) / 1000 || 0);
    last = now;
    pace = passed;
    let moving = now - glitched < GLITCH;
    if (lively && near && !document.hidden) {
      seat = (seat + (2 * Math.PI * passed) / SEAT_TURN) % (2 * Math.PI);
      clock += passed;
      moving = true;
    }
    if (travel < 1) {
      goal = null;
    } else if (held[0] || held[1]) {
      // Keys walk for as long as they are held.
      const { flat, right } = seen();
      const pace = (WALK * passed) / Math.max(1, Math.hypot(held[0], held[1]));
      goal = null;
      [eye[0], eye[2]] = standing(
        eye[0] + pace * (held[0] * flat[0] + held[1] * right[0]),
        eye[2] + pace * (held[0] * flat[2] + held[1] * right[2]),
      );
      moving = true;
    } else if (goal) {
      // A click walks there, slowing as it arrives.
      const [gx, gz] = [goal[0] - eye[0], goal[1] - eye[2]];
      const gap = Math.hypot(gx, gz);
      const pace = lively ? Math.min(gap, Math.min(2.4, Math.max(0.25, gap * 2.5)) * passed) : gap;
      if (gap < 0.005 || pace >= gap) {
        [eye[0], eye[2]] = goal;
        goal = null;
      } else {
        [eye[0], eye[2]] = [eye[0] + (gx / gap) * pace, eye[2] + (gz / gap) * pace];
        moving = true;
      }
    }
    // After the last change the camera draws a few frames more: the picture is gathered from them.
    if (filmed && settle > 0) {
      settle--;
      moving = true;
    }
    draw();
    if (moving && near) due ||= requestAnimationFrame(step);
  };
  const redraw = () => {
    settle = SETTLE;
    due ||= requestAnimationFrame(step);
  };

  canvas.addEventListener('webglcontextlost', (event) => {
    event.preventDefault(); // without this the browser never gives the context back
    ready = shown = false;
    onDrawn(false);
  });
  canvas.addEventListener('webglcontextrestored', () => {
    if (!away && build()) redraw();
  });
  document.addEventListener('visibilitychange', () => document.hidden || redraw());

  const glassChanged = () => {
    if (!ready || gl.isContextLost()) return;
    gl.activeTexture(gl.TEXTURE0 + GLASS);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, glass);
    gl.generateMipmap(gl.TEXTURE_2D);
    redraw();
  };

  const arrived = () => {
    if (!ready && !away && build()) redraw();
  };
  // The meshes come gzipped. A server that has already unpacked them on the way is taken at its word.
  fetch(folder + (phone ? MESHES.replace('room/', 'room/phone/') : MESHES))
    .then((answer) => (answer.ok ? answer.arrayBuffer() : Promise.reject()))
    .then((bytes) => {
      const [a, b] = new Uint8Array(bytes, 0, 2);
      if (a !== 0x1f || b !== 0x8b) return bytes;
      return new Response(
        new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip')),
      ).arrayBuffer();
    })
    .then(unpackMeshes)
    .then(
      (bytes) => {
        geometry = bytes;
        arrived();
      },
      () => {},
    );
  // A phone's copies of the pictures are no larger than 512 pixels (scripts/room/phone.py).
  const small = new Set<string>(phone ? baked.phone.pictures : []);
  for (const file of files) {
    const picture = new Image();
    picture.onload = () => {
      loaded[file] = picture;
      arrived();
    };
    picture.src = folder + (small.has(file) ? file.replace('room/', 'room/phone/') : file);
  }

  return {
    setMinute: (next) => {
      if (next === minute) return;
      minute = next;
      redraw();
    },
    resize: () => {
      const box = canvas.getBoundingClientRect();
      if (!box.width || !box.height) return;
      // Sharp on a dense screen, up to a size a phone's GPU still draws without effort.
      const density = Math.min(
        devicePixelRatio || 1,
        phone ? 1.5 : 2,
        Math.sqrt(3.2e6 / (box.width * box.height)),
      );
      const [w, h] = [Math.round(box.width * density), Math.round(box.height * density)];
      if (w === canvas.width && h === canvas.height) return;
      canvas.width = w;
      canvas.height = h;
      frame = frameFor(w / h);
      redraw();
    },
    glass,
    glassTall: SCREEN.h / SCREEN.w,
    glassChanged,
    windowOn: (aspect) => {
      const [w, h] = windowSize(aspect);
      return { x: (1 - w / SCREEN.w) / 2, y: (1 - h / SCREEN.h) / 2, w: w / SCREEN.w, h: h / SCREEN.h };
    },
    glitch: () => {
      glitched = performance.now();
      redraw();
    },
    fly: (next) => {
      next = Math.min(1, Math.max(0, next));
      if (next === travel) return;
      travel = next;
      if (travel < 1) aim = null;
      redraw();
    },
    setNear: (next) => {
      if (next === near) return;
      near = next;
      if (near) redraw();
    },
    setAway: (next) => {
      if (next === away) return;
      away = next;
      if (!away) return arrived();
      if (!ready) return;
      ready = false;
      cancelAnimationFrame(due);
      due = 0;
      for (const [thing, drop] of made) drop(thing);
      made.clear();
      stage = null;
    },
    setLively: (next) => {
      if (next === lively) return;
      lively = next;
      redraw();
    },
    look: (right, up) => {
      if (travel < 1) return;
      head.right = (head.right + right) % (2 * Math.PI);
      head.up = Math.min(TILT, Math.max(-TILT, head.up + up));
      redraw();
    },
    point: (across, upward = 0) => {
      const next = across === null ? null : floorUnder(across, upward);
      if (next?.[0] !== aim?.[0] || next?.[1] !== aim?.[1]) redraw();
      aim = next;
      return !!aim;
    },
    go: (across, upward) => {
      const to = floorUnder(across, upward);
      if (to) goal = to;
      redraw();
      return !!to;
    },
    walk: (forward, sideways) => {
      [held[0], held[1]] = [forward, sideways];
      redraw();
    },
    wide: () => 2 * Math.atan(frame.halfW),
  };
};
