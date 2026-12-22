import { fireEvent, render, screen } from '@testing-library/react'
import { expect, test } from 'vitest'
import ArraySearch from './ArraySearch'

const sixteen = [3, 7, 11, 15, 19, 23, 27, 31, 35, 39, 43, 47, 51, 55, 59, 63]

const next = () => fireEvent.click(screen.getByRole('button', { name: 'Next' }))
const checks = () => screen.getByText(/Checks so far/).textContent

function clickNextUntilDone() {
  const button = screen.getByRole('button', { name: 'Next' }) as HTMLButtonElement
  while (!button.disabled) fireEvent.click(button)
}

test('halving 16 values to find the last takes 5 checks', () => {
  render(<ArraySearch values={sixteen} target={63} algorithm="binary" />)
  expect(checks()).toBe('Checks so far: 0')
  clickNextUntilDone()
  expect(checks()).toBe('Checks so far: 5')
  expect(screen.getByText(/Found after 5 checks/)).toBeTruthy()
})

test('one by one takes 16 checks', () => {
  render(<ArraySearch values={sixteen} target={63} algorithm="linear" />)
  clickNextUntilDone()
  expect(checks()).toBe('Checks so far: 16')
})

test('ruled-out boxes are marked in text, not only colour', () => {
  render(<ArraySearch values={sixteen} target={63} algorithm="binary" />)
  next()
  // the first check is position 7, which rules out 0..7
  expect(screen.getByText('position 7, checked')).toBeTruthy()
  expect(screen.getByText('position 0, ruled out')).toBeTruthy()
  expect(screen.getByText('position 8, still possible')).toBeTruthy()
})

test('back and start again', () => {
  render(<ArraySearch values={sixteen} target={63} algorithm="binary" />)
  next()
  next()
  fireEvent.click(screen.getByRole('button', { name: 'Back' }))
  expect(checks()).toBe('Checks so far: 1')
  fireEvent.click(screen.getByRole('button', { name: 'Start again' }))
  expect(checks()).toBe('Checks so far: 0')
})

test('picking a different target starts again', () => {
  render(<ArraySearch values={sixteen} target={63} algorithm="binary" />)
  next()
  fireEvent.change(screen.getByLabelText('Target'), { target: { value: '31' } })
  expect(checks()).toBe('Checks so far: 0')
  next()
  expect(screen.getByText(/it holds 31. Found after 1 check\./)).toBeTruthy()
})

test('a target that is not there ends with a clear sentence', () => {
  render(<ArraySearch values={[4, 8]} target={5} algorithm="linear" />)
  clickNextUntilDone()
  expect(screen.getByText(/5 is not in the list/)).toBeTruthy()
})
