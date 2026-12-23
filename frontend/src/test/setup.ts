import '@testing-library/jest-dom/vitest'
import { cleanup } from '@testing-library/react'
import { afterEach } from 'vitest'

// Unmount each test's page (automatic only with Vitest globals, which are off here).
afterEach(cleanup)
