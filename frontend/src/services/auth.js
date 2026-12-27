/**
 * Auth state management — token storage, org context, session persistence.
 */
import { auth as authApi, orgs } from './api.js'

export const authState = {
  user: null,
  token: null,
  refreshToken: null,
  org: null,
  orgId: null,
}

export function isAuthenticated() {
  return !!getStoredToken()
}

export function getStoredToken() {
  return sessionStorage.getItem('phantom_token') || localStorage.getItem('phantom_token')
}

export function persistSession(accessToken, refreshToken, remember = false) {
  const store = remember ? localStorage : sessionStorage
  store.setItem('phantom_token', accessToken)
  store.setItem('phantom_refresh_token', refreshToken)
  authState.token = accessToken
  authState.refreshToken = refreshToken
}

export function clearSession() {
  ['phantom_token', 'phantom_refresh_token', 'phantom_org_id', 'phantom_api_key']
    .forEach(k => { sessionStorage.removeItem(k); localStorage.removeItem(k) })
  authState.user = null
  authState.token = null
  authState.org = null
  authState.orgId = null
}

export function setOrgContext(org) {
  authState.org = org
  authState.orgId = org.id
  sessionStorage.setItem('phantom_org_id', org.id)
}

export async function loadSession() {
  const token = getStoredToken()
  if (!token) return false
  try {
    const user = await authApi.me()
    authState.user = user
    const orgList = await orgs.list()
    if (orgList?.length) {
      const storedOrgId = sessionStorage.getItem('phantom_org_id') || localStorage.getItem('phantom_org_id')
      const org = (storedOrgId && orgList.find(o => o.id === storedOrgId)) || orgList[0]
      setOrgContext(org)
    }
    return true
  } catch {
    clearSession()
    return false
  }
}

export async function login(email, password, remember) {
  const data = await authApi.login({ email, password })
  persistSession(data.access_token, data.refresh_token, remember)
  const user = await authApi.me()
  authState.user = user
  const orgList = await orgs.list()
  if (orgList?.length) setOrgContext(orgList[0])
  return { user, orgs: orgList }
}

export async function logout() {
  clearSession()
}
