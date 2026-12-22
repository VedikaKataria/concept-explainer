import { useEffect, useState } from 'react'

type LessonSummary = { id: string; title: string; subject: string; ideaCount: number }

type State = { status: 'loading' } | { status: 'error' } | { status: 'ready'; lessons: LessonSummary[] }

// Lists the lessons in public/lesson-list.json (written before each build).
export default function Home() {
  const [state, setState] = useState<State>({ status: 'loading' })

  useEffect(() => {
    let cancelled = false
    fetch(`${import.meta.env.BASE_URL}lesson-list.json`)
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(String(r.status)))))
      .then((lessons: LessonSummary[]) => {
        if (!cancelled) setState({ status: 'ready', lessons: Array.isArray(lessons) ? lessons : [] })
      })
      .catch(() => {
        if (!cancelled) setState({ status: 'error' })
      })
    return () => {
      cancelled = true
    }
  }, [])

  if (state.status === 'loading') return <p className="status">Loading lessons…</p>
  if (state.status === 'error')
    return (
      <p className="error" role="alert">
        The list of lessons could not be loaded. Check your connection and reload the page.
      </p>
    )
  if (state.lessons.length === 0) return <p className="empty">No lessons yet</p>

  return (
    <section>
      <h1 className="home-title">Lessons</h1>
      <ul className="lesson-list">
        {state.lessons.map((l) => (
          <li key={l.id}>
            <a href={`${import.meta.env.BASE_URL}?lesson=${l.id}`}>
              <span className="lesson-list-title">{l.title}</span>
              <span className="lesson-list-meta">
                {l.subject} · {l.ideaCount} {l.ideaCount === 1 ? 'idea' : 'ideas'}
              </span>
            </a>
          </li>
        ))}
      </ul>
    </section>
  )
}
