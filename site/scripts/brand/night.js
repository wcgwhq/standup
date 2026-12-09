// The night icon's picture: the logo's underscore and u cut from the moon, over a night sky.
// One function draws it at any size, so every favicon and app icon is the same picture.
// Layers, back to front: sky, darkening, moon mist, glow of the mark, its shadow, the mark
// (moon texture, shading, a lift), wisps in front, grain. The photographs beside this file
// were made with an image model on 2026-12-08 for the plugin icon (plugin/assets/icon.png).
//
//   night(width, height, transform, options) -> an <svg> string
//
// `transform` places the mark, drawn in a 1024 square: the underscore spans x 196-508,
// y 648-740, the u x 546-822, y 296-590. Options round the corners (`rx`) and change the
// look; the defaults are the plugin icon's. `mark: false` leaves the sky alone (the home share
// card); `moon: { x, y, r }` puts the site's moon photograph (public/moon.webp) in that sky,
// behind the wisps.
const BAR = { x: 196, y: 648, w: 312, h: 92 };
const U = 'M592 296v156a92 92 0 0 0 184 0V296';
const DEFAULTS = {
  rx: 0,
  rim: false,
  darken: 0.6,
  mist: 0.6,
  wisps: 0.1,
  lift: 0.35,
  glowBlur: 40,
  dropBlur: 16,
  drop: 20,
  grain: true,
  sheen: false,
  mark: true,
  moon: null,
};

function night(w, h, transform, options = {}) {
  const o = { ...DEFAULTS, ...options };
  const S = Math.max(w, h);
  const photo = (name, extra = '') =>
    `<image href="${name}.jpg" x="${(w - S) / 2}" y="${(h - S) / 2}" width="${S}" height="${S}" preserveAspectRatio="xMidYMid slice" ${extra}/>`;
  const mark = (fill) =>
    `<g transform="${transform}"><rect x="${BAR.x}" y="${BAR.y}" width="${BAR.w}" height="${BAR.h}" fill="${fill}"/><path d="${U}" fill="none" stroke="${fill}" stroke-width="92"/></g>`;
  const screen = (opacity) => `opacity="${opacity}" style="mix-blend-mode:screen"`;
  const moon = ({
    x,
    y,
    r,
  }) => `<circle cx="${x}" cy="${y}" r="${r * 8}" fill="url(#halo)" style="mix-blend-mode:screen"/>
    <clipPath id="disc"><circle cx="${x}" cy="${y}" r="${r}"/></clipPath>
    <image href="../../public/moon.webp" x="${x - r * 1.02}" y="${y - r * 1.02}" width="${r * 2.04}" height="${r * 2.04}" clip-path="url(#disc)" style="filter:brightness(1.9) contrast(1.05)"/>
    <circle cx="${x}" cy="${y}" r="${r}" fill="#fff" ${screen(0.2)}/>
    <mask id="near" maskUnits="userSpaceOnUse" x="0" y="0" width="${w}" height="${h}"><circle cx="${x}" cy="${y}" r="${r * 4}" fill="url(#veil)"/></mask>
    <g mask="url(#near)">${photo('fx-wisps', screen(0.25))}</g>`;
  return `<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="${h}" viewBox="0 0 ${w} ${h}">
  <defs>
    <clipPath id="clip"><rect width="${w}" height="${h}" rx="${o.rx}"/></clipPath>
    <mask id="mark" maskUnits="userSpaceOnUse" x="0" y="0" width="${w}" height="${h}"><rect width="${w}" height="${h}" fill="#000"/>${mark('#fff')}</mask>
    <filter id="glow" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="${o.glowBlur}"/></filter>
    <filter id="drop" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="${o.dropBlur}"/></filter>
    <filter id="grain"><feTurbulence type="fractalNoise" baseFrequency=".9" numOctaves="2" stitchTiles="stitch"/><feColorMatrix values="0 0 0 0 .5  0 0 0 0 .5  0 0 0 0 .5  0 0 0 .08 0"/></filter>
    <linearGradient id="shade" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#fff" stop-opacity=".35"/><stop offset=".45" stop-color="#fff" stop-opacity="0"/><stop offset="1" stop-color="#1c2645" stop-opacity=".35"/></linearGradient>
    <linearGradient id="sheen" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity=".2"/><stop offset=".45" stop-color="#fff" stop-opacity=".03"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>
    <linearGradient id="rim" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity=".5"/><stop offset=".5" stop-color="#fff" stop-opacity=".05"/><stop offset="1" stop-color="#fff" stop-opacity=".2"/></linearGradient>
    <radialGradient id="halo"><stop offset="0" stop-color="#fff" stop-opacity="1"/><stop offset=".2" stop-color="#d6e2ff" stop-opacity=".45"/><stop offset="1" stop-color="#cfdcff" stop-opacity="0"/></radialGradient>
    <radialGradient id="veil"><stop offset="0" stop-color="#fff"/><stop offset="1" stop-color="#000"/></radialGradient>
  </defs>
  <g clip-path="url(#clip)">
    ${photo('sky-evening')}<rect width="${w}" height="${h}" fill="#00030f" opacity="${o.darken}"/>
    ${o.mist ? photo('fx-moonmist', screen(o.mist)) : ''}
    ${o.moon ? moon(o.moon) : ''}
    ${
      o.mark
        ? `<g opacity=".8" filter="url(#glow)">${mark('#dbe6ff')}</g>
    <g transform="translate(0 ${o.drop})" opacity=".6" filter="url(#drop)">${mark('#000')}</g>
    <g mask="url(#mark)">
      <rect width="${w}" height="${h}" fill="#e3e8f3"/>
      <g transform="${transform}"><image href="mat-moon.jpg" x="80" y="180" width="864" height="680" preserveAspectRatio="xMidYMid slice"/><rect width="1024" height="1024" fill="url(#shade)"/></g>
      <rect width="${w}" height="${h}" fill="#fff" ${screen(o.lift)}/>
    </g>`
        : ''
    }
    ${photo('fx-wisps', screen(o.wisps))}
    ${o.grain ? `<rect width="${w}" height="${h}" filter="url(#grain)"/>` : ''}
    ${o.sheen ? `<rect width="${w}" height="${h}" fill="url(#sheen)"/>` : ''}
  </g>
  ${o.rim ? `<rect x="2" y="2" width="${w - 4}" height="${h - 4}" rx="${o.rx - 2}" fill="none" stroke="url(#rim)" stroke-width="4" opacity=".45"/>` : ''}
</svg>`;
}
