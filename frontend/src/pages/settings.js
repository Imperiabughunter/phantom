import { orgs, audit } from '../services/api.js'
import { authState, logout } from '../services/auth.js'
import { formatRelative } from '../utils/formatters.js'
import { toast } from '../utils/notifications.js'

export async function renderSettings(container) {
  container.innerHTML = `
    <div class="page-header">
      <div><h2>Settings</h2><div class="subtitle">Organisation, user, and system configuration</div></div>
    </div>
    <div class="tabs">
      <div class="tab active" data-tab="organisation">Organisation</div>
      <div class="tab" data-tab="audit">Audit Log</div>
      <div class="tab" data-tab="account">Account</div>
    </div>
    <div id="settings-content"></div>`

  let activeTab = 'organisation'
  async function loadTab(tab) {
    activeTab = tab
    const c = document.getElementById('settings-content')
    if (tab === 'organisation') await loadOrg(c)
    else if (tab === 'audit') await loadAudit(c)
    else loadAccount(c)
  }

  container.querySelectorAll('.tab').forEach(t => {
    t.addEventListener('click', () => {
      container.querySelectorAll('.tab').forEach(x => x.classList.remove('active'))
      t.classList.add('active')
      loadTab(t.dataset.tab)
    })
  })
  await loadTab('organisation')
}

async function loadOrg(c) {
  const org = authState.org
  c.innerHTML = `
    <div class="card" style="max-width:500px">
      <div class="card-title" style="margin-bottom:1rem">Organisation Details</div>
      <div class="form-group"><label class="form-label">Name</label>
        <input class="form-input" id="org-name" value="${org?.name || ''}" /></div>
      <div class="form-group"><label class="form-label">Slug</label>
        <input class="form-input" value="${org?.slug || ''}" disabled /></div>
      <div class="form-group"><label class="form-label">Organisation ID</label>
        <input class="form-input text-mono" value="${org?.id || ''}" disabled /></div>
      <button class="btn btn-primary" id="save-org-btn">Save Changes</button>
    </div>`
  document.getElementById('save-org-btn')?.addEventListener('click', async () => {
    try {
      await orgs.update(org.id, { name: document.getElementById('org-name').value })
      toast.success('Organisation updated.')
    } catch (e) { toast.error(e.message) }
  })
}

async function loadAudit(c) {
  c.innerHTML = `<div class="skeleton" style="height:200px;border-radius:8px"></div>`
  try {
    const logs = await audit.list()
    if (!logs.length) { c.innerHTML = `<div class="empty-state"><div class="empty-state-title">No audit entries.</div></div>`; return }
    c.innerHTML = `<div class="table-container"><table>
      <thead><tr><th>Action</th><th>Actor</th><th>Target</th><th>IP</th><th>Time</th></tr></thead>
      <tbody>${logs.map(l => `<tr>
        <td class="text-mono">${l.action}</td>
        <td>${l.actor_type}</td>
        <td>${l.target_type ? `${l.target_type} ${l.target_id?.slice(0,8) || ''}` : '—'}</td>
        <td class="text-mono">${l.ip_address || '—'}</td>
        <td>${formatRelative(l.created_at)}</td>
      </tr>`).join('')}</tbody>
    </table></div>`
  } catch (e) { toast.error(e.message) }
}

function loadAccount(c) {
  const user = authState.user
  c.innerHTML = `
    <div class="card" style="max-width:500px">
      <div class="card-title" style="margin-bottom:1rem">Account</div>
      <div class="form-group"><label class="form-label">Email</label>
        <input class="form-input" value="${user?.email || ''}" disabled /></div>
      <div class="form-group"><label class="form-label">Name</label>
        <input class="form-input" value="${user?.full_name || ''}" disabled /></div>
      <div class="form-group"><label class="form-label">User ID</label>
        <input class="form-input text-mono" value="${user?.id || ''}" disabled /></div>
      <button class="btn btn-danger" id="logout-btn">Sign Out</button>
    </div>`
  document.getElementById('logout-btn')?.addEventListener('click', async () => {
    await logout()
    location.reload()
  })
}
