/**
 * PHANTOM API client — wraps every backend endpoint.
 * All calls go through the fetch() wrapper which handles auth headers,
 * JSON serialisation, and error normalisation.
 */

const BASE = '/api/v1'

function getToken() {
  return sessionStorage.getItem('phantom_token') || localStorage.getItem('phantom_token')
}

function getOrgId() {
  return sessionStorage.getItem('phantom_org_id') || localStorage.getItem('phantom_org_id')
}

function getApiKey() {
  return sessionStorage.getItem('phantom_api_key') || localStorage.getItem('phantom_api_key')
}

function buildHeaders(extra = {}) {
  const h = { 'Content-Type': 'application/json', ...extra }
  const token = getToken()
  const apiKey = getApiKey()
  const orgId = getOrgId()
  if (token) h['Authorization'] = `Bearer ${token}`
  if (apiKey) h['X-API-Key'] = apiKey
  if (orgId) h['X-Organisation-Id'] = orgId
  return h
}

export class ApiError extends Error {
  constructor(status, body) {
    super(body?.message || `HTTP ${status}`)
    this.status = status
    this.code = body?.code
    this.details = body?.details
  }
}

async function request(method, path, body, opts = {}) {
  const url = `${BASE}${path}`
  const headers = buildHeaders(opts.headers || {})

  const init = { method, headers }

  if (body instanceof FormData) {
    delete init.headers['Content-Type']
    init.body = body
  } else if (body !== undefined) {
    init.body = JSON.stringify(body)
  }

  const resp = await fetch(url, init)

  if (resp.status === 204) return null

  let data
  try { data = await resp.json() } catch { data = null }

  if (!resp.ok) throw new ApiError(resp.status, data)
  return data
}

const get  = (path, opts)       => request('GET',    path, undefined, opts)
const post = (path, body, opts) => request('POST',   path, body, opts)
const patch= (path, body, opts) => request('PATCH',  path, body, opts)
const del  = (path, opts)       => request('DELETE', path, undefined, opts)

// ── Auth ───────────────────────────────────────────────────────────────────────
export const auth = {
  register: (data)          => post('/auth/register', data),
  login:    (data)          => post('/auth/login', data),
  refresh:  (refreshToken)  => post('/auth/refresh', { refresh_token: refreshToken }),
  me:       ()              => get('/auth/me'),
}

// ── Organisations ──────────────────────────────────────────────────────────────
export const orgs = {
  list:   ()         => get('/organisations'),
  create: (data)     => post('/organisations', data),
  update: (id, data) => patch(`/organisations/${id}`, data),
}

// ── Applications ───────────────────────────────────────────────────────────────
export const applications = {
  list:   ()         => get('/applications'),
  create: (data)     => post('/applications', data),
  get:    (id)       => get(`/applications/${id}`),
  update: (id, data) => patch(`/applications/${id}`, data),
}

// ── API Keys ───────────────────────────────────────────────────────────────────
export const apiKeys = {
  list:   (appId)   => get(`/api-keys${appId ? `?application_id=${appId}` : ''}`),
  create: (data)    => post('/api-keys', data),
  revoke: (id)      => del(`/api-keys/${id}`),
  rotate: (id)      => post(`/api-keys/${id}/rotate`),
}

// ── Audit ─────────────────────────────────────────────────────────────────────
export const audit = {
  list: (page = 1) => get(`/audit-logs?page=${page}&page_size=50`),
}

// ── Overview ─────────────────────────────────────────────────────────────────
export const overview = {
  metrics:      () => get('/overview/metrics'),
  systemStatus: () => get('/overview/system-status'),
}

// ── SENTINEL ─────────────────────────────────────────────────────────────────
export const sentinel = {
  submitEvent:  (data)       => post('/events', data),
  listEvents:   (p = 1, filters = '') => get(`/events?page=${p}&page_size=25${filters}`),
  getEvent:     (id)         => get(`/events/${id}`),
  listRules:    ()           => get('/detection-rules'),
  listIncidents:(p = 1, status = '') => get(`/incidents?page=${p}&page_size=25${status ? `&status=${status}` : ''}`),
  getIncident:  (id)         => get(`/incidents/${id}`),
  updateIncident:(id, data)  => patch(`/incidents/${id}`, data),
  investigate:  (id)         => post(`/incidents/${id}/investigate`),
}

// ── GHOST ─────────────────────────────────────────────────────────────────────
export const ghost = {
  listProfiles:    (p = 1) => get(`/ghost/profiles?page=${p}&page_size=25`),
  createProfile:   (data)  => post('/ghost/profiles', data),
  getProfile:      (id)    => get(`/ghost/profiles/${id}`),
  listEnvironments:(p = 1) => get(`/ghost/environments?page=${p}&page_size=25`),
  createEnvironment:(data) => post('/ghost/environments', data),
  getEnvironment:  (id)    => get(`/ghost/environments/${id}`),
  resetEnvironment:(id)    => post(`/ghost/environments/${id}/reset`),
  terminateEnvironment:(id)=> post(`/ghost/environments/${id}/terminate`),
  listSessions:    (p = 1, envId = '') => get(`/ghost/sessions?page=${p}&page_size=25${envId ? `&environment_id=${envId}` : ''}`),
  getSession:      (id)    => get(`/ghost/sessions/${id}`),
  getSessionActivity:(id)  => get(`/ghost/sessions/${id}/activity`),
  listPolicies:    ()      => get('/ghost/routing-policies'),
  createPolicy:    (data)  => post('/ghost/routing-policies', data),
  gatewayProbe:    (data)  => post('/gateway/probe', data),
}

// ── PARALLEL ──────────────────────────────────────────────────────────────────
export const parallel = {
  submitFile: (formData)   => request('POST', '/parallel/files', formData),
  getFile:    (id)         => get(`/parallel/files/${id}`),
  listJobs:   (p = 1)      => get(`/parallel/jobs?page=${p}&page_size=25`),
  createJob:  (data)       => post('/parallel/jobs', data),
  getJob:     (id)         => get(`/parallel/jobs/${id}`),
  getReport:  (id)         => get(`/parallel/reports/${id}`),
}

// ── CYBER DETECTIVE ───────────────────────────────────────────────────────────
export const detective = {
  listInvestigations: (p = 1) => get(`/detective/investigations?page=${p}&page_size=25`),
  createInvestigation:(data)  => post('/detective/investigations', data),
  getInvestigation:   (id)    => get(`/detective/investigations/${id}`),
  updateInvestigation:(id, d) => patch(`/detective/investigations/${id}`, d),
  getTimeline:        (id)    => get(`/detective/investigations/${id}/timeline`),
  getRelationships:   (id)    => get(`/detective/investigations/${id}/relationships`),
  getEvidence:        (id)    => get(`/detective/investigations/${id}/evidence`),
  getCallbacks:       (id)    => get(`/detective/investigations/${id}/callbacks`),
  addFinding:         (id, d) => post(`/detective/investigations/${id}/findings`, d),
  listFindings:       (id)    => get(`/detective/investigations/${id}/findings`),
  updateFinding:      (id, fid, d) => patch(`/detective/investigations/${id}/findings/${fid}`, d),
  deleteFinding:      (id, fid)    => del(`/detective/investigations/${id}/findings/${fid}`),
  addRelationship:    (id, d) => post(`/detective/investigations/${id}/relationships`, d),
  registerCallback:   (data)  => post('/detective/callbacks/register', data),
  listCallbackClients:(id)    => get(`/detective/investigations/${id}/callback-clients`),
  deactivateCallbackClient: (cid) => post(`/detective/callbacks/${cid}/deactivate`),
  listAllCallbacks:   ()      => get('/detective/callbacks'),
  // Beacons
  listBeacons:        (invId) => get(`/detective/investigations/${invId}/beacons`),
  createBeacon:       (invId, formData) => request('POST', `/detective/investigations/${invId}/beacons`, formData),
  uploadBeaconPayload:(clientId, formData) => request('POST', `/detective/beacons/${clientId}/payload`, formData),
  listBeaconHits:     (invId, clientId = '') => get(`/detective/investigations/${invId}/beacon-hits${clientId ? `?client_id=${clientId}` : ''}`),
}

// ── TRACE ─────────────────────────────────────────────────────────────────────
export const trace = {
  lookup:         (data)    => post('/trace/lookup', data),
  listIndicators: (p = 1, type = '') => get(`/trace/indicators?page=${p}&page_size=25${type ? `&indicator_type=${type}` : ''}`),
  getIndicator:   (id)      => get(`/trace/indicators/${id}`),
  getRelationships:(id)     => get(`/trace/indicators/${id}/relationships`),
}

// ── VAULT ─────────────────────────────────────────────────────────────────────
export const vault = {
  listEvidence:   (p = 1, invId = '') => get(`/vault/evidence?page=${p}&page_size=25${invId ? `&investigation_id=${invId}` : ''}`),
  createEvidence: (formData) => request('POST', '/vault/evidence', formData),
  getEvidence:    (id)       => get(`/vault/evidence/${id}`),
  verify:         (id)       => post(`/vault/evidence/${id}/verify`),
  getHistory:     (id)       => get(`/vault/evidence/${id}/history`),
}

// ── INTELLIGENCE ──────────────────────────────────────────────────────────────
export const intelligence = {
  generateReport: (data)   => post('/intelligence/reports', data),
  listReports:    (p = 1)  => get(`/intelligence/reports?page=${p}&page_size=25`),
  getReport:      (id)     => get(`/intelligence/reports/${id}`),
  providerStatus: ()       => get('/intelligence/provider-status'),
}

// ── RESPONSE ──────────────────────────────────────────────────────────────────
export const response = {
  listRecommendations: (p = 1) => get(`/response/recommendations?page=${p}&page_size=25`),
  createRecsFromReport:(rId)   => post(`/response/reports/${rId}/recommendations`),
  createActionFromRecommendation: (recId) => post(`/response/recommendations/${recId}/actions`),
  listActions:   (p = 1, status = '') => get(`/response/actions?page=${p}&page_size=25${status ? `&status=${status}` : ''}`),
  createAction:  (data)   => post('/response/actions', data),
  getAction:     (id)     => get(`/response/actions/${id}`),
  approve:       (id)     => post(`/response/actions/${id}/approve`),
  reject:        (id, reason = '') => post(`/response/actions/${id}/reject`, { reason }),
  execute:       (id)     => post(`/response/actions/${id}/execute`),
}

// ── NERVE ─────────────────────────────────────────────────────────────────────
export const nerve = {
  health:        ()        => get('/nerve/health'),
  listResources: (p = 1)   => get(`/nerve/resources?page=${p}&page_size=25`),
  listOperations:(p = 1)   => get(`/nerve/operations?page=${p}&page_size=25`),
  cleanup:       ()        => post('/nerve/cleanup'),
}
