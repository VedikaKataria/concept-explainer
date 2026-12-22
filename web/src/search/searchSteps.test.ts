import { describe, expect, test } from 'vitest'
import { describeStep, searchSteps } from './searchSteps'

const sixteen = [3, 7, 11, 15, 19, 23, 27, 31, 35, 39, 43, 47, 51, 55, 59, 63]
const checked = (steps: { checked: number }[]) => steps.map((s) => s.checked)

describe('linear search', () => {
  test('found first', () => {
    expect(searchSteps([4, 8, 1], 4, 'linear')).toEqual([{ checked: 0, low: 0, high: 0, result: 'found' }])
  })

  test('found last', () => {
    const steps = searchSteps([4, 8, 1], 1, 'linear')
    expect(checked(steps)).toEqual([0, 1, 2])
    expect(steps.at(-1)!.result).toBe('found')
  })

  test('found in the middle', () => {
    const steps = searchSteps([4, 8, 1], 8, 'linear')
    expect(steps).toEqual([
      { checked: 0, low: 1, high: 2, result: 'not-it' },
      { checked: 1, low: 1, high: 1, result: 'found' },
    ])
  })

  test('not found: every box checked, nothing left', () => {
    const steps = searchSteps([4, 8, 1], 5, 'linear')
    expect(checked(steps)).toEqual([0, 1, 2])
    expect(steps.every((s) => s.result === 'not-it')).toBe(true)
    const last = steps.at(-1)!
    expect(last.high < last.low).toBe(true)
  })

  test('one value', () => {
    expect(searchSteps([9], 9, 'linear')).toEqual([{ checked: 0, low: 0, high: 0, result: 'found' }])
    expect(searchSteps([9], 2, 'linear')).toEqual([{ checked: 0, low: 1, high: 0, result: 'not-it' }])
  })

  test('empty list: no checks', () => {
    expect(searchSteps([], 3, 'linear')).toEqual([])
  })

  test('repeated values: stops at the first match', () => {
    expect(checked(searchSteps([5, 2, 2, 2], 2, 'linear'))).toEqual([0, 1])
  })

  test('16 values, last one: 16 checks', () => {
    expect(searchSteps(sixteen, 63, 'linear')).toHaveLength(16)
  })
})

describe('binary search (middle rounded down)', () => {
  test('found first', () => {
    // 0..15 -> 7, 0..6 -> 3, 0..2 -> 1, 0..0 -> 0
    const steps = searchSteps(sixteen, 3, 'binary')
    expect(checked(steps)).toEqual([7, 3, 1, 0])
    expect(steps.at(-1)!.result).toBe('found')
  })

  test('found last: 5 checks out of 16', () => {
    const steps = searchSteps(sixteen, 63, 'binary')
    expect(checked(steps)).toEqual([7, 11, 13, 14, 15])
    expect(steps.slice(0, 4).every((s) => s.result === 'go-right')).toBe(true)
    expect(steps[4].result).toBe('found')
  })

  test('found in the middle: 1 check', () => {
    expect(searchSteps(sixteen, 31, 'binary')).toEqual([{ checked: 7, low: 7, high: 7, result: 'found' }])
  })

  test('the possible part shrinks each step', () => {
    const steps = searchSteps(sixteen, 3, 'binary')
    expect(steps.slice(0, 3).map((s) => [s.low, s.high])).toEqual([[0, 6], [0, 2], [0, 0]])
    expect(steps[0].result).toBe('go-left')
  })

  test('not found: ends with nothing left', () => {
    const steps = searchSteps(sixteen, 20, 'binary')
    const last = steps.at(-1)!
    expect(last.result).not.toBe('found')
    expect(last.high < last.low).toBe(true)
    expect(steps.length).toBeLessThanOrEqual(5)
  })

  test('one value', () => {
    expect(searchSteps([9], 9, 'binary')).toEqual([{ checked: 0, low: 0, high: 0, result: 'found' }])
    expect(searchSteps([9], 10, 'binary')).toEqual([{ checked: 0, low: 1, high: 0, result: 'go-right' }])
  })

  test('empty list: no checks', () => {
    expect(searchSteps([], 3, 'binary')).toEqual([])
  })

  test('repeated values: finds one of them', () => {
    const values = [1, 4, 4, 4, 4, 9]
    const steps = searchSteps(values, 4, 'binary')
    expect(steps).toHaveLength(1)
    expect(values[steps[0].checked]).toBe(4)
  })

  test('unsorted list can miss a value that is there', () => {
    // The lesson's "why sorted" example: 40 is at position 4 but is ruled out.
    const steps = searchSteps([12, 3, 25, 7, 40, 18, 9, 31], 40, 'binary')
    expect(checked(steps)).toEqual([3, 5, 6, 7])
    expect(steps.some((s) => s.result === 'found')).toBe(false)
  })
})

describe('describeStep', () => {
  test('before the first check', () => {
    expect(describeStep([], -1, [1, 2], 2)).toBe('Looking for 2. Press Next to make the first check.')
  })

  test('empty list', () => {
    expect(describeStep([], -1, [], 2)).toBe('The list is empty, so 2 cannot be in it.')
  })

  test('found', () => {
    const steps = searchSteps(sixteen, 63, 'binary')
    expect(describeStep(steps, 4, sixteen, 63)).toBe('Checked position 15: it holds 63. Found after 5 checks.')
  })

  test('halving to the right', () => {
    const steps = searchSteps(sixteen, 63, 'binary')
    expect(describeStep(steps, 0, sixteen, 63)).toBe(
      'Checked the middle, position 7: 31 is smaller than 63, so 63 can only be to the right.',
    )
  })

  test('not found at the end', () => {
    const steps = searchSteps([4, 8], 5, 'linear')
    expect(describeStep(steps, 1, [4, 8], 5)).toBe(
      'Checked position 1: 8 is not 5. Nothing is left to check, so 5 is not in the list.',
    )
  })
})
