import { useRef, useState, type KeyboardEvent } from 'react'
import type { Graphic, Lesson } from './lesson'
import { loadProgress, saveProgress } from './progress'
import Question from './Question'
import ArraySearch from './search/ArraySearch'
import SourceButton from './SourceButton'

export default function LessonPlayer({ lesson }: { lesson: Lesson }) {
  const [openIndex, setOpenIndex] = useState(0)
  // Ids of the ideas answered correctly, remembered between visits.
  const [understood, setUnderstood] = useState<string[]>(() => loadProgress(lesson.id))
  const listRef = useRef<HTMLOListElement>(null)
  const idea = lesson.ideas[openIndex]
  const last = lesson.ideas.length - 1

  function markUnderstood(ideaId: string) {
    if (understood.includes(ideaId)) return
    const next = [...understood, ideaId]
    setUnderstood(next)
    saveProgress(lesson.id, next)
  }

  const understoodCount = lesson.ideas.filter((it) => understood.includes(it.id)).length

  // Up/Down (and Home/End) move through the side list, like a menu.
  function onListKey(e: KeyboardEvent<HTMLButtonElement>, i: number) {
    let next = i
    if (e.key === 'ArrowDown') next = Math.min(i + 1, last)
    else if (e.key === 'ArrowUp') next = Math.max(i - 1, 0)
    else if (e.key === 'Home') next = 0
    else if (e.key === 'End') next = last
    else return
    e.preventDefault()
    setOpenIndex(next)
    listRef.current?.querySelectorAll('button')[next]?.focus()
  }

  return (
    <div className="lesson">
      <div className="lesson-heading">
        <h1>{lesson.title}</h1>
        <p className="subject">{lesson.subject}</p>
        <p className="progress">
          {understoodCount} of {lesson.ideas.length} ideas understood
        </p>
      </div>

      <div className="player">
        <nav className="idea-nav" aria-label="Ideas in this lesson">
          <ol ref={listRef}>
            {lesson.ideas.map((it, i) => (
              <li key={it.id}>
                <button
                  type="button"
                  aria-current={i === openIndex ? 'step' : undefined}
                  onClick={() => setOpenIndex(i)}
                  onKeyDown={(e) => onListKey(e, i)}
                >
                  <span className="idea-number">{i + 1}</span> {it.title}
                  {understood.includes(it.id) && (
                    <span className="tick">
                      {' '}✓<span className="visually-hidden"> understood</span>
                    </span>
                  )}
                </button>
              </li>
            ))}
          </ol>
        </nav>

        <article className="idea" key={idea.id}>
          <h2>{idea.title}</h2>
          <p className="explanation">{idea.explanation}</p>
          <SourceButton sourceRefs={idea.sourceRefs} sources={lesson.sources} />
          <GraphicView graphic={idea.graphic} />
          <Question
            question={idea.question}
            understood={understood.includes(idea.id)}
            onCorrect={() => markUnderstood(idea.id)}
          />

          <div className="idea-steps">
            <button type="button" onClick={() => setOpenIndex(openIndex - 1)} disabled={openIndex === 0}>
              ← Previous idea
            </button>
            <span>
              Idea {openIndex + 1} of {lesson.ideas.length}
            </span>
            <button type="button" onClick={() => setOpenIndex(openIndex + 1)} disabled={openIndex === last}>
              Next idea →
            </button>
          </div>
        </article>
      </div>
    </div>
  )
}

// Picks the right drawing for a graphic type. New types are added here.
function GraphicView({ graphic }: { graphic: Graphic }) {
  switch (graphic.type) {
    case 'array-search':
      return (
        <ArraySearch
          values={graphic.data.values}
          target={graphic.data.target}
          algorithm={graphic.data.algorithm}
        />
      )
  }
}
