import { expect, test } from 'vitest'
import lessonJson from '../public/lessons/binary-search.json'
import { checkLesson, loadLesson } from './loadLesson'

function fakeFetch(body: string, status = 200, type = 'application/json'): typeof fetch {
  return async () => new Response(body, { status, headers: { 'content-type': type } })
}

test('the hand-written lesson passes', async () => {
  const result = await loadLesson('binary-search', fakeFetch(JSON.stringify(lessonJson)))
  expect(result.ok).toBe(true)
})

test('a missing lesson (404)', async () => {
  const result = await loadLesson('nope', fakeFetch('Not found', 404, 'text/plain'))
  expect(result).toEqual({ ok: false, message: 'There is no lesson called "nope".' })
})

test('a missing lesson on the dev server (HTML instead of JSON)', async () => {
  const result = await loadLesson('nope', fakeFetch('<!doctype html>', 200, 'text/html'))
  expect(result).toEqual({ ok: false, message: 'There is no lesson called "nope".' })
})

test('a broken JSON file', async () => {
  const result = await loadLesson('broken', fakeFetch('{ oops'))
  expect(result).toEqual({ ok: false, message: 'This lesson file is broken: it is not valid JSON.' })
})

test('no connection', async () => {
  const result = await loadLesson('binary-search', async () => {
    throw new TypeError('offline')
  })
  expect(result.ok).toBe(false)
})

test('a lesson name with odd characters is refused before fetching', async () => {
  let fetched = false
  const result = await loadLesson('../secret', async () => {
    fetched = true
    return new Response('{}')
  })
  expect(result.ok).toBe(false)
  expect(fetched).toBe(false)
})

test('a lesson in the wrong shape names the problem', () => {
  const bad = structuredClone(lessonJson) as Record<string, unknown>
  delete bad.title
  const result = checkLesson(bad)
  expect(result.ok).toBe(false)
  if (!result.ok) expect(result.message).toContain("must have required property 'title'")
})
