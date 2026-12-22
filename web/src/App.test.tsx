import { render, screen } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import lessonJson from '../public/lessons/binary-search.json'
import App from './App'

afterEach(() => {
  vi.unstubAllGlobals()
  window.history.pushState({}, '', '/')
})

const summary = { id: 'binary-search', title: lessonJson.title, subject: lessonJson.subject, ideaCount: 3 }

test('the home page lists the lessons with links to them', async () => {
  vi.stubGlobal('fetch', async () => Response.json([summary]))
  render(<App />)
  expect(screen.getByText('Concept Explainer')).toBeTruthy()
  const link = (await screen.findByRole('link', { name: /Finding a value/ })) as HTMLAnchorElement
  expect(link.getAttribute('href')).toBe('/?lesson=binary-search')
  expect(link.textContent).toContain('3 ideas')
})

test('with no lessons the home page says so', async () => {
  vi.stubGlobal('fetch', async () => Response.json([]))
  render(<App />)
  expect(await screen.findByText('No lessons yet')).toBeTruthy()
})

test('if the list cannot be loaded the home page says so', async () => {
  vi.stubGlobal('fetch', async () => new Response('', { status: 500 }))
  render(<App />)
  expect(await screen.findByText(/could not be loaded/)).toBeTruthy()
})

test('?lesson= loads and shows that lesson', async () => {
  vi.stubGlobal('fetch', async () => Response.json(lessonJson))
  window.history.pushState({}, '', '/?lesson=binary-search')
  render(<App />)
  expect(await screen.findByRole('heading', { name: lessonJson.title })).toBeTruthy()
})

test('a missing lesson shows a clear message and a way home', async () => {
  vi.stubGlobal('fetch', async () => new Response('Not found', { status: 404 }))
  window.history.pushState({}, '', '/?lesson=nope')
  render(<App />)
  expect(await screen.findByText('There is no lesson called "nope".')).toBeTruthy()
  expect(screen.getByRole('link', { name: 'See all lessons' })).toBeTruthy()
})
