import Ajv2020 from 'ajv/dist/2020'
import schema from '../../lesson.schema.json'
import type { Lesson } from './lesson'

export type LoadResult = { ok: true; lesson: Lesson } | { ok: false; message: string }

const ajv = new Ajv2020({ allErrors: true })
const checkSchema = ajv.compile(schema)

const ID_PATTERN = /^[a-z0-9]+(-[a-z0-9]+)*$/

// Check data that has already been parsed from JSON.
export function checkLesson(data: unknown): LoadResult {
  if (checkSchema(data)) return { ok: true, lesson: data as Lesson }
  const problems = (checkSchema.errors ?? [])
    .slice(0, 3)
    .map((e) => `${e.instancePath || '(top level)'} ${e.message}`)
  return {
    ok: false,
    message: `This lesson file is not in the right format: ${problems.join('; ')}.`,
  }
}

// Fetch lessons/<id>.json from the site and check it.
export async function loadLesson(id: string, fetchFn: typeof fetch = fetch): Promise<LoadResult> {
  if (!ID_PATTERN.test(id)) {
    return { ok: false, message: `"${id}" is not a valid lesson name.` }
  }

  let response: Response
  try {
    response = await fetchFn(`${import.meta.env.BASE_URL}lessons/${id}.json`)
  } catch {
    return { ok: false, message: 'The lesson could not be downloaded. Check your connection and try again.' }
  }

  // The dev server answers a missing file with the home page (HTML), not a 404.
  const type = response.headers.get('content-type') ?? ''
  if (!response.ok || type.includes('text/html')) {
    return { ok: false, message: `There is no lesson called "${id}".` }
  }

  let data: unknown
  try {
    data = await response.json()
  } catch {
    return { ok: false, message: 'This lesson file is broken: it is not valid JSON.' }
  }
  return checkLesson(data)
}
