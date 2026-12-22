// Run with: node scripts/write-lesson-list.ts  (npm runs it before dev and build)
import { writeFileSync } from 'node:fs'
import { buildLessonList } from './lessonList.ts'

const { lessons, warnings } = buildLessonList('public/lessons')
for (const w of warnings) console.warn(`warning: ${w}`)
writeFileSync('public/lesson-list.json', JSON.stringify(lessons, null, 2) + '\n')
console.log(`wrote public/lesson-list.json (${lessons.length} lesson${lessons.length === 1 ? '' : 's'})`)
