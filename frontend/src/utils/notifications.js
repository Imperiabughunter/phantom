/**
 * Toast notification system.
 */

let container = null

function getContainer() {
  if (!container) {
    container = document.createElement('div')
    container.className = 'notification-container'
    document.body.appendChild(container)
  }
  return container
}

export function notify(message, type = 'info', duration = 4000) {
  const el = document.createElement('div')
  el.className = `notification notification-${type}`
  el.textContent = message
  getContainer().appendChild(el)
  setTimeout(() => {
    el.style.opacity = '0'
    el.style.transition = 'opacity 0.3s'
    setTimeout(() => el.remove(), 300)
  }, duration)
}

export const toast = {
  success: (msg) => notify(msg, 'success'),
  error:   (msg) => notify(msg, 'error'),
  warning: (msg) => notify(msg, 'warning'),
  info:    (msg) => notify(msg, 'info'),
}
