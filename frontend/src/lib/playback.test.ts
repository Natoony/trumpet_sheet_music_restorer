import { existsSync } from 'node:fs'
import { expect, it } from 'vitest'
import { INSTRUMENTS, sounds } from './instruments'
import { readMusicXml } from './musicxml'
import { nearest, samplesOf } from './sounds'

const note = (step: string, duration: number, more = '') =>
  `<note><pitch><step>${step}</step><octave>4</octave></pitch><duration>${duration}</duration>${more}</note>`
const repeat = (direction: string) => `<barline><repeat direction="${direction}"/></barline>`
const ending = (type: string, number: number, more = '') => `<barline><ending type="${type}" number="${number}"/>${more}</barline>`
const score = (...bars: string[]) =>
  readMusicXml(`<score-partwise><part id="P1">${bars.map((bar, i) => `<measure number="${i + 1}">${bar}</measure>`).join('')}</part></score-partwise>`)
const order = (...bars: string[]) => score(...bars).bars.join('')

it('has a sound near every note of every instrument', () => {
  for (const instrument of INSTRUMENTS) {
    expect(existsSync(`src/assets/samples/${instrument.program}.flac`), instrument.name).toBe(true)
    for (const written of instrument.range) {
      const midi = written + sounds(instrument)
      expect(Math.abs(nearest(samplesOf(instrument.program), midi)[0] - midi), `${instrument.name} ${midi}`).toBeLessThan(11) // the double bass recordings stop at A3
    }
  }
})

it('reads pitch, time, ties, rests, dots, loudness and tempo', () => {
  const { events, bars, bpm } = score(
    `<attributes><divisions>2</divisions></attributes>
     <direction><direction-type><metronome><beat-unit>half</beat-unit><per-minute>60</per-minute></metronome></direction-type></direction>
     <direction><direction-type><dynamics><p/></dynamics></direction-type></direction>
     <note><pitch><step>B</step><alter>-1</alter><octave>3</octave></pitch><duration>2</duration><notations><articulations><staccato/></articulations></notations></note>
     <note><rest/><duration>2</duration></note>${note('C', 4, '<tie type="start"/>')}`,
    note('C', 2, '<tie type="stop"/>') + note('D', 2),
  )
  expect(bpm).toBe(120)
  expect(events.map(({ midi, pos, len, staccato, dyn }) => [midi, pos, len, staccato, dyn])).toEqual([
    [58, 0, 24, true, 'p'],
    [60, 48, 72, false, 'p'],
    [62, 120, 24, false, 'p'],
  ])
  expect(bars).toEqual(['1', '1', '2'])
})

it('gives grace notes a little of the next note', () => {
  const grace = '<note><grace/><pitch><step>D</step><octave>4</octave></pitch></note>'
  expect(score(grace + note('C', 1)).events.map(({ midi, pos, len }) => [midi, pos, len])).toEqual([[62, 0, 3], [60, 3, 21]])
})

it('follows repeats and endings', () => {
  const n = note('C', 4)
  expect(order(n, repeat('forward') + n, n + repeat('backward'), n)).toBe('123234')
  expect(order(n, n + repeat('backward'), n, n + repeat('backward'))).toBe('12123434')
  const first = ending('start', 1) + n + ending('stop', 1, '<repeat direction="backward"/>')
  const second = ending('start', 2) + n + ending('stop', 2)
  expect(order(n, first, second, n)).toBe('12134')
  expect(order(n, first, second, n, n + repeat('backward'))).toBe('121345' + '45')
  expect(order(n, first, n)).toBe('1213') // the second ending was not read
  expect(order(n, ending('start', 1) + n, second, n)).toBe('1234') // the repeat sign was not read
})
