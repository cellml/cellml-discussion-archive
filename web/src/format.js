const dateFormat = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' })
const dateTimeFormat = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' })
const monthFormat = new Intl.DateTimeFormat(undefined, { month: 'long', year: 'numeric', timeZone: 'UTC' })
const shortMonth = new Intl.DateTimeFormat(undefined, { month: 'short', timeZone: 'UTC' })

export const formatDate = (iso) => (iso ? dateFormat.format(new Date(iso)) : 'unknown date')
export const formatDateTime = (iso) => (iso ? dateTimeFormat.format(new Date(iso)) : 'unknown date')
export const formatMonth = (month) => monthFormat.format(new Date(`${month}-01T00:00:00Z`))
export const monthName = (number) => shortMonth.format(new Date(Date.UTC(2000, number - 1, 1)))

const ESCAPES = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }
const escapeHtml = (text) => text.replace(/[&<>"']/g, (c) => ESCAPES[c])

const URL_RE = /\bhttps?:\/\/[^\s<>"']+/g

function linkify(escaped) {
  return escaped.replace(URL_RE, (url) => {
    const trailing = url.match(/(?:[).,;:!?\]]|&gt;)+$/)?.[0] ?? ''
    const href = trailing ? url.slice(0, -trailing.length) : url
    return `<a href="${href}" rel="nofollow noopener" target="_blank">${href}</a>${trailing}`
  })
}

/**
 * Plain-text message body to safe HTML: everything is escaped first, then
 * URLs become links and quoted lines ("> ...") are marked by quote depth.
 */
export function renderBody(text) {
  return text
    .split('\n')
    .map((line) => {
      const depth = (line.match(/^(\s*>)+/)?.[0].match(/>/g) || []).length
      const html = linkify(escapeHtml(line))
      return depth ? `<span class="q q${Math.min(depth, 3)}">${html}</span>` : html
    })
    .join('\n')
}

export function formatSize(bytes) {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`
}
