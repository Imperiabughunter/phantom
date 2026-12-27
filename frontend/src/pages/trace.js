import { trace } from '../services/api.js'
import { formatRelative, statusBadge } from '../utils/formatters.js'
import { toast } from '../utils/notifications.js'

export async function renderTrace(container) {
  container.innerHTML = `
    <div class="page-header">
      <div><h2>TRACE</h2><div class="subtitle">Network and threat intelligence enrichment</div></div>
      <button class="btn btn-secondary btn-sm" id="trace-refresh">↻ Refresh</button>
    </div>

    <div class="card" style="margin-bottom:1.5rem">
      <div class="card-header"><span class="card-title">Indicator Lookup</span></div>
      <div style="display:flex;gap:0.75rem;align-items:flex-end;flex-wrap:wrap">
        <div class="form-group" style="margin:0;flex:1;min-width:140px">
          <label class="form-label">Type</label>
          <select class="form-select" id="lookup-type">
            <option value="ip">IP Address</option>
            <option value="domain">Domain</option>
            <option value="hash">Hash</option>
            <option value="url">URL</option>
          </select>
        </div>
        <div class="form-group" style="margin:0;flex:3;min-width:200px">
          <label class="form-label">Value</label>
          <input class="form-input" id="lookup-value" placeholder="203.0.113.42" />
        </div>
        <button class="btn btn-primary" id="lookup-btn">Lookup</button>
      </div>
      <div id="lookup-result" style="margin-top:1rem"></div>
    </div>

    <div class="card">
      <div class="card-header"><span class="card-title">Indicator History</span></div>
      <div id="indicators-list">
        <div class="skeleton" style="height:120px;border-radius:8px"></div>
      </div>
    </div>`

  document.getElementById('lookup-btn')?.addEventListener('click', async () => {
    const btn = document.getElementById('lookup-btn')
    const type = document.getElementById('lookup-type').value
    const value = document.getElementById('lookup-value').value.trim()
    if (!value) { toast.error('Enter a value to look up.'); return }
    btn.disabled = true; btn.textContent = 'Looking up…'
    try {
      const result = await trace.lookup({ indicator_type: type, value })
      const e = result.enrichment
      const r = document.getElementById('lookup-result')
      if (!e) {
        r.innerHTML = `<div class="text-muted">Indicator recorded. No enrichment available for this type.</div>`
      } else if (!e.is_available) {
        r.innerHTML = `<div class="text-warning">Enrichment unavailable: ${e.unavailability_reason || 'Provider unreachable'}</div>`
      } else {
        r.innerHTML = `
          <div class="card">
            <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(160px,1fr));gap:0.75rem;font-size:0.8125rem">
              ${row('Country', e.country_name)}
              ${row('Region', e.region)}
              ${row('City', e.city)}
              ${row('ASN', e.asn)}
              ${row('Organisation', e.asn_org)}
              ${row('Provider', e.network_provider)}
              ${row('VPN', e.is_vpn === null ? '—' : e.is_vpn ? 'Yes' : 'No')}
              ${row('Proxy', e.is_proxy === null ? '—' : e.is_proxy ? 'Yes' : 'No')}
              ${row('Tor', e.is_tor === null ? '—' : e.is_tor ? 'Yes' : 'No')}
              ${row('Datacenter', e.is_datacenter === null ? '—' : e.is_datacenter ? 'Yes' : 'No')}
            </div>
            <div class="text-muted" style="font-size:0.75rem;margin-top:0.75rem">
              Source: ${e.provider} · ${e.observed_at}
              <br><strong>Note:</strong> Approximate geolocation does not identify a person.
            </div>
          </div>`
      }
      await loadIndicators()
    } catch (err) { toast.error(err.message) }
    finally { btn.disabled = false; btn.textContent = 'Lookup' }
  })

  document.getElementById('trace-refresh')?.addEventListener('click', loadIndicators)
  await loadIndicators()

  async function loadIndicators() {
    const c = document.getElementById('indicators-list')
    try {
      const data = await trace.listIndicators()
      const items = data.items || []
      if (!items.length) { c.innerHTML = `<div class="empty-state"><div class="empty-state-title">No indicators recorded.</div></div>`; return }
      c.innerHTML = `<div class="table-container"><table>
        <thead><tr><th>Type</th><th>Value</th><th>Observations</th><th>Risk</th><th>Enriched</th><th>Last Seen</th></tr></thead>
        <tbody>${items.map(i => `<tr>
          <td><span class="badge badge-info">${i.indicator_type}</span></td>
          <td class="text-mono">${i.value}</td>
          <td>${i.observation_count}</td>
          <td>${(i.risk_score * 100).toFixed(0)}%</td>
          <td>${i.is_enriched ? '<span class="badge badge-success">Yes</span>' : '<span class="badge badge-muted">No</span>'}</td>
          <td>${formatRelative(i.last_seen)}</td>
        </tr>`).join('')}</tbody>
      </table></div>`
    } catch (e) { toast.error(e.message) }
  }
}

function row(label, value) {
  return `<div><div class="text-muted" style="font-size:0.7rem;text-transform:uppercase;letter-spacing:0.05em">${label}</div>
    <div style="font-weight:500">${value || '—'}</div></div>`
}
