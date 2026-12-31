import { vault } from '../services/api.js'
import { escapeHtml, formatRelative, statusBadge, hashShort, formatBytes } from '../utils/formatters.js'
import { toast } from '../utils/notifications.js'

export async function renderVault(container) {
  container.innerHTML = `
    <div class="page-header">
      <div><h2>VAULT</h2><div class="subtitle">Evidence preservation and forensic integrity</div></div>
      <div style="display:flex;gap:0.5rem">
        <button class="btn btn-secondary btn-sm" id="vault-refresh">↻ Refresh</button>
        <button class="btn btn-primary btn-sm" id="store-evidence-btn">+ Store Evidence</button>
      </div>
    </div>
    <div id="vault-content">
      <div class="skeleton" style="height:200px;border-radius:8px"></div>
    </div>`

  document.getElementById('vault-refresh')?.addEventListener('click', loadEvidence)
  document.getElementById('store-evidence-btn')?.addEventListener('click', showStoreModal)
  await loadEvidence()

  async function loadEvidence() {
    const c = document.getElementById('vault-content')
    c.innerHTML = `<div class="skeleton" style="height:200px;border-radius:8px"></div>`
    try {
      const data = await vault.listEvidence()
      const items = data.items || []
      if (!items.length) {
        c.innerHTML = `<div class="empty-state">
          <div class="empty-state-icon">🔒</div>
          <div class="empty-state-title">No evidence stored.</div>
          <div class="empty-state-desc">Evidence is stored automatically from PARALLEL, GHOST, and SENTINEL, or submitted manually.</div>
        </div>`
        return
      }
      c.innerHTML = `<div class="table-container"><table>
        <thead><tr><th>Title</th><th>Type</th><th>SHA256</th><th>Integrity</th><th>Source</th><th>Collected</th><th>Actions</th></tr></thead>
        <tbody>${items.map(e => `<tr>
          <td>${escapeHtml(e.title)}</td>
          <td><span class="badge badge-info">${escapeHtml(e.evidence_type)}</span></td>
          <td class="text-mono">${hashShort(e.sha256)}</td>
          <td>${statusBadge(e.integrity_status)}</td>
          <td>${escapeHtml(e.source)}</td>
          <td>${formatRelative(e.collected_at)}</td>
          <td style="display:flex;gap:4px">
            <button class="btn btn-secondary btn-sm" data-verify="${e.id}">Verify</button>
            <button class="btn btn-secondary btn-sm" data-history="${e.id}">History</button>
          </td>
        </tr>`).join('')}</tbody>
      </table></div>`

      c.querySelectorAll('[data-verify]').forEach(btn => {
        btn.addEventListener('click', async () => {
          btn.disabled = true; btn.textContent = '…'
          try {
            const r = await vault.verify(btn.dataset.verify)
            const color = r.integrity_status === 'verified' ? 'var(--success)' : 'var(--danger)'
            toast.success(`${r.integrity_status.toUpperCase()} — ${r.message}`)
            await loadEvidence()
          } catch (e) { toast.error(e.message) }
          finally { btn.disabled = false; btn.textContent = 'Verify' }
        })
      })

      c.querySelectorAll('[data-history]').forEach(btn => {
        btn.addEventListener('click', async () => {
          try {
            const records = await vault.getHistory(btn.dataset.history)
            const { showModal, closeModal } = await import('../components/modal.js')
            showModal({
              title: 'Evidence Access History',
              body: records.length
                ? `<div class="table-container"><table>
                    <thead><tr><th>Action</th><th>Actor</th><th>IP</th><th>Time</th></tr></thead>
                    <tbody>${records.map(r => `<tr>
                      <td>${r.action}</td><td>${r.actor_type}</td>
                      <td class="text-mono">${r.ip_address || '—'}</td>
                      <td>${formatRelative(r.accessed_at)}</td>
                    </tr>`).join('')}</tbody>
                  </table></div>`
                : '<div class="text-muted">No access records.</div>',
              confirmLabel: 'Close', onConfirm: closeModal,
            })
          } catch (e) { toast.error(e.message) }
        })
      })
    } catch (e) { toast.error(e.message) }
  }

  function showStoreModal() {
    import('../components/modal.js').then(({ showModal, closeModal }) => {
      showModal({
        title: 'Store Evidence',
        body: `
          <div class="form-group"><label class="form-label">Title *</label>
            <input class="form-input" id="ev-title" placeholder="Network capture" /></div>
          <div class="form-group"><label class="form-label">Type</label>
            <select class="form-select" id="ev-type">
              <option>event</option><option>session</option><option>network</option>
              <option>callback</option><option>screenshot</option><option>custom</option>
            </select></div>
          <div class="form-group"><label class="form-label">Source</label>
            <input class="form-input" id="ev-source" placeholder="SENTINEL" /></div>
          <div class="form-group"><label class="form-label">File (optional)</label>
            <input type="file" id="ev-file" /></div>`,
        confirmLabel: 'Store',
        onConfirm: async () => {
          const title = document.getElementById('ev-title').value.trim()
          if (!title) { toast.error('Title required.'); return }
          const fd = new FormData()
          fd.append('title', title)
          fd.append('evidence_type', document.getElementById('ev-type').value)
          fd.append('source', document.getElementById('ev-source').value || 'manual')
          fd.append('collection_method', 'manual')
          const file = document.getElementById('ev-file').files[0]
          if (file) fd.append('file', file)
          try {
            await vault.createEvidence(fd)
            toast.success('Evidence stored.')
            closeModal()
            await loadEvidence()
          } catch (e) { toast.error(e.message) }
        },
      })
    })
  }
}
