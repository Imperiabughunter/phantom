import { nerve } from '../services/api.js'
import { formatRelative, statusBadge } from '../utils/formatters.js'
import { toast } from '../utils/notifications.js'

export async function renderNerve(container) {
  container.innerHTML = `
    <div class="page-header">
      <div><h2>NERVE</h2><div class="subtitle">Infrastructure orchestration</div></div>
      <div style="display:flex;gap:0.5rem">
        <button class="btn btn-secondary btn-sm" id="nerve-refresh">↻ Refresh</button>
        <button class="btn btn-secondary btn-sm" id="nerve-cleanup">Run Cleanup</button>
      </div>
    </div>
    <div id="nerve-health-panel" class="card" style="margin-bottom:1.5rem">
      <div class="skeleton" style="height:60px;border-radius:4px"></div>
    </div>
    <div class="tabs">
      <div class="tab active" data-tab="resources">Resources</div>
      <div class="tab" data-tab="operations">Operations</div>
    </div>
    <div id="nerve-content"></div>`

  let activeTab = 'resources'

  async function loadHealth() {
    try {
      const h = await nerve.health()
      const isSimulated = h.is_simulated
      document.getElementById('nerve-health-panel').innerHTML = `
        <div style="display:flex;align-items:center;gap:1.5rem;flex-wrap:wrap">
          <div>
            <div class="text-muted" style="font-size:0.7rem;text-transform:uppercase;letter-spacing:0.05em">Provider</div>
            <div style="font-weight:600">${h.provider}</div>
          </div>
          <div>
            <div class="text-muted" style="font-size:0.7rem;text-transform:uppercase;letter-spacing:0.05em">Status</div>
            ${statusBadge(h.status)}
          </div>
          ${isSimulated ? '<span class="badge badge-simulated">⚠ SIMULATED INFRASTRUCTURE</span>' : '<span class="badge badge-success">LIVE INFRASTRUCTURE</span>'}
          <div class="text-muted" style="font-size:0.8125rem;flex:1">${h.message}</div>
        </div>`
    } catch (e) {
      document.getElementById('nerve-health-panel').innerHTML =
        `<div class="text-danger">Health check failed: ${e.message}</div>`
    }
  }

  async function loadTab(tab) {
    activeTab = tab
    const c = document.getElementById('nerve-content')
    c.innerHTML = `<div class="skeleton" style="height:200px;border-radius:8px"></div>`
    if (tab === 'resources') await loadResources(c)
    else await loadOperations(c)
  }

  container.querySelectorAll('.tab').forEach(t => {
    t.addEventListener('click', () => {
      container.querySelectorAll('.tab').forEach(x => x.classList.remove('active'))
      t.classList.add('active')
      loadTab(t.dataset.tab)
    })
  })

  document.getElementById('nerve-refresh')?.addEventListener('click', async () => {
    await loadHealth()
    await loadTab(activeTab)
  })

  document.getElementById('nerve-cleanup')?.addEventListener('click', async () => {
    try {
      const r = await nerve.cleanup()
      toast.success(`Cleanup complete. Terminated: ${r.terminated?.length || 0} environments.`)
      await loadTab(activeTab)
    } catch (e) { toast.error(e.message) }
  })

  await Promise.all([loadHealth(), loadTab('resources')])
}

async function loadResources(c) {
  try {
    const data = await nerve.listResources()
    const items = data.items || []
    if (!items.length) {
      c.innerHTML = `<div class="empty-state"><div class="empty-state-title">No infrastructure resources tracked.</div></div>`
      return
    }
    c.innerHTML = `<div class="table-container"><table>
      <thead><tr><th>Name</th><th>Type</th><th>Provider</th><th>Status</th><th>Purpose</th><th>Provider ID</th><th>Created</th></tr></thead>
      <tbody>${items.map(r => `<tr>
        <td>${r.name}</td>
        <td>${r.resource_type}</td>
        <td>${r.provider} ${r.is_simulated ? '<span class="badge badge-simulated">SIM</span>' : ''}</td>
        <td>${statusBadge(r.status)}</td>
        <td>${r.purpose}</td>
        <td class="text-mono">${r.provider_id ? r.provider_id.slice(0, 16) + '…' : '—'}</td>
        <td>${formatRelative(r.created_at)}</td>
      </tr>`).join('')}</tbody>
    </table></div>`
  } catch (e) { toast.error(e.message) }
}

async function loadOperations(c) {
  try {
    const data = await nerve.listOperations()
    const items = data.items || []
    if (!items.length) {
      c.innerHTML = `<div class="empty-state"><div class="empty-state-title">No infrastructure operations recorded.</div></div>`
      return
    }
    c.innerHTML = `<div class="table-container"><table>
      <thead><tr><th>Operation</th><th>Status</th><th>Provider</th><th>Duration</th><th>Error</th><th>Completed</th></tr></thead>
      <tbody>${items.map(o => `<tr>
        <td class="text-mono">${o.operation}</td>
        <td>${statusBadge(o.status)}</td>
        <td>${o.provider} ${o.is_simulated ? '<span class="badge badge-simulated">SIM</span>' : ''}</td>
        <td>${o.duration_ms ? o.duration_ms.toFixed(0) + 'ms' : '—'}</td>
        <td class="text-danger" style="max-width:200px;overflow:hidden;text-overflow:ellipsis">${o.error_message ? o.error_message.slice(0, 60) : '—'}</td>
        <td>${formatRelative(o.completed_at)}</td>
      </tr>`).join('')}</tbody>
    </table></div>`
  } catch (e) { toast.error(e.message) }
}
