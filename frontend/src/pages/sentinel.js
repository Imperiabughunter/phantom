import { sentinel } from '../services/api.js'
import { formatRelative, severityBadge, statusBadge, truncate } from '../utils/formatters.js'
import { toast } from '../utils/notifications.js'
import { showModal, closeModal } from '../components/modal.js'

export async function renderSentinel(container) {
  container.innerHTML = `
    <div class="page-header">
      <div><h2>SENTINEL</h2><div class="subtitle">Event detection and incident management</div></div>
      <div style="display:flex;gap:0.5rem">
        <button class="btn btn-secondary btn-sm" id="sentinel-refresh">↻ Refresh</button>
        <button class="btn btn-primary btn-sm" id="submit-event-btn">+ Submit Event</button>
      </div>
    </div>
    <div class="tabs">
      <div class="tab active" data-tab="incidents">Incidents</div>
      <div class="tab" data-tab="events">Events</div>
      <div class="tab" data-tab="rules">Detection Rules</div>
    </div>
    <div id="sentinel-tab-content"></div>`

  let activeTab = 'incidents'

  async function loadTab(tab, quiet = false) {
    activeTab = tab
    const c = document.getElementById('sentinel-tab-content')
    if (!quiet) c.innerHTML = `<div class="skeleton" style="height:200px;border-radius:8px"></div>`
    const next = document.createElement('div')
    if (tab === 'incidents') await loadIncidents(next)
    else if (tab === 'events') await loadEvents(next)
    else await loadRules(next)
    // Another tab may have been opened meanwhile, and a failed refresh leaves nothing to show.
    if (tab === activeTab && (!quiet || next.hasChildNodes())) c.replaceChildren(next)
  }

  container.querySelectorAll('.tab').forEach(t => {
    t.addEventListener('click', () => {
      container.querySelectorAll('.tab').forEach(x => x.classList.remove('active'))
      t.classList.add('active')
      loadTab(t.dataset.tab)
    })
  })

  document.getElementById('sentinel-refresh')?.addEventListener('click', () => loadTab(activeTab))
  document.getElementById('submit-event-btn')?.addEventListener('click', showSubmitEventModal)
  container.onrefresh = () => loadTab(activeTab, true)
  await loadTab('incidents')
}

async function loadIncidents(c) {
  try {
    const data = await sentinel.listIncidents()
    const items = data.items || []
    if (!items.length) { c.innerHTML = emptyState('No incidents recorded.'); return }
    c.innerHTML = `
      <div class="table-container"><table>
        <thead><tr>
          <th>Title</th><th>Severity</th><th>Status</th><th>Risk</th><th>Source IPs</th><th>Created</th><th>Actions</th>
        </tr></thead>
        <tbody>${items.map(inc => `
          <tr>
            <td>${truncate(inc.title, 50)}</td>
            <td>${severityBadge(inc.severity)}</td>
            <td>${statusBadge(inc.status)}</td>
            <td><span class="sev-${riskClass(inc.risk_score)}">${(inc.risk_score * 100).toFixed(0)}%</span></td>
            <td class="text-mono">${(inc.source_ips || []).slice(0, 2).join(', ') || '—'}</td>
            <td>${formatRelative(inc.created_at)}</td>
            <td style="display:flex;gap:4px">
              ${inc.investigation_id
                ? `<span class="badge badge-success">Investigating</span>`
                : `<button class="btn btn-secondary btn-sm" data-investigate="${inc.id}">Investigate</button>`}
            </td>
          </tr>`).join('')}
        </tbody>
      </table></div>`

    c.querySelectorAll('[data-investigate]').forEach(btn => {
      btn.addEventListener('click', async () => {
        btn.disabled = true; btn.textContent = '...'
        try {
          await sentinel.investigate(btn.dataset.investigate)
          toast.success('Investigation started.')
          loadIncidents(c)
        } catch (e) { toast.error(e.message); btn.disabled = false; btn.textContent = 'Investigate' }
      })
    })
  } catch (e) { toast.error(e.message); c.innerHTML = emptyState('Failed to load incidents.') }
}

async function loadEvents(c) {
  try {
    const data = await sentinel.listEvents()
    const items = data.items || []
    if (!items.length) { c.innerHTML = emptyState('No events recorded.'); return }
    c.innerHTML = `
      <div class="table-container"><table>
        <thead><tr><th>Type</th><th>Severity</th><th>Source IP</th><th>Risk</th><th>Status</th><th>Created</th></tr></thead>
        <tbody>${items.map(ev => `
          <tr>
            <td class="text-mono">${ev.event_type}</td>
            <td>${severityBadge(ev.severity)}</td>
            <td class="text-mono">${ev.source_ip || '—'}</td>
            <td>${(ev.risk_score * 100).toFixed(0)}%</td>
            <td>${statusBadge(ev.status)}</td>
            <td>${formatRelative(ev.created_at)}</td>
          </tr>`).join('')}
        </tbody>
      </table></div>`
  } catch (e) { toast.error(e.message) }
}

async function loadRules(c) {
  try {
    const rules = await sentinel.listRules()
    if (!rules.length) { c.innerHTML = emptyState('No detection rules configured.'); return }
    c.innerHTML = `
      <div class="table-container"><table>
        <thead><tr><th>Name</th><th>Type</th><th>Severity</th><th>Risk Score</th><th>System</th></tr></thead>
        <tbody>${rules.map(r => `
          <tr>
            <td>${r.name}</td>
            <td class="text-mono">${r.rule_type}</td>
            <td>${severityBadge(r.severity)}</td>
            <td>${(r.risk_score * 100).toFixed(0)}%</td>
            <td>${r.is_system ? '✓' : ''}</td>
          </tr>`).join('')}
        </tbody>
      </table></div>`
  } catch (e) { toast.error(e.message) }
}

function showSubmitEventModal() {
  showModal({
    title: 'Submit Security Event',
    body: `
      <div class="form-group"><label class="form-label">Event Type *</label>
        <select class="form-select" id="ev-type">
          <option>authentication_failure</option>
          <option>http_request</option>
          <option>endpoint_enumeration</option>
          <option>threat_indicator_match</option>
          <option>suspicious_file_submission</option>
          <option>unusual_connection</option>
        </select></div>
      <div class="form-group"><label class="form-label">Source IP</label>
        <input class="form-input" id="ev-ip" placeholder="e.g. 203.0.113.42" /></div>
      <div class="form-group"><label class="form-label">Severity</label>
        <select class="form-select" id="ev-sev">
          <option>info</option><option>low</option><option selected>medium</option>
          <option>high</option><option>critical</option>
        </select></div>
      <div class="form-group"><label class="form-label">Destination / Endpoint</label>
        <input class="form-input" id="ev-dest" placeholder="/api/admin" /></div>`,
    confirmLabel: 'Submit',
    onConfirm: async () => {
      try {
        await sentinel.submitEvent({
          event_type: document.getElementById('ev-type').value,
          source_ip: document.getElementById('ev-ip').value || null,
          severity: document.getElementById('ev-sev').value,
          destination: document.getElementById('ev-dest').value || null,
          request_metadata: {},
        })
        toast.success('Event submitted.')
        closeModal()
      } catch (e) { toast.error(e.message) }
    },
  })
}

function riskClass(score) {
  if (score >= 0.8) return 'critical'
  if (score >= 0.6) return 'high'
  if (score >= 0.4) return 'medium'
  return 'low'
}

function emptyState(msg) {
  return `<div class="empty-state"><div class="empty-state-title">${msg}</div></div>`
}
