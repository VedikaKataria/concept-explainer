import { useEffect, useState } from 'react'
import Home from './Home'
import LessonPlayer from './LessonPlayer'
import { loadLesson, type LoadResult } from './loadLesson'

// The lesson to show comes from the address, e.g. ?lesson=binary-search
function lessonIdFromAddress(): string | null {
  return new URLSearchParams(window.location.search).get('lesson')
}

export default function App() {
  const lessonId = lessonIdFromAddress()
  const [result, setResult] = useState<LoadResult | null>(null)

  useEffect(() => {
    if (!lessonId) return
    let cancelled = false
    loadLesson(lessonId).then((r) => {
      if (!cancelled) setResult(r)
    })
    return () => {
      cancelled = true
    }
  }, [lessonId])

  let body
  if (!lessonId) body = <Home />
  else if (!result) body = <p className="status">Loading the lesson…</p>
  else if (!result.ok)
    body = (
      <div className="error" role="alert">
        <h1>This lesson cannot be shown</h1>
        <p>{result.message}</p>
        <p>
          <a href={import.meta.env.BASE_URL}>See all lessons</a>
        </p>
      </div>
    )
  else body = <LessonPlayer lesson={result.lesson} />

  return (
    <>
      <header className="site-header">
        <a className="site-title" href={import.meta.env.BASE_URL}>
          Concept Explainer
        </a>
        <span className="site-tagline">Interactive lessons from lectures</span>
      </header>
      <main className="page">{body}</main>
    </>
  )
}
