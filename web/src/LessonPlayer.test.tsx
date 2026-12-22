import { fireEvent, render, screen } from '@testing-library/react'
import { expect, test } from 'vitest'
import lessonJson from '../public/lessons/binary-search.json'
import type { Lesson } from './lesson'
import LessonPlayer from './LessonPlayer'

const lesson = lessonJson as Lesson

function openTitle() {
  return screen.getByRole('heading', { level: 2 }).textContent
}

test('shows the lesson title and the first idea', () => {
  render(<LessonPlayer lesson={lesson} />)
  expect(screen.getByRole('heading', { level: 1 }).textContent).toBe(lesson.title)
  expect(openTitle()).toBe('Checking one by one')
  expect(screen.getAllByRole('button', { current: 'step' })).toHaveLength(1)
})

test('clicking an idea in the side list opens it', () => {
  render(<LessonPlayer lesson={lesson} />)
  fireEvent.click(screen.getByRole('button', { name: /Why the list must be sorted/ }))
  expect(openTitle()).toBe('Why the list must be sorted')
})

test('arrow keys move through the side list', () => {
  render(<LessonPlayer lesson={lesson} />)
  const first = screen.getByRole('button', { name: /Checking one by one/ })
  fireEvent.keyDown(first, { key: 'ArrowDown' })
  expect(openTitle()).toBe('Halving a sorted list')
  expect(document.activeElement?.textContent).toContain('Halving a sorted list')
  fireEvent.keyDown(document.activeElement!, { key: 'End' })
  expect(openTitle()).toBe('Why the list must be sorted')
  fireEvent.keyDown(document.activeElement!, { key: 'ArrowUp' })
  expect(openTitle()).toBe('Halving a sorted list')
})

test('previous and next idea buttons', () => {
  render(<LessonPlayer lesson={lesson} />)
  expect((screen.getByRole('button', { name: /Previous idea/ }) as HTMLButtonElement).disabled).toBe(true)
  fireEvent.click(screen.getByRole('button', { name: /Next idea/ }))
  expect(openTitle()).toBe('Halving a sorted list')
})

test('the source button shows the notes page', () => {
  render(<LessonPlayer lesson={lesson} />)
  fireEvent.click(screen.getByRole('button', { name: 'Where this came from' }))
  expect(screen.getByText('Notes: Searching a list (builder\'s own notes), page 1')).toBeTruthy()
})

test('a video source links to the right time', () => {
  const withVideo: Lesson = structuredClone(lesson)
  withVideo.sources.push({ id: 'lecture', kind: 'video', title: 'Lecture 3', url: 'https://example.org/l3.mp4' })
  withVideo.ideas[0].sourceRefs = [{ sourceId: 'lecture', startSeconds: 125 }]
  render(<LessonPlayer lesson={withVideo} />)
  fireEvent.click(screen.getByRole('button', { name: 'Where this came from' }))
  const link = screen.getByRole('link', { name: 'Video: Lecture 3, at 2:05' }) as HTMLAnchorElement
  expect(link.href).toBe('https://example.org/l3.mp4#t=125')
})
