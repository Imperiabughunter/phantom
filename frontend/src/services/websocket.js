/**
 * WebSocket client for real-time updates.
 * Connects to /ws/updates and dispatches custom DOM events.
 */

let ws = null
let reconnectTimer = null
const handlers = {}

export function connectWebSocket(orgId, token) {
  if (ws && ws.readyState === WebSocket.OPEN) return

  const proto = location.protocol === 'https:' ? 'wss' : 'ws'
  const url = `${proto}://${location.host}/ws/updates?org_id=${orgId}&token=${token}`

  try {
    ws = new WebSocket(url)

    ws.onopen = () => {
      console.debug('[WS] Connected')
      clearTimeout(reconnectTimer)
    }

    ws.onmessage = (e) => {
      try {
        const msg = JSON.parse(e.data)
        const type = msg.type || 'unknown'
        const fns = handlers[type] || []
        fns.forEach(fn => fn(msg.data))
        window.dispatchEvent(new CustomEvent('phantom:ws', { detail: msg }))
      } catch { /* ignore malformed */ }
    }

    ws.onclose = () => {
      console.debug('[WS] Disconnected — reconnecting in 5s')
      reconnectTimer = setTimeout(() => connectWebSocket(orgId, token), 5000)
    }

    ws.onerror = () => ws.close()
  } catch (e) {
    console.debug('[WS] Not available:', e.message)
  }
}

export function disconnectWebSocket() {
  clearTimeout(reconnectTimer)
  if (ws) { ws.onclose = null; ws.close(); ws = null }
}

export function onWsEvent(type, fn) {
  if (!handlers[type]) handlers[type] = []
  handlers[type].push(fn)
}

export function offWsEvent(type, fn) {
  if (handlers[type]) handlers[type] = handlers[type].filter(f => f !== fn)
}
