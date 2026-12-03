// Unit tests for the app's pure logic. Run with `npm test` (node --test).
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { renderBody, formatSize } from '../src/format.js'
import { prepare, threadTree, threadSummary } from '../src/data.js'

test('renderBody escapes HTML', () => {
  const html = renderBody('<script>alert("x")</script> & <b>')
  assert.equal(html, '&lt;script&gt;alert(&quot;x&quot;)&lt;/script&gt; &amp; &lt;b&gt;')
})

test('renderBody links URLs without trailing punctuation', () => {
  const html = renderBody('See http://www.cellml.org/specs. Or <https://example.org/a?b=1&c=2>')
  assert.match(html, /<a href="http:\/\/www\.cellml\.org\/specs" [^>]*>http:\/\/www\.cellml\.org\/specs<\/a>\./)
  assert.match(html, /<a href="https:\/\/example\.org\/a\?b=1&amp;c=2" [^>]*>[^<]*<\/a>&gt;/)
})

test('renderBody does not let URLs break out of attributes', () => {
  const html = renderBody('http://x.org/"onmouseover="alert(1)')
  assert.ok(!html.includes('"onmouseover'))
})

test('renderBody marks quote depth', () => {
  const html = renderBody('reply\n> quoted\n> > deeper\n>>> deepest')
  assert.equal(
    html,
    'reply\n<span class="q q1">&gt; quoted</span>\n<span class="q q2">&gt; &gt; deeper</span>\n<span class="q q3">&gt;&gt;&gt; deepest</span>',
  )
})

test('formatSize', () => {
  assert.equal(formatSize(512), '512 B')
  assert.equal(formatSize(2048), '2 KB')
  assert.equal(formatSize(3 * 1024 * 1024), '3.0 MB')
})

const sample = () =>
  prepare({
    messages: [
      { id: '2007-03-1', name: 'Alice', month: '2007-03', parent: null, thread: '2007-03-1', date: '2007-03-01T00:00:00Z' },
      { id: '2007-03-2', name: 'Bob', month: '2007-03', parent: '2007-03-1', thread: '2007-03-1', date: '2007-03-02T00:00:00Z' },
      { id: '2007-03-3', name: 'Carol', month: '2007-03', parent: null, thread: '2007-03-3', date: '2007-03-03T00:00:00Z' },
      { id: '2007-04-1', name: 'Alice', month: '2007-04', parent: '2007-03-1', thread: '2007-03-1', date: '2007-04-01T00:00:00Z' },
      { id: '2007-04-2', name: 'Carol', month: '2007-04', parent: '2007-03-2', thread: '2007-03-1', date: '2007-04-02T00:00:00Z' },
    ],
  })

test('prepare groups messages by thread and month', () => {
  const index = sample()
  assert.deepEqual([...index.months.keys()], ['2007-03', '2007-04'])
  assert.equal(index.threads.get('2007-03-1').length, 4)
  assert.equal(index.byId.get('2007-04-2').order, 4)
})

test('threadTree is depth first with depths', () => {
  const tree = threadTree(sample(), '2007-03-1').map(({ message, depth }) => [message.id, depth])
  assert.deepEqual(tree, [
    ['2007-03-1', 0],
    ['2007-03-2', 1],
    ['2007-04-2', 2],
    ['2007-04-1', 1],
  ])
})

test('threadSummary', () => {
  const summary = threadSummary(sample(), '2007-03-1')
  assert.equal(summary.count, 4)
  assert.deepEqual(summary.names, ['Alice', 'Bob', 'Carol'])
  assert.equal(summary.last.id, '2007-04-2')
})
