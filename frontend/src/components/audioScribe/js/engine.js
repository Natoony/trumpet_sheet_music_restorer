/* Turns a mono recording of one melody line into notes. No dependencies.
   Works in the browser, a Web Worker and Node. */
'use strict';

const SR = 22050, WIN = 1024, HOP = 256, FRAME = HOP / SR;
const FMIN = 140, FMAX = 1400;            // concert pitch range searched
const LOW = 49, HIGH = 89;                // MIDI states (C#3 .. F6)

const midiOf = f => 69 + 12 * Math.log2(f / 440);

/* YIN: returns up to 4 pitch candidates {midi, ap} (ap = aperiodicity, 0 is a pure tone). */
function yinFrame(x, start, d) {
  const minLag = Math.floor(SR / FMAX), maxLag = Math.ceil(SR / FMIN);
  let sum = 0;
  d[0] = 1;
  for (let lag = 1; lag <= maxLag + 1; lag++) {
    let diff = 0;
    for (let i = start, end = start + WIN; i < end; i++) {
      const v = x[i] - x[i + lag];
      diff += v * v;
    }
    sum += diff;
    d[lag] = sum > 0 ? diff * lag / sum : 1;
  }
  const found = [];
  for (let lag = Math.max(minLag, 2); lag <= maxLag; lag++) {
    if (d[lag] < d[lag - 1] && d[lag] <= d[lag + 1] && d[lag] < 0.6) {
      const a = d[lag - 1], b = d[lag], c = d[lag + 1];
      const curve = a - 2 * b + c;
      const shift = curve ? 0.5 * (a - c) / curve : 0;
      found.push({ midi: midiOf(SR / (lag + shift)), ap: Math.max(b - 0.25 * (a - c) * shift, 0) + 0.0003 * lag });
    }
  }
  found.sort((p, q) => p.ap - q.ap);
  return found.slice(0, 4);
}

function analyzeFrames(samples, onProgress) {
  const pad = Math.ceil(SR / FMIN) + 2;
  const x = new Float32Array(samples.length + WIN + pad);
  x.set(samples, WIN >> 1);
  const count = Math.max(Math.floor(samples.length / HOP), 1);
  const d = new Float64Array(pad);
  const frames = new Array(count);
  for (let n = 0; n < count; n++) {
    const start = n * HOP;
    let energy = 0;
    for (let i = start; i < start + WIN; i++) energy += x[i] * x[i];
    const db = 10 * Math.log10(energy / WIN + 1e-12);
    frames[n] = { db, cands: db > -65 ? yinFrame(x, start, d) : [] };
    if (onProgress && n % 200 === 0) onProgress(n / count);
  }
  return frames;
}

function envelope(samples) {
  const count = Math.max(Math.floor(samples.length / HOP), 1), half = 256;
  const out = new Float32Array(count);
  for (let n = 0; n < count; n++) {
    let e = 0, c = 0;
    for (let i = Math.max(n * HOP - half, 0); i < Math.min(n * HOP + half, samples.length); i++) {
      e += samples[i] * samples[i]; c++;
    }
    out[n] = 10 * Math.log10(e / Math.max(c, 1) + 1e-12);
  }
  return out;
}

function percentile(values, p) {
  const s = Array.from(values).sort((a, b) => a - b);
  return s.length ? s[Math.min(Math.floor(p * s.length), s.length - 1)] : 0;
}

function tuningOffset(frames, gate) {
  let re = 0, im = 0;
  for (const f of frames) {
    const c = f.cands[0];
    if (!c || c.ap > 0.15 || f.db < gate) continue;
    const angle = 2 * Math.PI * (c.midi - Math.round(c.midi));
    re += Math.cos(angle); im += Math.sin(angle);
  }
  return re || im ? Math.atan2(im, re) / (2 * Math.PI) : 0;
}

function decode(frames, offset, gate, peak) {
  const S = HIGH - LOW + 2, SIL = S - 1;
  let cost = new Float64Array(S), next = new Float64Array(S);
  const back = frames.map(() => new Uint8Array(S));
  for (let n = 0; n < frames.length; n++) {
    const f = frames[n];
    let best = 0;
    for (let s = 1; s < S; s++) if (cost[s] < cost[best]) best = s;
    const bestAp = f.cands.length ? f.cands[0].ap : 1;
    for (let s = 0; s < S; s++) {
      let emit;
      if (s === SIL) {
        emit = f.db < gate ? 0.1 : 1.2 + 3 * Math.max(0.4 - bestAp, 0) * 4 + Math.max(f.db - peak + 25, 0) * 0.05;
      } else if (f.db < gate) {
        emit = 4;
      } else {
        emit = 5;
        for (const c of f.cands) {
          const dist = Math.abs(c.midi - offset - (LOW + s));
          const e = Math.min(dist * dist * 4, 1 + dist) + c.ap * 6 + (c.ap - bestAp) * 6;
          if (e < emit) emit = e;
        }
      }
      const change = s === SIL || best === SIL ? 1.5 : 2.4;
      let from = s, total = cost[s];
      if (cost[best] + change < total) { total = cost[best] + change; from = best; }
      next[s] = total + emit;
      back[n][s] = from;
    }
    [cost, next] = [next, cost];
  }
  let state = 0;
  for (let s = 1; s < S; s++) if (cost[s] < cost[state]) state = s;
  const path = new Array(frames.length);
  for (let n = frames.length - 1; n >= 0; n--) {
    path[n] = state === SIL ? null : LOW + state;
    state = back[n][state];
  }
  return path;
}

function segment(path, env) {
  const runs = [];
  for (let n = 0; n < path.length;) {
    let m = n;
    while (m < path.length && path[m] === path[n]) m++;
    if (path[n] !== null) runs.push({ from: n, to: m, midi: path[n] });
    n = m;
  }
  const split = [];
  const DIP = 6;
  const W = 6, MIN = 6;
  for (const run of runs) {
    let from = run.from;
    for (let n = run.from + MIN; n < run.to - MIN; n++) {
      let left = -200, right = -200, isMin = true;
      for (let i = Math.max(n - W, from); i < n; i++) left = Math.max(left, env[i]);
      for (let i = n + 1; i <= Math.min(n + W, run.to - 1); i++) right = Math.max(right, env[i]);
      for (let i = n - 3; i <= n + 3; i++) if (env[i] < env[n]) isMin = false;
      if (isMin && n - from >= MIN && left - env[n] > DIP && right - env[n] > DIP) {
        split.push({ from, to: n, midi: run.midi });
        from = n;
      }
    }
    split.push({ from, to: run.to, midi: run.midi });
  }
  const kept = split.filter((r, i) => {
    const length = r.to - r.from, prev = split[i - 1], next = split[i + 1];
    const leaps = o => !o || Math.abs(o.midi - r.midi) >= 10;
    return length >= 6 && !(length < 10 && leaps(prev) && leaps(next));
  });
  const notes = kept.map(r => ({
    midi: r.midi, start: r.from * FRAME, end: r.to * FRAME,
    db: percentile(env.subarray(r.from, r.to), 0.6), legato: false,
  }));
  for (let i = 0; i + 1 < kept.length; i++) {
    if (kept[i + 1].from - kept[i].to > 3) continue;
    let low = 0;
    for (let n = Math.max(kept[i].to - 4, 0); n <= Math.min(kept[i + 1].from + 3, env.length - 1); n++) low = Math.min(low, env[n]);
    notes[i].legato = Math.min(notes[i].db, notes[i + 1].db) - low < 3.5;
  }
  return notes;
}

export function transcribe(samples, onProgress) {
  const frames = analyzeFrames(samples, onProgress);
  const env = envelope(samples);
  const peak = percentile(frames.map(f => f.db), 0.95);
  const gate = Math.max(peak - 32, -60);
  const offset = tuningOffset(frames, gate);
  const notes = segment(decode(frames, offset, gate, peak), env);
  let loud = 0, clear = 0;
  for (const f of frames) if (f.db > gate) { loud++; if (f.cands[0] && f.cands[0].ap < 0.25) clear++; }
  return { notes, tuningCents: Math.round(offset * 100), duration: samples.length / SR, clarity: loud ? clear / loud : 0 };
}

export const Engine = { SR, transcribe };
