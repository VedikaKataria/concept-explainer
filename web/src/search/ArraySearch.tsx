import { useMemo, useState } from 'react'
import { describeStep, searchSteps, type Algorithm } from './searchSteps'

type Props = {
  values: number[]
  target: number
  algorithm: Algorithm
}

export default function ArraySearch({ values, target: startTarget, algorithm }: Props) {
  const [target, setTarget] = useState(startTarget)
  const [targetText, setTargetText] = useState(String(startTarget))
  const [stepIndex, setStepIndex] = useState(-1) // -1 = before the first check

  const steps = useMemo(() => searchSteps(values, target, algorithm), [values, target, algorithm])
  const step = stepIndex >= 0 ? steps[stepIndex] : null
  const sentence = describeStep(steps, stepIndex, values, target)

  function changeTarget(text: string) {
    setTargetText(text)
    const n = Number(text)
    if (text.trim() !== '' && Number.isFinite(n)) {
      setTarget(n)
      setStepIndex(-1)
    }
  }

  function boxState(position: number) {
    if (step && position === step.checked) return step.result === 'found' ? 'found' : 'checked'
    if (step && (position < step.low || position > step.high)) return 'ruled-out'
    return 'possible'
  }

  const name = algorithm === 'linear' ? 'Checking one by one' : 'Halving'

  return (
    <figure className="graphic array-search">
      <figcaption>
        {name}: looking for <strong>{target}</strong>
      </figcaption>

      <ol className="boxes" aria-label="The list">
        {values.map((value, position) => {
          const state = boxState(position)
          return (
            <li key={position} className={`box ${state}`}>
              <span className="marker" aria-hidden="true">
                {state === 'checked' || state === 'found' ? '▼' : ''}
              </span>
              <span className="value">{value}</span>
              <span className="position">{position}</span>
              <span className="visually-hidden">
                {`position ${position}, ${state === 'possible' ? 'still possible' : state.replace('-', ' ')}`}
              </span>
            </li>
          )
        })}
      </ol>

      <div className="legend" aria-hidden="true">
        <span><span className="key key-checked">▼</span> checked</span>
        <span><span className="key key-ruled-out">7</span> ruled out</span>
      </div>

      <p className="sentence" aria-live="polite">{sentence}</p>
      <p className="checks">Checks so far: {stepIndex + 1}</p>

      <div className="controls">
        <button type="button" onClick={() => setStepIndex(stepIndex - 1)} disabled={stepIndex < 0}>
          Back
        </button>
        <button
          type="button"
          onClick={() => setStepIndex(stepIndex + 1)}
          disabled={stepIndex >= steps.length - 1}
        >
          Next
        </button>
        <button type="button" onClick={() => setStepIndex(-1)} disabled={stepIndex < 0}>
          Start again
        </button>
        <label className="target-input">
          Target
          <input
            type="number"
            value={targetText}
            onChange={(e) => changeTarget(e.target.value)}
          />
        </label>
      </div>
    </figure>
  )
}
