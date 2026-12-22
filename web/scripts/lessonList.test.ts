import { mkdtempSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { expect, test } from 'vitest'
import { buildLessonList } from './lessonList.ts'

function folderWith(files: Record<string, string>) {
  const dir = mkdtempSync(join(tmpdir(), 'lessons-'))
  for (const [name, body] of Object.entries(files)) writeFileSync(join(dir, name), body)
  return dir
}

const lesson = (id: string, title: string) =>
  JSON.stringify({ id, title, subject: 'DSA', sources: [], ideas: [{}, {}] })

test('lists each lesson, sorted by title', () => {
  const dir = folderWith({ 'b.json': lesson('b', 'Sorting'), 'a.json': lesson('a', 'Arrays'), 'notes.txt': 'x' })
  expect(buildLessonList(dir)).toEqual({
    lessons: [
      { id: 'a', title: 'Arrays', subject: 'DSA', ideaCount: 2 },
      { id: 'b', title: 'Sorting', subject: 'DSA', ideaCount: 2 },
    ],
    warnings: [],
  })
})

test('leaves out broken files and mismatched names, with a warning', () => {
  const dir = folderWith({ 'broken.json': '{', 'x.json': lesson('y', 'Wrong name') })
  const { lessons, warnings } = buildLessonList(dir)
  expect(lessons).toEqual([])
  expect(warnings).toHaveLength(2)
})

test('the real lessons folder', () => {
  const { lessons, warnings } = buildLessonList('public/lessons')
  expect(warnings).toEqual([])
  expect(lessons.map((l) => l.id)).toContain('binary-search')
})
