import { expect, test } from 'vitest'
import { loadProgress, saveProgress } from './progress'

function memoryStore() {
  const data = new Map<string, string>()
  return {
    getItem: (k: string) => data.get(k) ?? null,
    setItem: (k: string, v: string) => void data.set(k, v),
  }
}

const blockedStore = {
  getItem: () => {
    throw new Error('SecurityError')
  },
  setItem: () => {
    throw new Error('SecurityError')
  },
}

test('saves and loads per lesson', () => {
  const store = memoryStore()
  saveProgress('lesson-a', ['one', 'two'], store)
  expect(loadProgress('lesson-a', store)).toEqual(['one', 'two'])
  expect(loadProgress('lesson-b', store)).toEqual([])
})

test('nothing saved yet', () => {
  expect(loadProgress('lesson-a', memoryStore())).toEqual([])
})

test('blocked storage: no crash, no progress', () => {
  expect(() => saveProgress('lesson-a', ['one'], blockedStore)).not.toThrow()
  expect(loadProgress('lesson-a', blockedStore)).toEqual([])
})

test('no storage at all', () => {
  expect(() => saveProgress('lesson-a', ['one'], null)).not.toThrow()
  expect(loadProgress('lesson-a', null)).toEqual([])
})

test('garbage in storage is ignored', () => {
  const store = memoryStore()
  store.setItem('concept-explainer:progress:lesson-a', '{not json')
  expect(loadProgress('lesson-a', store)).toEqual([])
  store.setItem('concept-explainer:progress:lesson-a', '{"a":1}')
  expect(loadProgress('lesson-a', store)).toEqual([])
})
