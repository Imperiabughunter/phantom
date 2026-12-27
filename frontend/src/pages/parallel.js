import { parallel } from '../services/api.js'
import { formatRelative, statusBadge, formatBytes, hashShort } from '../utils/formatters.js'
import { toast } from '../utils/notifications.js'

export async function renderParallel(container) {
  container.innerHTML = `
    <div class="page-header">
      <div><h2>PARALLEL</h2><div class="subtitle">File analysis and sandboxing</div></div>
      <div style="display:flex;gap:0.5rem">
        <button class="btn btn-secondary btn-sm" id="par-refresh">↻ Refresh</button>
        <button class="btn btn-primary btn-sm" id="upload-file-btn">+ Submit File</button>
      </div>
    </div>
    <div class="tabs">
      <div class="tab active" data-tab="jobs">Analysis Jobs</div>
      <div class="tab" data-tab="files">Submitted Files</div>
    </div>
    <div id="par-content"></div>
    <div id="file-upload-panel" style="display:none" class="card" style="margin-bottom:1rem">
      <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:1rem">
        <strong>Submit File for Analysis</strong>
        <button class="btn btn-secondary btn-sm" id="close-upload">✕</button>
      </div>
      <input type="file" id="file-input" style="margin-bottom:1rem" />
      <div style="display:flex;gap:0.5rem">
        <select class="form-select" id="analysis-type" style="width:auto">
          <option value="static">Static</option>
          <option value="combined">Combined</option>
        </select>
        <button class="btn btn-primary btn-sm" id="submit-file-confirm">Analyse</button>
      </div>
      <div id="upload-result" style="margin-top:0.75rem"></div>
    </div>`

  let activeTab = 'jobs'

  async function loadTab(tab) {
    activeTab = tab
    const c = document.getElementById('par-content')
    if (tab === 'jobs') await loadJobs(c)
    else await loadFiles(c)
  }

  container.querySelectorAll('.tab').forEach(t => {
    t.addEventListener('click', () => {
      container.querySelectorAll('.tab').forEach(x => x.classList.remove('active'))
      t.classList.add('active')
      loadTab(t.dataset.tab)
    })
  })

  document.getElementById('par-refresh')?.addEventListener('click', () => loadTab(activeTab))

  document.getElementById('upload-file-btn')?.addEventListener('click', () => {
    const panel = document.getElementById('file-upload-panel')
    panel.style.display = panel.style.display === 'none' ? 'block' : 'none'
  })
  document.getElementById('close-upload')?.addEventListener('click', () => {
    document.getElementById('file-upload-panel').style.display = 'none'
  })

  document.getElementById('submit-file-confirm')?.addEventListener('click', async () => {
    const fileInput = document.getElementById('file-input')
    if (!fileInput.files.length) { toast.error('Select a file first.'); return }
    const btn = document.getElementById('submit-file-confirm')
    btn.disabled = true; btn.textContent = 'Uploading…'
    try {
      const fd = new FormData()
      fd.append('file', fileInput.files[0])
      const fileObj = await parallel.submitFile(fd)
      document.getElementById('upload-result').innerHTML = `
        <div style="color:var(--success);font-size:0.8125rem">
          ✓ File received. SHA256: <span class="text-mono">${hashShort(fileObj.sha256)}</span>
        </div>`
      const job = await parallel.createJob({
        file_id: fileObj.id,
        analysis_type: document.getElementById('analysis-type').value,
      })
      toast.success(`Analysis job created — status: ${job.status}`)
      await loadTab('jobs')
    } catch (e) {
      toast.error(e.message)
      document.getElementById('upload-result').innerHTML = `<div class="text-danger">${e.message}</div>`
    } finally { btn.disabled = false; btn.textContent = 'Analyse' }
  })

  await loadTab('jobs')
}

async function loadJobs(c) {
  c.innerHTML = `<div class="skeleton" style="height:200px;border-radius:8px"></div>`
  try {
    const data = await parallel.listJobs()
    const jobs = data.items || []
    if (!jobs.length) {
      c.innerHTML = `<div class="empty-state"><div class="empty-state-icon">🔬</div>
        <div class="empty-state-title">No analysis jobs yet.</div>
        <div class="empty-state-desc">Submit a file to begin analysis.</div></div>`
      return
    }
    c.innerHTML = `<div class="table-container"><table>
      <thead><tr><th>Job ID</th><th>File ID</th><th>Type</th><th>Status</th><th>Provider</th><th>Report</th><th>Created</th></tr></thead>
      <tbody>${jobs.map(j => `<tr>
        <td class="text-mono">${j.id.slice(0,8)}…</td>
        <td class="text-mono">${j.file_id.slice(0,8)}…</td>
        <td>${j.analysis_type}</td>
        <td>${statusBadge(j.status)}</td>
        <td>${j.provider}${j.is_simulated ? ' <span class="badge badge-simulated">SIM</span>' : ''}</td>
        <td>${j.report_id ? `<button class="btn btn-secondary btn-sm" data-report="${j.report_id}">View Report</button>` : '—'}</td>
        <td>${formatRelative(j.created_at)}</td>
      </tr>`).join('')}</tbody>
    </table></div>`

    c.querySelectorAll('[data-report]').forEach(btn => {
      btn.addEventListener('click', () => showReport(btn.dataset.report))
    })
  } catch (e) { toast.error(e.message) }
}

async function loadFiles(c) {
  c.innerHTML = `<div class="skeleton" style="height:200px;border-radius:8px"></div>`
  // No list endpoint, derive from jobs
  c.innerHTML = `<div class="empty-state"><div class="empty-state-title">Use Analysis Jobs tab to view submitted files.</div></div>`
}

async function showReport(reportId) {
  try {
    const r = await parallel.getReport(reportId)
    const verdictColor = { clean: 'var(--success)', suspicious: 'var(--warning)', malicious: 'var(--danger)', unknown: 'var(--text-muted)' }[r.verdict] || 'var(--text-muted)'
    const { showModal, closeModal } = await import('../components/modal.js')
    showModal({
      title: `Analysis Report — ${r.id.slice(0,8)}…`,
      body: `
        <div style="margin-bottom:1rem">
          <div style="font-size:1.5rem;font-weight:700;color:${verdictColor}">${r.verdict.toUpperCase()}</div>
          <div class="text-muted">Risk: ${(r.risk_score * 100).toFixed(0)}% · Type: ${r.file_type || '—'} · Entropy: ${r.entropy?.toFixed(2) || '—'}</div>
          ${r.is_packed ? '<div class="text-warning">⚠ High entropy — possible packing or encryption</div>' : ''}
          ${r.is_simulated ? '<div class="badge badge-simulated" style="margin-top:4px">SIMULATED ANALYSIS</div>' : ''}
        </div>
        <div class="detail-section-title">Summary</div>
        <p style="font-size:0.8125rem;margin-bottom:1rem">${r.summary || '—'}</p>
        ${r.embedded_urls.length ? `<div class="detail-section-title">Embedded URLs (${r.embedded_urls.length})</div>
          <div class="json-viewer">${r.embedded_urls.slice(0,20).join('\n')}</div>` : ''}
        ${r.embedded_ips.length ? `<div class="detail-section-title" style="margin-top:1rem">Embedded IPs</div>
          <div class="text-mono" style="font-size:0.8125rem">${r.embedded_ips.join(', ')}</div>` : ''}
        ${r.indicators.length ? `<div class="detail-section-title" style="margin-top:1rem">Indicators (${r.indicators.length})</div>
          <div class="json-viewer">${JSON.stringify(r.indicators.slice(0,10), null, 2)}</div>` : ''}`,
      confirmLabel: 'Close',
      onConfirm: closeModal,
    })
  } catch (e) { toast.error('Failed to load report: ' + e.message) }
}
