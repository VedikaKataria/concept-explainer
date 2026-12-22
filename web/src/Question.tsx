import { useState } from 'react'
import type { Question as QuestionData } from './lesson'

type Props = {
  question: QuestionData
  understood: boolean
  onCorrect: () => void
}

export default function Question({ question, understood, onCorrect }: Props) {
  const [chosen, setChosen] = useState<number | null>(null)
  const option = chosen === null ? null : question.options[chosen]

  function choose(i: number) {
    setChosen(i)
    if (question.options[i].correct) onCorrect()
  }

  return (
    <section className="question" aria-label="Predict the answer">
      <h3>Predict: {question.prompt}</h3>
      {understood && <p className="understood-note">✓ You have understood this idea.</p>}

      <ul className="options">
        {question.options.map((o, i) => (
          <li key={i}>
            <button
              type="button"
              aria-pressed={chosen === i}
              className={chosen === i ? (o.correct ? 'option right' : 'option wrong') : 'option'}
              onClick={() => choose(i)}
            >
              {o.text}
            </button>
          </li>
        ))}
      </ul>

      <div className="feedback" aria-live="polite">
        {option && (
          <p className={option.correct ? 'feedback-right' : 'feedback-wrong'}>
            <strong>{option.correct ? 'Correct. ' : 'Not quite. '}</strong>
            {option.feedback}
            {!option.correct && ' Pick another answer to try again.'}
          </p>
        )}
      </div>
    </section>
  )
}
