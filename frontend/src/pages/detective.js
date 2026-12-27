import { detective, trace } from '../services/api.js'
import { formatRelative, formatDate, statusBadge, confidenceBar, truncate } from '../utils/formatters.js'
import { toast } from '../utils/notifications.js'
import { showModal, closeModal } from '../components/modal.js'

// ── Top-level page render ──────────────────────────────────────────────────────

export async function renderDetective(container) {
  container.innerHTML = `
    <div class="page-header">
      <div>
        <h2>CYBER DETECTIVE</h2>
        <div class="subtitle">Adversary investigation and attribution intelligence</div>
      </div>
      <div style="display:flex;gap:0.5rem">
        <button class="btn btn-secondary btn-sm" id="det-refresh">↻ Refresh</button>
        <button class="btn btn-primary btn-sm" id="new-inv-btn">+ New Investigation</button>
      </div>
    </div>
    <div class="research-banner">
      <strong>Active Device Investigation Research:</strong> Callback and beacon infrastructure is
      available for authorised laboratory testing only. Consent must be confirmed before use.
      These tools may only be used against systems you own or have explicit written authorisation to test.
    </div>
    <div id="det-content"></div>`

  document.getElementById('new-inv-btn').addEventListener('click', () =>
    showCreateInvModal(() => loadInvestigations(container))
  )
  document.getElementById('det-refresh').addEventListener('click', () =>
    loadInvestigations(container)
  )

  await loadInvestigations(container)
}

// ── Investigation list ─────────────────────────────────────────────────────────

async function loadInvestigations(rootContainer) {
  const c = rootContainer.querySelector
    ? rootContainer.querySelector('#det-content')
    : document.getElementById('det-content')
  if (!c) return

  c.innerHTML = `<div class="skeleton" style="height:200px;border-radius:8px"></div>`
  try {
    const data = await detective.listInvestigations()
    const invs = data.items || []
    if (!invs.length) {
      c.innerHTML = `<div class="empty-state">
        <div class="empty-state-icon">🔍</div>
        <div class="empty-state-title">No investigations yet.</div>
        <div class="empty-state-desc">Create one directly or from an incident.</div>
      </div>`
      return
    }
    c.innerHTML = `<div class="table-container"><table>
      <thead><tr>
        <th>Title</th><th>Status</th><th>Attribution</th>
        <th>Indicators</th><th>Last Activity</th><th>Actions</th>
      </tr></thead>
      <tbody>${invs.map(inv => `<tr>
        <td>${truncate(inv.title, 45)}</td>
        <td>${statusBadge(inv.status)}</td>
        <td>${inv.attribution_level}/5</td>
        <td>${(inv.source_indicators || []).length}</td>
        <td>${formatRelative(inv.last_activity_at || inv.created_at)}</td>
        <td><button class="btn btn-secondary btn-sm" data-view="${inv.id}">Open</button></td>
      </tr>`).join('')}</tbody>
    </table></div>`

    c.querySelectorAll('[data-view]').forEach(btn =>
      btn.addEventListener('click', () => showInvestigationDetail(btn.dataset.view, c, rootContainer))
    )
  } catch (e) { toast.error(e.message) }
}

// ── Investigation detail ───────────────────────────────────────────────────────

async function showInvestigationDetail(invId, contentEl, rootContainer) {
  contentEl.innerHTML = `<div class="skeleton" style="height:500px;border-radius:8px"></div>`
  try {
    const [inv, timeline, rels, evidence, callbacks, cbClients, findings, beacons] =
      await Promise.all([
        detective.getInvestigation(invId),
        detective.getTimeline(invId),
        detective.getRelationships(invId),
        detective.getEvidence(invId),
        detective.getCallbacks(invId),
        detective.listCallbackClients(invId),
        detective.listFindings(invId),
        detective.listBeacons(invId),
      ])

    renderDetail(inv, timeline, rels, evidence, callbacks, cbClients, findings, beacons,
      contentEl, rootContainer)
  } catch (e) { toast.error(e.message) }
}

function renderDetail(inv, timeline, rels, evidence, callbacks, cbClients, findings, beacons,
  contentEl, rootContainer) {

  contentEl.innerHTML = `
    <div style="display:flex;align-items:center;gap:0.75rem;margin-bottom:1.5rem;flex-wrap:wrap">
      <button class="btn btn-secondary btn-sm" id="back-inv">← Back</button>
      <h3 style="font-size:1rem;flex:1;min-width:0">${truncate(inv.title, 60)}</h3>
      ${statusBadge(inv.status)}
      <div style="display:flex;gap:0.5rem">
        <button class="btn btn-secondary btn-sm" id="edit-status-btn">Change Status</button>
        <button class="btn btn-secondary btn-sm" id="edit-attribution-btn">Attribution</button>
      </div>
    </div>

    <div class="detail-layout">
      <!-- LEFT COLUMN -->
      <div>

        <!-- Source Indicators -->
        <div class="detail-section">
          <div class="detail-section-title" style="display:flex;justify-content:space-between;align-items:center">
            <span>Source Indicators</span>
            <button class="btn btn-secondary btn-sm" id="add-indicator-btn">+ Add</button>
          </div>
          <div class="indicator-list" id="indicator-list">
            ${renderIndicators(inv.source_indicators)}
          </div>
          <div id="enrich-result" style="margin-top:0.75rem"></div>
        </div>

        <!-- Timeline -->
        <div class="detail-section">
          <div class="detail-section-title">Timeline (${timeline.length} events)</div>
          <div class="timeline">
            ${timeline.length ? timeline.slice(0, 25).map(e => `
              <div class="timeline-item">
                <div class="timeline-content">
                  <div class="timeline-title">
                    <span class="badge badge-info" style="font-size:0.65rem;margin-right:4px">${e.type}</span>
                    ${e.title || e.observed_source_ip || e.id.slice(0, 8)}
                    ${e.type === 'callback' && e.is_replay
                      ? '<span class="badge badge-high" style="font-size:0.65rem;margin-left:4px">REPLAY</span>'
                      : ''}
                  </div>
                  <div class="timeline-meta">${formatDate(e.timestamp)}</div>
                </div>
              </div>`).join('')
            : '<div class="text-muted" style="font-size:0.8125rem">No events yet.</div>'}
          </div>
        </div>

        <!-- Findings -->
        <div class="detail-section">
          <div class="detail-section-title" style="display:flex;justify-content:space-between;align-items:center">
            <span>Findings (${findings.length})</span>
            <button class="btn btn-secondary btn-sm" id="add-finding-btn">+ Add Finding</button>
          </div>
          <div id="findings-list">
            ${renderFindings(findings)}
          </div>
        </div>

        <!-- Relationship Graph -->
        <div class="detail-section">
          <div class="detail-section-title" style="display:flex;justify-content:space-between;align-items:center">
            <span>Relationships (${rels.length})</span>
            <button class="btn btn-secondary btn-sm" id="add-rel-btn">+ Add</button>
          </div>
          ${rels.length
            ? renderRelationshipGraph(rels)
            : '<div class="graph-container"><div class="text-muted" style="font-size:0.8125rem">No relationships recorded.</div></div>'}
        </div>

      </div>

      <!-- RIGHT COLUMN -->
      <div>

        <!-- Attribution -->
        <div class="card" style="margin-bottom:1rem">
          <div class="card-title" style="margin-bottom:0.75rem">
            Attribution Level <strong>${inv.attribution_level}/5</strong>
          </div>
          <div id="confidence-scores-panel">
            ${renderConfidenceScores(inv.confidence_scores)}
          </div>
          <div class="text-muted" style="font-size:0.75rem;margin-top:0.75rem">
            Human identity: <strong>Unknown</strong>.
            Attribution requires independent corroborated evidence.
          </div>
        </div>

        <!-- Evidence -->
        <div class="card" style="margin-bottom:1rem">
          <div class="card-title" style="margin-bottom:0.75rem">Evidence (${evidence.length})</div>
          ${evidence.length ? evidence.slice(0, 10).map(e => `
            <div class="evidence-item">
              <div>
                <div style="font-size:0.8125rem">${truncate(e.title, 40)}</div>
                <div class="evidence-hash">${e.sha256 ? e.sha256.slice(0, 16) + '…' : e.evidence_type}</div>
              </div>
              ${statusBadge(e.integrity_status)}
            </div>`).join('')
          : '<div class="text-muted" style="font-size:0.8125rem">No evidence stored.</div>'}
        </div>

        <!-- Callback Clients -->
        <div class="card" style="margin-bottom:1rem">
          <div class="card-header" style="margin-bottom:0.5rem">
            <span class="card-title">Callback Clients (${cbClients.length})</span>
            <button class="btn btn-secondary btn-sm" id="register-cb-btn">Register</button>
          </div>
          <div id="cb-clients-list">
            ${renderCallbackClients(cbClients)}
          </div>
          ${callbacks.length ? `
            <div style="margin-top:0.75rem;padding-top:0.75rem;border-top:1px solid var(--border-subtle)">
              <div style="font-size:0.75rem;color:var(--text-muted);margin-bottom:0.375rem">
                Recent callback events (${callbacks.length})
              </div>
              ${callbacks.slice(0, 5).map(cb => `
                <div style="font-size:0.8125rem;padding:0.25rem 0;border-bottom:1px solid var(--border-subtle);display:flex;justify-content:space-between;align-items:center">
                  <span class="text-mono">${cb.observed_source_ip || 'unknown'}</span>
                  <div style="display:flex;gap:6px;align-items:center">
                    ${cb.is_replay ? '<span class="badge badge-high" style="font-size:0.65rem">REPLAY</span>' : ''}
                    ${cb.evidence_id ? '<span class="badge badge-success" style="font-size:0.65rem">EVD</span>' : ''}
                    <span class="text-muted">${formatRelative(cb.received_at)}</span>
                  </div>
                </div>`).join('')}
            </div>` : ''}
        </div>

        <!-- Beacons -->
        <div class="card" style="margin-bottom:1rem">
          <div class="card-header" style="margin-bottom:0.5rem">
            <span class="card-title">Beacon Clients (${beacons.length})</span>
            <button class="btn btn-secondary btn-sm" id="create-beacon-btn">Create</button>
          </div>
          <div id="beacons-list">
            ${renderBeaconClients(beacons)}
          </div>
        </div>

        <!-- Notes -->
        <div class="card">
          <div class="card-title" style="margin-bottom:0.5rem">Investigator Notes</div>
          <div style="font-size:0.8125rem;color:var(--text-secondary);white-space:pre-wrap">${inv.investigator_notes || '—'}</div>
          <button class="btn btn-secondary btn-sm" id="add-note-btn" style="margin-top:0.75rem">Edit Notes</button>
        </div>

      </div>
    </div>`

  // ── Back button (fixed) ──
  contentEl.querySelector('#back-inv').addEventListener('click', () =>
    loadInvestigations(rootContainer)
  )

  // ── Status change ──
  contentEl.querySelector('#edit-status-btn').addEventListener('click', () =>
    showStatusModal(inv, invId => refreshDetail(invId, contentEl, rootContainer))
  )

  // ── Attribution editing ──
  contentEl.querySelector('#edit-attribution-btn').addEventListener('click', () =>
    showAttributionModal(inv, async updated => {
      contentEl.querySelector('#confidence-scores-panel').innerHTML =
        renderConfidenceScores(updated.confidence_scores)
      contentEl.querySelector('.card-title strong').textContent =
        `${updated.attribution_level}/5`
    })
  )

  // ── Add indicator ──
  contentEl.querySelector('#add-indicator-btn').addEventListener('click', () =>
    showAddIndicatorModal(inv, async updated => {
      contentEl.querySelector('#indicator-list').innerHTML =
        renderIndicators(updated.source_indicators)
      bindEnrichButtons(contentEl, inv.id)
    })
  )

  // ── Enrich buttons ──
  bindEnrichButtons(contentEl, inv.id)

  // ── Findings ──
  contentEl.querySelector('#add-finding-btn').addEventListener('click', () =>
    showAddFindingModal(inv.id, async () => {
      const updated = await detective.listFindings(inv.id)
      contentEl.querySelector('#findings-list').innerHTML = renderFindings(updated)
      bindFindingButtons(contentEl, inv.id)
    })
  )
  bindFindingButtons(contentEl, inv.id)

  // ── Add relationship ──
  contentEl.querySelector('#add-rel-btn').addEventListener('click', () =>
    showAddRelationshipModal(inv.id, () => refreshDetail(inv.id, contentEl, rootContainer))
  )

  // ── Register callback client ──
  contentEl.querySelector('#register-cb-btn').addEventListener('click', () =>
    showCallbackModal(inv.id, async () => {
      const updated = await detective.listCallbackClients(inv.id)
      contentEl.querySelector('#cb-clients-list').innerHTML = renderCallbackClients(updated)
      bindCallbackClientButtons(contentEl, inv.id)
    })
  )
  bindCallbackClientButtons(contentEl, inv.id)

  // ── Create beacon ──
  contentEl.querySelector('#create-beacon-btn').addEventListener('click', () =>
    showCreateBeaconModal(inv.id, async () => {
      const updated = await detective.listBeacons(inv.id)
      contentEl.querySelector('#beacons-list').innerHTML = renderBeaconClients(updated)
      bindBeaconButtons(contentEl, inv.id)
    })
  )
  bindBeaconButtons(contentEl, inv.id)

  // ── Notes ──
  contentEl.querySelector('#add-note-btn').addEventListener('click', () =>
    showNotesModal(inv, inv.id, () => refreshDetail(inv.id, contentEl, rootContainer))
  )
}

async function refreshDetail(invId, contentEl, rootContainer) {
  await showInvestigationDetail(invId, contentEl, rootContainer)
}

// ── Render helpers ─────────────────────────────────────────────────────────────

function renderIndicators(indicators) {
  if (!indicators || !indicators.length)
    return '<div class="text-muted" style="font-size:0.8125rem">No indicators recorded.</div>'
  return indicators.map(ind => `
    <div class="indicator-item">
      <span class="indicator-type">${ind.type}</span>
      <span class="indicator-value">${ind.value}</span>
      <button class="btn btn-secondary btn-sm" data-enrich-val="${ind.value}" data-enrich-type="${ind.type}">Enrich</button>
    </div>`).join('')
}

function renderFindings(findings) {
  if (!findings || !findings.length)
    return '<div class="text-muted" style="font-size:0.8125rem">No findings recorded.</div>'

  const typeColor = { observed_fact: 'success', inference: 'info', hypothesis: 'warning', unknown: 'muted' }
  return findings.map(f => `
    <div class="evidence-item" data-finding-id="${f.id}">
      <div style="flex:1;min-width:0">
        <div style="font-size:0.8125rem;display:flex;align-items:center;gap:6px;flex-wrap:wrap">
          <span class="badge badge-${typeColor[f.finding_type] || 'info'}">${f.finding_type}</span>
          <span class="badge badge-muted">${f.category}</span>
          <strong>${truncate(f.title, 40)}</strong>
        </div>
        <div style="font-size:0.75rem;color:var(--text-secondary);margin-top:2px">${truncate(f.description, 80)}</div>
        <div style="margin-top:4px">${confidenceBar(f.confidence)}</div>
      </div>
      <div style="display:flex;gap:4px;flex-shrink:0">
        <button class="btn btn-secondary btn-sm" data-edit-finding="${f.id}">Edit</button>
        <button class="btn btn-danger btn-sm" data-delete-finding="${f.id}">✕</button>
      </div>
    </div>`).join('')
}

function renderConfidenceScores(scores) {
  const entries = Object.entries(scores || {})
  if (!entries.length)
    return '<div class="text-muted" style="font-size:0.8125rem">Unknown — insufficient evidence.</div>'
  return entries.map(([k, v]) => `
    <div style="margin-bottom:0.5rem;font-size:0.8125rem">
      <div style="margin-bottom:2px;color:var(--text-secondary)">${k}</div>
      ${confidenceBar(v)}
    </div>`).join('')
}

function renderCallbackClients(clients) {
  if (!clients || !clients.length)
    return '<div class="text-muted" style="font-size:0.8125rem">No clients registered.</div>'
  return clients.map(c => `
    <div style="font-size:0.8125rem;padding:0.375rem 0;border-bottom:1px solid var(--border-subtle);display:flex;justify-content:space-between;align-items:center">
      <div>
        <span style="color:var(--text-primary)">${truncate(c.name, 25)}</span>
        <span class="text-muted" style="margin-left:6px">${c.callback_count}/${c.max_callbacks} hits</span>
        ${c.token_prefix ? `<span class="text-mono" style="font-size:0.7rem;margin-left:6px">${c.token_prefix}</span>` : ''}
      </div>
      <div style="display:flex;gap:4px;align-items:center">
        ${statusBadge(c.is_active ? 'active' : 'closed')}
        ${c.is_active
          ? `<button class="btn btn-danger btn-sm" data-deactivate-cb="${c.id}">Revoke</button>`
          : ''}
      </div>
    </div>`).join('')
}

function renderBeaconClients(beacons) {
  if (!beacons || !beacons.length)
    return '<div class="text-muted" style="font-size:0.8125rem">No beacons created.</div>'
  return beacons.map(b => `
    <div style="font-size:0.8125rem;padding:0.375rem 0;border-bottom:1px solid var(--border-subtle)">
      <div style="display:flex;justify-content:space-between;align-items:center">
        <div>
          <span style="color:var(--text-primary)">${truncate(b.name, 25)}</span>
          <span class="badge badge-info" style="font-size:0.65rem;margin-left:6px">${b.beacon_type}</span>
          ${b.has_custom_payload ? '<span class="badge badge-warning" style="font-size:0.65rem;margin-left:4px">payload</span>' : ''}
        </div>
        <div style="display:flex;gap:4px;align-items:center">
          ${statusBadge(b.is_active ? 'active' : 'closed')}
          <span class="text-muted">${b.hit_count} hits</span>
          <button class="btn btn-secondary btn-sm" data-beacon-hits="${b.id}" data-beacon-name="${b.name}">Hits</button>
          ${b.beacon_type === 'custom' && b.is_active
            ? `<button class="btn btn-secondary btn-sm" data-upload-payload="${b.id}">Upload</button>`
            : ''}
        </div>
      </div>
      <div class="text-mono" style="font-size:0.7rem;color:var(--text-muted);margin-top:2px;word-break:break-all">
        Last hit: ${b.last_hit_at ? formatRelative(b.last_hit_at) : 'never'}
      </div>
    </div>`).join('')
}

function renderRelationshipGraph(rels) {
  const nodes = {}
  rels.forEach(r => {
    nodes[r.source_id] = r.source_type
    nodes[r.target_id] = r.target_type
  })
  const nodeList = Object.entries(nodes)
  const cols = Math.min(nodeList.length, 4)
  const positions = nodeList.map(([id, type], i) => ({
    id, type,
    x: 20 + (i % cols) * (280 / Math.max(cols, 1)),
    y: 20 + Math.floor(i / cols) * 60,
  }))
  const nodesHtml = positions.map(n =>
    `<div class="graph-node node-${n.type}" style="left:${n.x}%;top:${n.y}px" title="${n.id}">${n.id.slice(0, 20)}</div>`
  ).join('')
  return `<div class="graph-container" style="min-height:200px;position:relative;">${nodesHtml}
    <div style="position:absolute;bottom:8px;right:8px;font-size:0.7rem;color:var(--text-muted)">
      Relationships based on verified evidence.
    </div>
  </div>`
}

// ── Button binding helpers ─────────────────────────────────────────────────────

function bindEnrichButtons(contentEl, invId) {
  contentEl.querySelectorAll('[data-enrich-val]').forEach(btn => {
    btn.addEventListener('click', async () => {
      btn.disabled = true; btn.textContent = '…'
      try {
        const result = await trace.lookup({
          indicator_type: btn.dataset.enrichType,
          value: btn.dataset.enrichVal,
          investigation_id: invId,
        })
        const e = result.enrichment
        const panel = contentEl.querySelector('#enrich-result')
        if (panel) {
          panel.innerHTML = e
            ? `<div class="card" style="font-size:0.8125rem">
                <strong>${btn.dataset.enrichVal}</strong><br>
                ${[e.country_name, e.asn_org, e.network_provider].filter(Boolean).join(' · ')}<br>
                ${e.is_vpn ? '🔒 VPN ' : ''}${e.is_proxy ? '🔀 Proxy ' : ''}${e.is_tor ? '🧅 Tor ' : ''}${e.is_datacenter ? '🏢 Datacenter' : ''}
                <br><span class="text-muted">Provider: ${e.provider || '—'}</span>
              </div>`
            : '<div class="text-muted" style="font-size:0.8125rem">No enrichment data available.</div>'
        }
      } catch (err) { toast.error(err.message) }
      finally { btn.disabled = false; btn.textContent = 'Enrich' }
    })
  })
}

function bindFindingButtons(contentEl, invId) {
  contentEl.querySelectorAll('[data-edit-finding]').forEach(btn => {
    btn.addEventListener('click', async () => {
      const fid = btn.dataset.editFinding
      const row = btn.closest('[data-finding-id]')
      const title = row?.querySelector('strong')?.textContent || ''
      showEditFindingModal(invId, fid, title, async () => {
        const updated = await detective.listFindings(invId)
        contentEl.querySelector('#findings-list').innerHTML = renderFindings(updated)
        bindFindingButtons(contentEl, invId)
      })
    })
  })

  contentEl.querySelectorAll('[data-delete-finding]').forEach(btn => {
    btn.addEventListener('click', async () => {
      if (!confirm('Delete this finding?')) return
      try {
        await detective.deleteFinding(invId, btn.dataset.deleteFinding)
        toast.success('Finding deleted.')
        const updated = await detective.listFindings(invId)
        contentEl.querySelector('#findings-list').innerHTML = renderFindings(updated)
        bindFindingButtons(contentEl, invId)
      } catch (e) { toast.error(e.message) }
    })
  })
}

function bindCallbackClientButtons(contentEl, invId) {
  contentEl.querySelectorAll('[data-deactivate-cb]').forEach(btn => {
    btn.addEventListener('click', async () => {
      if (!confirm('Revoke this callback client? It will stop accepting new callbacks.')) return
      try {
        await detective.deactivateCallbackClient(btn.dataset.deactivateCb)
        toast.success('Callback client revoked.')
        const updated = await detective.listCallbackClients(invId)
        contentEl.querySelector('#cb-clients-list').innerHTML = renderCallbackClients(updated)
        bindCallbackClientButtons(contentEl, invId)
      } catch (e) { toast.error(e.message) }
    })
  })
}

function bindBeaconButtons(contentEl, invId) {
  contentEl.querySelectorAll('[data-beacon-hits]').forEach(btn => {
    btn.addEventListener('click', () =>
      showBeaconHitsModal(invId, btn.dataset.beaconHits, btn.dataset.beaconName)
    )
  })

  contentEl.querySelectorAll('[data-upload-payload]').forEach(btn => {
    btn.addEventListener('click', () =>
      showUploadPayloadModal(btn.dataset.uploadPayload, async () => {
        const updated = await detective.listBeacons(invId)
        contentEl.querySelector('#beacons-list').innerHTML = renderBeaconClients(updated)
        bindBeaconButtons(contentEl, invId)
      })
    )
  })
}

// ── Modal: Create investigation ────────────────────────────────────────────────

function showCreateInvModal(onDone) {
  showModal({
    title: 'New Investigation',
    body: `
      <div class="form-group"><label class="form-label">Title *</label>
        <input class="form-input" id="inv-title" placeholder="Suspicious activity from 198.51.100.42" /></div>
      <div class="form-group"><label class="form-label">Description</label>
        <textarea class="form-textarea" id="inv-desc" rows="2"></textarea></div>
      <div class="form-group"><label class="form-label">Source IP (optional)</label>
        <input class="form-input" id="inv-ip" placeholder="203.0.113.42" /></div>`,
    confirmLabel: 'Create',
    onConfirm: async () => {
      const title = document.getElementById('inv-title').value.trim()
      if (!title) { toast.error('Title is required.'); return }
      const ip = document.getElementById('inv-ip').value.trim()
      try {
        await detective.createInvestigation({
          title,
          description: document.getElementById('inv-desc').value || null,
          source_indicators: ip ? [{ type: 'ip', value: ip }] : [],
        })
        toast.success('Investigation created.')
        closeModal()
        onDone()
      } catch (e) { toast.error(e.message) }
    },
  })
}

// ── Modal: Change status ───────────────────────────────────────────────────────

function showStatusModal(inv, onDone) {
  const statuses = ['open', 'investigating', 'closed', 'archived']
  showModal({
    title: 'Change Investigation Status',
    body: `
      <div class="form-group"><label class="form-label">Status</label>
        <select class="form-input" id="inv-status">
          ${statuses.map(s => `<option value="${s}" ${s === inv.status ? 'selected' : ''}>${s}</option>`).join('')}
        </select>
      </div>`,
    confirmLabel: 'Update',
    onConfirm: async () => {
      const status = document.getElementById('inv-status').value
      try {
        await detective.updateInvestigation(inv.id, { status })
        toast.success(`Status changed to ${status}.`)
        closeModal()
        inv.status = status
        onDone(inv.id)
      } catch (e) { toast.error(e.message) }
    },
  })
}

// ── Modal: Attribution level + confidence scores ───────────────────────────────

function showAttributionModal(inv, onDone) {
  const existing = JSON.stringify(inv.confidence_scores || {}, null, 2)
  showModal({
    title: 'Attribution & Confidence',
    body: `
      <div class="form-group">
        <label class="form-label">Attribution Level (1–5)</label>
        <input class="form-input" id="attr-level" type="number" min="1" max="5"
          value="${inv.attribution_level || 1}" />
        <div class="text-muted" style="font-size:0.75rem;margin-top:4px">
          1 = unknown · 3 = network identified · 5 = actor attributed
        </div>
      </div>
      <div class="form-group">
        <label class="form-label">Confidence Scores (JSON)</label>
        <textarea class="form-textarea" id="attr-scores" rows="6"
          style="font-family:var(--font-mono);font-size:0.8125rem">${existing}</textarea>
        <div class="text-muted" style="font-size:0.75rem;margin-top:4px">
          Keys are score categories (e.g. "network", "identity"). Values are 0.0–1.0.
        </div>
      </div>`,
    confirmLabel: 'Save',
    onConfirm: async () => {
      const level = parseInt(document.getElementById('attr-level').value, 10)
      if (isNaN(level) || level < 1 || level > 5) {
        toast.error('Attribution level must be 1–5.'); return
      }
      let scores
      try {
        scores = JSON.parse(document.getElementById('attr-scores').value || '{}')
      } catch {
        toast.error('Confidence scores must be valid JSON.'); return
      }
      try {
        const updated = await detective.updateInvestigation(inv.id, {
          attribution_level: level,
          confidence_scores: scores,
        })
        toast.success('Attribution updated.')
        closeModal()
        inv.attribution_level = updated.attribution_level
        inv.confidence_scores = updated.confidence_scores
        onDone(updated)
      } catch (e) { toast.error(e.message) }
    },
  })
}

// ── Modal: Add source indicator ────────────────────────────────────────────────

function showAddIndicatorModal(inv, onDone) {
  showModal({
    title: 'Add Source Indicator',
    body: `
      <div class="form-group"><label class="form-label">Type</label>
        <select class="form-input" id="ind-type">
          <option value="ip">IP Address</option>
          <option value="domain">Domain</option>
          <option value="hash">File Hash</option>
          <option value="email">Email</option>
          <option value="url">URL</option>
          <option value="asn">ASN</option>
          <option value="other">Other</option>
        </select>
      </div>
      <div class="form-group"><label class="form-label">Value *</label>
        <input class="form-input" id="ind-value" placeholder="203.0.113.42" /></div>`,
    confirmLabel: 'Add',
    onConfirm: async () => {
      const value = document.getElementById('ind-value').value.trim()
      if (!value) { toast.error('Value is required.'); return }
      const type = document.getElementById('ind-type').value
      const indicators = [...(inv.source_indicators || []), { type, value }]
      try {
        const updated = await detective.updateInvestigation(inv.id, { source_indicators: indicators })
        toast.success('Indicator added.')
        closeModal()
        inv.source_indicators = updated.source_indicators
        onDone(updated)
      } catch (e) { toast.error(e.message) }
    },
  })
}

// ── Modal: Add finding ─────────────────────────────────────────────────────────

function showAddFindingModal(invId, onDone) {
  showModal({
    title: 'Add Finding',
    body: `
      <div class="form-group"><label class="form-label">Type</label>
        <select class="form-input" id="f-type">
          <option value="observed_fact">Observed Fact</option>
          <option value="inference">Inference</option>
          <option value="hypothesis">Hypothesis</option>
          <option value="unknown">Unknown</option>
        </select>
      </div>
      <div class="form-group"><label class="form-label">Category *</label>
        <input class="form-input" id="f-cat" placeholder="network, identity, malware…" /></div>
      <div class="form-group"><label class="form-label">Title *</label>
        <input class="form-input" id="f-title" /></div>
      <div class="form-group"><label class="form-label">Description *</label>
        <textarea class="form-textarea" id="f-desc" rows="3"></textarea></div>
      <div class="form-group"><label class="form-label">Confidence (0–1)</label>
        <input class="form-input" id="f-conf" type="number" min="0" max="1" step="0.05" value="0.5" /></div>`,
    confirmLabel: 'Add',
    onConfirm: async () => {
      const title = document.getElementById('f-title').value.trim()
      const desc  = document.getElementById('f-desc').value.trim()
      const cat   = document.getElementById('f-cat').value.trim()
      if (!title || !desc || !cat) { toast.error('Title, category and description are required.'); return }
      const conf = parseFloat(document.getElementById('f-conf').value)
      try {
        await detective.addFinding(invId, {
          finding_type: document.getElementById('f-type').value,
          category: cat,
          title,
          description: desc,
          confidence: isNaN(conf) ? 0.5 : Math.min(1, Math.max(0, conf)),
        })
        toast.success('Finding added.')
        closeModal()
        onDone()
      } catch (e) { toast.error(e.message) }
    },
  })
}

// ── Modal: Edit finding ────────────────────────────────────────────────────────

function showEditFindingModal(invId, findingId, currentTitle, onDone) {
  showModal({
    title: `Edit Finding`,
    body: `
      <div class="form-group"><label class="form-label">Title</label>
        <input class="form-input" id="ef-title" value="${currentTitle}" /></div>
      <div class="form-group"><label class="form-label">Confidence (0–1)</label>
        <input class="form-input" id="ef-conf" type="number" min="0" max="1" step="0.05" value="0.5" /></div>
      <div class="form-group"><label class="form-label">Type</label>
        <select class="form-input" id="ef-type">
          <option value="observed_fact">Observed Fact</option>
          <option value="inference">Inference</option>
          <option value="hypothesis">Hypothesis</option>
          <option value="unknown">Unknown</option>
        </select>
      </div>`,
    confirmLabel: 'Save',
    onConfirm: async () => {
      const title = document.getElementById('ef-title').value.trim()
      const conf = parseFloat(document.getElementById('ef-conf').value)
      const patch = {}
      if (title) patch.title = title
      if (!isNaN(conf)) patch.confidence = Math.min(1, Math.max(0, conf))
      patch.finding_type = document.getElementById('ef-type').value
      try {
        await detective.updateFinding(invId, findingId, patch)
        toast.success('Finding updated.')
        closeModal()
        onDone()
      } catch (e) { toast.error(e.message) }
    },
  })
}

// ── Modal: Add relationship ────────────────────────────────────────────────────

function showAddRelationshipModal(invId, onDone) {
  showModal({
    title: 'Add Relationship',
    body: `
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:0.75rem">
        <div class="form-group"><label class="form-label">Source Type *</label>
          <input class="form-input" id="rel-stype" placeholder="ip, session, file…" /></div>
        <div class="form-group"><label class="form-label">Source ID *</label>
          <input class="form-input" id="rel-sid" /></div>
        <div class="form-group"><label class="form-label">Target Type *</label>
          <input class="form-input" id="rel-ttype" /></div>
        <div class="form-group"><label class="form-label">Target ID *</label>
          <input class="form-input" id="rel-tid" /></div>
      </div>
      <div class="form-group"><label class="form-label">Relationship Type *</label>
        <input class="form-input" id="rel-type" placeholder="communicates_with, owns, used_by…" /></div>
      <div class="form-group"><label class="form-label">Confidence (0–1)</label>
        <input class="form-input" id="rel-conf" type="number" min="0" max="1" step="0.05" value="0.5" /></div>
      <div class="form-group"><label class="form-label">Evidence Basis</label>
        <input class="form-input" id="rel-basis" placeholder="Callback event ID, vault evidence ID…" /></div>`,
    confirmLabel: 'Add',
    onConfirm: async () => {
      const st = document.getElementById('rel-stype').value.trim()
      const si = document.getElementById('rel-sid').value.trim()
      const tt = document.getElementById('rel-ttype').value.trim()
      const ti = document.getElementById('rel-tid').value.trim()
      const rt = document.getElementById('rel-type').value.trim()
      if (!st || !si || !tt || !ti || !rt) {
        toast.error('Source type/id, target type/id, and relationship type are all required.'); return
      }
      try {
        await detective.addRelationship(invId, {
          source_type: st, source_id: si,
          target_type: tt, target_id: ti,
          relationship_type: rt,
          confidence: parseFloat(document.getElementById('rel-conf').value) || 0.5,
          evidence_basis: document.getElementById('rel-basis').value || null,
        })
        toast.success('Relationship added.')
        closeModal()
        onDone()
      } catch (e) { toast.error(e.message) }
    },
  })
}

// ── Modal: Register callback client ───────────────────────────────────────────

function showCallbackModal(invId, onDone) {
  showModal({
    title: 'Register Callback Client',
    body: `
      <div class="research-banner">
        <strong>⚠ Authorised use only.</strong> Callback clients may only be used against systems
        you own or have explicit written authorisation to test.
      </div>
      <div class="form-group"><label class="form-label">Client Name *</label>
        <input class="form-input" id="cb-name" placeholder="Lab VM 1" /></div>
      <div class="form-group"><label class="form-label">Test Environment ID</label>
        <input class="form-input" id="cb-env" placeholder="lab-vm-001" /></div>
      <div class="form-group"><label class="form-label">Max Callbacks</label>
        <input class="form-input" id="cb-max" type="number" min="1" max="10000" value="100" /></div>
      <div class="form-group"><label class="form-label">Consent Notes</label>
        <textarea class="form-textarea" id="cb-notes" rows="2"
          placeholder="Describe the authorised test environment."></textarea></div>
      <div class="form-group">
        <label style="display:flex;align-items:center;gap:8px;cursor:pointer">
          <input type="checkbox" id="cb-consent" />
          <span style="font-size:0.8125rem">I confirm this client will only be used against
            systems I own or have explicit authorisation to test.</span>
        </label>
      </div>
      <div id="cb-token-result"></div>`,
    confirmLabel: 'Register',
    onConfirm: async () => {
      if (!document.getElementById('cb-consent').checked) {
        toast.error('You must confirm authorisation.'); return
      }
      const name = document.getElementById('cb-name').value.trim()
      if (!name) { toast.error('Client name is required.'); return }
      try {
        const result = await detective.registerCallback({
          name,
          investigation_id: invId,
          consent_confirmed: true,
          consent_notes: document.getElementById('cb-notes').value || null,
          test_environment_id: document.getElementById('cb-env').value || null,
          max_callbacks: parseInt(document.getElementById('cb-max').value, 10) || 100,
          allowed_fields: ['source_ip', 'user_agent'],
        })
        document.getElementById('cb-token-result').innerHTML = `
          <div style="color:var(--success);margin-top:0.75rem;font-size:0.8125rem">
            ✓ Registered. Token shown once — store it now:<br>
            <div class="key-display" style="margin-top:4px">${result.plaintext_token}</div>
          </div>`
        // Update the button so double-click doesn't re-register
        document.getElementById('modal-confirm-btn').disabled = true
        onDone()
      } catch (e) { toast.error(e.message) }
    },
  })
}

// ── Modal: Create beacon ───────────────────────────────────────────────────────

function showCreateBeaconModal(invId, onDone) {
  showModal({
    title: 'Create Beacon',
    body: `
      <div class="research-banner">
        <strong>⚠ Authorised use only.</strong> Beacons may only be embedded in content served to
        systems you own or have explicit written authorisation to test. Passive HTTP observation only.
      </div>
      <div class="form-group"><label class="form-label">Name *</label>
        <input class="form-input" id="bc-name" placeholder="Decoy PDF beacon" /></div>
      <div class="form-group"><label class="form-label">Beacon Type</label>
        <select class="form-input" id="bc-type">
          <option value="pixel">pixel — 1×1 transparent GIF</option>
          <option value="js">js — Browser fingerprint script</option>
          <option value="doc">doc — HTML redirect / email image</option>
          <option value="custom">custom — Upload your own payload</option>
        </select>
      </div>
      <div class="form-group"><label class="form-label">Allowed Fields</label>
        <div style="display:flex;flex-wrap:wrap;gap:8px;margin-top:4px" id="bc-fields">
          ${['source_ip','user_agent','referer','headers','browser_fingerprint','timing'].map(f =>
            `<label style="display:flex;align-items:center;gap:4px;font-size:0.8125rem;cursor:pointer">
              <input type="checkbox" value="${f}" ${['source_ip','user_agent'].includes(f) ? 'checked' : ''} />
              ${f}
            </label>`).join('')}
        </div>
      </div>
      <div class="form-group"><label class="form-label">Test Environment ID</label>
        <input class="form-input" id="bc-env" placeholder="lab-env-001" /></div>
      <div class="form-group"><label class="form-label">Description</label>
        <input class="form-input" id="bc-desc" /></div>
      <div class="form-group">
        <label style="display:flex;align-items:center;gap:8px;cursor:pointer">
          <input type="checkbox" id="bc-consent" />
          <span style="font-size:0.8125rem">I confirm this beacon will only be used in an
            authorised test environment.</span>
        </label>
      </div>
      <div id="bc-result"></div>`,
    confirmLabel: 'Create',
    onConfirm: async () => {
      if (!document.getElementById('bc-consent').checked) {
        toast.error('You must confirm authorisation.'); return
      }
      const name = document.getElementById('bc-name').value.trim()
      if (!name) { toast.error('Name is required.'); return }
      const checked = [...document.querySelectorAll('#bc-fields input:checked')].map(cb => cb.value)
      const fd = new FormData()
      fd.append('name', name)
      fd.append('beacon_type', document.getElementById('bc-type').value)
      fd.append('allowed_fields', checked.join(','))
      fd.append('consent_confirmed', 'true')
      fd.append('test_environment_id', document.getElementById('bc-env').value || '')
      fd.append('description', document.getElementById('bc-desc').value || '')
      try {
        const result = await detective.createBeacon(invId, fd)
        document.getElementById('bc-result').innerHTML = `
          <div style="margin-top:0.75rem;font-size:0.8125rem;color:var(--success)">
            ✓ Created. Embed snippet:<br>
            <div class="key-display" style="margin-top:4px;word-break:break-all;font-size:0.75rem">${result.embed_snippet}</div>
            <div style="margin-top:6px">
              Beacon URL: <span class="text-mono" style="font-size:0.75rem">${result.beacon_url}</span>
            </div>
          </div>`
        document.getElementById('modal-confirm-btn').disabled = true
        onDone()
      } catch (e) { toast.error(e.message) }
    },
  })
}

// ── Modal: Beacon hits ─────────────────────────────────────────────────────────

async function showBeaconHitsModal(invId, clientId, clientName) {
  showModal({
    title: `Beacon Hits — ${clientName}`,
    body: `<div id="bh-loading" class="text-muted" style="font-size:0.8125rem">Loading…</div>`,
    confirmLabel: 'Close',
    onConfirm: closeModal,
  })

  try {
    const data = await detective.listBeaconHits(invId, clientId)
    const hits = data.items || []
    const el = document.getElementById('bh-loading')
    if (!el) return
    if (!hits.length) {
      el.textContent = 'No hits recorded yet.'
      return
    }
    el.outerHTML = `<div style="max-height:400px;overflow-y:auto">
      ${hits.map(h => `
        <div style="font-size:0.8125rem;padding:0.5rem 0;border-bottom:1px solid var(--border-subtle)">
          <div style="display:flex;justify-content:space-between;align-items:center">
            <span class="text-mono">${h.observed_source_ip || 'unknown'}</span>
            <span class="text-muted">${formatDate(h.received_at)}</span>
          </div>
          ${h.user_agent ? `<div class="text-muted" style="font-size:0.75rem;margin-top:2px">${truncate(h.user_agent, 80)}</div>` : ''}
          ${h.referer ? `<div class="text-muted" style="font-size:0.75rem">Referer: ${truncate(h.referer, 60)}</div>` : ''}
          ${h.accept_language ? `<div class="text-muted" style="font-size:0.75rem">Lang: ${h.accept_language}</div>` : ''}
          ${Object.keys(h.browser_fingerprint || {}).length
            ? `<details style="margin-top:4px">
                <summary style="font-size:0.75rem;cursor:pointer;color:var(--accent)">Browser fingerprint</summary>
                <pre style="font-size:0.7rem;margin-top:4px;max-height:120px;overflow:auto">${JSON.stringify(h.browser_fingerprint, null, 2)}</pre>
               </details>`
            : ''}
        </div>`).join('')}
    </div>`
  } catch (e) {
    const el = document.getElementById('bh-loading')
    if (el) el.textContent = e.message
  }
}

// ── Modal: Upload custom beacon payload ────────────────────────────────────────

function showUploadPayloadModal(clientId, onDone) {
  showModal({
    title: 'Upload Custom Beacon Payload',
    body: `
      <div class="research-banner" style="margin-bottom:0.75rem">
        The file is served verbatim when the beacon URL is fetched.
        You are solely responsible for the payload content.
      </div>
      <div class="form-group"><label class="form-label">File *</label>
        <input type="file" id="payload-file" class="form-input" /></div>`,
    confirmLabel: 'Upload',
    onConfirm: async () => {
      const fileEl = document.getElementById('payload-file')
      if (!fileEl.files.length) { toast.error('Select a file.'); return }
      const fd = new FormData()
      fd.append('file', fileEl.files[0])
      try {
        const result = await detective.uploadBeaconPayload(clientId, fd)
        toast.success(`Payload uploaded: ${result.custom_payload_filename} (${result.size_bytes} bytes)`)
        closeModal()
        onDone()
      } catch (e) { toast.error(e.message) }
    },
  })
}

// ── Modal: Investigator notes ──────────────────────────────────────────────────

function showNotesModal(inv, invId, onDone) {
  showModal({
    title: 'Investigator Notes',
    body: `<textarea class="form-textarea" id="inv-notes-text" rows="8"
      style="width:100%">${inv.investigator_notes || ''}</textarea>`,
    confirmLabel: 'Save',
    onConfirm: async () => {
      try {
        await detective.updateInvestigation(invId, {
          investigator_notes: document.getElementById('inv-notes-text').value,
        })
        toast.success('Notes saved.')
        closeModal()
        onDone()
      } catch (e) { toast.error(e.message) }
    },
  })
}
