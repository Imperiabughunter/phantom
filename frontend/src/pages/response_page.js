import { response } from '../services/api.js'
import { formatRelative, statusBadge } from '../utils/formatters.js'
import { toast } from '../utils/notifications.js'

export async function renderResponse(container) {
  container.innerHTML = `
    <div class="page-header">
      <div><h2>RESPONSE</h2><div class="subtitle">Defensive recommendations and approval workflow</div></div>
      <button class="btn btn-secondary btn-sm" id="resp-refresh">↻ Refresh</button>
    </div>
    <div class="tabs">
      <div class="tab active" data-tab="actions">Actions</div>
      <div class="tab" data-tab="recommendations">Recommendations</div>
    </div>
    <div id="resp-content"></div>`

  let activeTab = 'actions'

  async function loadTab(tab) {
    activeTab = tab
    const c = document.getElementById('resp-content')
    c.innerHTML = `<div class="skeleton" style="height:200px;border-radius:8px"></div>`
    if (tab === 'actions') await loadActions(c)
    else await loadRecommendations(c)
  }

  container.querySelectorAll('.tab').forEach(t => {
    t.addEventListener('click', () => {
      container.querySelectorAll('.tab').forEach(x => x.classList.remove('active'))
      t.classList.add('active')
      loadTab(t.dataset.tab)
    })
  })

  document.getElementById('resp-refresh')?.addEventListener('click', () => loadTab(activeTab))
  await loadTab('actions')
}

async function loadActions(c) {
  try {
    const data = await response.listActions()
    const items = data.items || []
    if (!items.length) {
      c.innerHTML = `<div class="empty-state">
        <div class="empty-state-icon">🛡</div>
        <div class="empty-state-title">No response actions yet.</div>
        <div class="empty-state-desc">Generate an intelligence report and create recommendations to produce actions.</div>
      </div>`
      return
    }
    c.innerHTML = `<div class="table-container"><table>
      <thead><tr><th>Title</th><th>Type</th><th>Risk</th><th>Status</th><th>Production Impact</th><th>Created</th><th>Actions</th></tr></thead>
      <tbody>${items.map(a => `<tr>
        <td>${a.title}</td>
        <td class="text-mono">${a.action_type}</td>
        <td><span class="badge badge-${a.risk_classification === 'high' || a.risk_classification === 'critical' ? 'high' : 'muted'}">${a.risk_classification}</span></td>
        <td>${statusBadge(a.status)}</td>
        <td>${a.is_production_impacting ? '<span class="badge badge-warning">Yes</span>' : '<span class="badge badge-muted">No</span>'}</td>
        <td>${formatRelative(a.created_at)}</td>
        <td style="display:flex;gap:4px">
          ${a.status === 'pending_approval' ? `
            <button class="btn btn-primary btn-sm" data-approve="${a.id}">Approve</button>
            <button class="btn btn-danger btn-sm" data-reject="${a.id}">Reject</button>` : ''}
          ${a.status === 'approved' ? `<button class="btn btn-primary btn-sm" data-execute="${a.id}">Execute</button>` : ''}
          ${a.status === 'completed' ? '<span class="badge badge-success">Done</span>' : ''}
        </td>
      </tr>`).join('')}</tbody>
    </table></div>`

    c.querySelectorAll('[data-approve]').forEach(btn => {
      btn.addEventListener('click', async () => {
        btn.disabled = true
        try { await response.approve(btn.dataset.approve); toast.success('Approved.'); loadActions(c) }
        catch (e) { toast.error(e.message); btn.disabled = false }
      })
    })
    c.querySelectorAll('[data-reject]').forEach(btn => {
      btn.addEventListener('click', async () => {
        const reason = prompt('Rejection reason (optional):')
        try { await response.reject(btn.dataset.reject, reason || ''); toast.info('Rejected.'); loadActions(c) }
        catch (e) { toast.error(e.message) }
      })
    })
    c.querySelectorAll('[data-execute]').forEach(btn => {
      btn.addEventListener('click', async () => {
        btn.disabled = true
        try { await response.execute(btn.dataset.execute); toast.success('Executed.'); loadActions(c) }
        catch (e) { toast.error(e.message); btn.disabled = false }
      })
    })
  } catch (e) { toast.error(e.message) }
}

async function loadRecommendations(c) {
  try {
    const data = await response.listRecommendations()
    const items = data.items || []
    if (!items.length) {
      c.innerHTML = `<div class="empty-state"><div class="empty-state-title">No recommendations.</div></div>`
      return
    }
    c.innerHTML = `<div class="table-container"><table>
      <thead><tr><th>Title</th><th>Source</th><th>Risk</th><th>Status</th><th>Created</th><th>Actions</th></tr></thead>
      <tbody>${items.map(r => `<tr>
        <td>${r.title}</td>
        <td>${r.source}</td>
        <td><span class="badge badge-${r.risk_classification === 'high' ? 'high' : 'muted'}">${r.risk_classification}</span></td>
        <td>${statusBadge(r.status)}</td>
        <td>${formatRelative(r.created_at)}</td>
        <td>${r.status === 'pending' ? `<button class="btn btn-primary btn-sm" data-create-action="${r.id}">Create Action</button>` : '—'}</td>
      </tr>`).join('')}</tbody>
    </table></div>`

    c.querySelectorAll('[data-create-action]').forEach(btn => {
      btn.addEventListener('click', async () => {
        btn.disabled = true
        try {
          await response.createActionFromRecommendation(btn.dataset.createAction)
          toast.success('Action created.')
          loadActions(c)
        } catch (e) { toast.error(e.message); btn.disabled = false }
      })
    })
  } catch (e) { toast.error(e.message) }
}
