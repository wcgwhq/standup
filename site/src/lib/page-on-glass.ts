/**
 * A piece of the page, drawn again by hand on a canvas: the room's display shows it, and the camera
 * comes into the room out of that picture. It draws what the end of a ruled sheet is made of and
 * no more: backgrounds, borders, text a word at a time where the browser laid it, line
 * drawings and pictures. Close enough to stand in for the page at the size a display has in a room.
 */
interface Box {
  x: number;
  y: number;
  w: number;
  h: number;
}

const STRETCH: [number, string][] = [
  [56, 'ultra-condensed'],
  [69, 'extra-condensed'],
  [81, 'condensed'],
  [94, 'semi-condensed'],
  [106, 'normal'],
  [119, 'semi-expanded'],
  [137, 'expanded'],
  [175, 'extra-expanded'],
];

/** Draws what `roots` show inside `from` (a box of the window, in CSS pixels) into `onto` (a box of the canvas). */
export const drawPage = (pen: CanvasRenderingContext2D, roots: Element[], from: Box, onto: Box) => {
  const scale = onto.w / from.w;
  pen.save();
  pen.beginPath();
  pen.rect(onto.x, onto.y, onto.w, onto.h);
  pen.clip();
  pen.translate(onto.x - from.x * scale, onto.y - from.y * scale);
  pen.scale(scale, scale);

  const inside = (box: DOMRect) =>
    box.width > 0 &&
    box.height > 0 &&
    box.bottom > from.y &&
    box.top < from.y + from.h &&
    box.right > from.x &&
    box.left < from.x + from.w;
  const range = document.createRange();

  const ground = (style: CSSStyleDeclaration, box: DOMRect) => {
    if (!['rgba(0, 0, 0, 0)', 'transparent'].includes(style.backgroundColor)) {
      pen.fillStyle = style.backgroundColor;
      pen.fillRect(box.left, box.top, box.width, box.height);
    }
    for (const [side, x, y, w, h] of [
      ['Top', 0, 0, 1, 0],
      ['Bottom', 0, 1, 1, 0],
      ['Left', 0, 0, 0, 1],
      ['Right', 1, 0, 0, 1],
    ] as const) {
      const wide = parseFloat(style.getPropertyValue(`border-${side.toLowerCase()}-width`));
      if (!wide || style.getPropertyValue(`border-${side.toLowerCase()}-style`) === 'none') continue;
      pen.fillStyle = style.getPropertyValue(`border-${side.toLowerCase()}-color`);
      pen.fillRect(
        box.left + x * (box.width - wide),
        box.top + y * (box.height - wide),
        w ? box.width : wide,
        h ? box.height : wide,
      );
    }
  };

  const drawing = (svg: SVGSVGElement, box: DOMRect) => {
    const view = svg.viewBox.baseVal;
    const [w, h] = view?.width ? [view.width, view.height] : [box.width, box.height];
    let [sx, sy] = [box.width / w, box.height / h];
    if (svg.getAttribute('preserveAspectRatio') !== 'none') sx = sy = Math.min(sx, sy);
    const place = new DOMMatrix()
      .translate(box.left + (box.width - w * sx) / 2, box.top + (box.height - h * sy) / 2)
      .scale(sx, sy)
      .translate(-(view?.x ?? 0), -(view?.y ?? 0));
    for (const path of svg.querySelectorAll('path')) {
      const d = path.getAttribute('d');
      if (!d) continue;
      const style = getComputedStyle(path);
      const line = new Path2D();
      line.addPath(new Path2D(d), place);
      if (style.fill !== 'none') {
        pen.fillStyle = style.fill;
        pen.fill(line, style.fillRule === 'evenodd' ? 'evenodd' : 'nonzero');
      }
      const wide = parseFloat(style.strokeWidth);
      if (style.stroke !== 'none' && wide > 0) {
        pen.strokeStyle = style.stroke;
        pen.lineWidth = style.vectorEffect === 'non-scaling-stroke' ? wide : wide * sx;
        pen.stroke(line);
      }
    }
  };

  const text = (node: Text) => {
    const parent = node.parentElement;
    if (!parent || !node.data.trim()) return;
    const style = getComputedStyle(parent);
    pen.font = `${style.fontStyle} ${style.fontWeight} ${style.fontSize} ${style.fontFamily}`;
    const stretch = parseFloat(style.getPropertyValue('font-stretch'));
    if ('fontStretch' in pen && stretch)
      pen.fontStretch = (STRETCH.find(([most]) => stretch < most)?.[1] ??
        'ultra-expanded') as CanvasFontStretch;
    if ('letterSpacing' in pen)
      pen.letterSpacing = style.letterSpacing === 'normal' ? '0px' : style.letterSpacing;
    pen.fillStyle = style.color;
    pen.textBaseline = 'alphabetic';
    const link = parent.closest('a');
    const lined = link ? getComputedStyle(link).textDecorationLine.includes('underline') : false;
    for (const word of node.data.matchAll(/\S+/g)) {
      range.setStart(node, word.index);
      range.setEnd(node, word.index + word[0].length);
      const box = range.getBoundingClientRect();
      if (!inside(box)) continue;
      const shown =
        style.textTransform === 'uppercase'
          ? word[0].toUpperCase()
          : style.textTransform === 'lowercase'
            ? word[0].toLowerCase()
            : word[0];
      const size = pen.measureText(shown);
      const base =
        box.top +
        (box.height * size.fontBoundingBoxAscent) /
          (size.fontBoundingBoxAscent + size.fontBoundingBoxDescent);
      pen.fillText(shown, box.left, base, box.width);
      if (lined) pen.fillRect(box.left, base + 2, box.width, 1);
    }
  };

  /** What a stylesheet writes before or after an element's own text, such as the comma between two names. */
  const written = (node: Element, where: '::before' | '::after') => {
    const style = getComputedStyle(node, where);
    const said = /^"(.*)"$/.exec(style.content)?.[1];
    const boxes = said?.trim() ? node.getClientRects() : [];
    if (!said || !boxes.length || style.display !== 'inline') return;
    const box = where === '::before' ? boxes[0] : boxes[boxes.length - 1];
    if (!inside(box)) return;
    pen.font = `${style.fontStyle} ${style.fontWeight} ${style.fontSize} ${style.fontFamily}`;
    pen.fillStyle = style.color;
    pen.textBaseline = 'alphabetic';
    const size = pen.measureText(said);
    const base =
      box.top +
      (box.height * size.fontBoundingBoxAscent) / (size.fontBoundingBoxAscent + size.fontBoundingBoxDescent);
    pen.fillText(said, where === '::before' ? box.left : box.right - size.width, base);
  };

  const each = (node: Node) => {
    if (node instanceof Text) return text(node);
    if (!(node instanceof Element)) return;
    const style = getComputedStyle(node);
    if (style.display === 'none' || style.visibility === 'hidden') return;
    const box = node.getBoundingClientRect();
    // Whatever is far off the piece being drawn, and what is there for screen readers alone.
    if (box.height > 0 && (box.bottom < from.y - 60 || box.top > from.y + from.h + 60)) return;
    if (style.overflow !== 'visible' && box.width <= 1 && box.height <= 1) return;
    if (node instanceof SVGSVGElement) return inside(box) && drawing(node, box);
    if (inside(box)) {
      ground(style, box);
      if (node instanceof HTMLImageElement && node.complete && node.naturalWidth) {
        // A picture from elsewhere would lock the canvas against being read.
        if (new URL(node.currentSrc, location.href).origin === location.origin)
          pen.drawImage(node, box.left, box.top, box.width, box.height);
        return;
      }
    }
    written(node, '::before');
    for (const child of node.childNodes) each(child);
    written(node, '::after');
  };
  roots.forEach(each);
  pen.restore();
};
