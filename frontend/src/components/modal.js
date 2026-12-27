/**
 * Reusable modal component.
 */

let _overlay = null

export function showModal({ title, body, confirmLabel = 'Confirm', onConfirm, danger = false }) {
  closeModal()
  _overlay = document.createElement('div')
  _overlay.className = 'modal-overlay'
  _overlay.innerHTML = `
    <div class="modal">
      <div class="modal-header">
        <span class="modal-title">${title}</span>
        <button class="modal-close" id="modal-close-btn">✕</button>
      </div>
      <div class="modal-body">${body}</div>
      <div class="modal-footer">
        <button class="btn btn-secondary" id="modal-cancel-btn">Cancel</button>
        <button class="btn ${danger ? 'btn-danger' : 'btn-primary'}" id="modal-confirm-btn">${confirmLabel}</button>
      </div>
    </div>`
  document.body.appendChild(_overlay)
  _overlay.querySelector('#modal-close-btn').addEventListener('click', closeModal)
  _overlay.querySelector('#modal-cancel-btn').addEventListener('click', closeModal)
  _overlay.querySelector('#modal-confirm-btn').addEventListener('click', onConfirm)
  _overlay.addEventListener('click', e => { if (e.target === _overlay) closeModal() })
}

export function closeModal() {
  if (_overlay) { _overlay.remove(); _overlay = null }
}
