/**
 * PHANTOM Developer Console — main entry point.
 * Client-side router without a frontend framework.
 */
import { isAuthenticated, loadSession, login, logout, authState, getStoredToken } from './services/auth.js'
import { connectWebSocket } from './services/websocket.js'
import { toast } from './utils/notifications.js'

import { renderOverview }     from './pages/overview.js'
import { renderApplications } from './pages/applications.js'
import { renderApiKeys }      from './pages/api_keys.js'
import { renderSentinel }     from './pages/sentinel.js'
import { renderGhost }        from './pages/ghost.js'
import { renderParallel }     from './pages/parallel.js'
import { renderDetective }    from './pages/detective.js'
import { renderTrace }        from './pages/trace.js'
import { renderVault }        from './pages/vault.js'
import { renderIntelligence } from './pages/intelligence.js'
import { renderNerve }        from './pages/nerve.js'
import { renderResponse }     from './pages/response_page.js'
import { renderSettings }     from './pages/settings.js'

// ── Route definitions ─────────────────────────────────────────────────────────

const ROUTES = {
  overview:     { label: 'Overview',     icon: '◉', render: renderOverview,     section: 'platform' },
  applications: { label: 'Applications', icon: '□', render: renderApplications, section: 'platform' },
  api_keys:     { label: 'API Keys',     icon: '🔑', render: renderApiKeys,     section: 'platform' },
  sentinel:     { label: 'SENTINEL',     icon: '◈', render: renderSentinel,     section: 'modules' },
  ghost:        { label: 'GHOST',        icon: '◎', render: renderGhost,        section: 'modules' },
  parallel:     { label: 'PARALLEL',     icon: '⬡', render: renderParallel,     section: 'modules' },
  detective:    { label: 'DETECTIVE',    icon: '◆', render: renderDetective,    section: 'modules' },
  trace:        { label: 'TRACE',        icon: '◉', render: renderTrace,        section: 'modules' },
  vault:        { label: 'VAULT',        icon: '⬛', render: renderVault,        section: 'modules' },
  intelligence: { label: 'INTELLIGENCE', icon: '◇', render: renderIntelligence, section: 'modules' },
  nerve:        { label: 'NERVE',        icon: '⬢', render: renderNerve,        section: 'infrastructure' },
  response:     { label: 'RESPONSE',     icon: '◩', render: renderResponse,     section: 'infrastructure' },
  settings:     { label: 'Settings',     icon: '⚙', render: renderSettings,     section: 'system' },
}

let currentPage = 'overview'

// ── Auth screen ───────────────────────────────────────────────────────────────

function renderLogin(app) {
  app.innerHTML = `
    <div class="auth-container">
      <div class="auth-card">
        <div class="auth-logo">
          <h1>PHANTOM</h1>
          <div class="tagline">Cyber Deception Platform</div>
        </div>
        <form id="login-form">
          <div class="form-group">
            <label class="form-label">Email</label>
            <input class="form-input" type="email" id="login-email" placeholder="admin@example.com" autocomplete="email" />
          </div>
          <div class="form-group">
            <label class="form-label">Password</label>
            <input class="form-input" type="password" id="login-password" autocomplete="current-password" />
          </div>
          <div id="login-error" style="color:var(--danger);font-size:0.8125rem;margin-bottom:0.75rem;display:none"></div>
          <button class="btn btn-primary" type="submit" id="login-btn" style="width:100%">Sign In</button>
        </form>
      </div>
    </div>`

  document.getElementById('login-form').addEventListener('submit', async (e) => {
    e.preventDefault()
    const btn = document.getElementById('login-btn')
    const errEl = document.getElementById('login-error')
    btn.disabled = true; btn.textContent = 'Signing in…'
    errEl.style.display = 'none'
    try {
      await login(
        document.getElementById('login-email').value,
        document.getElementById('login-password').value,
        false,
      )
      init()
    } catch (err) {
      errEl.textContent = err.message || 'Authentication failed.'
      errEl.style.display = 'block'
      btn.disabled = false; btn.textContent = 'Sign In'
    }
  })
}

// ── Shell ─────────────────────────────────────────────────────────────────────

function renderShell(app) {
  const sections = { platform: [], modules: [], infrastructure: [], system: [] }
  Object.entries(ROUTES).forEach(([key, r]) => sections[r.section].push({ key, ...r }))

  const navSections = {
    platform:       'Platform',
    modules:        'Modules',
    infrastructure: 'Infrastructure',
    system:         'System',
  }

  app.innerHTML = `
    <div class="sidebar">
      <div class="sidebar-logo">
        <span class="name">PHANTOM</span>
        <span class="version">v0.1</span>
      </div>
      <nav class="sidebar-nav">
        ${Object.entries(navSections).map(([key, label]) => `
          <div class="nav-section-label">${label}</div>
          ${sections[key].map(r => `
            <div class="nav-item${currentPage === r.key ? ' active' : ''}" data-route="${r.key}">
              <span class="icon">${r.icon}</span>${r.label}
            </div>`).join('')}
        `).join('')}
      </nav>
      <div class="sidebar-footer">
        <div class="org-name">${authState.org?.name || '—'}</div>
        <div style="font-size:0.7rem;color:var(--text-muted);margin-top:2px">${authState.user?.email || ''}</div>
      </div>
    </div>
    <div class="main-content">
      <div class="topbar">
        <span class="topbar-title" id="topbar-title">${ROUTES[currentPage]?.label || 'PHANTOM'}</span>
        <div class="topbar-spacer"></div>
        <span style="font-size:0.75rem;color:var(--text-muted)">
          ${authState.org?.name ? `Org: ${authState.org.name}` : ''}
        </span>
      </div>
      <div class="page-content" id="page-content"></div>
    </div>`

  app.querySelectorAll('[data-route]').forEach(el => {
    el.addEventListener('click', () => navigate(el.dataset.route))
  })

  navigate(currentPage, true)
}

async function navigate(page, skipHistoryPush = false) {
  if (!ROUTES[page]) page = 'overview'
  currentPage = page

  // Update nav active state
  document.querySelectorAll('.nav-item').forEach(el => {
    el.classList.toggle('active', el.dataset.route === page)
  })
  const topbar = document.getElementById('topbar-title')
  if (topbar) topbar.textContent = ROUTES[page].label

  const content = document.getElementById('page-content')
  if (!content) return

  content.onrefresh = null
  content.innerHTML = `<div style="padding:2rem 0;text-align:center;color:var(--text-muted)">Loading…</div>`
  try {
    await ROUTES[page].render(content)
  } catch (e) {
    content.innerHTML = `<div style="color:var(--danger);padding:1rem">${e.message}</div>`
    console.error(`[PHANTOM] Page error (${page}):`, e)
  }

  if (!skipHistoryPush) {
    history.pushState({ page }, '', `#${page}`)
  }
}

// Live updates: a page that can refresh quietly sets container.onrefresh. At most one refresh per half second,
// a moment after the event, because the server sends it just before it saves.
let refreshTimer = null
window.addEventListener('phantom:ws', (e) => {
  if (refreshTimer || ['connected', 'ping'].includes(e.detail.type)) return
  refreshTimer = setTimeout(() => {
    refreshTimer = null
    document.getElementById('page-content')?.onrefresh?.()
  }, 500)
})

window.addEventListener('popstate', (e) => {
  const page = e.state?.page || location.hash.slice(1) || 'overview'
  navigate(page, true)
})

// ── Bootstrap ─────────────────────────────────────────────────────────────────

async function init() {
  const app = document.getElementById('app')
  if (!app) return

  const authenticated = await loadSession()
  if (!authenticated) {
    renderLogin(app)
    return
  }

  const pageFromHash = location.hash.slice(1)
  if (pageFromHash && ROUTES[pageFromHash]) currentPage = pageFromHash

  renderShell(app)
  connectWebSocket(authState.orgId, getStoredToken())
}

init()
