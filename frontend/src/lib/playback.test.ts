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
/** The bars in the order they are heard, told by their C. */
const order = (...bars: string[]) => {
  const tune = score(...bars)
  return tune.bars.filter((_, i) => tune.events[i].midi === 60).join('')
}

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

const sign = (inside: string) => `<direction><direction-type>${inside}</direction-type></direction>`
const words = (text: string) => sign(`<words>${text}</words>`)
const double = '<barline location="right"><bar-style>light-light</bar-style></barline>'
const n = note('C', 2) + note('D', 2)
const at = (text: string) => note('C', 2) + words(text) + note('D', 2) // over the last note of a bar

it('goes back for D.C. and D.S. and stops at Fine', () => {
  expect(order(n, at('Fine'), at('D.C. al Fine'))).toBe('12312')
  expect(order(n, sign('<segno/>') + n, at('Fine'), at('D.S. al Fine'))).toBe('1234' + '23')
  expect(order(n, n, at('Da Capo'))).toBe('123123')
  expect(order(n, n, at('D.C. al Fine'), n)).toBe('1234') // the Fine was not read
  expect(order(n, n, at('D.S.'), n)).toBe('1234') // the segno was not read
})

it('goes to the coda the second time', () => {
  expect(order(n, sign('<segno/>') + n, at('To Coda'), n, at('D.S. al Coda'), sign('<coda/>') + n, n)).toBe('12345' + '23' + '67')
  expect(order(n, note('C', 2) + sign('<coda/>') + note('D', 2), at('D.C. al Coda'), words('CODA') + n)).toBe('123' + '12' + '4')
  expect(order(n, n, at('D.C. al Coda'), sign('<coda/>') + n)).toBe('1234') // the way out was not read
})

it('never leaves out bars because a sign was misread', () => {
  expect(order(n, at('Fine'), at('D.C. al Fine'), n, n)).toBe('12345')
  expect(order(n, at('To Coda'), at('D.C. al Coda'), n, sign('<coda/>') + n)).toBe('12345')
  expect(order(n, at('D.C. al Fine'), at('Fine'), at('D.S. al Coda'), sign('<coda/>') + n)).toBe('12345')
})

it('plays repeats once, with their last ending, after going back', () => {
  const first = ending('start', 1) + n + ending('stop', 1, '<repeat direction="backward"/>')
  const second = ending('start', 2) + n + ending('stop', 2)
  expect(order(n, first, second, at('Fine'), at('D.C. al Fine'))).toBe('12' + '1345' + '134')
  expect(order(n, n + repeat('backward'), at('Fine') + repeat('backward'), at('D.C. al Fine'))).toBe('1212' + '33' + '4' + '123')
})

it('takes a sign over the start of the next bar for the end of the bar before', () => {
  expect(order(n, n, words('To Coda') + n, at('D.C. al Coda'), sign('<coda/>') + n)).toBe('1234' + '12' + '5')
  expect(order(n, note('C', 4) + double, words('Fine') + note('C', 4), at('D.C. al Fine'))).toBe('1234' + '12')
  expect(order(n, words('Fine') + n + double, at('D.C. al Fine'))).toBe('123' + '12')
})

it('changes tempo where the page does', () => {
  const tempo = (bpm: number) => `<direction><direction-type><metronome><beat-unit>quarter</beat-unit><per-minute>${bpm}</per-minute></metronome></direction-type><sound tempo="${bpm}"/></direction>`
  const four = note('C', 4)
  const { events, bpm } = score(tempo(120) + four, tempo(60) + four, words('Tempo I') + four, at('D.C.'))
  expect(bpm).toBe(120)
  // Times count in quarter notes of the first tempo, so the slow bar is twice as long.
  expect(events.map(({ pos, len }) => [pos / 24, len / 24])).toEqual([[0, 4], [4, 8], [12, 4], [16, 2], [18, 2], [20, 4], [24, 8], [32, 4], [36, 2], [38, 2]])
  expect(score(four, tempo(100) + four).events[1].pos).toBe(96)
  const held = score(tempo(120) + note('C', 2) + tempo(60) + note('C', 2, '<tie type="stop"/>')).events
  expect(held.map(({ len }) => len / 24)).toEqual([6])
})

it('keeps time through long rests, sextuplets and new time signatures', () => {
  const rest = '<note><rest measure="yes"/><duration>12</duration></note>'
  const six = note('C', 2, '<time-modification><actual-notes>6</actual-notes><normal-notes>4</normal-notes></time-modification>').repeat(6)
  const { events, bars } = score(
    `<attributes><divisions>12</divisions><time><beats>4</beats><beat-type>4</beat-type></time></attributes>${six}${note('D', 36)}`,
    '<attributes><measure-style><multiple-rest>3</multiple-rest></measure-style><time><beats>2</beats><beat-type>8</beat-type></time></attributes>' + rest,
    rest,
    rest,
    `<attributes><time><beats>6</beats><beat-type>8</beat-type></time></attributes>${note('E', 6).repeat(6)}`,
    `<attributes><time><beats>3</beats><beat-type>4</beat-type></time></attributes>${note('F', 36)}`,
  )
  expect(events.map(({ pos }) => pos)).toEqual([0, 4, 8, 12, 16, 20, 24, 168, 180, 192, 204, 216, 228, 240])
  expect(bars.slice(6, 8)).toEqual(['1', '5'])
})
