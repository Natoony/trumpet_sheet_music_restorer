/* Draws the score as SVG. Units: 1 staff space = SP. No dependencies besides GLYPHS and Score. */
'use strict';
import { GLYPHS } from './glyphs.js';
import * as Score from './score.js';

const SP = 10, K = SP / 250;
const PAD = 12, STEM = 3.5 * SP;

/* For each clef: its symbol and the line it sits on, the note on the bottom line (steps above C0),
   and where the sharps and flats of a key go. Positions count up from the bottom line. */
const CLEFS = {
  treble: { symbol: 'gClef', at: 2, bottom: 30, sharps: [8, 5, 9, 6, 3, 7, 4], flats: [4, 7, 3, 6, 2, 5, 1] },
  bass: { symbol: 'fClef', at: 6, bottom: 18, sharps: [6, 3, 7, 4, 1, 5, 2], flats: [2, 5, 1, 4, 0, 3, -1] },
  alto: { symbol: 'cClef', at: 4, bottom: 24, sharps: [7, 4, 8, 5, 2, 6, 3], flats: [3, 6, 2, 5, 1, 4, 0] },
  tenor: { symbol: 'cClef', at: 6, bottom: 22, sharps: [2, 6, 3, 7, 4, 8, 5], flats: [5, 8, 4, 7, 3, 6, 2] },
};

/* The whole score as one <svg>. */
export function render(events, opts) {
  const { width, height, systems, bars } = layoutScore(events, opts);
  return svg(width, height, systems.map(s => s.markup).join(''), `Score, ${bars} bars`);
}

export const svg = (width, height, markup, label) =>
  `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${width} ${height}" width="100%" fill="currentColor" font-family="'Times New Roman', Times, serif" role="img" aria-label="${label}">${markup}</svg>`;

/* Places everything and returns one piece of markup per line of music, so a page break can fall between them. */
export function layoutScore(events, opts) {
  const { fifths = 0, beats = 4, beatType = 4, bpm = 100, width = 700, selected = -1, swing = false, expression = true, clef = 'treble' } = opts;
  const { symbol, at: clefLine, bottom, sharps, flats } = CLEFS[clef];
  const G = GLYPHS;
  const { bars, beat, barLen } = Score.layoutBars(events, beats, beatType);
  let out = [];
  const glyph = (name, x, y, scale = 1, extra = '') =>
    out.push(`<path d="${G[name].d}" transform="translate(${x.toFixed(1)} ${y.toFixed(1)}) scale(${K * scale} ${-K * scale})"${extra}/>`);
  const line = (x1, y1, x2, y2, w = 1) =>
    out.push(`<line x1="${x1.toFixed(1)}" y1="${y1.toFixed(1)}" x2="${x2.toFixed(1)}" y2="${y2.toFixed(1)}" stroke="currentColor" stroke-width="${w}"/>`);
  const gw = name => G[name].w * K;

  const place = n => { const p = Score.spell(n.midi, fifths); return { ...p, pos: p.octave * 7 + p.step - bottom }; };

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
        if (!n.tieStop) shown[key] = p.alter;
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
  if (widest > width) return layoutScore(events, { ...opts, width: Math.ceil(widest) });

  const beamCount = n => (n && n.midi !== null && { eighth: 1, '16th': 2, '32nd': 3 }[n.type]) || 0;
  const head = n => (n.type === 'whole' ? 'whole' : n.type === 'half' ? 'half' : 'black');
  const RESTS = { whole: 'restWhole', half: 'restHalf', quarter: 'restQuarter', eighth: 'rest8', '16th': 'rest16', '32nd': 'rest32' };

  /* Runs of flagged notes inside one beat share a beam. */
  const beamGroups = notes => {
    const groups = [];
    let open = null;
    for (const n of notes) {
      const slot = Math.floor(n.at / beat);
      if (!beamCount(n)) { open = null; continue; }
      if (!open || open.slot !== slot || open.tuplet !== n.tuplet) groups.push(open = { slot, tuplet: n.tuplet, notes: [] });
      open.notes.push(n);
    }
    return groups.map(g => g.notes).filter(g => g.length > 1);
  };

  const drawn = [], marks = [];
  let top = 0;
  systems.forEach((system, s) => {
    out = [];
    const start = top;
    const positions = system.flatMap(b => b.notes.filter(n => n.p).map(n => n.p.pos));
    const hasDynamics = expression && system.some(b => b.notes.some(n => n.dyn));
    const above = Math.max(4.5, (Math.max(8, ...positions) - 8) / 2 + 4.5) + (s === 0 ? 2 : 0);
    const below = Math.max(3.5, -Math.min(0, ...positions) / 2 + 3.5) + (hasDynamics ? 2.5 : 0);
    top += above * SP;
    const staffTop = top;
    const Y = pos => staffTop + 4 * SP - pos * SP / 2;
    const header = headerWidth(s === 0);
    const natural = system.reduce((a, b) => a + b.width, 0);
    const avail = width - 2 * PAD - header;
    const stretch = s === systems.length - 1 ? Math.min(avail / natural, 1.15) : avail / natural;
    const right = PAD + header + natural * stretch;
    for (let l = 0; l < 5; l++) line(PAD, staffTop + l * SP, right, staffTop + l * SP);

    if (s === 0) {
      const y = start + 2.2 * SP;
      glyph('black', PAD + 2, y, 0.8);
      line(PAD + 2 + gw('black') * 0.8 - 0.5, y, PAD + 2 + gw('black') * 0.8 - 0.5, y - 2.4 * SP, 1);
      out.push(`<text x="${PAD + 18}" y="${y + 4}" font-size="15">= ${bpm}${swing ? '  Swing' : ''}</text>`);
    } else {
      out.push(`<text x="${PAD}" y="${staffTop - 1.6 * SP}" font-size="12">${system[0].number}</text>`);
    }

    glyph(symbol, PAD + 0.4 * SP, Y(clefLine));
    let x = PAD + 4 * SP;
    const keyPos = fifths > 0 ? sharps : flats;
    for (let k = 0; k < Math.abs(fifths); k++) { glyph(fifths > 0 ? 'sharp' : 'flat', x, Y(keyPos[k])); x += 1.1 * SP; }
    if (s === 0) {
      for (const [value, pos] of [[beats, 6], [beatType, 2]]) {
        let dx = x + 0.6 * SP;
        for (const d of String(value)) { glyph('d' + d, dx, Y(pos)); dx += gw('d' + d); }
      }
    }

    x = PAD + header;
    system.forEach((bar, b) => {
      let at = x + 0.75 * SP * stretch;
      for (const n of bar.notes) {
        n.x = n.fullBar ? x + (bar.width * stretch - gw('restWhole')) / 2 : at + n.left;
        at += n.space * stretch;
      }
      x += bar.width * stretch;
      const last = s === systems.length - 1 && b === system.length - 1;
      line(last ? x - 5 : x, staffTop, last ? x - 5 : x, staffTop + 4 * SP);
      if (last) line(x - 1.5, staffTop, x - 1.5, staffTop + 4 * SP, 3);

      const groups = beamGroups(bar.notes);
      for (const g of groups) {
        const ps = g.map(n => n.p.pos);
        const up = ps.reduce((a, p) => a + p, 0) / ps.length < 4;
        const beamY = up ? Math.min(Y(Math.max(...ps)) - STEM, Y(4)) : Math.max(Y(Math.min(...ps)) + STEM, Y(4));
        for (const n of g) { n.up = up; n.beamY = beamY; }
      }

      const dynY = staffTop + (below - 1.5) * SP + 4 * SP;
      for (const n of bar.notes) {
        if (n.midi === null) {
          glyph(RESTS[n.type], n.x, n.type === 'whole' ? Y(6) : Y(4));
          if (n.dots) glyph('dot', n.x + gw(RESTS[n.type]) + 3, Y(5));
          continue;
        }
        const y = Y(n.p.pos), w = gw(head(n));
        n.up = n.up ?? n.p.pos < 4;
        out.push(`<g class="note${n.index === selected ? ' selected' : ''}" data-i="${n.index}">`);
        out.push(`<rect x="${(n.x - 6).toFixed(1)}" y="${Math.min(y - 14, staffTop - 10)}" width="${(w + 12).toFixed(1)}" height="${Math.max(y + 14, staffTop + 4 * SP + 10) - Math.min(y - 14, staffTop - 10)}" fill="none" pointer-events="all"/>`);
        for (let l = -2; l >= n.p.pos; l -= 2) line(n.x - 3, Y(l), n.x + w + 3, Y(l));
        for (let l = 10; l <= n.p.pos; l += 2) line(n.x - 3, Y(l), n.x + w + 3, Y(l));
        if (n.acc) glyph(n.acc, n.x - gw(n.acc) - 3, y);
        glyph(head(n), n.x, y);
        if (n.dots) glyph('dot', n.x + w + 3, Y(n.p.pos % 2 ? n.p.pos : n.p.pos + 1));
        if (n.type !== 'whole') {
          const sx = n.up ? n.x + w - 0.6 : n.x + 0.6;
          const end = n.beamY ?? (n.up ? Math.min(y - STEM, Y(4)) : Math.max(y + STEM, Y(4)));
          line(sx, y, sx, end, 1.2);
          n.stemX = sx;
          n.stemEnd = end;
          if (beamCount(n) && n.beamY === undefined) glyph(`flag${{ eighth: 8, '16th': 16, '32nd': 32 }[n.type]}${n.up ? 'Up' : 'Down'}`, sx - 0.6, end);
        }
        if (expression && n.staccato) glyph('dot', n.x + w / 2 - gw('dot') / 2, Y(n.up ? n.p.pos - (n.p.pos % 2 ? 2 : 3) : n.p.pos + (n.p.pos % 2 ? 2 : 3)));
        if (expression && n.dyn) {
          let dx = n.x - 2;
          for (const c of n.dyn) { const g = 'dyn' + c.toUpperCase(); glyph(g, dx, dynY); dx += gw(g); }
        }
        out.push('</g>');
        marks.push({ x: n.x, w, y, up: n.up, slur: n.slur, start: n.tieStart, stop: n.tieStop, system: s });
      }

      for (const g of groups) {
        const { up, beamY } = g[0], thick = SP / 2 * (up ? 1 : -1);
        const beam = (x1, x2, level) => {
          const y = beamY + level * 0.75 * SP * (up ? 1 : -1);
          out.push(`<path d="M${x1.toFixed(1)} ${y}H${x2.toFixed(1)}v${thick}H${x1.toFixed(1)}Z"/>`);
        };
        beam(g[0].stemX - 0.6, g[g.length - 1].stemX + 0.6, 0);
        for (let level = 2; level <= 3; level++) g.forEach((n, i) => {
          if (beamCount(n) < level) return;
          const next = g[i + 1], prev = g[i - 1];
          if (beamCount(next) >= level) beam(n.stemX - 0.6, next.stemX + 0.6, level - 1);
          else if (beamCount(prev) < level) beam(prev ? n.stemX - SP : n.stemX - 0.6, prev ? n.stemX + 0.6 : n.stemX + SP, level - 1);
        });
      }

      for (let i = 0; i < bar.notes.length;) {
        let j = i + 1;
        if (bar.notes[i].tuplet !== null) {
          while (j < bar.notes.length && bar.notes[j].tuplet === bar.notes[i].tuplet) j++;
          const g = bar.notes.slice(i, j), pitched = g.filter(n => n.midi !== null);
          const up = pitched.length ? pitched[0].up : true;
          const ends = pitched.map(n => n.stemEnd);
          const y = up ? Math.min(staffTop, ...ends) - 6 : Math.max(staffTop + 4 * SP, ...ends) + 14;
          const x1 = g[0].x, x2 = g[g.length - 1].x + gw('black'), mid = (x1 + x2) / 2;
          out.push(`<text x="${mid.toFixed(1)}" y="${y}" font-size="13" font-style="italic" text-anchor="middle">3</text>`);
          if (g.some(n => n.beamY === undefined)) {
            const tick = up ? 4 : -4, at = y - 4;
            out.push(`<path d="M${x1} ${at + tick}V${at}H${mid - 7}M${mid + 7} ${at}H${x2}V${at + tick}" fill="none" stroke="currentColor"/>`);
          }
        }
        i = j;
      }
    });

    top = staffTop + (4 + below) * SP;
    drawn.push({ top: start, bottom: top, out });
  });

  /* Ties and slurs come last, because they can run on into the next line of music. */
  const curve = (system, x1, y1, x2, y2, d, bend) => {
    const mx = (x1 + x2) / 2, my = (d > 0 ? Math.max(y1, y2) : Math.min(y1, y2)) + d * bend;
    drawn[system].out.push(`<path d="M${x1.toFixed(1)} ${y1}Q${mx.toFixed(1)} ${my} ${x2.toFixed(1)} ${y2}Q${mx.toFixed(1)} ${my - d * 3} ${x1.toFixed(1)} ${y1}Z"/>`);
  };
  const join = (a, b, inset, bend) => {
    const d = a.up ? 1 : -1, y1 = a.y + d * inset, y2 = b.y + d * inset;
    if (a.system === b.system) return curve(a.system, a.x + a.w / 2, y1, b.x + b.w / 2, y2, d, bend);
    curve(a.system, a.x + a.w / 2, y1, a.x + a.w + 26, y1, d, bend);
    curve(b.system, b.x - 22, y2, b.x + b.w / 2, y2, d, bend);
  };
  marks.forEach((m, i) => { if (m.start && marks[i + 1]) join(m, marks[i + 1], 7, 10); });
  if (expression) for (let i = 0; i < marks.length; i++) {
    if (!marks[i].slur) continue;
    let j = i;
    while (j + 1 < marks.length && (marks[j].slur || marks[j].start)) j++;
    join(marks[i], marks[j], 9, 14);
    i = j - 1;
  }

  return {
    width, height: Math.ceil(top), bars: bars.length,
    systems: drawn.map(d => ({ top: d.top, bottom: d.bottom, markup: d.out.join('') })),
  };
}
