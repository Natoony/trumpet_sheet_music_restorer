import { describe, expect, it } from 'vitest'
import { findInstruments } from '../components/InstrumentPicker'
import { arrange, instrumentOf, moveKey, noteName, outOfRange } from './instruments'
import * as Music from './scribe/score.js'
import type { ScoreEvent } from './scribe/types'

const play = (...pitches: number[]): ScoreEvent[] =>
  pitches.map((midi, i) => ({ midi, pos: i * 24, len: 24, staccato: false, slur: false, dyn: '' }))

const shown = (id: string, events: ScoreEvent[], fifths: number) => {
  const part = arrange(events, fifths, instrumentOf(id)!)
  return [part.events.map((e) => noteName(e.midi, part.fifths)).join(' '), part.fifths, part.clef]
}

// Worked out by hand: concert F, A, B flat and C in F major. The server tests use the same tune.
describe('writing a tune for an instrument', () => {
  const tune = play(65, 69, 70, 72)
  it.each([
    ['concert', 'F4 A4 B♭4 C5', -1, 'treble'],
    ['trumpet', 'G4 B4 C5 D5', 1, 'treble'],
    ['clarinet', 'G4 B4 C5 D5', 1, 'treble'],
    ['alto-sax', 'D5 F♯5 G5 A5', 2, 'treble'],
    ['tenor-sax', 'G5 B5 C6 D6', 1, 'treble'],
    ['baritone-sax', 'D6 F♯6 G6 A6', 2, 'treble'],
    ['horn', 'C5 E5 F5 G5', 0, 'treble'],
    ['flute', 'F4 A4 B♭4 C5', -1, 'treble'],
    ['viola', 'F4 A4 B♭4 C5', -1, 'alto'],
    ['cello', 'F4 A4 B♭4 C5', -1, 'treble'],
    ['tuba', 'F4 A4 B♭4 C5', -1, 'bass'],
    ['guitar', 'F5 A5 B♭5 C6', -1, 'treble'],
  ])('%s', (id, notes, fifths, clef) => {
    expect(shown(id, tune, -1)).toEqual([notes, fifths, clef])
  })

  it('shows a low tune in bass clef', () => {
    expect(shown('concert', play(40, 43, 45), 0)).toEqual(['E2 G2 A2', 0, 'bass'])
  })
})

it('keeps keys readable', () => {
  expect(moveKey(5, 2)).toBe(-5) // B major would be C sharp major
  expect(moveKey(0, 12)).toBe(0)
  for (let key = -5; key <= 6; key++) for (let up = -26; up <= 26; up++) expect(Math.abs(moveKey(key, up))).toBeLessThanOrEqual(6)
})

it('finds notes an instrument does not reach', () => {
  expect(outOfRange(play(60, 60, 60, 60, 40), 0, instrumentOf('flute')!, 4, 4)).toEqual([{ bar: '2', note: 'E2' }])
})

it('searches by any word, with or without the flat sign', () => {
  const ids = (search: string) => findInstruments(search).map((i) => i.id)
  expect(ids('sax alto')).toEqual(['alto-sax'])
  expect(ids('Bb trumpet')).toContain('trumpet')
  expect(ids('french')).toEqual(['horn'])
  expect(ids('kazoo')).toEqual([])
})

it('writes the transposition into MusicXML, and MIDI at concert pitch', () => {
  const tune = play(58)
  const instrument = instrumentOf('tenor-sax')!
  const part = arrange(tune, -2, instrument)
  const xml = Music.toMusicXML(part.events, { instrument, fifths: part.fifths, clef: part.clef })
  expect(xml).toContain('<transpose><diatonic>-1</diatonic><chromatic>-2</chromatic><octave-change>-1</octave-change></transpose>')
  expect(xml).toContain('<step>C</step><octave>5</octave>')
  expect(xml).toContain('<part-name>Tenor saxophone</part-name>')
  expect([...Music.toMidi(tune, 120)]).toContain(58)
})
