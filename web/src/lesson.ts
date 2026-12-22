// TypeScript types for a lesson file.
// They mirror lesson.schema.json at the repository root; change both together.

export type Lesson = {
  id: string
  title: string
  subject: string
  sources: Source[]
  ideas: Idea[] // one to six
}

export type Source = {
  id: string
  kind: 'video' | 'notes'
  title: string
  url?: string
  credit?: string
  licence?: string
}

// startSeconds for a video source, page for a notes source.
export type SourceRef = {
  sourceId: string
  startSeconds?: number
  page?: number
}

export type Idea = {
  id: string
  title: string
  explanation: string
  sourceRefs: SourceRef[] // at least one
  graphic: Graphic
  question: Question
}

// Only one graphic type so far. Later types join this union.
export type Graphic = ArraySearchGraphic

export type ArraySearchGraphic = {
  type: 'array-search'
  data: {
    values: number[]
    target: number
    algorithm: 'linear' | 'binary'
    allowUnsorted?: boolean
  }
}

export type Question = {
  prompt: string
  options: Option[] // two to four, exactly one correct
}

export type Option = {
  text: string
  correct: boolean
  feedback: string
}
