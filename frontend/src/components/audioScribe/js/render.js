/* Draws the score as SVG. Units: 1 staff space = SP. No dependencies besides GLYPHS and Score. */
'use strict';
import { GLYPHS } from './glyphs.js';
import * as Score from './score.js';

const SP = 10, K = SP / 250;
const PAD = 12, STEM = 3.5 * SP;

export function render(events, opts) {
  const { fifths = 0, beats = 4, beatType = 4, bpm = 100, width = 700, selected = -1, swing = false, expression = true } = opts;
  const G = GLYPHS;
  const { bars, beat, barLen } = Score.layoutBars(events, beats, beatType);
  const out = [];
  const glyph = (name, x, y, scale = 1, extra = '') =>
    out.push(`<path d="${G[name].d}" transform="translate(${x.toFixed(1)} ${y.toFixed(1)}) scale(${K * scale} ${-K * scale})"${extra}/>`);
  const line = (x1, y1, x2, y2, w = 1) =>
    out.push(`<line x1="${x1.toFixed(1)}" y1="${y1.toFixed(1)}" x2="${x2.toFixed(1)}" y2="${y2.toFixed(1)}" stroke="currentColor" stroke-width="${w}"/>`);
  const gw = name => G[name].w * K;

  const place = n => { const p = Score.spell(n.midi, fifths); return { ...p, pos: p.octave * 7 + p.step - 30 }; };

  const prepared = bars.map(bar => {
    const shown = {};
    const notes = bar.map(n => {
      const item = { ...n };
      if (n.midi !== null) {
        const p = place(n);
        item.p = p;
        const key = p.step + ':' + p.octave;
        const current = key in shown ? shown[key] : Score.keyAlter(p.step, fifths);
        if (p.alter !== current && !n.tieStop) item.acc = { '-1': 'flat', 0: 'natural', 1: 'sharp' }[p.alter];
        shown[key] = p.alter;
      }
      item.left = item.acc ? 1.4 * SP : 0;
      item.space = item.fullBar ? 7 * SP : item.left + SP * Math.max(1.9, 2.3 + 1.25 * Math.log2(n.len / 6)) + (n.dots ? 0.5 * SP : 0);
      return item;
    });
    return { notes, width: notes.reduce((s, n) => s + n.space, 1.5 * SP) };
  });

  const keyWidth = Math.abs(fifths) * 1.1 * SP;
  const headerWidth = first => 4 * SP + keyWidth + (first ? 3 * SP : 0.5 * SP);
  const systems = [];
  let current = [], used = 0;
  prepared.forEach((bar, i) => {
    const avail = width - 2 * PAD - headerWidth(!systems.length);
    if (current.length && used + bar.width * 0.85 > avail) { systems.push(current); current = []; used = 0; }
    current.push({ ...bar, number: i + 1 });
    used += bar.width;
  });
  systems.push(current);

  const widest = Math.max(...prepared.map(b => b.width)) * 0.85 + headerWidth(true) + 2 * PAD;
  if (widest > width) return render(events, { ...opts, width: Math.ceil(widest) });

  let top = 0;
  const ties = [], curves = [];
  systems.forEach((system, s) => {
    const positions = system.flatMap(b => b.notes.filter(n => n.p).map(n => n.p.pos));
    const above = Math.max(4.5, (Math.max(8, ...positions) - 8) / 2 + 4);
    const below = Math.max(3.5, -Math.min(0, ...positions) / 2 + 3) + (expression && system.some(b => b.notes.some(n => n.dyn)) ? 2 : 0);
    top += above * SP + (s === 0 ? 1.5 * SP : 0);
    const Y = pos => top + 4 * SP - pos * SP / 2;
    const header = headerWidth(s === 0);
    const natural = system.reduce((a, b) => a + b.width, 0);
    const avail = width - 2 * PAD - header;
    const stretch = s === systems.length - 1 ? Math.min(avail / natural, 1.15) : avail / natural;
    const right = PAD + header + natural * stretch;
    for (let l = 0; l < 5; l++) line(PAD, top + l * SP, right, top + l * SP);

    glyph('gClef', PAD + 0.4 * SP, Y(2));
    let x = PAD + 4 * SP;
    const keyPos = fifths > 0 ? [8, 5, 9, 6, 3, 7, 4] : [4, 7, 3, 6, 2, 5, 1];
    for (let k = 0; k < Math.abs(fifths); k++) { glyph(fifths > 0 ? 'sharp' : 'flat', x, Y(keyPos[k])); x += 1.1 * SP; }
    if (s === 0) {
      for (const [value, pos] of [[beats, 6], [beatType, 2]]) {
        const digits = String(value).split('');
        let dx = x + 0.6 * SP;
        for (const d of digits) { glyph('d' + d, dx, Y(pos)); dx += gw('d' + d); }
      }
      x += 1 * SP;
    }

    const staffTop = top;
    for (const bar of system) {
      out.push(`<g data-i="${bar.number - 1}">`);
      let items = [], groups = [], lastGroup = null;
      bar.notes.forEach(n => {
        if (n.tuplet !== null && n.tuplet !== lastGroup) { groups.push(items = []); lastGroup = n.tuplet; }
        items.push(n);
        if (n.beamY === undefined) lastGroup = null;
      });
      const dynY = staffTop - (expression ? 7 * SP : 4 * SP);
      bar.notes.forEach(n => {
        if (n.midi === null) {
          const type = n.fullBar ? 'restWhole' : n.type === 'whole' ? 'restWhole' : n.type === 'half' ? 'restHalf' : n.type === 'quarter' ? 'restQuarter' : n.type === 'eighth' ? 'rest8' : n.type === '16th' ? 'rest16' : 'rest32';
          const gwR = gw(type);
          const y = Y(4);
          if (n.acc) glyph(n.acc, n.x - gwR - 3, y);
          glyph(type, n.x, y);
          if (expression && n.dyn) {
            let dx = n.x - 2;
            for (const c of n.dyn) { const g = 'dyn' + c.toUpperCase(); glyph(g, dx, dynY); dx += gw(g); }
          }
          out.push(`<rect class="hit" x="${n.x - 8}" y="${staffTop - 14}" width="${gwR + 16}" height="${4 * SP + 28}" fill="transparent"/>`);
          out.push('</g>');
          return;
        }
        const y = Y(n.p.pos);
        const head = n.type === 'whole' ? 'whole' : n.type === 'half' ? 'half' : 'black';
        const w = gw(head);
        for (let l = -2; l >= n.p.pos; l -= 2) line(n.x - 3, Y(l), n.x + w + 3, Y(l));
        for (let l = 10; l <= n.p.pos; l += 2) line(n.x - 3, Y(l), n.x + w + 3, Y(l));
        if (n.acc) glyph(n.acc, n.x - gw(n.acc) - 3, y);
        glyph(head, n.x, y);
        if (n.dots) glyph('dot', n.x + w + 3, Y(n.p.pos % 2 ? n.p.pos : n.p.pos + 1));
        const up = n.up !== undefined ? n.up : n.p.pos < 4;
        if (n.type !== 'whole') {
          const sx = up ? n.x + w - 0.6 : n.x + 0.6;
          const end = n.beamY !== undefined ? n.beamY : up ? Math.min(y - STEM, Y(4)) : Math.max(y + STEM, Y(4));
          line(sx, y, sx, end, 1.2);
          n.stemX = sx;
          const flag = { eighth: 'flag8', '16th': 'flag16', '32nd': 'flag32' }[n.type];
          if (flag && n.beamY === undefined) glyph(flag + (up ? 'Up' : 'Down'), sx - 0.6, end);
        }
        out.push(`<rect class="hit" x="${n.x - 8}" y="${Math.min(y - 14, staffTop)}" width="${w + 16}" height="${Math.max(y + 14, staffTop + 4 * SP) - Math.min(y - 14, staffTop)}" fill="transparent"/>`);
        if (expression && n.staccato) glyph('dot', n.x + w / 2 - gw('dot') / 2, Y(up ? n.p.pos - (n.p.pos % 2 ? 2 : 3) : n.p.pos + (n.p.pos % 2 ? 2 : 3)));
        if (expression && n.dyn) {
          let dx = n.x - 2;
          for (const c of n.dyn) { const g = 'dyn' + c.toUpperCase(); glyph(g, dx, dynY); dx += gw(g); }
        }
        curves.push({ x: n.x, w, y, up, slur: n.slur, held: n.tieStart, system: staffTop });
        if (n.tieStop || n.tieStart) ties.push({ x: n.x, w, y, up, start: n.tieStart, stop: n.tieStop, system: staffTop, index: n.index });
        out.push('</g>');
      });
      for (const g of groups) {
        const up = g[0].up, y = g[0].beamY, thick = SP / 2 * (up ? 1 : -1);
        const beam = (x1, x2, level) => {
          const by = y + level * 0.75 * SP * (up ? 1 : -1);
          out.push(`<path d="M${x1} ${by}H${x2}v${thick}H${x1}Z"/>`);
        };
        beam(g[0].stemX - 0.6, g[g.length - 1].stemX + 0.6, 0);
        const beamsOf = n => ({ eighth: 1, '16th': 2, '32nd': 3 }[n && n.type] || 0);
        for (let level = 2; level <= 3; level++) g.forEach((n, i) => {
          if (beamsOf(n) < level) return;
          const next = g[i + 1], prev = g[i - 1];
          if (beamsOf(next) >= level) beam(n.stemX - 0.6, next.stemX + 0.6, level - 1);
          else if (beamsOf(prev) < level) beam(prev ? n.stemX - SP : n.stemX - 0.6, prev ? n.stemX + 0.6 : n.stemX + SP, level - 1);
        });
      }
      for (let i = 0; i < items.length;) {
        let j = i + 1;
        if (items[i].tuplet !== null) {
          while (j < items.length && items[j].tuplet === items[i].tuplet) j++;
          const g = items.slice(i, j);
          const pitched = g.filter(n => n.midi !== null);
          const up = pitched.length ? (pitched[0].up !== undefined ? pitched[0].up : pitched[0].p.pos < 4) : true;
          const ys = pitched.map(n => (n.beamY !== undefined ? n.beamY : Y(n.p.pos) + (up ? -STEM : STEM)));
          const y = up ? Math.min(staffTop, ...ys) - 6 : Math.max(staffTop + 4 * SP, ...ys) + 14;
          const x1 = g[0].x, x2 = g[g.length - 1].x + gw('black'), mid = (x1 + x2) / 2;
          out.push(`<text x="${mid}" y="${y}" font-size="13" font-style="italic" text-anchor="middle">3</text>`);
          if (g.some(n => n.beamY === undefined) || pitched.length < g.length) {
            const tick = up ? 4 : -4, at = y - 4;
            out.push(`<path d="M${x1} ${at + tick}V${at}H${mid - 7}M${mid + 7} ${at}H${x2}V${at + tick}" fill="none" stroke="currentColor"/>`);
          }
        }
        i = j;
      }
      out.push('</g>');
    }

    const arc = (x1, x2, y, up) => {
      const d = up ? 1 : -1, mid = (x1 + x2) / 2;
      out.push(`<path d="M${x1} ${y}Q${mid} ${y + d * 11} ${x2} ${y}Q${mid} ${y + d * 8} ${x1} ${y}Z"/>`);
    };
    ties.forEach((t, i) => {
      const next = ties[i + 1];
      const y = t.y + (t.up ? 6 : -6);
      if (t.start) {
        if (next && next.stop && next.system === t.system) arc(t.x + t.w - 2, next.x + 2, y, t.up);
        else arc(t.x + t.w - 2, t.x + t.w + 18, y, t.up);
      }
      if (t.stop && !(ties[i - 1] && ties[i - 1].start && ties[i - 1].system === t.system)) arc(t.x - 18, t.x + 2, y, t.up);
    });

    if (expression) for (let i = 0; i < curves.length; i++) {
      if (!curves[i].slur) continue;
      let j = i;
      while (j + 1 < curves.length && (curves[j].slur || curves[j].held)) j++;
      const a = curves[i], b = curves[j], d = a.up ? 1 : -1;
      const curve = (x1, y1, x2, y2) => {
        const mx = (x1 + x2) / 2, my = (d > 0 ? Math.max(y1, y2) : Math.min(y1, y2)) + d * 14;
        out.push(`<path d="M${x1} ${y1}Q${mx} ${my} ${x2} ${y2}Q${mx} ${my - d * 3} ${x1} ${y1}Z"/>`);
      };
      const y1 = a.y + d * 8, y2 = b.y + d * 8;
      if (a.system === b.system) curve(a.x + a.w / 2, y1, b.x + b.w / 2, y2);
      else { curve(a.x + a.w / 2, y1, a.x + a.w + 26, y1); curve(b.x - 22, y2, b.x + b.w / 2, y2); }
      i = j - 1;
    }

    top += (s === systems.length - 1 ? 4 * SP : 0);
  });

  const height = Math.ceil(top + SP);
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${width} ${height}" width="100%" fill="currentColor" font-family="Georgia, serif" role="img" aria-label="Trumpet score, ${bars.length} bars">${out.join('')}</svg>`;
}
