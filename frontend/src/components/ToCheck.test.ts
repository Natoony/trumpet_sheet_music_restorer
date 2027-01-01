import { expect, test } from 'vitest'
import { barList } from './ToCheck'

test('the bars to check are all named', () => {
  expect(barList([12])).toBe('Bar 12')
  expect(barList([0])).toBe('The pickup')
  expect(barList(['0', '2', '55'])).toBe('The pickup and bars 2, 55')
  expect(barList([0, 3])).toBe('The pickup and bar 3')
  expect(barList([1, 2, 3, 4, 5, 6, 7, 8, 9, 10])).toBe('Bars 1, 2, 3, 4, 5, 6, 7, 8, 9, 10')
})
