import { expect, test } from 'vitest'
import { formatTime, videoLink } from './time'

test('formatTime shows minutes and seconds', () => {
  expect(formatTime(0)).toBe('0:00')
  expect(formatTime(65)).toBe('1:05')
  expect(formatTime(599.9)).toBe('9:59')
  expect(formatTime(3725)).toBe('1:02:05')
})

test('videoLink adds the time for YouTube', () => {
  expect(videoLink('https://www.youtube.com/watch?v=abc', 125)).toBe('https://www.youtube.com/watch?v=abc&t=125s')
  expect(videoLink('https://youtu.be/abc', 30)).toBe('https://youtu.be/abc?t=30s')
})

test('videoLink adds a media fragment for other videos', () => {
  expect(videoLink('https://example.org/lecture.mp4', 90)).toBe('https://example.org/lecture.mp4#t=90')
})

test('videoLink leaves a broken url alone', () => {
  expect(videoLink('not a url', 10)).toBe('not a url')
})
