import { cleanup } from '@testing-library/react'
import { afterEach } from 'vitest'

// Remove whatever a test drew before the next test starts.
afterEach(() => cleanup())
