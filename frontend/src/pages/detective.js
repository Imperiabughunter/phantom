import { detective, vault, trace } from '../services/api.js'
import { formatRelative, statusBadge, confidenceBar, truncate } from '../utils/formatters.js'
import { toast } from '../utils/notifications.js'
import { showModal, closeModal } from '../components/modal.js'

export async function renderDetective(container) {
  container.innerHTML = `
    <div class="page-header">
      <div><h2>CYBER DETECTIVE</h2><div class="subtitle">Adversary investigation and attribution intelligence</div></div>
      <div style="display:flex;gap:0.5rem">
        <button class="btn btn-secondary btn-sm" id="det-refresh">↻ Refresh</button>
        <button class="btn btn-primary btn-sm" id="new-inv-btn">+ New Investigation</button>
      </div>
    </div>
    <div class="research-banner">
      <strong>Active Device Investigation Research:</strong> Callback infrastructure is available for
      authorised laboratory testing only. Consent must be confirmed before registering a callback client.
      Callbacks may only be used against systems you own or have explicit written authorisation to test.
    </div>
    <div id="det-content"></div>`

  document.getElementById('new-inv-btn')?.addEventListener('click', () =>
    showCreateInvModal(() => loadInvestigations())
  )
  document.getElementById('det-refresh')?.addEventListener('click', loadInvestigations)

  async function loadInvestigations() {
    const c = document.getElementById('det-content')
    c.innerHTML = `<div class="skeleton" style="height:200px;border-radius:8px"></div>`
    try {
      const data = await detective.listInvestigations()
      const invs = data.items || []
      if (!invs.length) {
        c.innerHTML = `<div class="empty-state">
          <div class="empty-state-icon">🔍</div>
          <div class="empty-state-title">No investigations yet.</div>
          <div class="empty-state-desc">Investigations are created from incidents or directly.</div>
        </div>`
        return
      }
      c.innerHTML = `<div class="table-container"><table>
        <thead><tr><th>Title</th><th>Status</th><th>Attribution Level</th><th>Indicators</th><th>Last Activity</th><th>Actions</th></tr></thead>
        <tbody>${invs.map(inv => `<tr>
          <td>${truncate(inv.title, 45)}</td>
          <td>${statusBadge(inv.status)}</td>
          <td>${inv.attribution_level}/5</td>
          <td>${(inv.source_indicators || []).length}</td>
          <td>${formatRelative(inv.last_activity_at || inv.created_at)}</td>
          <td>
            <button class="btn btn-secondary btn-sm" data-view="${inv.id}">Open</button>
          </td>
        </tr>`).join('')}</tbody>
      </table></div>`

      c.querySelectorAll('[data-view]').forEach(btn => {
        btn.addEventListener('click', () => showInvestigationDetail(btn.dataset.view, c))
      })
    } catch (e) { toast.error(e.message) }
  }

  await loadInvestigations()
}

async function showInvestigationDetail(invId, container) {
  container.innerHTML = `<div class="skeleton" style="height:400px;border-radius:8px"></div>`
  try {
    const [inv, timeline, rels, evidence, callbacks] = await Promise.all([
      detective.getInvestigation(invId),
      detective.getTimeline(invId),
      detective.getRelationships(invId),
      detective.getEvidence(invId),
      detective.getCallbacks(invId),
    ])

    container.innerHTML = `
      <div style="display:flex;align-items:center;gap:0.75rem;margin-bottom:1.5rem">
        <button class="btn btn-secondary btn-sm" id="back-inv">← Back</button>
        <h3 style="font-size:1rem">${truncate(inv.title, 60)}</h3>
        ${statusBadge(inv.status)}
      </div>

      <div class="detail-layout">
        <div>
          <!-- Source Indicators -->
          <div class="detail-section">
            <div class="detail-section-title">Source Indicators</div>
            <div class="indicator-list">
              ${(inv.source_indicators || []).map(ind => `
                <div class="indicator-item">
                  <span class="indicator-type">${ind.type}</span>
                  <span class="indicator-value">${ind.value}</span>
                  <button class="btn btn-secondary btn-sm" data-enrich-ip="${ind.value}" data-enrich-type="${ind.type}">Enrich</button>
                </div>`).join('') || '<div class="text-muted" style="font-size:0.8125rem">No indicators recorded.</div>'}
            </div>
            <div id="enrich-result" style="margin-top:0.75rem"></div>
          </div>

          <!-- Timeline -->
          <div class="detail-section">
            <div class="detail-section-title">Timeline (${timeline.length} events)</div>
            <div class="timeline">
              ${timeline.slice(0, 20).map(e => `
                <div class="timeline-item">
                  <div class="timeline-content">
                    <div class="timeline-title">${e.type}: ${e.title || e.observed_source_ip || e.id.slice(0,8)}</div>
                    <div class="timeline-meta">${e.timestamp}</div>
                  </div>
                </div>`).join('') || '<div class="text-muted" style="font-size:0.8125rem">No timeline entries.</div>'}
            </div>
          </div>

          <!-- Relationship Graph -->
          <div class="detail-section">
            <div class="detail-section-title">Relationships (${rels.length})</div>
            ${rels.length ? renderRelationshipGraph(rels) : '<div class="graph-container"><div class="text-muted">No relationships recorded. Relationships are built from verified evidence.</div></div>'}
          </div>
        </div>

        <!-- Right panel -->
        <div>
          <!-- Confidence -->
          <div class="card" style="margin-bottom:1rem">
            <div class="card-title" style="margin-bottom:0.75rem">Attribution Level ${inv.attribution_level}/5</div>
            ${Object.entries(inv.confidence_scores || {}).map(([k, v]) =>
              `<div style="margin-bottom:0.5rem;font-size:0.8125rem">
                <div style="margin-bottom:2px;color:var(--text-secondary)">${k}</div>
                ${confidenceBar(v)}
              </div>`).join('') || '<div class="text-muted" style="font-size:0.8125rem">Unknown — insufficient evidence.</div>'}
            <div class="text-muted" style="font-size:0.75rem;margin-top:0.75rem">
              Human identity: <strong>Unknown</strong>. Attribution requires independent corroborated evidence.
            </div>
          </div>

          <!-- Evidence -->
          <div class="card" style="margin-bottom:1rem">
            <div class="card-title" style="margin-bottom:0.75rem">Evidence (${evidence.length})</div>
            ${evidence.slice(0, 10).map(e => `
              <div class="evidence-item">
                <div>
                  <div style="font-size:0.8125rem">${e.title}</div>
                  <div class="evidence-hash">${e.sha256 ? e.sha256.slice(0,16) + '…' : e.evidence_type}</div>
                </div>
                ${statusBadge(e.integrity_status)}
              </div>`).join('') || '<div class="text-muted" style="font-size:0.8125rem">No evidence stored.</div>'}
          </div>

          <!-- Callbacks -->
          <div class="card" style="margin-bottom:1rem">
            <div class="card-header">
              <span class="card-title">Callbacks (${callbacks.length})</span>
              <button class="btn btn-secondary btn-sm" id="register-cb-btn">Register Client</button>
            </div>
            ${callbacks.slice(0, 5).map(cb => `
              <div style="font-size:0.8125rem;padding:0.375rem 0;border-bottom:1px solid var(--border-subtle)">
                <span class="text-mono">${cb.observed_source_ip || 'unknown'}</span>
                <span class="text-muted" style="margin-left:8px">${formatRelative(cb.received_at)}</span>
              </div>`).join('') || '<div class="text-muted" style="font-size:0.8125rem">No callbacks received.</div>'}
          </div>

          <!-- Notes -->
          <div class="card">
            <div class="card-title" style="margin-bottom:0.5rem">Investigator Notes</div>
            <div style="font-size:0.8125rem;color:var(--text-secondary)">${inv.investigator_notes || '—'}</div>
            <button class="btn btn-secondary btn-sm" id="add-note-btn" style="margin-top:0.75rem">Edit Notes</button>
          </div>
        </div>
      </div>`

    document.getElementById('back-inv')?.addEventListener('click', () => {
      const { renderDetective } = import('./detective.js')
      // Reload the full detective view
      const pageContent = document.querySelector('.page-content')
      if (pageContent) { const m = document.getElementById('det-content'); if (m) loadInvestigationsInContainer(m) }
    })

    // Enrich indicators
    container.querySelectorAll('[data-enrich-ip]').forEach(btn => {
      btn.addEventListener('click', async () => {
        btn.disabled = true; btn.textContent = '…'
        try {
          const result = await trace.lookup({ indicator_type: btn.dataset.enrichType, value: btn.dataset.enrichIp, investigation_id: invId })
          const e = result.enrichment
          document.getElementById('enrich-result').innerHTML = e
            ? `<div class="card" style="font-size:0.8125rem">
                <strong>${btn.dataset.enrichIp}</strong><br>
                ${e.country_name || ''} · ${e.asn_org || ''} · ${e.network_provider || ''}<br>
                ${e.is_vpn ? '🔒 VPN ' : ''}${e.is_proxy ? '🔀 Proxy ' : ''}${e.is_tor ? '🧅 Tor ' : ''}${e.is_datacenter ? '🏢 Datacenter' : ''}
                <br><span class="text-muted">Provider: ${e.provider} · Available: ${e.is_available}</span>
              </div>`
            : '<div class="text-muted">No enrichment available.</div>'
        } catch (err) { toast.error(err.message) }
        finally { btn.disabled = false; btn.textContent = 'Enrich' }
      })
    })

    document.getElementById('register-cb-btn')?.addEventListener('click', () =>
      showCallbackModal(invId)
    )
    document.getElementById('add-note-btn')?.addEventListener('click', () =>
      showNotesModal(inv, invId)
    )
  } catch (e) { toast.error(e.message) }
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
      Relationships based on stored database evidence.
    </div>
  </div>`
}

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

function showCallbackModal(invId) {
  showModal({
    title: 'Register Callback Client',
    body: `
      <div class="research-banner">
        <strong>⚠ Authorised use only.</strong> Callback clients may only be used against systems
        you own or have explicit written authorisation to test. You must confirm consent below.
      </div>
      <div class="form-group"><label class="form-label">Client Name *</label>
        <input class="form-input" id="cb-name" placeholder="Lab VM 1" /></div>
      <div class="form-group"><label class="form-label">Test Environment ID</label>
        <input class="form-input" id="cb-env" placeholder="lab-vm-001" /></div>
      <div class="form-group"><label class="form-label">Consent Notes</label>
        <textarea class="form-textarea" id="cb-notes" rows="2" placeholder="Describe the authorised test environment."></textarea></div>
      <div class="form-group">
        <label style="display:flex;align-items:center;gap:8px;cursor:pointer">
          <input type="checkbox" id="cb-consent" />
          <span style="font-size:0.8125rem">I confirm this client will only be used against systems I own or have explicit authorisation to test.</span>
        </label>
      </div>
      <div id="cb-token-result"></div>`,
    confirmLabel: 'Register',
    onConfirm: async () => {
      if (!document.getElementById('cb-consent').checked) {
        toast.error('You must confirm authorisation before registering a callback client.')
        return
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
          allowed_fields: ['source_ip', 'user_agent'],
        })
        document.getElementById('cb-token-result').innerHTML = `
          <div style="color:var(--success);margin-top:0.5rem;font-size:0.8125rem">
            ✓ Registered. Token (store now — shown once):<br>
            <div class="key-display">${result.plaintext_token}</div>
          </div>`
      } catch (e) { toast.error(e.message) }
    },
  })
}

function showNotesModal(inv, invId) {
  showModal({
    title: 'Investigator Notes',
    body: `<textarea class="form-textarea" id="inv-notes-text" rows="6" style="width:100%">${inv.investigator_notes || ''}</textarea>`,
    confirmLabel: 'Save',
    onConfirm: async () => {
      try {
        await detective.updateInvestigation(invId, {
          investigator_notes: document.getElementById('inv-notes-text').value,
        })
        toast.success('Notes saved.')
        closeModal()
      } catch (e) { toast.error(e.message) }
    },
  })
}

function loadInvestigationsInContainer(el) {
  renderDetective({ innerHTML: '', ...el, querySelector: el.querySelector.bind(el), querySelectorAll: el.querySelectorAll.bind(el) })
}
