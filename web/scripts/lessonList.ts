// A static site cannot list the files in a folder, so before each build we
// write public/lesson-list.json: one short entry per lesson file.

import { readdirSync, readFileSync } from 'node:fs'
import { join } from 'node:path'

export type LessonSummary = {
  id: string
  title: string
  subject: string
  ideaCount: number
}

export function buildLessonList(lessonsDir: string): { lessons: LessonSummary[]; warnings: string[] } {
  const lessons: LessonSummary[] = []
  const warnings: string[] = []

  const files = readdirSync(lessonsDir).filter((f) => f.endsWith('.json')).sort()
  for (const file of files) {
    const fileId = file.slice(0, -'.json'.length)
    let lesson
    try {
      lesson = JSON.parse(readFileSync(join(lessonsDir, file), 'utf-8'))
    } catch {
      warnings.push(`${file}: not valid JSON, left out`)
      continue
    }
    if (lesson.id !== fileId) {
      // The player finds a lesson by its file name, so they must match.
      warnings.push(`${file}: its id is "${lesson.id}" but the file is named "${fileId}", left out`)
      continue
    }
    lessons.push({
      id: lesson.id,
      title: String(lesson.title),
      subject: String(lesson.subject),
      ideaCount: Array.isArray(lesson.ideas) ? lesson.ideas.length : 0,
    })
  }

  lessons.sort((a, b) => a.title.localeCompare(b.title))
  return { lessons, warnings }
}
