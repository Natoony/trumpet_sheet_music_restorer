/* Notes in seconds -> rhythm, key, bars, MusicXML and MIDI.
   Time is counted in ticks, 24 to a quarter note: that holds 32nds (3) and triplets (8 or 4).
   Pitches are whatever the caller works in: "events" from quantize are at concert pitch. */
'use strict';

const Q = 24;
const COMMON = [[1 / 8, 0.45], [1 / 6, 0.4], [0.25, 0.22], [1 / 3, 0.22], [0.5, 0.05], [2 / 3, 0.2], [0.75, 0.3], [1, 0],
  [1.5, 0.12], [2, 0.05], [3, 0.15], [4, 0.15], [6, 0.35], [8, 0.35]];

function estimateTempo(notes) {
  const gaps = [];
  for (let i = 1; i < notes.length; i++) {
    const g = notes[i].start - notes[i - 1].start;
    if (g > 0.05 && g < 5) gaps.push(g);
  }
  if (!gaps.length) return 100;
  const swung = swingTempo(gaps);
  if (swung) return swung;
  let best = 100, bestCost = Infinity;
  for (let bpm = 45; bpm <= 210; bpm++) {
    let cost = 0;
    for (const g of gaps) {
      const beats = g * bpm / 60;
      let c = Infinity;
      for (const [value, price] of COMMON) c = Math.min(c, Math.abs(Math.log2(beats / value)) * 3 + price);
      cost += c;
    }
    cost = cost / gaps.length + 0.16 * Math.log2(bpm / 100) ** 2;
    if (cost < bestCost) { bestCost = cost; best = bpm; }
  }
  return best;
}

function swingTempo(gaps) {
  const sums = [];
  for (let i = 0; i + 1 < gaps.length; i++) {
    const ratio = gaps[i] / gaps[i + 1];
    if (ratio > 1.6 && ratio < 2.45) sums.push(gaps[i] + gaps[i + 1]);
  }
  if (sums.length < 4) return 0;
  sums.sort((a, b) => a - b);
  const beat = sums[sums.length >> 1];
  const near = (g, v) => Math.abs(g / v - 1) < 0.13;
  let fits = 0, even = 0;
  gaps.forEach((g, i) => {
    if (near(g, beat / 3) || near(g, 2 * beat / 3) || (Math.round(g / beat) >= 1 && Math.abs(g / beat - Math.round(g / beat)) < 0.12)) fits++;
    if (i && near(g, beat / 3) && near(gaps[i - 1], beat / 3)) even++;
  });
  const bpm = Math.round(60 / beat);
  return fits >= 0.9 * gaps.length && even <= 0.03 * gaps.length && bpm >= 60 && bpm <= 200 ? bpm : 0;
}

const DIVISIONS = [[1, 0], [2, 0.0003], [4, 0.0012], [3, 0.0016], [6, 0.004], [8, 0.0055]];

function beatTimes(notes, bpm, fine, thirtySeconds = true) {
  const nominal = 60 / bpm;
  let beat = nominal, at = 0;
  const times = [0];
  for (let i = 1; i < notes.length; i++) {
    const span = notes[i].start - notes[i - 1].start;
    const prev = times[i - 1];
    at = prev + span / beat;
    let snap = at, cost = Infinity;
    for (const [d, price] of DIVISIONS) {
      if (d === 1 || (d % 3 === 0 && !fine.length) || (d === 8 && !thirtySeconds)) continue;
      const to = Math.round(at * d) / d;
      const c = (to - at) ** 2 + 2 * price;
      if (c < cost) { cost = c; snap = to; }
    }
    const moved = snap - Math.floor(prev * 12 + 0.5) / 12;
    if (moved >= 0.5 && Math.abs(span / moved / nominal - 1) < 0.15) beat += 0.15 * (span / moved - beat);
    times.push(at + 0.6 * (snap - at));
  }
  return times;
}

function detectSwing(notes, bpm) {
  const beats = new Map();
  for (const t of beatTimes(notes, bpm, [3])) {
    const b = Math.floor(t + 0.12);
    if (!beats.has(b)) beats.set(b, []);
    beats.get(b).push(t - b);
  }
  let long = 0, other = 0;
  for (const f of beats.values()) {
    if (f.length < 2 || Math.abs(f[0]) > 0.12) continue;
    if (f.length === 2 && f[1] > 0.58 && f[1] < 0.74) long++;
    else other += f.length === 3 && Math.abs(f[1] - 1 / 3) < 0.1 ? 1 : 0.5;
  }
  return long >= 4 && long > 1.5 * other;
}

function quantize(notes, bpm, { shortest = 3, triplets = true, swing = false } = {}) {
  if (!notes.length) return [];
  const maxDiv = Q / shortest;
  const divisions = DIVISIONS.filter(([d]) => (d % 3 ? d <= maxDiv : triplets && d * 0.75 <= maxDiv));
  let times = beatTimes(notes, bpm, triplets ? [3, 6] : [], shortest === 3);
  if (swing) times = times.map(t => {
    const b = Math.floor(t + 0.12), f = t - b;
    return f > 0.57 && f < 0.76 ? b + 0.5 : t;
  });

  const ticks = new Array(times.length);
  for (let i = 0; i < times.length;) {
    const beat = Math.floor(times[i] + 0.07);
    let j = i;
    while (j < times.length && Math.floor(times[j] + 0.07) === beat) j++;
    let best = null, bestCost = Infinity;
    for (const [d, price] of divisions) {
      let cost = price * 2, last = i ? ticks[i - 1] : -1;
      const slots = [];
      for (let k = i; k < j; k++) {
        let slot = beat * Q + Math.round((times[k] - beat) * d) * (Q / d);
        if (slot <= last) { cost += 0.05; slot = last + Q / d; }
        cost += (slot / Q - times[k]) ** 2;
        slots.push(slot); last = slot;
      }
      if (cost < bestCost) { bestCost = cost; best = slots; }
    }
    best.forEach((slot, k) => {
      const step = slot % 3 ? 4 : 3;
      ticks[i + k] = Math.round(slot / step) * step;
    });
    i = j;
  }

  const spb = 60 / bpm;
  const loud = levels(notes);
  return notes.map((n, i) => {
    const next = notes[i + 1], pos = ticks[i];
    const slot = next ? Math.max(ticks[i + 1] - pos, 3) : 0;
    const sounded = (n.end - n.start) / spb * Q;
    let len = slot, staccato = false;
    if (next) {
      const gap = next.start - n.end;
      const share = (n.end - n.start) / (next.start - n.start);
      if (share < 0.62 && slot >= 9 && slot <= Q && gap > 0.07) staccato = true;
      else if (gap > Math.max(0.2 * spb, 0.3 * (next.start - n.start))) {
        const unit = slot % 3 ? 8 : Math.min(12, slot);
        len = Math.max(Math.min(Math.round(sounded / unit) * unit, slot - Math.min(unit, slot)), Math.min(unit, slot));
      }
    } else {
      const unit = pos % 3 ? 8 : 12;
      len = Math.max(Math.round(sounded / unit), 1) * unit;
    }
    const slur = !!(n.legato && next && len === slot && next.midi !== n.midi);
    return { midi: n.midi, pos, len, staccato, slur, dyn: loud[i] };
  });
}

function levels(notes) {
  const marks = new Array(notes.length).fill('');
  if (notes.length < 6 || notes[0].db === undefined) return marks;
  const sorted = notes.map(n => n.db).sort((a, b) => a - b);
  const middle = sorted[sorted.length >> 1];
  const smooth = notes.map((_, i) => {
    const near = notes.slice(Math.max(i - 1, 0), i + 3).map(n => n.db).sort((a, b) => a - b);
    return near[near.length >> 1] - middle;
  });
  const name = d => (d > 9 ? 'ff' : d > 4.5 ? 'f' : d < -9 ? 'p' : d < -4.5 ? 'mp' : 'mf');
  let current = '', since = 0;
  smooth.forEach((d, i) => {
    const next = name(d);
    if (next !== current && (i === 0 || (i - since >= 3 && smooth.slice(i, i + 3).every(v => name(v) === next)))) {
      marks[i] = current = next; since = i;
    }
  });
  if (marks.filter(Boolean).length === 1) marks.fill('');
  return marks;
}

function detectMeter(events) {
  if (events.length < 8) return { beats: 4, shift: 0 };
  const total = Math.ceil((events[events.length - 1].pos + events[events.length - 1].len) / Q);
  const weight = new Array(total).fill(0);
  const rank = { p: -2, mp: -1, mf: 0, f: 1, ff: 2 };
  events.forEach((e, i) => {
    if (e.pos % Q) return;
    let w = 0.3 + Math.log2(1 + e.len / Q);
    const before = events[i - 1];
    if (before && e.pos - before.pos - before.len >= Q) w += 0.3;
    weight[e.pos / Q] += w + 0.1 * (rank[e.dyn] || 0);
  });
  const mean = weight.reduce((a, b) => a + b, 0) / total;
  const strength = bar => {
    let best = { score: -Infinity, phase: 0 }, first = 0;
    for (let phase = 0; phase < bar; phase++) {
      let sum = 0, n = 0;
      for (let b = phase; b < total; b += bar) { sum += weight[b]; n++; }
      const score = sum / n - mean - (phase ? 0.08 : 0);
      if (!phase) first = score;
      if (score > best.score) best = { score, phase };
    }
    return best.phase && best.score - first < 0.45 ? { score: first, phase: 0 } : best;
  };
  const four = strength(4), three = strength(3);
  const pick = three.score > four.score * 1.25 + 0.05 ? [3, three] : [4, four];
  const [beats, { phase, score }] = pick;
  const shift = phase && score > 0.3 ? (beats - phase) * Q : 0;
  return { beats, shift };
}

const MAJOR = [6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88];
const MINOR = [6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17];

function detectKey(events) {
  const hist = new Array(12).fill(0);
  for (const e of events) hist[e.midi % 12] += e.len / 6;
  if (events.length) hist[events[events.length - 1].midi % 12] += 4;
  const mean = a => a.reduce((s, v) => s + v, 0) / 12;
  const corr = (a, b) => {
    const ma = mean(a), mb = mean(b);
    let num = 0, da = 0, db = 0;
    for (let i = 0; i < 12; i++) { num += (a[i] - ma) * (b[i] - mb); da += (a[i] - ma) ** 2; db += (b[i] - mb) ** 2; }
    return num / Math.sqrt(da * db || 1);
  };
  let best = 0, bestScore = -2;
  for (let tonic = 0; tonic < 12; tonic++) {
    const rotated = hist.map((_, i) => hist[(i + tonic) % 12]);
    for (const [profile, major] of [[MAJOR, tonic], [MINOR, (tonic + 3) % 12]]) {
      const s = corr(rotated, profile);
      const fifths = ((major * 7 + 5) % 12) - 5;
      if (s > bestScore) { bestScore = s; best = fifths; }
    }
  }
  return best;
}

const STEPS = 'CDEFGAB', BASE = [0, 2, 4, 5, 7, 9, 11];
function keyAlter(step, fifths) {
  if (fifths > 0 && 'FCGDAEB'.indexOf(STEPS[step]) < fifths) return 1;
  if (fifths < 0 && 'BEADGCF'.indexOf(STEPS[step]) < -fifths) return -1;
  return 0;
}

function spell(midi, fifths) {
  const pc = midi % 12;
  const tries = [];
  for (let s = 0; s < 7; s++) {
    const a = keyAlter(s, fifths);
    if ((BASE[s] + a + 12) % 12 === pc) tries.push([s, a]);
  }
  for (const a of [0, fifths < 0 ? -1 : 1, fifths < 0 ? 1 : -1])
    for (let s = 0; s < 7; s++) if ((BASE[s] + a + 12) % 12 === pc) tries.push([s, a]);
  const [step, alter] = tries[0];
  return { step, alter, octave: Math.floor((midi - BASE[step] - alter) / 12) - 1 };
}

const PLAIN = { 96: ['whole', 0], 72: ['half', 1], 48: ['half', 0], 36: ['quarter', 1], 24: ['quarter', 0],
  18: ['eighth', 1], 12: ['eighth', 0], 9: ['16th', 1], 6: ['16th', 0], 3: ['32nd', 0] };
const VALUES = [96, 72, 48, 36, 24, 18, 12, 9, 6, 3];

function fit(at, length, beat, bar, isRest) {
  for (const d of VALUES) {
    if (d > length || at + d > bar) continue;
    const off = at % beat;
    if (off) {
      const syncopation = !isRest && beat === Q && off === 12 && d === 24;
      if (d > beat - off && !syncopation) continue;
      if (off % 6 && d > (off % 12 === 3 ? 9 : 3)) continue;
      if (!(off % 6) && off % 12 && d > 12) continue;
    } else if (d > beat) {
      if (beat === 36 && d !== 72) continue;
      if (beat === Q && d !== 36 && d >= 48 && at % (isRest ? 48 : Q)) continue;
    }
    return d;
  }
  return 3;
}

function tripletGroups(events) {
  const cuts = new Map();
  for (const e of events) for (const t of [e.pos, e.pos + e.len]) {
    const b = Math.floor(t / Q);
    if (!cuts.has(b)) cuts.set(b, []);
    cuts.get(b).push(t - b * Q);
  }
  const groups = [];
  for (const [b, r] of cuts) {
    if (r.every(v => v % 8 === 0) && r.some(v => v)) groups.push({ from: b * Q, span: Q });
    else for (const half of [0, 12]) if (r.some(v => v - half === 4 || v - half === 8)) groups.push({ from: b * Q + half, span: 12 });
  }
  return groups;
}

function layoutBars(events, beats = 4, beatType = 4) {
  const barLen = beats * 4 * Q / beatType;
  const beat = beatType === 8 && beats % 3 === 0 ? 36 : Q;
  const sorted = events.map((e, index) => ({ ...e, index })).sort((a, b) => a.pos - b.pos);
  const groups = tripletGroups(sorted);
  const starts = new Map(groups.map(g => [g.from, g]));
  const groupAt = t => starts.get(t - (t % 12)) || starts.get(t - (t % Q));
  const total = sorted.reduce((m, e) => Math.max(m, e.pos + e.len), 0);
  const bars = Array.from({ length: Math.max(Math.ceil(total / barLen), 1) }, () => []);
  function put(from, to, midi, index, e) {
    let t = from;
    while (t < to) {
      const b = Math.floor(t / barLen), at = t - b * barLen;
      const rest = midi === null;
      let g = groupAt(t);
      if (g && t >= g.from + g.span) g = undefined;
      let d, type, dots = 0, tuplet = null;
      const whole = rest && at === 0 && to - t >= barLen;
      if (g) {
        const third = g.span / 3, left = Math.min(to, g.from + g.span) - t;
        d = left >= 2 * third && (t - g.from) % third === 0 ? 2 * third : Math.min(left, third);
        if (left === g.span) d = g.span;
        if (d === g.span) [type, dots] = PLAIN[d];
        else {
          const written = PLAIN[d * 1.5] || PLAIN[3];
          [type, dots] = written;
          tuplet = g.from;
        }
      } else if (whole) {
        d = barLen; type = 'whole';
      } else {
        let limit = to - t;
        const ahead = groups.reduce((m, x) => (x.from > t && x.from < m ? x.from : m), Infinity);
        limit = Math.min(limit, ahead - t);
        d = fit(at, limit, beat, barLen, rest);
        [type, dots] = PLAIN[d];
      }
      const last = t + d >= to;
      bars[b].push({ midi, at, len: d, type, dots, tuplet, index, fullBar: whole,
        tieStop: !rest && t > from, tieStart: !rest && !last,
        staccato: !rest && !!e.staccato && t === from && last,
        slur: !rest && !!e.slur && last,
        dyn: !rest && t === from ? e.dyn || '' : '' });
      t += d;
    }
  }
  let cursor = 0;
  for (const e of sorted) {
    if (e.pos > cursor) put(cursor, e.pos, null, -1, {});
    const from = Math.max(e.pos, cursor);
    if (e.pos + e.len > from) { put(from, e.pos + e.len, e.midi, e.index, e); cursor = e.pos + e.len; }
  }
  put(cursor, bars.length * barLen, null, -1, {});
  return { bars, barLen, beat };
}

const escapeXml = s => String(s).replace(/[<>&"']/g, c => ({ '<': '&lt;', '>': '&gt;', '&': '&amp;', '"': '&quot;', "'": '&apos;' }[c]));

const CLEFS = { treble: ['G', 2], bass: ['F', 4], alto: ['C', 3], tenor: ['C', 4] };

/* The events are as the instrument reads them, and <transpose> says how they sound. */
function toMusicXML(events, { instrument, clef = 'treble', title = 'Transcription', bpm = 100, fifths = 0, beats = 4, beatType = 4, swing = false, expression = true }) {
  const [sign, line] = CLEFS[clef];
  const { diatonic, chromatic, octave } = instrument;
  const transpose = !chromatic && !octave ? '' :
    `<transpose><diatonic>${diatonic}</diatonic><chromatic>${chromatic}</chromatic>${octave ? `<octave-change>${octave}</octave-change>` : ''}</transpose>`;
  const { bars } = layoutBars(events, beats, beatType);
  const out = ['<?xml version="1.0" encoding="UTF-8"?>',
    '<!DOCTYPE score-partwise PUBLIC "-//Recordare//DTD MusicXML 3.1 Partwise//EN" "http://www.musicxml.org/dtds/partwise.dtd">',
    '<score-partwise version="3.1">', `<work><work-title>${escapeXml(title)}</work-title></work>`,
    `<part-list><score-part id="P1"><part-name>${instrument.name}</part-name><score-instrument id="P1-I1"><instrument-name>${instrument.name}</instrument-name></score-instrument>`,
    `<midi-instrument id="P1-I1"><midi-program>${instrument.program}</midi-program></midi-instrument></score-part></part-list>`, '<part id="P1">'];
  let slurOpen = false;
  bars.forEach((bar, i) => {
    out.push(`<measure number="${i + 1}">`);
    if (i === 0) {
      out.push(`<attributes><divisions>${Q}</divisions><key><fifths>${fifths}</fifths></key><time><beats>${beats}</beats><beat-type>${beatType}</beat-type></time>`,
        `<clef><sign>${sign}</sign><line>${line}</line></clef>${transpose}</attributes>`,
        `<direction placement="above"><direction-type><metronome><beat-unit>quarter</beat-unit><per-minute>${bpm}</per-minute></metronome></direction-type><sound tempo="${bpm}"/></direction>`);
      if (swing) out.push('<direction placement="above"><direction-type><words>Swing</words></direction-type></direction>');
    }
    const shown = {};
    bar.forEach((n, k) => {
      if (expression && n.dyn) out.push(`<direction placement="below"><direction-type><dynamics><${n.dyn}/></dynamics></direction-type></direction>`);
      let x = '<note>', p = null;
      if (n.midi === null) x += n.fullBar ? '<rest measure="yes"/>' : '<rest/>';
      else {
        p = spell(n.midi, fifths);
        x += `<pitch><step>${STEPS[p.step]}</step>${p.alter ? `<alter>${p.alter}</alter>` : ''}<octave>${p.octave}</octave></pitch>`;
      }
      x += `<duration>${n.len}</duration>`;
      if (n.tieStop) x += '<tie type="stop"/>';
      if (n.tieStart) x += '<tie type="start"/>';
      x += '<voice>1</voice>';
      if (!n.fullBar) x += `<type>${n.type}</type>` + '<dot/>'.repeat(n.dots);
      if (p) {
        const key = p.step + ':' + p.octave;
        const current = key in shown ? shown[key] : keyAlter(p.step, fifths);
        if (p.alter !== current && !n.tieStop) x += `<accidental>${{ '-1': 'flat', 0: 'natural', 1: 'sharp' }[p.alter]}</accidental>`;
        if (!n.tieStop) shown[key] = p.alter;
      }
      if (n.tuplet !== null) x += '<time-modification><actual-notes>3</actual-notes><normal-notes>2</normal-notes></time-modification>';
      let marks = (n.tieStop ? '<tied type="stop"/>' : '') + (n.tieStart ? '<tied type="start"/>' : '');
      if (n.tuplet !== null) {
        if (!bar[k - 1] || bar[k - 1].tuplet !== n.tuplet) marks += '<tuplet type="start"/>';
        if (!bar[k + 1] || bar[k + 1].tuplet !== n.tuplet) marks += '<tuplet type="stop"/>';
      }
      if (expression && p) {
        const carries = n.slur || (slurOpen && n.tieStart);
        if (!slurOpen && n.slur) { marks += '<slur type="start" number="1"/>'; slurOpen = true; }
        else if (slurOpen && !carries) { marks += '<slur type="stop" number="1"/>'; slurOpen = false; }
        if (n.staccato) marks += '<articulations><staccato/></articulations>';
      }
      if (marks) x += `<notations>${marks}</notations>`;
      out.push(x + '</note>');
    });
    if (i === bars.length - 1) out.push('<barline location="right"><bar-style>light-heavy</bar-style></barline>');
    out.push('</measure>');
  });
  out.push('</part></score-partwise>');
  return out.join('\n');
}

function heard(tick, swing) {
  const t = tick / Q;
  if (!swing) return t;
  const b = Math.floor(t), f = t - b;
  return b + (f <= 0.5 ? f * 4 / 3 : 2 / 3 + (f - 0.5) * 2 / 3);
}

/* Takes events at concert pitch, whatever the instrument reads. */
function toMidi(events, bpm, { swing = false, program = 1 } = {}) {
  const PPQ = 480, msgs = [];
  const volume = { p: 55, mp: 72, mf: 90, f: 108, ff: 124 };
  let velocity = 90;
  for (const e of events) {
    velocity = volume[e.dyn] || velocity;
    const on = Math.round(heard(e.pos, swing) * PPQ), off = Math.round(heard(e.pos + e.len, swing) * PPQ);
    msgs.push([on, 1, [0x90, e.midi, velocity]]);
    msgs.push([e.staccato ? on + Math.round((off - on) / 2) : off, 0, [0x80, e.midi, 0]]);
  }
  msgs.sort((a, b) => a[0] - b[0] || a[1] - b[1]);
  const vlq = v => { const b = [v & 127]; while ((v >>= 7)) b.unshift((v & 127) | 128); return b; };
  const us = Math.round(60e6 / bpm);
  const track = [0, 0xff, 0x51, 3, us >> 16 & 255, us >> 8 & 255, us & 255, 0, 0xc0, program - 1];
  let last = 0;
  for (const [t, , m] of msgs) { track.push(...vlq(t - last), ...m); last = t; }
  track.push(0, 0xff, 0x2f, 0);
  const n = track.length;
  return new Uint8Array([77, 84, 104, 100, 0, 0, 0, 6, 0, 0, 0, 1, PPQ >> 8, PPQ & 255,
    77, 84, 114, 107, n >>> 24, n >> 16 & 255, n >> 8 & 255, n & 255, ...track]);
}

export { Q, estimateTempo, detectSwing, quantize, detectMeter, detectKey, spell, keyAlter, layoutBars, toMusicXML, toMidi, heard };
