/// <reference types="vitest/config" />
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig({
  // On GitHub Pages the site lives at /<repository-name>/. The workflow sets
  // BASE_PATH to that; on your computer it is just /.
  base: process.env.BASE_PATH || '/',
  plugins: [react()],
  server: {
    // lesson.schema.json lives one folder up, shared with maker/
    fs: { allow: ['..'] },
  },
  test: {
    environment: 'jsdom',
    setupFiles: ['./src/test-setup.ts'],
    // Node 25 has its own empty localStorage that hides the test browser's one.
    execArgv: ['--no-experimental-webstorage'],
  },
})
