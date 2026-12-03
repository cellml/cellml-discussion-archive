import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import { resolve } from 'node:path'

// The archive data is never part of this repository. During development,
// point SITE_DATA_DIR at the directory written by
// `cellml-discussion-migrate site --out DIR` (the one containing data/), and
// the dev server will serve it. Production builds contain only the app; the
// data is added next to it when the site is deployed.
export default defineConfig(({ command }) => ({
  base: './',
  plugins: [vue()],
  publicDir:
    command === 'serve' && process.env.SITE_DATA_DIR
      ? resolve(process.env.SITE_DATA_DIR)
      : false,
}))
