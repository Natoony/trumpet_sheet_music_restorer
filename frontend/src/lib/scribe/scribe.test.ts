import { describe, expect, it } from 'vitest'
import { CONCERT } from '../instruments'
import { editScore } from './edit'
import { Engine } from './engine.js'
import { paginate } from './pdf'
import { layoutScore, render } from './render.js'
import * as Music from './score.js'
import type { ScoreEvent } from './types'

const SETTINGS = { bpm: 120, fifths: 0, beats: 4, beatType: 4, width: 700 }

/** Notes one after another, from [midi, length] pairs. A null pitch is a rest. */
function line(...notes: [number | null, number][]): ScoreEvent[] {
  let pos = 0
  return notes.flatMap(([midi, len]) => {
    const event = { midi: midi ?? 0, pos, len, staccato: false, slur: false, dyn: '' }
    pos += len
    return midi === null ? [] : [event]
  })
}

function tones(pitches: number[], seconds: number) {
  const samples = new Float32Array(Math.round(pitches.length * seconds * Engine.SR))
  samples.forEach((_, i) => {
    const t = i / Engine.SR
    const note = Math.min(Math.floor(t / seconds), pitches.length - 1)
    const at = t - note * seconds
    const loud = Math.min(at / 0.02, 1, Math.max(seconds - 0.04 - at, 0) / 0.02)
    const hz = 440 * 2 ** ((pitches[note] - 69) / 12)
    samples[i] = 0.3 * loud * [1, 0.5, 0.25].reduce((sum, a, k) => sum + a * Math.sin(2 * Math.PI * hz * (k + 1) * t), 0)
  })
  return samples
}

describe('transcribing', () => {
  it('writes a scale at the pitch it was played', () => {
    const { notes } = Engine.transcribe(tones([58, 60, 62, 63, 65, 67, 69, 70], 0.5))
    const bpm = Music.estimateTempo(notes)
    const events: ScoreEvent[] = Music.quantize(notes, bpm)
    expect(bpm).toBe(120)
    expect(events.map((e) => e.midi)).toEqual([58, 60, 62, 63, 65, 67, 69, 70])
    expect(events.map((e) => e.len)).toEqual(Array(8).fill(24))
    expect(Music.detectKey(events)).toBe(-2)
  })

  it('finds nothing in silence', () => {
    expect(Engine.transcribe(new Float32Array(Engine.SR)).notes).toEqual([])
  })
})

describe('drawing', () => {
  const tune = line([62, 24], [64, 12], [66, 12], [74, 8], [76, 8], [78, 8], [60, 12], [null, 12], [67, 144], [69, 6], [71, 6])

  it('places every note with real numbers', () => {
    const markup = render(tune, SETTINGS)
    expect(markup).not.toMatch(/NaN|undefined/)
    tune.forEach((_, i) => expect(markup).toContain(`data-i="${i}"`))
    expect(markup.match(/<g/g)!.length).toBe(markup.match(/<\/g>/g)!.length)
  })

  it('puts the lines of music below each other', () => {
    const { systems, height } = layoutScore([...Array(40)].flatMap((_, i) => line([60 + (i % 12), 24]).map((e) => ({ ...e, pos: i * 24 }))), SETTINGS)
    expect(systems.length).toBeGreaterThan(1)
    systems.slice(1).forEach((s, i) => expect(s.top).toBe(systems[i].bottom))
    expect(height).toBeGreaterThanOrEqual(systems[systems.length - 1].bottom)
  })

  it('puts the same note on another line in each clef', () => {
    const middleC = line([60, 96])
    const heads = (['treble', 'alto', 'bass'] as const).map((clef) => render(middleC, { ...SETTINGS, fifths: -3, clef }))
    expect(new Set(heads).size).toBe(3)
    heads.forEach((markup) => expect(markup).not.toMatch(/NaN|undefined/))
  })

  it('draws an empty score', () => {
    expect(render([], SETTINGS)).toContain('<svg')
  })

  it('breaks pages between lines of music', () => {
    const systems = [...Array(7)].map((_, i) => ({ top: i * 100, bottom: (i + 1) * 100, markup: '' }))
    expect(paginate(systems, 250, 300).map((p) => p.length)).toEqual([2, 3, 2])
    expect(paginate([{ top: 0, bottom: 900, markup: '' }], 250, 300)).toHaveLength(1)
  })
})

describe('MusicXML', () => {
  it('closes triplets and is well formed', () => {
    const xml = Music.toMusicXML(line([62, 8], [64, 8], [66, 8], [67, 72]), { instrument: CONCERT, title: 'A & B', bpm: 90 })
    const doc = new DOMParser().parseFromString(xml, 'application/xml')
    expect(doc.querySelector('parsererror')).toBeNull()
    expect([...doc.querySelectorAll('tuplet')].map((t) => t.getAttribute('type'))).toEqual(['start', 'stop'])
    expect(doc.querySelector('work-title')!.textContent).toBe('A & B')
  })
})

describe('editing', () => {
  const tune = line([60, 24], [62, 24], [64, 24])

  it('moves a note, and stops at the end of a keyboard', () => {
    expect(editScore(tune, 1, 'up')[1].midi).toBe(63)
    expect(editScore(line([21, 24]), 0, 'down')[0].midi).toBe(21)
  })

  it('makes a note longer by taking time from the next one', () => {
    const longer = editScore(tune, 0, 'longer')
    expect(longer.map((e) => [e.pos, e.len])).toEqual([[0, 36], [36, 12], [48, 24]])
    expect(editScore(longer, 0, 'longer').map((e) => [e.pos, e.len])).toEqual([[0, 48], [48, 24]])
  })

  it('leaves a rest where a note was deleted', () => {
    expect(editScore(tune, 1, 'delete').map((e) => e.pos)).toEqual([0, 48])
  })

  it('makes room for an added note', () => {
    expect(editScore(tune, 0, 'add').map((e) => e.pos)).toEqual([0, 24, 48, 72])
  })

  it('does not change the score it was given', () => {
    const before = structuredClone(tune)
    editScore(tune, 0, 'longer')
    expect(tune).toEqual(before)
  })
})
