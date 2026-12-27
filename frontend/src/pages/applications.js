import { applications, apiKeys } from '../services/api.js'
import { formatRelative, statusBadge } from '../utils/formatters.js'
import { toast } from '../utils/notifications.js'
import { showModal, closeModal } from '../components/modal.js'

export async function renderApplications(container) {
  container.innerHTML = `
    <div class="page-header">
      <div><h2>Applications</h2><div class="subtitle">Registered applications and credentials</div></div>
      <button class="btn btn-primary btn-sm" id="create-app-btn">+ Register Application</button>
    </div>
    <div id="apps-list"></div>`

  document.getElementById('create-app-btn')?.addEventListener('click', () => showCreateAppModal(loadApps))
  await loadApps()

  async function loadApps() {
    const c = document.getElementById('apps-list')
    c.innerHTML = `<div class="skeleton" style="height:120px;border-radius:8px"></div>`
    try {
      const apps = await applications.list()
      if (!apps.length) {
        c.innerHTML = `<div class="empty-state">
          <div class="empty-state-icon">📱</div>
          <div class="empty-state-title">No applications registered.</div>
          <div class="empty-state-desc">Register your first application to start monitoring.</div>
        </div>`
        return
      }
      c.innerHTML = `
        <div class="table-container"><table>
          <thead><tr><th>Name</th><th>Environment</th><th>Status</th><th>Created</th><th>Actions</th></tr></thead>
          <tbody>${apps.map(app => `
            <tr>
              <td><strong>${app.name}</strong>${app.description ? `<br><span class="text-muted" style="font-size:0.75rem">${app.description}</span>` : ''}</td>
              <td><span class="badge badge-info">${app.environment}</span></td>
              <td>${app.is_active ? '<span class="badge badge-success">Active</span>' : '<span class="badge badge-muted">Inactive</span>'}</td>
              <td>${formatRelative(app.created_at)}</td>
              <td><button class="btn btn-secondary btn-sm" data-app-id="${app.id}">View Keys</button></td>
            </tr>`).join('')}
          </tbody>
        </table></div>`

      c.querySelectorAll('[data-app-id]').forEach(btn => {
        btn.addEventListener('click', () => showAppKeys(btn.dataset.appId, apps.find(a => a.id === btn.dataset.appId)))
      })
    } catch (e) { toast.error(e.message) }
  }
}

function showCreateAppModal(onDone) {
  showModal({
    title: 'Register Application',
    body: `
      <div class="form-group"><label class="form-label">Name *</label>
        <input class="form-input" id="app-name" placeholder="My API" /></div>
      <div class="form-group"><label class="form-label">Description</label>
        <input class="form-input" id="app-desc" placeholder="Optional description" /></div>
      <div class="form-group"><label class="form-label">Environment</label>
        <select class="form-select" id="app-env">
          <option value="production">production</option>
          <option value="staging">staging</option>
          <option value="development">development</option>
        </select></div>`,
    confirmLabel: 'Register',
    onConfirm: async () => {
      const name = document.getElementById('app-name').value.trim()
      if (!name) { toast.error('Name is required.'); return }
      try {
        await applications.create({
          name,
          description: document.getElementById('app-desc').value || null,
          environment: document.getElementById('app-env').value,
        })
        toast.success('Application registered.')
        closeModal()
        onDone()
      } catch (e) { toast.error(e.message) }
    },
  })
}

async function showAppKeys(appId, app) {
  let keys = []
  try { keys = await apiKeys.list(appId) } catch {}

  showModal({
    title: `API Keys — ${app?.name || appId}`,
    body: `
      <div style="margin-bottom:1rem">
        <button class="btn btn-primary btn-sm" id="create-key-btn-modal">+ Generate Key</button>
      </div>
      <div id="keys-modal-list">
        ${keys.length ? `<div class="table-container"><table>
          <thead><tr><th>Name</th><th>Prefix</th><th>Status</th><th>Used</th><th>Action</th></tr></thead>
          <tbody>${keys.map(k => `<tr>
            <td>${k.name}</td>
            <td class="text-mono">${k.key_prefix}****</td>
            <td>${k.is_active ? '<span class="badge badge-success">Active</span>' : '<span class="badge badge-muted">Revoked</span>'}</td>
            <td>${k.usage_count}</td>
            <td>${k.is_active ? `<button class="btn btn-danger btn-sm" data-revoke="${k.id}">Revoke</button>` : '—'}</td>
          </tr>`).join('')}</tbody>
        </table></div>` : '<div class="text-muted" style="font-size:0.8125rem">No API keys yet.</div>'}
        <div id="new-key-display"></div>
      </div>`,
    confirmLabel: 'Close',
    onConfirm: closeModal,
  })

  document.getElementById('create-key-btn-modal')?.addEventListener('click', async () => {
    try {
      const name = prompt('Key name:')
      if (!name) return
      const result = await apiKeys.create({ name, application_id: appId, permissions: ['*'] })
      document.getElementById('new-key-display').innerHTML = `
        <div style="margin-top:1rem">
          <strong style="color:var(--success)">✓ Key created. Store it now — it will not be shown again.</strong>
          <div class="key-display">${result.plaintext_key}</div>
        </div>`
    } catch (e) { toast.error(e.message) }
  })

  document.querySelectorAll('[data-revoke]').forEach(btn => {
    btn.addEventListener('click', async () => {
      if (!confirm('Revoke this key? This cannot be undone.')) return
      try {
        await apiKeys.revoke(btn.dataset.revoke)
        toast.success('Key revoked.')
        closeModal()
        showAppKeys(appId, app)
      } catch (e) { toast.error(e.message) }
    })
  })
}
