/** Shared formatting utilities. */

/** For text from outside, such as what an attacker sent, before it goes into HTML. */
export function escapeHtml(value) {
  const map = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }
  return String(value ?? '').replace(/[&<>"']/g, c => map[c])
}

export function formatDate(iso) {
  if (!iso) return '—'
  return new Date(iso).toLocaleString()
}

export function formatRelative(iso) {
  if (!iso) return '—'
  const diff = Date.now() - new Date(iso).getTime()
  const s = Math.floor(diff / 1000)
  if (s < 60) return `${s}s ago`
  if (s < 3600) return `${Math.floor(s / 60)}m ago`
  if (s < 86400) return `${Math.floor(s / 3600)}h ago`
  return `${Math.floor(s / 86400)}d ago`
}

export function formatBytes(n) {
  if (n === null || n === undefined) return '—'
  if (n < 1024) return `${n} B`
  if (n < 1048576) return `${(n / 1024).toFixed(1)} KB`
  return `${(n / 1048576).toFixed(1)} MB`
}

export function truncate(str, n = 40) {
  if (!str) return '—'
  return str.length > n ? str.slice(0, n) + '…' : str
}

export function severityBadge(severity) {
  const s = (severity || 'info').toLowerCase()
  return `<span class="badge badge-${s}">${s}</span>`
}

export function statusBadge(status) {
  const map = {
    open: 'high', investigating: 'warning', resolved: 'success', closed: 'muted',
    running: 'success', provisioning: 'info', terminated: 'muted', failed: 'high',
    pending: 'info', completed: 'success', queued: 'info', pending_approval: 'warning',
    approved: 'success', rejected: 'high', active: 'success',
  }
  const cls = map[(status || '').toLowerCase()] || 'muted'
  return `<span class="badge badge-${cls}">${status || '—'}</span>`
}

export function confidenceBar(val) {
  const pct = Math.round((val || 0) * 100)
  return `
    <div class="confidence-bar">
      <div class="confidence-track"><div class="confidence-fill" style="width:${pct}%"></div></div>
      <span>${pct}%</span>
    </div>`
}

export function hashShort(hash) {
  if (!hash) return '—'
  return hash.slice(0, 8) + '…' + hash.slice(-8)
}
