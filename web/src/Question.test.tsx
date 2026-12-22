import { fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import lessonJson from '../public/lessons/binary-search.json'
import type { Lesson } from './lesson'
import LessonPlayer from './LessonPlayer'
import Question from './Question'

const lesson = lessonJson as Lesson
const question = lesson.ideas[0].question

beforeEach(() => localStorage.clear())
afterEach(() => vi.restoreAllMocks())

test('each wrong answer shows its own feedback and invites another try', () => {
  const onCorrect = vi.fn()
  render(<Question question={question} understood={false} onCorrect={onCorrect} />)
  for (const option of question.options.filter((o) => !o.correct)) {
    fireEvent.click(screen.getByRole('button', { name: option.text }))
    expect(screen.getByText(/Not quite/).parentElement!.textContent).toContain(option.feedback)
    expect(screen.getByText(/Pick another answer to try again/)).toBeTruthy()
  }
  expect(onCorrect).not.toHaveBeenCalled()
})

test('the correct answer shows its feedback and reports success', () => {
  const onCorrect = vi.fn()
  render(<Question question={question} understood={false} onCorrect={onCorrect} />)
  const right = question.options.find((o) => o.correct)!
  fireEvent.click(screen.getByRole('button', { name: right.text }))
  expect(screen.getByText(/Correct\./).parentElement!.textContent).toContain(right.feedback)
  expect(onCorrect).toHaveBeenCalledTimes(1)
})

test('every option in the lesson has different feedback', () => {
  for (const idea of lesson.ideas) {
    const feedback = idea.question.options.map((o) => o.feedback)
    expect(new Set(feedback).size).toBe(feedback.length)
  }
})

test('answering correctly marks the idea understood and survives a reload', () => {
  const { unmount } = render(<LessonPlayer lesson={lesson} />)
  expect(screen.getByText('0 of 3 ideas understood')).toBeTruthy()

  fireEvent.click(screen.getByRole('button', { name: '4' })) // wrong first
  expect(screen.getByText('0 of 3 ideas understood')).toBeTruthy()
  fireEvent.click(screen.getByRole('button', { name: '8' })) // then right
  expect(screen.getByText('1 of 3 ideas understood')).toBeTruthy()
  expect(screen.getByRole('button', { name: /Checking one by one.*✓.*understood/ })).toBeTruthy()

  unmount() // like closing the page
  render(<LessonPlayer lesson={lesson} />)
  expect(screen.getByText('1 of 3 ideas understood')).toBeTruthy()
  expect(screen.getByText(/You have understood this idea/)).toBeTruthy()
})

test('the lesson still works when storage is blocked', () => {
  vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => {
    throw new Error('SecurityError')
  })
  vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
    throw new Error('SecurityError')
  })
  render(<LessonPlayer lesson={lesson} />)
  fireEvent.click(screen.getByRole('button', { name: '8' }))
  expect(screen.getByText('1 of 3 ideas understood')).toBeTruthy()
})
