/*
 * libicons.js - tiny black-and-white pictures for the Library (looks, filters, effects, transitions, text styles).
 *
 * WHY it exists:
 *   The Library used big ring icons plus a name under each one, which told you nothing about what the item does.
 *   Now every item is a small picture that SHOWS the result (fade = a picture fading out, dissolve = dots,
 *   blur = a soft picture ...). The name appears only when you hover (the button's title).
 *
 * HOW it works:
 *   - SF.libIcon(kind, name, extra) returns an SVG string, 40 x 30 units, drawn from simple shapes.
 *   - A tiny "scene" (sun + hills) is drawn in black and white, then the item's idea is drawn on top of it
 *     (a gradient for fades, a dot pattern for dissolve, blocks for pixelate ...).
 *   - Names we do not know (new filters, packs) get a pattern picked from the letters of the name, so every item
 *     still has its own distinct picture.
 *   - Text styles are drawn as "Aa" in the real colour and style (outline / box / plain).
 *
 * HOW TO IMPROVE:
 *   Add a case to SCENES for a new effect name. Draw with plain shapes only (no images), keep it 40 x 30.
 */
(() => {
  'use strict';
  const SF = window.SF = window.SF || {};
  let uid = 0;                                           // every icon needs its own ids for gradients and filters

  // The base picture: white sky, black sun, black hills.
  const SCENE = '<rect width="40" height="30" fill="#fff"/><circle cx="29" cy="9" r="4" fill="#000"/><path d="M0 30 L12 12 L21 23 L27 17 L40 30Z" fill="#000"/>';

  // Small helpers that draw one idea each.
  const lines = (step, dir, op) => {                       // stripes (dir h / v / d)
    let s = '';
    for (let i = 0; i < 44; i += step) {
      if (dir === 'h') s += `<rect x="0" y="${i}" width="40" height="1" fill="#888" opacity="${op}"/>`;
      else if (dir === 'v') s += `<rect x="${i}" y="0" width="1" height="30" fill="#888" opacity="${op}"/>`;
      else s += `<path d="M${i - 30} 30 L${i} 0" stroke="#888" stroke-width="1" opacity="${op}"/>`;
    }
    return s;
  };
  const dots = (n, seed) => {                              // scattered dots (grain / dissolve)
    let s = '', r = seed;
    for (let i = 0; i < n; i++) { r = (r * 9301 + 49297) % 233280; const x = (r / 233280) * 40; r = (r * 9301 + 49297) % 233280; const y = (r / 233280) * 30; s += `<rect x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="1.6" height="1.6" fill="#777"/>`; }
    return s;
  };
  const hash = n => [...String(n)].reduce((a, c) => (a * 31 + c.charCodeAt(0)) >>> 0, 7);

  // name -> function(id) returning the inside of the 40 x 30 picture
  const SCENES = {
    blur: id => `<defs><filter id="b${id}"><feGaussianBlur stdDeviation="1.6"/></filter></defs><g filter="url(#b${id})">${SCENE}</g>`,
    sharpen: () => SCENE + '<path d="M12 12 L0 30 M12 12 L21 23 L27 17 L40 30" stroke="#fff" stroke-width=".8" fill="none"/><circle cx="29" cy="9" r="4" fill="none" stroke="#fff" stroke-width=".8"/>',
    vignette: id => `<defs><radialGradient id="g${id}"><stop offset=".45" stop-color="#000" stop-opacity="0"/><stop offset="1" stop-color="#000"/></radialGradient></defs>${SCENE}<rect width="40" height="30" fill="url(#g${id})"/>`,
    vhs: () => SCENE + lines(3, 'h', .55) + '<rect x="0" y="20" width="40" height="2" fill="#fff" opacity=".8"/>',
    glitch: () => `<clipPath id="c1"><rect y="6" width="40" height="5"/></clipPath><clipPath id="c2"><rect y="17" width="40" height="4"/></clipPath>${SCENE}<g clip-path="url(#c1)" transform="translate(5 0)">${SCENE}</g><g clip-path="url(#c2)" transform="translate(-6 0)">${SCENE}</g>`,
    pixelate: () => SCENE + '<g fill="#fff" opacity=".75">' + [...Array(40)].map((_, i) => ((i % 8) + ((i / 8) | 0)) % 2 ? `<rect x="${(i % 8) * 5}" y="${((i / 8) | 0) * 6}" width="5" height="6"/>` : '').join('') + '</g>',
    'film grain': () => SCENE + dots(70, 5),
    flash: id => `<defs><radialGradient id="f${id}"><stop offset="0" stop-color="#fff"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient></defs>${SCENE}<rect width="40" height="30" fill="url(#f${id})"/>`,
    shake: () => `<g opacity=".35" transform="translate(-2 1)">${SCENE}</g><g opacity=".35" transform="translate(2 -1)">${SCENE}</g>${SCENE.replace('fill="#fff"', 'fill="#fff" opacity=".6"')}`,
    'zoom in': () => `<g transform="translate(-10 -8) scale(1.5)">${SCENE}</g><path d="M2 8 V2 H8 M32 2 H38 V8 M38 22 V28 H32 M8 28 H2 V22" stroke="#000" fill="none" stroke-width="1.5"/>`,
    'zoom out': () => `<g transform="translate(8 6) scale(.6)">${SCENE}</g><rect x=".7" y=".7" width="38.6" height="28.6" fill="none" stroke="#000" stroke-width="1.4"/>`,
    'zoom punch': () => `<g transform="translate(-6 -5) scale(1.3)">${SCENE}</g><path d="M20 0 L24 12 L36 15 L24 18 L20 30 L16 18 L4 15 L16 12Z" fill="#fff" opacity=".6"/>`,
    'mirror split': () => `<clipPath id="m"><rect width="20" height="30"/></clipPath><g clip-path="url(#m)">${SCENE}</g><g clip-path="url(#m)" transform="translate(40 0) scale(-1 1)">${SCENE}</g><rect x="19.6" width=".8" height="30" fill="#888"/>`,
    'edge glow': () => '<rect width="40" height="30" fill="#000"/><path d="M0 30 L12 12 L21 23 L27 17 L40 30" fill="none" stroke="#fff" stroke-width="1.4"/><circle cx="29" cy="9" r="4" fill="none" stroke="#fff" stroke-width="1.4"/>',
    pulse: () => `<g opacity=".4">${SCENE}</g><circle cx="20" cy="15" r="4" fill="none" stroke="#000" stroke-width="1.4"/><circle cx="20" cy="15" r="9" fill="none" stroke="#000" stroke-width="1" opacity=".6"/><circle cx="20" cy="15" r="14" fill="none" stroke="#000" stroke-width=".7" opacity=".35"/>`,
    'spin in': () => `<g transform="rotate(-18 20 15) translate(2 0)">${SCENE}</g><path d="M6 6 A14 14 0 0 1 28 4" fill="none" stroke="#000" stroke-width="1.4"/><path d="M28 4 l-4 -1 l1 4z" fill="#000"/>`,
    // ---- transitions ----
    fade: id => `<defs><linearGradient id="l${id}" x1="0" x2="1"><stop offset="0" stop-color="#000" stop-opacity="0"/><stop offset="1" stop-color="#000"/></linearGradient></defs>${SCENE}<rect width="40" height="30" fill="url(#l${id})"/>`,
    fadeblack: id => SCENES.fade(id),
    fadewhite: id => `<defs><linearGradient id="l${id}" x1="0" x2="1"><stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset="1" stop-color="#fff"/></linearGradient></defs>${SCENE}<rect width="40" height="30" fill="url(#l${id})"/><rect x=".5" y=".5" width="39" height="29" fill="none" stroke="#000"/>`,
    dissolve: () => SCENE + '<g>' + dots(110, 11).replace(/#777/g, '#fff') + '</g>',
    slideleft: () => `<g transform="translate(-8 0)">${SCENE}</g><path d="M36 15 H22 M26 10 L20 15 L26 20" stroke="#000" stroke-width="1.6" fill="none"/>`,
    slideright: () => `<g transform="translate(8 0)">${SCENE}</g><path d="M4 15 H18 M14 10 L20 15 L14 20" stroke="#000" stroke-width="1.6" fill="none"/>`,
    slideup: () => `<g transform="translate(0 -7)">${SCENE}</g><path d="M20 28 V14 M15 18 L20 12 L25 18" stroke="#000" stroke-width="1.6" fill="none"/>`,
    wipeleft: () => `<clipPath id="w"><rect width="22" height="30"/></clipPath><g clip-path="url(#w)">${SCENE}</g><rect x="22" width="18" height="30" fill="#ddd"/><rect x="21.4" width="1.4" height="30" fill="#000"/>`,
    circleopen: () => `<rect width="40" height="30" fill="#ddd"/><clipPath id="o"><circle cx="20" cy="15" r="11"/></clipPath><g clip-path="url(#o)">${SCENE}</g><circle cx="20" cy="15" r="11" fill="none" stroke="#000"/>`,
    pixelize: () => SCENES.pixelate(),
    zoomin: () => SCENES['zoom in'](),
  };
  // Filter names -> a pattern over the picture (hatching styles) so each one looks different in black and white.
  const FILTER_STYLE = {
    'black and white': () => SCENE.replace(/#000/g, '#444'),
    warm: () => SCENE + lines(4, 'd', .7),
    cool: () => SCENE + lines(4, 'v', .7),
    vintage: () => SCENE + dots(40, 3) + lines(5, 'h', .35),
    vivid: () => SCENE + '<rect width="40" height="30" fill="none" stroke="#000" stroke-width="3"/>',
    cinematic: () => SCENE + '<rect width="40" height="5" fill="#000"/><rect y="25" width="40" height="5" fill="#000"/>',
  };

  // Text styles: "Aa" drawn with the real colour and style.
  function textIcon(t) {
    const col = t.color || '#fff', size = Math.max(12, Math.min(20, (t.size || 80) / 6));
    const back = t.style === 'box' ? `<rect x="3" y="7" width="34" height="16" rx="2" fill="#000" opacity=".85"/>` : '';
    const stroke = t.style === 'outline' ? 'stroke="#000" stroke-width="2.4" paint-order="stroke"' : '';
    const shift = { 'slide left': -3, 'slide up': 0, pop: 0, fade: 0, none: 0 }[t.anim] || 0;
    return `<rect width="40" height="30" fill="#6b6b6b"/>${back}<text x="${20 + shift}" y="${15 + size / 3}" text-anchor="middle" font-family="Arial Black, Arial, sans-serif" font-weight="900" font-size="${size}" fill="${col}" ${stroke}>Aa</text>`;
  }

  // kind: 'looks' | 'filters' | 'effects' | 'transitions' | 'text'. extra: the look / text style object when there is one.
  SF.libIcon = (kind, name, extra) => {
    const id = ++uid, key = String(name).toLowerCase();
    let inner;
    if (kind === 'text') inner = textIcon(extra || {});
    else if (SCENES[key]) inner = SCENES[key](id);
    else if (FILTER_STYLE[key]) inner = FILTER_STYLE[key]();
    else if (kind === 'looks' && extra && SCENES[extra.effect]) inner = SCENES[extra.effect](id) + (FILTER_STYLE[extra.filter] ? '' : '');
    else {                                                   // unknown name: pick a pattern from the letters
      const h = hash(key), pick = h % 4;
      inner = SCENE + (pick === 0 ? lines(3 + (h >> 3) % 3, 'd', .6) : pick === 1 ? lines(3 + (h >> 3) % 3, 'v', .6) : pick === 2 ? lines(3 + (h >> 3) % 3, 'h', .6) : dots(40 + (h >> 3) % 40, h));
    }
    return `<svg class="lico" viewBox="0 0 40 30" width="40" height="30" aria-hidden="true" focusable="false"><g>${inner}</g><rect x=".5" y=".5" width="39" height="29" fill="none" stroke="#000" stroke-width="1"/></svg>`;
  };
})();
