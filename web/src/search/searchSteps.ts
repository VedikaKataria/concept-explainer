// The search itself, with no drawing. Given the values, the target and the
// algorithm, list every check the search makes. The graphic only displays them.

export type Algorithm = 'linear' | 'binary'

export type StepResult =
  | 'found' // the checked box holds the target
  | 'not-it' // linear: not this box, move on
  | 'go-right' // binary: checked value is smaller, so the target can only be to the right
  | 'go-left' // binary: checked value is bigger, so the target can only be to the left

export type Step = {
  checked: number // position looked at in this step
  low: number // after this step, the target can only be in positions low..high
  high: number // (when high < low, nothing is left)
  result: StepResult
}

export function searchSteps(values: number[], target: number, algorithm: Algorithm): Step[] {
  return algorithm === 'linear' ? linearSteps(values, target) : binarySteps(values, target)
}

function linearSteps(values: number[], target: number): Step[] {
  const steps: Step[] = []
  const last = values.length - 1
  for (let i = 0; i < values.length; i++) {
    if (values[i] === target) {
      steps.push({ checked: i, low: i, high: i, result: 'found' })
      return steps
    }
    steps.push({ checked: i, low: i + 1, high: last, result: 'not-it' })
  }
  return steps
}

// The middle is rounded down: between positions 6 and 7, check 6.
function binarySteps(values: number[], target: number): Step[] {
  const steps: Step[] = []
  let low = 0
  let high = values.length - 1
  while (low <= high) {
    const mid = Math.floor((low + high) / 2)
    if (values[mid] === target) {
      steps.push({ checked: mid, low: mid, high: mid, result: 'found' })
      return steps
    }
    if (values[mid] < target) {
      low = mid + 1
      steps.push({ checked: mid, low, high, result: 'go-right' })
    } else {
      high = mid - 1
      steps.push({ checked: mid, low, high, result: 'go-left' })
    }
  }
  return steps
}

// One plain sentence for what happened in a step.
// stepIndex -1 means "before the first check".
export function describeStep(steps: Step[], stepIndex: number, values: number[], target: number): string {
  if (values.length === 0) return `The list is empty, so ${target} cannot be in it.`
  if (stepIndex < 0) return `Looking for ${target}. Press Next to make the first check.`

  const step = steps[stepIndex]
  const value = values[step.checked]
  const checks = stepIndex + 1
  const nothingLeft = step.high < step.low
  const ending = ` Nothing is left to check, so ${target} is not in the list.`

  switch (step.result) {
    case 'found':
      return `Checked position ${step.checked}: it holds ${target}. Found after ${checks} ${checks === 1 ? 'check' : 'checks'}.`
    case 'not-it':
      return `Checked position ${step.checked}: ${value} is not ${target}.` + (nothingLeft ? ending : ' Move on to the next box.')
    case 'go-right':
      return `Checked the middle, position ${step.checked}: ${value} is smaller than ${target}, so ${target} can only be to the right.` + (nothingLeft ? ending : '')
    case 'go-left':
      return `Checked the middle, position ${step.checked}: ${value} is bigger than ${target}, so ${target} can only be to the left.` + (nothingLeft ? ending : '')
  }
}
