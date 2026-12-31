/* Turns a mono recording of one melody line into notes. No dependencies.
   Works in the browser, a Web Worker and Node. */
'use strict';

const SR = 22050, WIN = 1024, HOP = 256, FRAME = HOP / SR;
const LOW = 21, HIGH = 108;               // MIDI notes searched, the range of a piano (A0 .. C8)
const FMIN = 26, FMAX = 4400;

const SMOOTH_BELOW = 49;

/* Low notes need a longer look and very high notes a finer one, so there are three passes.
   The low one listens to every fourth sample, and the top one to an extra sample between each two. */
const SPLIT = 140, TOP = 1400;
const TOP_PASS = { step: 0.5, win: WIN, minLag: Math.floor(2 * SR / FMAX), maxLag: Math.ceil(2 * SR / TOP) };
const MIDDLE_PASS = { step: 1, win: WIN, minLag: Math.floor(SR / TOP), maxLag: Math.ceil(SR / SPLIT) };
const LOW_PASS = { step: 4, win: 512, minLag: Math.floor(SR / 4 / SPLIT), maxLag: Math.ceil(SR / 4 / FMIN) };

const midiOf = f => 69 + 12 * Math.log2(f / 440);

/* Every multiple of a period repeats as well as the period itself, so longer ones must fit better. */
const lagCost = lag => 0.015 * Math.log2(lag / 5) + 0.03 * Math.max(Math.log2(lag / 157), 0);

/* The lowest point near `lag`, between samples: { lag, value }. */
function dip(d, lag) {
  const a = d[lag - 1], b = d[lag], c = d[lag + 1], curve = a - 2 * b + c;
  const shift = curve ? 0.5 * (a - c) / curve : 0;
  return { lag: lag + shift, value: Math.max(b - 0.25 * (a - c) * shift, 0) };
}

/* YIN: adds pitch candidates {midi, ap} to `found` (ap = aperiodicity, 0 is a pure tone). */
function yinFrame(x, start, d, pass, found) {
  const { step, win, minLag, maxLag } = pass;
  let sum = 0;
  d[0] = 1;
  for (let lag = 1; lag <= maxLag + 1; lag++) {
    let diff = 0;
    for (let i = start, end = start + win; i < end; i++) {
      const v = x[i] - x[i + lag];
      diff += v * v;
    }
    sum += diff;
    d[lag] = sum > 0 ? diff * lag / sum : 1;
  }
  const isDip = lag => d[lag] < d[lag - 1] && d[lag] <= d[lag + 1];
  for (let lag = Math.max(minLag, 2); lag <= maxLag; lag++) {
    if (!isDip(lag) || d[lag] >= 0.6) continue;
    const { lag: period, value } = dip(d, lag);
    found.push({ midi: midiOf(SR / step / period), ap: value + lagCost(period * step) });
  }
}

const BETWEEN = [0.6252, -0.181, 0.0801, -0.0337, 0.0103, -0.001]; // a windowed sinc

/* Fills `out` with the sound from `start` on, at twice the sample rate. */
function finer(x, start, out) {
  for (let i = 0; i < out.length; i += 2) {
    const at = start + (i >> 1);
    let v = 0;
    for (let k = 0; k < BETWEEN.length; k++) v += BETWEEN[k] * ((x[at - k] || 0) + (x[at + 1 + k] || 0));
    out[i] = x[at]; out[i + 1] = v;
  }
}

/* Every fourth sample, after removing what is too high for it. */
function thin(x) {
  const taps = 33, mid = taps >> 1, filter = new Float64Array(taps);
  for (let i = 0; i < taps; i++) {
    const k = (i - mid) * 0.2;
    filter[i] = 0.2 * (k ? Math.sin(Math.PI * k) / (Math.PI * k) : 1) * (0.5 + 0.5 * Math.cos(Math.PI * (i - mid) / (mid + 1)));
  }
  const out = new Float32Array(Math.ceil(x.length / 4));
  for (let n = 0; n < out.length; n++) {
    let v = 0;
    for (let i = 0; i < taps; i++) v += filter[i] * (x[4 * n + i - mid] || 0);
    out[n] = v;
  }
  return out;
}

function analyzeFrames(samples, onProgress) {
  const x = new Float32Array(samples.length + 2 * WIN + 4 * LOW_PASS.maxLag + 8);
  x.set(samples, WIN);
  const low = thin(x);
  const count = Math.max(Math.floor(samples.length / HOP), 1);
  const d = new Float64Array(LOW_PASS.maxLag + 2);
  const fine = new Float32Array(TOP_PASS.win + TOP_PASS.maxLag + 2);
  const frames = new Array(count);
  for (let n = 0; n < count; n++) {
    const middle = WIN + n * HOP, start = middle - (WIN >> 1);
    let energy = 0;
    for (let i = start; i < start + WIN; i++) energy += x[i] * x[i];
    const db = 10 * Math.log10(energy / WIN + 1e-12);
    const cands = [];
    if (db > -65) {
      finer(x, middle - (TOP_PASS.win >> 2), fine);
      yinFrame(fine, 0, d, TOP_PASS, cands);
      yinFrame(x, start, d, MIDDLE_PASS, cands);
      yinFrame(low, (middle >> 2) - (LOW_PASS.win >> 1), d, LOW_PASS, cands);
      cands.sort((p, q) => p.ap - q.ap);
    }
    frames[n] = { db, cands: cands.slice(0, 5) };
    if (onProgress && n % 200 === 0) onProgress(n / count);
  }
  return frames;
}

function envelope(samples, half) {
  const count = Math.max(Math.floor(samples.length / HOP), 1);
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

/* Loudness of one frequency around a frame. */
function toneAt(samples, frame, hz) {
  const size = 4096, start = Math.max(frame * HOP - (size >> 1), 0), end = Math.min(start + size, samples.length);
  let re = 0, im = 0;
  for (let i = start; i < end; i++) {
    const angle = 2 * Math.PI * hz * i / SR, fade = 0.5 - 0.5 * Math.cos(2 * Math.PI * (i - start) / size);
    re += samples[i] * fade * Math.cos(angle); im += samples[i] * fade * Math.sin(angle);
  }
  return re * re + im * im;
}

/* While one note rings into the next, both repeat together at a lower pitch nobody played.
   A real low note also has overtones that belong to neither neighbour. */
function dropEchoes(runs, samples, offset) {
  const out = [];
  runs.forEach((run, i) => {
    const before = out[out.length - 1], after = runs[i + 1];
    const near = [before, after].filter(o => o && Math.min(Math.abs(o.to - run.from), Math.abs(run.to - o.from)) <= 3);
    const ratios = near.map(o => 2 ** ((o.midi - run.midi) / 12)).filter(r => r > 1.9 && Math.abs(r - Math.round(r)) < 0.03 * r);
    if (run.to - run.from <= 40 && ratios.length) {
      const hz = 440 * 2 ** ((run.midi + offset - 69) / 12), middle = (run.from + run.to) >> 1;
      let own = 0, all = 0;
      for (let k = 1; k <= 12 && k * hz < SR / 2; k++) {
        const energy = toneAt(samples, middle, k * hz);
        all += energy;
        if (!ratios.some(r => k % Math.round(r) === 0)) own += energy;
      }
      if (own < 0.03 * all) {
        if (after && near.includes(after)) after.from = run.from; else before.to = run.to;
        return;
      }
    }
    out.push(run);
  });
  // A note cut in two by an echo is one note again.
  return out.filter((run, i) => {
    const after = out[i + 1];
    if (!after || after.midi !== run.midi || after.from > run.to) return true;
    after.from = run.from;
    return false;
  });
}

/* `quick` follows fast repeats. Low notes swing so slowly that they need the `smooth` one. */
function segment(path, quick, smooth, samples, offset) {
  const envFor = midi => midi < SMOOTH_BELOW ? smooth : quick;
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
  for (const run of dropEchoes(runs, samples, offset)) {
    const env = envFor(run.midi);
    let from = run.from;
    for (let n = run.from + MIN; n < run.to - MIN; n++) {
      let left = -200, right = -200, isMin = true;
      for (let i = Math.max(n - W, from); i < n; i++) left = Math.max(left, env[i]);
      for (let i = n + 1; i <= Math.min(n + W, run.to - 1); i++) right = Math.max(right, env[i]);
      for (let i = n - 3; i <= n + 3; i++) if (env[i] < env[n]) isMin = false;
      if (isMin && n - from >= MIN && left - env[n] > DIP && right - env[n] > DIP && right > left - 8) {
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
    db: percentile(quick.subarray(r.from, r.to), 0.6), legato: false,
  }));
  for (let i = 0; i + 1 < kept.length; i++) {
    if (kept[i + 1].from - kept[i].to > 3) continue;
    const env = envFor(Math.min(kept[i].midi, kept[i + 1].midi));
    let low = 0;
    for (let n = Math.max(kept[i].to - 4, 0); n <= Math.min(kept[i + 1].from + 3, env.length - 1); n++) low = Math.min(low, env[n]);
    notes[i].legato = Math.min(notes[i].db, notes[i + 1].db) - low < 3.5;
  }
  return notes;
}

export function transcribe(samples, onProgress) {
  const frames = analyzeFrames(samples, onProgress);
  const peak = percentile(frames.map(f => f.db), 0.95);
  const gate = Math.max(peak - 32, -60);
  const offset = tuningOffset(frames, gate);
  const notes = segment(decode(frames, offset, gate, peak), envelope(samples, 256), envelope(samples, 1024), samples, offset);
  let loud = 0, clear = 0;
  for (const f of frames) if (f.db > gate) { loud++; if (f.cands[0] && f.cands[0].ap < 0.25) clear++; }
  return { notes, tuningCents: Math.round(offset * 100), duration: samples.length / SR, clarity: loud ? clear / loud : 0 };
}

export const Engine = { SR, transcribe };
