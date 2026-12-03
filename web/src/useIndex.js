import { shallowRef } from 'vue'
import { loadIndex } from './data.js'

const index = shallowRef(null)
const error = shallowRef(null)
let started = false

/** The archive index, shared by every view; loaded once. */
export function useIndex() {
  if (!started) {
    started = true
    loadIndex().then(
      (value) => (index.value = value),
      (reason) => (error.value = reason),
    )
  }
  return { index, error }
}
