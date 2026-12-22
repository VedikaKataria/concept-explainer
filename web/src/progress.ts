// Remembers which ideas a learner has understood, per lesson, in the browser.
// If storage is blocked (private mode, strict settings) nothing is saved and
// the lesson still works; progress just lasts until the page is closed.

type Store = Pick<Storage, 'getItem' | 'setItem'>

function storageKey(lessonId: string) {
  return `concept-explainer:progress:${lessonId}`
}

// Reading window.localStorage can itself throw when storage is blocked.
function defaultStore(): Store | null {
  try {
    return window.localStorage
  } catch {
    return null
  }
}

export function loadProgress(lessonId: string, store: Store | null = defaultStore()): string[] {
  if (!store) return []
  try {
    const saved = JSON.parse(store.getItem(storageKey(lessonId)) ?? '[]')
    return Array.isArray(saved) ? saved.filter((x) => typeof x === 'string') : []
  } catch {
    return []
  }
}

export function saveProgress(lessonId: string, understood: string[], store: Store | null = defaultStore()): void {
  if (!store) return
  try {
    store.setItem(storageKey(lessonId), JSON.stringify(understood))
  } catch {
    // Blocked or full: keep going without saving.
  }
}
