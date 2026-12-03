// Loading and indexing the archive data exported by
// `cellml-discussion-migrate site`.

// BASE_URL is set by Vite; the fallback lets the module load in plain Node tests.
const base = import.meta.env?.BASE_URL ?? './'

async function fetchJson(path) {
  const response = await fetch(`${base}${path}`)
  if (!response.ok) throw new Error(`${path}: HTTP ${response.status}`)
  return response.json()
}

export function prepare(index) {
  const byId = new Map()
  const children = new Map()
  const threads = new Map()
  const months = new Map()
  index.messages.forEach((message, order) => {
    message.order = order
    byId.set(message.id, message)
    if (!threads.has(message.thread)) threads.set(message.thread, [])
    threads.get(message.thread).push(message)
    if (!months.has(message.month)) months.set(message.month, [])
    months.get(message.month).push(message)
    if (message.parent) {
      if (!children.has(message.parent)) children.set(message.parent, [])
      children.get(message.parent).push(message)
    }
  })
  return { ...index, byId, children, threads, months }
}

let indexPromise
export function loadIndex() {
  indexPromise ??= fetchJson('data/index.json').then(prepare)
  return indexPromise
}

const messageCache = new Map()
export function loadMessage(id) {
  if (!messageCache.has(id)) messageCache.set(id, fetchJson(`data/messages/${id}.json`))
  return messageCache.get(id)
}

let searchPromise
export function loadSearchText() {
  searchPromise ??= fetchJson('data/search.json').then((rows) => new Map(rows))
  return searchPromise
}

/** Messages of a thread in reply-tree order, each with its depth. */
export function threadTree(index, rootId) {
  const out = []
  const visit = (message, depth) => {
    out.push({ message, depth })
    for (const child of index.children.get(message.id) || []) visit(child, depth + 1)
  }
  const root = index.byId.get(rootId)
  if (root) visit(root, 0)
  return out
}

/** Summary of a thread: root, size, date range and participants. */
export function threadSummary(index, rootId) {
  const messages = index.threads.get(rootId) || []
  return {
    root: index.byId.get(rootId),
    count: messages.length,
    first: messages[0],
    last: messages[messages.length - 1],
    names: [...new Set(messages.map((m) => m.name))],
  }
}
