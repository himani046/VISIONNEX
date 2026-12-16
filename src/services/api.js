const API_BASE = (import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000').replace(/\/$/, '');

async function request(path, options = {}) {
  const response = await fetch(`${API_BASE}${path}`, options);
  const contentType = response.headers.get('content-type') || '';
  const body = contentType.includes('application/json') ? await response.json() : await response.text();
  if (!response.ok) {
    const message = typeof body === 'object' ? body.detail || body.message : body;
    throw new Error(message || `Request failed (${response.status})`);
  }
  return body;
}

export const api = {
  baseUrl: API_BASE,
  health: () => request('/health'),
  cameras: () => request('/api/v1/cameras'),
  registerCamera: (camera) => request('/api/v1/cameras', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(camera),
  }),
  cameraStatus: (id, status) => request(`/api/v1/cameras/${encodeURIComponent(id)}/status?status=${encodeURIComponent(status)}`, { method: 'PATCH' }),
  summary: () => request('/api/v1/analytics/summary'),
  events: () => request('/api/v1/events'),
  evaluateEvents: (jobId) => request(`/api/v1/events/evaluate/${encodeURIComponent(jobId)}`, { method: 'POST' }),
  updateEvent: (id, status) => request(`/api/v1/events/${encodeURIComponent(id)}/status?status=${encodeURIComponent(status)}`, { method: 'PATCH' }),
  upload: (file, cameraId = '') => {
    const data = new FormData();
    data.append('file', file);
    if (cameraId) data.append('camera_id', cameraId);
    return request('/api/v1/videos', { method: 'POST', body: data });
  },
  uploadKaggleBatch: (files, cameraId = '') => {
    const data = new FormData();
    Array.from(files).forEach((file) => data.append('files', file));
    if (cameraId) data.append('camera_id', cameraId);
    return request('/api/v1/kaggle/batches', { method: 'POST', body: data });
  },
  kaggleBatch: (id) => request(`/api/v1/kaggle/batches/${encodeURIComponent(id)}`),
  jobs: (limit = 50) => request(`/api/v1/jobs?limit=${limit}`),
  job: (id) => request(`/api/v1/jobs/${encodeURIComponent(id)}`),
  cancelJob: (id) => request(`/api/v1/jobs/${encodeURIComponent(id)}/cancel`, { method: 'POST' }),
  detections: (id, limit = 500) => request(`/api/v1/jobs/${encodeURIComponent(id)}/detections?limit=${limit}`),
  createAnnotatedVideo: (id) => request(`/api/v1/jobs/${encodeURIComponent(id)}/annotated-video`, { method: 'POST' }),
  annotatedVideoUrl: (id) => `${API_BASE}/api/v1/jobs/${encodeURIComponent(id)}/annotated-video`,
  search: (params) => request(`/api/v1/search?${new URLSearchParams(params)}`),
  submitCamera: (payload) => request('/api/v1/portal/camera-submissions', { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(payload) }),
  portalSubmissions: (headers={}) => request('/api/v1/portal/camera-submissions', { headers }),
  reviewCameraSubmission: (id,payload,headers={}) => request('/api/v1/portal/camera-submissions/'+encodeURIComponent(id)+'/review', { method:'POST', headers:{'Content-Type':'application/json',...headers}, body:JSON.stringify(payload) }),
  portalCrowd: (params,headers={}) => request('/api/v1/portal/crowd?'+new URLSearchParams(params), {headers}),
  portalAnpr: (params,headers={}) => request('/api/v1/portal/anpr?'+new URLSearchParams(params), {headers}),
  portalRetrieval: (params,headers={}) => request('/api/v1/portal/retrieval?'+new URLSearchParams(params), {headers}),
};
