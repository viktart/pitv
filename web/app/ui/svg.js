// @ts-check
// A handful of 24×24 line icons, drawn inline so there is no icon font and no extra request.

const NS = 'http://www.w3.org/2000/svg';

/** Stroke paths (fill none) and filled paths. */
const ICONS = /** @type {Record<string, { stroke?: string, fill?: string }>} */ ({
  up: { stroke: 'M6 15l6-6 6 6' },
  down: { stroke: 'M6 9l6 6 6-6' },
  left: { stroke: 'M15 6l-6 6 6 6' },
  right: { stroke: 'M9 6l6 6-6 6' },
  play: { fill: 'M8 5v14l11-7z' },
  pause: { fill: 'M7 5h3.5v14H7zM13.5 5H17v14h-3.5z' },
  stop: { fill: 'M6 6h12v12H6z' },
  skipPrevious: { fill: 'M6 5h2.5v14H6zM19 5v14l-10-7z' },
  skipNext: { fill: 'M15.5 5H18v14h-2.5zM5 5l10 7-10 7z' },
  captions: { stroke: 'M3 6h18v12H3zM7 14h4M13 14h4M7 10h2M11 10h6' },
  gauge: { stroke: 'M4 17a8 8 0 1116 0M12 17l4-5' },
  back: { stroke: 'M9 14L4 9l5-5M4 9h10a6 6 0 010 12h-3' },
  home: { stroke: 'M4 11l8-7 8 7M6 10v10h12V10' },
  desktop: { stroke: 'M3 5h18v11H3zM8 20h8M12 16v4' },
  minus: { stroke: 'M5 12h14' },
  plus: { stroke: 'M5 12h14M12 5v14' },
  volume: { stroke: 'M4 9v6h4l5 4V5L8 9H4zM16.5 9a4 4 0 010 6' },
  mute: { stroke: 'M4 9v6h4l5 4V5L8 9H4zM17 9l5 6M22 9l-5 6' },
  close: { stroke: 'M6 6l12 12M18 6L6 18' },
  keyboard: { stroke: 'M3 7h18v10H3zM7 11h.01M11 11h.01M15 11h.01M8 14h8' },
});

/**
 * @param {string} name one of the icons above
 * @returns {SVGSVGElement} decorative (aria-hidden): the button around it carries the label
 */
export function icon(name) {
  const def = ICONS[name];
  const svg = document.createElementNS(NS, 'svg');
  svg.setAttribute('viewBox', '0 0 24 24');
  svg.setAttribute('width', '24');
  svg.setAttribute('height', '24');
  svg.setAttribute('aria-hidden', 'true');
  svg.setAttribute('focusable', 'false');
  svg.setAttribute('class', 'icon');
  if (def) {
    const path = document.createElementNS(NS, 'path');
    path.setAttribute('d', def.stroke ?? def.fill ?? '');
    if (def.stroke) {
      path.setAttribute('fill', 'none');
      path.setAttribute('stroke', 'currentColor');
      path.setAttribute('stroke-width', '2');
      path.setAttribute('stroke-linecap', 'round');
      path.setAttribute('stroke-linejoin', 'round');
    } else {
      path.setAttribute('fill', 'currentColor');
    }
    svg.append(path);
  }
  return svg;
}
