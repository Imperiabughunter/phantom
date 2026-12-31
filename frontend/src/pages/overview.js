import { overview } from '../services/api.js'
import { formatRelative, statusBadge, severityBadge } from '../utils/formatters.js'
import { toast } from '../utils/notifications.js'

export async function renderOverview(container) {
  container.innerHTML = `
    <div class="page-header">
      <div><h2>Overview</h2><div class="subtitle">Platform metrics and recent activity</div></div>
      <button class="btn btn-secondary btn-sm" id="refresh-overview">↻ Refresh</button>
    </div>
    <div id="overview-content"><div class="skeleton" style="height:200px;border-radius:8px"></div></div>`

  async function load() {
    try {
      const [metrics, status] = await Promise.all([overview.metrics(), overview.systemStatus()])
      const isSimulated = status?.infrastructure?.simulated

      document.getElementById('overview-content').innerHTML = `
        <div class="stats-grid">
          ${stat(metrics.total_events, 'Total Events', 'var(--accent)')}
          ${stat(metrics.open_incidents, 'Open Incidents', 'var(--danger)')}
          ${stat(metrics.active_investigations, 'Active Investigations', 'var(--warning)')}
          ${stat(metrics.active_decoy_environments, 'Active Decoys', 'var(--success)')}
          ${stat(metrics.analysis_jobs, 'Analysis Jobs', 'var(--text-secondary)')}
          ${stat(metrics.applications, 'Applications', 'var(--text-secondary)')}
        </div>

        <div style="display:grid;grid-template-columns:1fr 1fr;gap:1rem;margin-bottom:1.5rem">
          <div class="card">
            <div class="card-header"><span class="card-title">Infrastructure</span>
              ${isSimulated ? '<span class="badge badge-simulated">MOCK</span>' : '<span class="badge badge-success">LIVE</span>'}
            </div>
            <div style="font-size:0.8125rem;color:var(--text-secondary)">
              Provider: <strong>${status?.infrastructure?.provider || '—'}</strong><br>
              AI: <strong>${status?.ai?.provider || '—'}${status?.ai?.rule_based ? ' (rule-based)' : ''}</strong><br>
              Redis: <strong>${status?.redis?.available ? '✓ Connected' : '✗ Unavailable'}</strong><br>
              Environment: <strong>${status?.environment || '—'}</strong>
            </div>
          </div>
          <div class="card">
            <div class="card-header"><span class="card-title">Event Severity Distribution</span></div>
            ${Object.entries(metrics.severity_distribution || {}).map(([sev, count]) =>
              `<div style="display:flex;align-items:center;gap:8px;margin-bottom:4px;font-size:0.8125rem">
                ${severityBadge(sev)}<span>${count}</span>
              </div>`).join('') || '<div class="text-muted" style="font-size:0.8125rem">No events yet.</div>'}
          </div>
        </div>

        <div class="card">
          <div class="card-header"><span class="card-title">Recent Activity</span></div>
          <div class="activity-feed">
            ${(metrics.recent_activity || []).slice(0, 10).map(a => `
              <div class="activity-item">
                <div class="activity-dot"></div>
                <div class="activity-text">${a.action}</div>
                <div class="activity-time">${formatRelative(a.timestamp)}</div>
              </div>`).join('') || '<div class="empty-state"><div class="empty-state-title">No activity yet.</div></div>'}
          </div>
        </div>`
    } catch (e) {
      toast.error('Failed to load overview: ' + e.message)
    }
  }

  document.getElementById('refresh-overview')?.addEventListener('click', load)
  container.onrefresh = load
  await load()
}

function stat(value, label, color) {
  return `<div class="stat-card">
    <div class="stat-value" style="color:${color}">${value ?? 0}</div>
    <div class="stat-label">${label}</div>
  </div>`
}
