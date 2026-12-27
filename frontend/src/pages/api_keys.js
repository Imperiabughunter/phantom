import { apiKeys, applications } from '../services/api.js'
import { formatRelative, statusBadge } from '../utils/formatters.js'
import { toast } from '../utils/notifications.js'
import { showModal, closeModal } from '../components/modal.js'

export async function renderApiKeys(container) {
  container.innerHTML = `
    <div class="page-header">
      <div><h2>API Keys</h2><div class="subtitle">Manage application credentials</div></div>
      <div style="display:flex;gap:0.5rem">
        <button class="btn btn-secondary btn-sm" id="keys-refresh">↻ Refresh</button>
        <button class="btn btn-primary btn-sm" id="create-key-btn">+ Generate Key</button>
      </div>
    </div>
    <div id="keys-content">
      <div class="skeleton" style="height:200px;border-radius:8px"></div>
    </div>`

  document.getElementById('keys-refresh')?.addEventListener('click', loadKeys)
  document.getElementById('create-key-btn')?.addEventListener('click', showCreateModal)
  await loadKeys()

  async function loadKeys() {
    const c = document.getElementById('keys-content')
    c.innerHTML = `<div class="skeleton" style="height:200px;border-radius:8px"></div>`
    try {
      const keys = await apiKeys.list()
      if (!keys.length) {
        c.innerHTML = `<div class="empty-state">
          <div class="empty-state-icon">🔑</div>
          <div class="empty-state-title">No API keys yet.</div>
          <div class="empty-state-desc">Generate a key to authenticate your application with PHANTOM.</div>
        </div>`
        return
      }
      c.innerHTML = `
        <div class="table-container"><table>
          <thead><tr>
            <th>Name</th><th>Prefix</th><th>Application</th><th>Status</th>
            <th>Permissions</th><th>Used</th><th>Last Used</th><th>Expires</th><th>Actions</th>
          </tr></thead>
          <tbody>${keys.map(k => `
            <tr>
              <td><strong>${k.name}</strong></td>
              <td class="text-mono">${k.key_prefix}****</td>
              <td class="text-mono">${k.application_id.slice(0, 8)}…</td>
              <td>${k.is_active
                ? '<span class="badge badge-success">Active</span>'
                : '<span class="badge badge-muted">Revoked</span>'}</td>
              <td class="text-mono">${(k.permissions || []).join(', ') || '*'}</td>
              <td>${k.usage_count}</td>
              <td>${formatRelative(k.last_used_at)}</td>
              <td>${k.expires_at ? formatRelative(k.expires_at) : '—'}</td>
              <td style="display:flex;gap:4px">
                ${k.is_active ? `
                  <button class="btn btn-secondary btn-sm" data-rotate="${k.id}" title="Rotate key">↻</button>
                  <button class="btn btn-danger btn-sm" data-revoke="${k.id}" title="Revoke key">Revoke</button>
                ` : ''}
              </td>
            </tr>`).join('')}
          </tbody>
        </table></div>
        <div id="key-action-result"></div>`

      c.querySelectorAll('[data-revoke]').forEach(btn => {
        btn.addEventListener('click', async () => {
          if (!confirm('Revoke this key? This cannot be undone.')) return
          btn.disabled = true
          try {
            await apiKeys.revoke(btn.dataset.revoke)
            toast.success('Key revoked.')
            await loadKeys()
          } catch (e) { toast.error(e.message); btn.disabled = false }
        })
      })

      c.querySelectorAll('[data-rotate]').forEach(btn => {
        btn.addEventListener('click', async () => {
          if (!confirm('Rotate this key? The old key will stop working immediately.')) return
          btn.disabled = true
          try {
            const result = await apiKeys.rotate(btn.dataset.rotate)
            document.getElementById('key-action-result').innerHTML = `
              <div class="card" style="margin-top:1rem;border-color:var(--success)">
                <div style="color:var(--success);margin-bottom:0.5rem">✓ Key rotated. Store the new key — it will not be shown again.</div>
                <div class="key-display">${result.plaintext_key}</div>
              </div>`
            await loadKeys()
          } catch (e) { toast.error(e.message); btn.disabled = false }
        })
      })
    } catch (e) { toast.error(e.message) }
  }

  async function showCreateModal() {
    let apps = []
    try { apps = await applications.list() } catch {}
    if (!apps.length) {
      toast.warning('Register an application first before generating an API key.')
      return
    }
    showModal({
      title: 'Generate API Key',
      body: `
        <div class="form-group"><label class="form-label">Key Name *</label>
          <input class="form-input" id="new-key-name" placeholder="Production Key" /></div>
        <div class="form-group"><label class="form-label">Application *</label>
          <select class="form-select" id="new-key-app">
            ${apps.map(a => `<option value="${a.id}">${a.name}</option>`).join('')}
          </select></div>
        <div class="form-group"><label class="form-label">Permissions (comma-separated, or * for all)</label>
          <input class="form-input" id="new-key-perms" value="*" placeholder="events:write,incidents:read" /></div>
        <div id="new-key-display"></div>`,
      confirmLabel: 'Generate',
      onConfirm: async () => {
        const name = document.getElementById('new-key-name').value.trim()
        if (!name) { toast.error('Key name is required.'); return }
        const permsRaw = document.getElementById('new-key-perms').value.trim()
        const permissions = permsRaw === '*' ? ['*'] : permsRaw.split(',').map(p => p.trim()).filter(Boolean)
        try {
          const result = await apiKeys.create({
            name,
            application_id: document.getElementById('new-key-app').value,
            permissions,
          })
          document.getElementById('new-key-display').innerHTML = `
            <div style="color:var(--success);margin-top:0.75rem;font-size:0.8125rem">
              ✓ Key generated. Store it now — it will not be shown again.
            </div>
            <div class="key-display">${result.plaintext_key}</div>`
          await loadKeys()
        } catch (e) { toast.error(e.message) }
      },
    })
  }
}
