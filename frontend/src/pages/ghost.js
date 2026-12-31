import { ghost } from '../services/api.js'
import { escapeHtml, formatDate, formatRelative, statusBadge } from '../utils/formatters.js'
import { toast } from '../utils/notifications.js'
import { showModal, closeModal } from '../components/modal.js'

export async function renderGhost(container) {
  container.innerHTML = `
    <div class="page-header">
      <div><h2>GHOST</h2><div class="subtitle">Cyber deception orchestration</div></div>
      <div style="display:flex;gap:0.5rem">
        <button class="btn btn-secondary btn-sm" id="ghost-refresh">↻ Refresh</button>
        <button class="btn btn-primary btn-sm" id="create-profile-btn">+ New Profile</button>
      </div>
    </div>
    <div class="tabs">
      <div class="tab active" data-tab="environments">Environments</div>
      <div class="tab" data-tab="profiles">Profiles</div>
      <div class="tab" data-tab="sessions">Sessions</div>
    </div>
    <div id="ghost-content"></div>`

  let activeTab = 'environments'

  async function loadTab(tab, quiet = false) {
    activeTab = tab
    const c = document.getElementById('ghost-content')
    if (!quiet) c.innerHTML = `<div class="skeleton" style="height:200px;border-radius:8px"></div>`
    const next = document.createElement('div')
    if (tab === 'environments') await loadEnvironments(next)
    else if (tab === 'profiles') await loadProfiles(next)
    else await loadSessions(next)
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

  document.getElementById('ghost-refresh')?.addEventListener('click', () => loadTab(activeTab))
  document.getElementById('create-profile-btn')?.addEventListener('click', () =>
    showCreateProfileModal(() => loadTab('profiles'))
  )
  container.onrefresh = () => { loadTab(activeTab, true); refreshSession() }
  await loadTab('environments')
}

async function loadEnvironments(c) {
  try {
    const [envData, profData] = await Promise.all([ghost.listEnvironments(), ghost.listProfiles()])
    const envs = envData.items || []
    const profiles = profData.items || []

    c.innerHTML = `
      <div style="display:flex;justify-content:flex-end;margin-bottom:1rem">
        <button class="btn btn-primary btn-sm" id="provision-env-btn">+ Provision Environment</button>
      </div>
      ${!envs.length ? `<div class="empty-state">
        <div class="empty-state-icon">🛡</div>
        <div class="empty-state-title">No decoy environments running.</div>
        <div class="empty-state-desc">Create a profile then provision an environment.</div>
      </div>` :
      `<div class="table-container"><table>
        <thead><tr><th>ID</th><th>Profile</th><th>Provider</th><th>Status</th><th>IP Address</th><th>Sessions</th><th>Actions</th></tr></thead>
        <tbody>${envs.map(env => `<tr>
          <td class="text-mono" style="font-size:0.75rem">${env.id.slice(0,12)}…</td>
          <td>${env.profile_id.slice(0,8)}…</td>
          <td>${env.provider} ${env.is_simulated ? '<span class="badge badge-simulated">MOCK</span>' : ''}</td>
          <td>${statusBadge(env.status)}</td>
          <td class="text-mono">${escapeHtml(env.exposed_ports.find(p => p.address)?.address || env.ip_address || '—')}</td>
          <td>${env.session_count}</td>
          <td style="display:flex;gap:4px">
            ${env.status === 'running' ? `
              <button class="btn btn-secondary btn-sm" data-reset="${env.id}">Reset</button>
              <button class="btn btn-danger btn-sm" data-terminate="${env.id}">Terminate</button>` : ''}
          </td>
        </tr>`).join('')}</tbody>
      </table></div>`}

      <div id="env-actions-feedback"></div>`

    c.querySelector('#provision-env-btn')?.addEventListener('click', () =>
      showProvisionModal(profiles, () => loadEnvironments(c))
    )
    c.querySelectorAll('[data-reset]').forEach(btn => {
      btn.addEventListener('click', async () => {
        btn.disabled = true
        try { await ghost.resetEnvironment(btn.dataset.reset); toast.success('Reset initiated.'); loadEnvironments(c) }
        catch (e) { toast.error(e.message); btn.disabled = false }
      })
    })
    c.querySelectorAll('[data-terminate]').forEach(btn => {
      btn.addEventListener('click', async () => {
        if (!confirm('Terminate this environment?')) return
        btn.disabled = true
        try { await ghost.terminateEnvironment(btn.dataset.terminate); toast.success('Terminated.'); loadEnvironments(c) }
        catch (e) { toast.error(e.message); btn.disabled = false }
      })
    })
  } catch (e) { toast.error(e.message) }
}

async function loadProfiles(c) {
  try {
    const data = await ghost.listProfiles()
    const profiles = data.items || []
    if (!profiles.length) {
      c.innerHTML = `<div class="empty-state"><div class="empty-state-title">No decoy profiles. Create one to get started.</div></div>`
      return
    }
    c.innerHTML = `<div class="table-container"><table>
      <thead><tr><th>Name</th><th>Type</th><th>OS Image</th><th>Egress</th><th>Lifetime</th><th>Created</th></tr></thead>
      <tbody>${profiles.map(p => `<tr>
        <td><strong>${p.name}</strong></td>
        <td><span class="badge badge-info">${p.environment_type}</span></td>
        <td class="text-mono">${p.os_image}</td>
        <td>${p.egress_policy}</td>
        <td>${p.lifetime_minutes}m</td>
        <td>${formatRelative(p.created_at)}</td>
      </tr>`).join('')}</tbody>
    </table></div>`
  } catch (e) { toast.error(e.message) }
}

async function loadSessions(c) {
  try {
    const data = await ghost.listSessions()
    const sessions = data.items || []
    if (!sessions.length) {
      c.innerHTML = `<div class="empty-state"><div class="empty-state-title">No decoy sessions recorded.</div></div>`
      return
    }
    c.innerHTML = `<div class="table-container"><table>
      <thead><tr><th>Source IP</th><th>Protocol</th><th>Status</th><th>Activities</th><th>Duration</th><th>Started</th><th></th></tr></thead>
      <tbody>${sessions.map(s => `<tr>
        <td class="text-mono">${escapeHtml(s.source_ip)}</td>
        <td>${s.protocol}</td>
        <td>${statusBadge(s.status)}</td>
        <td>${s.activity_count}</td>
        <td>${s.duration_seconds ? s.duration_seconds + 's' : '—'}</td>
        <td>${formatRelative(s.created_at)}</td>
        <td><button class="btn btn-secondary btn-sm" data-session="${s.id}">View</button></td>
      </tr>`).join('')}</tbody>
    </table></div>`
    c.querySelectorAll('[data-session]').forEach(btn => btn.addEventListener('click', () =>
      showSession(sessions.find(s => s.id === btn.dataset.session))))
  } catch (e) { toast.error(e.message) }
}

async function showSession(session) {
  try {
    const activity = await ghost.getSessionActivity(session.id)
    showModal({
      title: `Session from ${escapeHtml(session.source_ip)}`,
      body: `${session.user_agent ? `<p class="text-mono">${escapeHtml(session.user_agent)}</p>` : ''}
        <div class="table-container" id="session-activity" data-id="${session.id}" style="max-height:55vh;overflow:auto"><table>
        <thead><tr><th>Time</th><th>What</th><th>Details</th></tr></thead>
        <tbody>${activityRows(activity)}</tbody></table></div>
        ${session.activity_count > activity.length ? `<p>Only the first ${activity.length} of ${session.activity_count} actions were kept.</p>` : ''}`,
      confirmLabel: 'Close',
      onConfirm: closeModal,
    })
  } catch (e) { toast.error(e.message) }
}

const activityRows = (activity) => activity.map(a => `<tr>
  <td>${formatDate(a.timestamp)}</td>
  <td>${escapeHtml(a.activity_type)}</td>
  <td class="text-mono" style="overflow-wrap:anywhere">${describe(a.details)}</td>
</tr>`).join('')

async function refreshSession() {
  const box = document.getElementById('session-activity')
  if (!box) return
  try {
    box.querySelector('tbody').innerHTML = activityRows(await ghost.getSessionActivity(box.dataset.id))
    box.scrollTop = box.scrollHeight
  } catch { /* the next update tries again */ }
}

function describe({ user_agent, method, path, status, ...rest }) {
  const request = path ? [method, path, status && `→ ${status}`].filter(Boolean).join(' ') : ''
  return [request, ...Object.entries(rest).map(([k, v]) => `${k}: ${v}`)].filter(Boolean).map(escapeHtml).join('<br>')
}

function showCreateProfileModal(onDone) {
  showModal({
    title: 'Create Decoy Profile',
    body: `
      <div class="form-group"><label class="form-label">Name *</label>
        <input class="form-input" id="prof-name" placeholder="Web Application Decoy" /></div>
      <div class="form-group"><label class="form-label">Environment Type</label>
        <select class="form-select" id="prof-type">
          <option>web_app</option><option>api_server</option>
          <option>database</option><option>ssh_server</option><option>custom</option>
        </select></div>
      <div class="form-group"><label class="form-label">Egress Policy</label>
        <select class="form-select" id="prof-egress">
          <option value="blocked">blocked (recommended)</option>
          <option value="monitored">monitored</option>
        </select></div>
      <div class="form-group"><label class="form-label">Lifetime (minutes)</label>
        <input class="form-input" id="prof-lifetime" type="number" value="120" min="5" max="1440" /></div>
      <div class="form-group"><label class="form-label" for="prof-cleanup">When it ends</label>
        <select class="form-select" id="prof-cleanup">
          <option value="snapshot">save a snapshot as evidence if it was visited</option>
          <option value="terminate">wipe it, keep only the recorded actions</option>
        </select></div>`,
    confirmLabel: 'Create',
    onConfirm: async () => {
      const name = document.getElementById('prof-name').value.trim()
      if (!name) { toast.error('Name is required.'); return }
      try {
        await ghost.createProfile({
          name,
          environment_type: document.getElementById('prof-type').value,
          egress_policy: document.getElementById('prof-egress').value.split(' ')[0],
          cleanup_policy: document.getElementById('prof-cleanup').value,
          lifetime_minutes: parseInt(document.getElementById('prof-lifetime').value) || 120,
        })
        toast.success('Profile created.')
        closeModal()
        onDone()
      } catch (e) { toast.error(e.message) }
    },
  })
}

function showProvisionModal(profiles, onDone) {
  if (!profiles.length) { toast.warning('Create a decoy profile first.'); return }
  showModal({
    title: 'Provision Decoy Environment',
    body: `
      <div class="research-banner">
        <strong>Infrastructure note:</strong> When <code>PHANTOM_INFRA_PROVIDER=mock</code>
        (the default), environments are provisioned in-process with no real microVMs.
        Set <code>PHANTOM_INFRA_PROVIDER=virtax</code> and configure <code>VIRTAX_API</code>
        to provision real microVMs on a Virtax cluster.
      </div>
      <div class="form-group"><label class="form-label">Select Profile *</label>
        <select class="form-select" id="env-profile">
          ${profiles.map(p => `<option value="${p.id}">${p.name} (${p.environment_type})</option>`).join('')}
        </select></div>`,
    confirmLabel: 'Provision',
    onConfirm: async () => {
      try {
        const env = await ghost.createEnvironment({
          profile_id: document.getElementById('env-profile').value,
        })
        toast.success(`Environment ${env.id.slice(0, 8)}… provisioned (${env.provider}${env.is_simulated ? ' — mock provider' : ''}).`)
        closeModal()
        onDone()
      } catch (e) { toast.error(e.message) }
    },
  })
}
