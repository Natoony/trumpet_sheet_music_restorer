import { describe, expect, it } from 'vitest'
import { Engine } from './engine.js'

/** A plucked or blown tone per pitch. `ring` is how many seconds each one sounds into the next. */
function play(pitches: number[], seconds: number, overtones: number[], ring = 0) {
  const samples = new Float32Array(Math.round((pitches.length * seconds + ring) * Engine.SR))
  pitches.forEach((midi, n) => {
    const hz = 440 * 2 ** ((midi - 69) / 12)
    const from = Math.round(n * seconds * Engine.SR)
    const length = Math.round((seconds + ring) * Engine.SR)
    for (let i = 0; i < length; i++) {
      const t = i / Engine.SR
      const loud = Math.min(t / 0.02, 1, Math.max(seconds + ring - 0.04 - t, 0) / 0.02)
      overtones.forEach((a, k) => {
        if (hz * (k + 1) < Engine.SR / 2) samples[from + i] += 0.2 * loud * a * Math.sin(2 * Math.PI * hz * (k + 1) * t)
      })
    }
  })
  return samples
}

const heard = (samples: Float32Array) => Engine.transcribe(samples).notes.map((n) => n.midi)

describe('hearing every instrument', () => {
  it.each([
    ['tuba and double bass', [28, 31, 35, 40, 38, 33, 29], [0.4, 1, 0.7, 0.4, 0.2]],
    ['cello and bassoon', [36, 40, 43, 48, 45, 41, 38], [1, 0.8, 0.5, 0.3]],
    ['trumpet', [58, 62, 65, 70, 67, 63, 60], [1, 0.7, 0.5, 0.3]],
    ['flute', [84, 88, 91, 96, 93, 89, 86], [1, 0.3, 0.1]],
    ['piccolo', [98, 101, 103, 107, 105, 100, 99], [1, 0.1]],
  ])('%s', (_, pitches, overtones) => {
    expect(heard(play(pitches, 0.4, overtones))).toEqual(pitches)
  })

  it('does not write a low note when one note rings into the next', () => {
    // A fifth sounds together for a moment, and repeats an octave below its lower note.
    expect(heard(play([79, 86, 79], 0.6, [1, 0.3], 0.2))).toEqual([79, 86, 79])
  })
})
