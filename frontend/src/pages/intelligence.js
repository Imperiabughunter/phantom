import { intelligence, response } from '../services/api.js'
import { formatRelative, confidenceBar } from '../utils/formatters.js'
import { toast } from '../utils/notifications.js'
import { showModal, closeModal } from '../components/modal.js'

export async function renderIntelligence(container) {
  container.innerHTML = `
    <div class="page-header">
      <div><h2>INTELLIGENCE</h2><div class="subtitle">AI-orchestrated threat analysis and reporting</div></div>
      <div style="display:flex;gap:0.5rem">
        <button class="btn btn-secondary btn-sm" id="intel-refresh">↻ Refresh</button>
        <button class="btn btn-primary btn-sm" id="gen-report-btn">+ Generate Report</button>
      </div>
    </div>
    <div id="ai-provider-status" class="card" style="margin-bottom:1rem"></div>
    <div id="intel-content">
      <div class="skeleton" style="height:200px;border-radius:8px"></div>
    </div>`

  async function loadProviderStatus() {
    try {
      const s = await intelligence.providerStatus()
      document.getElementById('ai-provider-status').innerHTML = `
        <div style="display:flex;align-items:center;gap:1rem;font-size:0.8125rem">
          <div>Provider: <strong>${s.provider}</strong></div>
          <div>Model: <strong>${s.model || 'n/a'}</strong></div>
          ${s.is_rule_based ? '<span class="badge badge-simulated">RULE-BASED FALLBACK</span>' : '<span class="badge badge-success">AI Provider Active</span>'}
          <div class="text-muted" style="flex:1">${s.note || ''}</div>
        </div>`
    } catch {}
  }

  document.getElementById('intel-refresh')?.addEventListener('click', loadReports)
  document.getElementById('gen-report-btn')?.addEventListener('click', showGenerateModal)

  await Promise.all([loadProviderStatus(), loadReports()])

  async function loadReports() {
    const c = document.getElementById('intel-content')
    c.innerHTML = `<div class="skeleton" style="height:200px;border-radius:8px"></div>`
    try {
      const data = await intelligence.listReports()
      const reports = data.items || []
      if (!reports.length) {
        c.innerHTML = `<div class="empty-state">
          <div class="empty-state-icon">🧠</div>
          <div class="empty-state-title">No intelligence reports generated.</div>
          <div class="empty-state-desc">Generate a report from an incident or investigation.</div>
        </div>`
        return
      }
      c.innerHTML = `<div class="table-container"><table>
        <thead><tr><th>Report Type</th><th>Provider</th><th>Confidence</th><th>Summary</th><th>Created</th><th>Actions</th></tr></thead>
        <tbody>${reports.map(r => `<tr>
          <td><span class="badge badge-info">${r.report_type}</span></td>
          <td>${r.provider} ${r.is_rule_based ? '<span class="badge badge-simulated">RB</span>' : ''}</td>
          <td>${confidenceBar(r.confidence)}</td>
          <td style="max-width:300px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${r.executive_summary?.slice(0, 80) || '—'}</td>
          <td>${formatRelative(r.created_at)}</td>
          <td style="display:flex;gap:4px">
            <button class="btn btn-secondary btn-sm" data-view-report="${r.id}">View</button>
            <button class="btn btn-secondary btn-sm" data-create-recs="${r.id}">→ Actions</button>
          </td>
        </tr>`).join('')}</tbody>
      </table></div>`

      c.querySelectorAll('[data-view-report]').forEach(btn => {
        btn.addEventListener('click', () => showReportDetail(btn.dataset.viewReport))
      })
      c.querySelectorAll('[data-create-recs]').forEach(btn => {
        btn.addEventListener('click', async () => {
          btn.disabled = true
          try {
            const recs = await response.createRecsFromReport(btn.dataset.createRecs)
            toast.success(`${recs.length} recommendation(s) created.`)
          } catch (e) { toast.error(e.message) }
          finally { btn.disabled = false }
        })
      })
    } catch (e) { toast.error(e.message) }
  }

  function showGenerateModal() {
    showModal({
      title: 'Generate Intelligence Report',
      body: `
        <div class="form-group"><label class="form-label">Report Type</label>
          <select class="form-select" id="report-type">
            <option value="incident_summary">Incident Summary</option>
            <option value="behaviour_analysis">Behaviour Analysis</option>
            <option value="technique_mapping">Technique Mapping</option>
            <option value="threat_report">Threat Report</option>
            <option value="recommendations">Recommendations</option>
          </select></div>
        <div class="form-group"><label class="form-label">Incident ID (optional)</label>
          <input class="form-input" id="report-incident-id" placeholder="Leave blank for investigation-only" /></div>
        <div class="form-group"><label class="form-label">Investigation ID (optional)</label>
          <input class="form-input" id="report-inv-id" placeholder="investigation UUID" /></div>
        <div class="text-muted" style="font-size:0.75rem">Reports are grounded in stored evidence. Unknowns and alternative explanations are explicitly stated.</div>`,
      confirmLabel: 'Generate',
      onConfirm: async () => {
        const incId = document.getElementById('report-incident-id').value.trim()
        const invId = document.getElementById('report-inv-id').value.trim()
        if (!incId && !invId) { toast.error('Provide an incident ID or investigation ID.'); return }
        try {
          await intelligence.generateReport({
            report_type: document.getElementById('report-type').value,
            incident_id: incId || null,
            investigation_id: invId || null,
          })
          toast.success('Report generated.')
          closeModal()
          loadReports()
        } catch (e) { toast.error(e.message) }
      },
    })
  }

  async function showReportDetail(reportId) {
    try {
      const r = await intelligence.getReport(reportId)
      showModal({
        title: `${r.report_type.replace('_', ' ').toUpperCase()} — ${formatRelative(r.created_at)}`,
        body: `
          ${r.is_rule_based ? '<div class="badge badge-simulated" style="margin-bottom:0.75rem">RULE-BASED ANALYSIS — Not AI-generated</div>' : ''}
          <div class="detail-section-title">Executive Summary</div>
          <p style="font-size:0.8125rem;margin-bottom:1rem">${r.executive_summary || '—'}</p>
          <div class="detail-section-title">Confidence</div>
          <div style="margin-bottom:1rem">${confidenceBar(r.confidence)}</div>
          <div class="detail-section-title">Possible Techniques (${r.possible_techniques?.length || 0})</div>
          <div style="margin-bottom:1rem">${(r.possible_techniques || []).slice(0, 5).map(t =>
            `<div style="font-size:0.8125rem;margin-bottom:4px"><strong>${t.technique_id}</strong> — ${t.name}</div>`).join('') || '<div class="text-muted">None identified.</div>'}
          </div>
          <div class="detail-section-title">Recommended Actions</div>
          <div style="margin-bottom:1rem">${(r.recommended_actions || []).slice(0, 5).map(a =>
            `<div style="font-size:0.8125rem;padding:0.375rem;background:var(--bg-tertiary);border-radius:4px;margin-bottom:4px">${a.title} <span class="badge badge-${a.risk === 'high' ? 'high' : 'muted'}">${a.risk}</span></div>`).join('')}
          </div>
          <div class="detail-section-title">Unknowns</div>
          <ul style="font-size:0.8125rem;padding-left:1.25rem;color:var(--text-secondary)">
            ${(r.unknowns || []).map(u => `<li>${u}</li>`).join('') || '<li>None explicitly identified.</li>'}
          </ul>`,
        confirmLabel: 'Close',
        onConfirm: closeModal,
      })
    } catch (e) { toast.error(e.message) }
  }
}
