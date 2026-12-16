import { useCallback, useEffect, useMemo, useState } from 'react';
import { Activity, AlertTriangle, Archive, Camera, CheckCircle2, ChevronRight, CircleDot, Crosshair, Database, FileVideo, Loader2, MapPin, RefreshCw, Search, Shield, Upload, Video, Wifi, X } from 'lucide-react';
import CityMap from './features/CityMap';
import { api } from './services/api';
import './styles/command.css';
import './styles/live-app.css';

const formatTime = (value) => value ? new Date(value).toLocaleString() : '—';
const pretty = (value) => String(value || '').replaceAll('_', ' ').toUpperCase();

export default function App() {
  const [health, setHealth] = useState('checking');
  const [cameras, setCameras] = useState([]);
  const [summary, setSummary] = useState(null);
  const [events, setEvents] = useState([]);
  const [jobs, setJobs] = useState([]);
  const [activeJob, setActiveJob] = useState('');
  const [job, setJob] = useState(null);
  const [detections, setDetections] = useState([]);
  const [searchText, setSearchText] = useState('');
  const [objectType, setObjectType] = useState('all');
  const [selectedCamera, setSelectedCamera] = useState('');
  const [uploadCameraId, setUploadCameraId] = useState('');
  const [createUploadCamera, setCreateUploadCamera] = useState(false);
  const [uploadCameraForm, setUploadCameraForm] = useState({ name: '', location: '', latitude: '', longitude: '' });
  const [creatingUploadCamera, setCreatingUploadCamera] = useState(false);
  const [footageSidebarOpen, setFootageSidebarOpen] = useState(true);
  const [openCameraFolders, setOpenCameraFolders] = useState({});
  const [footageCameraFilter, setFootageCameraFilter] = useState('all');
  const [renderingFeedJob, setRenderingFeedJob] = useState('');
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [file, setFile] = useState(null);
  const [useKaggle, setUseKaggle] = useState(false);
  const [batchFiles, setBatchFiles] = useState([]);
  const [batch, setBatch] = useState(null);
  const [cameraForm, setCameraForm] = useState({ name: '', location: '', latitude: '', longitude: '' });
  const [registering, setRegistering] = useState(false);
  const [renderingVideo, setRenderingVideo] = useState(false);
  const [annotatedVideo, setAnnotatedVideo] = useState('');

  const loadDashboard = useCallback(async () => {
    try {
      const [cameraData, summaryData, eventData, healthData, jobData] = await Promise.all([
        api.cameras(), api.summary(), api.events(), api.health(), api.jobs(),
      ]);
      setCameras(cameraData.items || []);
      setSummary(summaryData);
      setEvents(eventData.items || []);
      setJobs(jobData.items || []);
      setHealth(healthData.status === 'ok' ? 'online' : 'offline');
    } catch (err) {
      setHealth('offline');
      setError(err.message || 'Cannot reach the VISIONNEX API.');
    }
  }, []);

  useEffect(() => { loadDashboard(); }, [loadDashboard]);

  useEffect(() => {
    if (!activeJob) return undefined;
    let cancelled = false;
    const refresh = async () => {
      try {
        const [jobData, detectionData] = await Promise.all([api.job(activeJob), api.detections(activeJob)]);
        if (cancelled) return;
        setJob(jobData);
        setDetections(detectionData.items || []);
        if (jobData.status === 'completed' && jobData.annotated_video_ready) {
          setAnnotatedVideo(api.annotatedVideoUrl(activeJob) + '?v=' + encodeURIComponent(jobData.completed_at || 'ready'));
        } else {
          setAnnotatedVideo('');
        }
        if (['completed', 'failed', 'cancelled'].includes(jobData.status)) {
          loadDashboard();
        }
      } catch (err) {
        if (!cancelled) setError(err.message);
      }
    };
    refresh();
    const timer = window.setInterval(refresh, 2500);
    return () => { cancelled = true; window.clearInterval(timer); };
  }, [activeJob, loadDashboard]);

  useEffect(() => {
    const id = batch?.batch_id || batch?.id;
    if (!id) return undefined;
    let cancelled = false;
    const refreshBatch = async () => {
      try {
        const result = await api.kaggleBatch(id);
        if (!cancelled) {
          setBatch(result);
          if (['completed', 'partial', 'failed'].includes(result.status)) {
            loadDashboard();
            const latestJobs = await api.jobs();
            if (cancelled) return;
            const firstCompleted = (latestJobs.items || []).find((item) => item.status === 'completed' && item.annotated_video_ready);
            if (firstCompleted) setActiveJob(firstCompleted.id);
          }
        }
      } catch (err) { if (!cancelled) setError(err.message); }
    };
    refreshBatch();
    const timer = window.setInterval(refreshBatch, 10000);
    return () => { cancelled = true; window.clearInterval(timer); };
  }, [batch?.batch_id, batch?.id, loadDashboard]);

  const cameraPoints = useMemo(() => cameras.map((camera) => ({
    id: camera.id, name: camera.name, lat: camera.latitude, lng: camera.longitude,
    status: camera.status, n: 0,
  })), [cameras]);

  const visibleDetections = useMemo(() => detections.filter((item) => {
    const matchesType = objectType === 'all' || item.object_type === objectType;
    const text = searchText.trim().toLowerCase();
    const matchesText = !text || [item.class_name, item.object_type, item.track_id, item.frame]
      .some((value) => String(value ?? '').toLowerCase().includes(text));
    return matchesType && matchesText;
  }), [detections, objectType, searchText]);

  const handleUpload = async (event) => {
    event.preventDefault();
    if ((useKaggle ? !batchFiles.length : !file) || !uploadCameraId) return;
    setUploading(true); setError(''); setNotice('');
    try {
      if (useKaggle) {
        const result = await api.uploadKaggleBatch(batchFiles, uploadCameraId);
        setBatch(result);
        setNotice('Kaggle batch accepted. Videos will run in sequential GPU chunks.');
        setBatchFiles([]);
        event.target.reset();
        return;
      }
      const result = await api.upload(file, uploadCameraId);
      setActiveJob(result.job_id);
      setJobs((current) => [{ id: result.job_id, filename: file.name, status: result.status }, ...current.filter((item) => item.id !== result.job_id)]);
      setJob({ id: result.job_id, filename: file.name, status: result.status, processed_frames: 0, total_frames: 0, detection_count: 0 });
      setDetections([]);
      setNotice('Video accepted. The backend inference service is processing it.');
      setFile(null);
      event.target.reset();
    } catch (err) {
      setError(err.message || 'Video upload failed.');
    } finally { setUploading(false); }
  };

  const handleCreateUploadCamera = async () => {
    setCreatingUploadCamera(true); setError('');
    try {
      const created = await api.registerCamera({
        ...uploadCameraForm,
        latitude: Number(uploadCameraForm.latitude),
        longitude: Number(uploadCameraForm.longitude),
      });
      setCameras((current) => [created, ...current.filter((camera) => camera.id !== created.id)]);
      setUploadCameraId(created.id);
      setSelectedCamera(created.id);
      setUploadCameraForm({ name: '', location: '', latitude: '', longitude: '' });
      setCreateUploadCamera(false);
      setNotice('Camera created and selected for this upload.');
      await loadDashboard();
    } catch (err) {
      setError(err.message || 'Could not create camera.');
    } finally {
      setCreatingUploadCamera(false);
    }
  };

  const handleRegisterCamera = async (event) => {
    event.preventDefault();
    setRegistering(true); setError('');
    try {
      await api.registerCamera({
        ...cameraForm, latitude: Number(cameraForm.latitude), longitude: Number(cameraForm.longitude),
      });
      setCameraForm({ name: '', location: '', latitude: '', longitude: '' });
      setNotice('Camera registered.');
      await loadDashboard();
    } catch (err) { setError(err.message || 'Camera registration failed.'); }
    finally { setRegistering(false); }
  };

  const generateAnnotatedVideo = async () => {
    if (!job?.id) return;
    setRenderingVideo(true); setError('');
    try {
      await api.createAnnotatedVideo(job.id);
      setAnnotatedVideo(api.annotatedVideoUrl(job.id) + '?v=' + Date.now());
      setNotice('Annotated MP4 generated from the saved detections.');
    } catch (err) { setError(err.message || 'Could not generate annotated video.'); }
    finally { setRenderingVideo(false); }
  };

  const selectJob = (id) => { setActiveJob(id); setError(''); };
  const activeProcessingJobs = jobs.filter((item) => ['queued', 'processing'].includes(String(item.status || '').toLowerCase())).length;
  const eventCount = summary?.open_events ?? events.filter((item) => item.status === 'OPEN').length;
  const totalDetections = summary?.detections_by_type?.reduce((sum, item) => sum + item.records, 0) ?? 0;
  const completedFootageJobs = jobs.filter((item) =>
    String(item.status || '').toLowerCase() === 'completed' &&
    !item.cancel_requested &&
    (footageCameraFilter === 'all' || item.camera_id === footageCameraFilter)
  );

  return <main className="vx live-app">
    <header className="top-dock">
      <a className="dock-brand" href="#overview"><span className="dock-mark"><Crosshair size={16}/></span><b>VISIONNEX</b></a>
      <nav className="dock-nav"><a className="dock-item active" href="#overview">OVERVIEW</a><a className="dock-item" href="#ingestion">VIDEO INGESTION</a><a className="dock-item" href="#cameras">CAMERAS</a><a className="dock-item" href="#observations">OBSERVATIONS</a><a className="dock-item" href="#events">EVENTS</a></nav>
      <div className="dock-status"><span className={health === 'online' ? 'api-state online' : 'api-state'}><i/> API {health.toUpperCase()}</span><button onClick={loadDashboard}><RefreshCw size={13}/> REFRESH</button></div>
    </header>


    <div className="dashboard-frame">
    <div className="live-shell">

      <section id="overview" className="live-hero live-hero-cinematic">
        <div className="hero-copy"><small className="eyebrow">VIDEO INTELLIGENCE / RESEARCH DEMO</small><h1>See the network.<br/><em>Understand the movement.</em></h1><p>Upload authorized footage, run the hybrid detection pipeline and inspect the observations persisted by VISIONNEX.</p></div>
        <div className="hero-traffic-scene" aria-label="Animated traffic-safety scene: a car approaches a motorcyclist, a simulated collision occurs, and the camera zooms in on the fallen rider." role="img">
          <svg viewBox="0 0 900 420" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
            <defs>
              <linearGradient id="heroSky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#111d25"/><stop offset="1" stopColor="#31434b"/></linearGradient>
              <linearGradient id="heroRoad" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#34434a"/><stop offset="1" stopColor="#10191f"/></linearGradient>
              <linearGradient id="heroCar" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stopColor="#ffc16b"/><stop offset="1" stopColor="#d56b24"/></linearGradient>
              <filter id="heroGlow"><feGaussianBlur stdDeviation="9"/></filter>
            </defs>
            <rect width="900" height="420" fill="url(#heroSky)"/>
            <g className="hero-city" fill="#17262d">
              <path d="M0 145V70h52v75h28V42h62v103h32V84h47v61h40V57h70v88h38V95h55v50h42V65h67v80h34V38h59v107h31V79h65v66h32V52h66v93h40V90h55v55z"/>
              <g fill="#f6b96e" opacity=".48"><path d="M95 60h7v8h-7zm24 0h7v8h-7zM270 75h7v8h-7zm25 0h7v8h-7zM690 55h7v8h-7zm25 0h7v8h-7zM790 75h7v8h-7z"/></g>
            </g>
            <path d="M330 132h240L900 420H0z" fill="url(#heroRoad)"/>
            <path d="M442 132h16L505 420h-28zM478 132h7l95 288h-15z" fill="#d6e0dc" opacity=".45"/>
            <path d="M340 132h5L190 420h-9zM555 132h5l170 288h-10z" fill="#f5b96b" opacity=".55"/>
            <g className="hero-road-dashes" fill="#dfe8e5" opacity=".7"><path d="M444 160h8l-3 24h-8zM434 222h12l-5 37h-12zM415 312h17l-8 55h-17z"/></g>
            <g className="hero-signal">
              <path d="M705 90v100" stroke="#8b9a98" strokeWidth="7"/><rect x="680" y="73" width="48" height="92" rx="10" fill="#0b1419" stroke="#91a09c" strokeWidth="3"/>
              <circle className="signal-red" cx="704" cy="96" r="11" fill="#ff5c50"/><circle cx="704" cy="119" r="10" fill="#4b5555"/><circle cx="704" cy="143" r="10" fill="#4b5555"/>
              <path d="M705 190h-18" stroke="#8b9a98" strokeWidth="5"/>
            </g>
            <g className="hero-camera-frame" fill="none" stroke="#eab36e" strokeWidth="2" opacity=".65">
              <path d="M520 202h28v-12m-28 12v28m0-28h-28m28 0v-28M780 330h-28v12m28-12v-28m0 28h28m-28 0v28"/>
            </g>
            <g className="hero-traffic-action">
              <g className="hero-bike">
                <circle cx="0" cy="0" r="13" fill="none" stroke="#c8d8d6" strokeWidth="5"/><circle cx="67" cy="0" r="13" fill="none" stroke="#c8d8d6" strokeWidth="5"/>
                <path d="M0 0l24-27 18 27H0l22-27h23l22 27" fill="none" stroke="#f0a34e" strokeWidth="7" strokeLinejoin="round"/>
                <circle cx="31" cy="-48" r="10" fill="#e9b17a"/><path d="M30-37l-9 24 18 12m-18-12-20 5m28-29 17 13" fill="none" stroke="#dce5e2" strokeWidth="9" strokeLinecap="round"/>
              </g>
              <g className="hero-rider-fallen">
                <circle cx="0" cy="0" r="11" fill="#e9b17a"/><path d="M12 2l42 10 26-8m-26 8-24 23m24-23 26 24" fill="none" stroke="#dce5e2" strokeWidth="12" strokeLinecap="round"/>
                <path d="M-10 0l-13-10" stroke="#f0a34e" strokeWidth="6" strokeLinecap="round"/>
              </g>
              <g className="hero-car">
                <path d="M-70-28h112l19 24v43h-150V-4z" fill="url(#heroCar)" stroke="#ffe0b5" strokeWidth="3"/>
                <path d="M-35-24h56l17 23h-89z" fill="#233944" stroke="#8ea8aa" strokeWidth="2"/>
                <rect x="-56" y="30" width="19" height="15" rx="5" fill="#0b1115"/><rect x="37" y="30" width="19" height="15" rx="5" fill="#0b1115"/>
                <rect x="-69" y="-5" width="10" height="13" rx="3" fill="#fff0c8"/><rect x="50" y="-5" width="10" height="13" rx="3" fill="#fff0c8"/>
              </g>
              <g className="hero-impact" filter="url(#heroGlow)"><circle cx="0" cy="0" r="55" fill="#ffb35f" opacity=".85"/></g>
              <g className="hero-impact-lines" stroke="#ffca83" strokeWidth="5" strokeLinecap="round"><path d="M0-65v-24M-62-30l-22-13M62-30l22-13M-75 18h-26M75 18h26"/></g>
            </g>
            <g className="hero-zoom-overlay" fill="none" stroke="#f2b56c" strokeWidth="2"><circle cx="0" cy="0" r="62"/><circle cx="0" cy="0" r="48" strokeDasharray="4 8"/><path d="M-85 0h170M0-85v170"/></g>
            <text x="34" y="36" fill="#d8e5df" fontSize="13" letterSpacing="3" fontFamily="monospace">LIVE TRAFFIC ANALYTICS</text>
            <text x="34" y="58" fill="#f0b46d" fontSize="10" letterSpacing="2" fontFamily="monospace">INCIDENT SIMULATION / LOOP 01</text>
          </svg>
          <div className="hero-scene-vignette"/>
          <div className="hero-scene-caption"><span className="hero-scene-dot"/> INCIDENT REPLAY <b>AI CAMERA TRACKING</b></div>
        </div>
        <div className="hero-status"><span><i/> {health === 'online' ? 'BACKEND CONNECTED' : 'BACKEND DISCONNECTED'}</span><small>{api.baseUrl}</small></div>
      </section>

      {error && <div className="live-alert error"><AlertTriangle size={16}/><span>{error}</span><button onClick={() => setError('')}><X size={15}/></button></div>}
      {notice && <div className="live-alert success"><CheckCircle2 size={16}/><span>{notice}</span><button onClick={() => setNotice('')}><X size={15}/></button></div>}

      <section className="live-metrics">
        <article><span><Camera size={16}/></span><small>REGISTERED CAMERAS</small><strong>{summary?.registered_cameras ?? cameras.length}</strong></article>
        <article><span><Database size={16}/></span><small>DETECTION RECORDS</small><strong>{totalDetections.toLocaleString()}</strong></article>
        <article><span><Archive size={16}/></span><small>ACTIVE JOBS</small><strong>{activeProcessingJobs}</strong></article>
        <article><span><AlertTriangle size={16}/></span><small>OPEN EVENT CANDIDATES</small><strong>{eventCount}</strong></article>
      </section>

      <div className="workspace-layout"><div className="workspace-main">
      <section id="ingestion" className="live-panel ingestion-panel">
        <div className="panel-heading"><div><small className="eyebrow">01 / INGESTION</small><h2>Process videos</h2><p>Run one video locally or submit a multi-video batch to Kaggle GPU.</p></div><span className="panel-tag"><Wifi size={13}/> PERSISTENT API</span></div>
        <form className="upload-form" onSubmit={handleUpload}>
          <label className="file-drop"><FileVideo size={25}/><strong>{useKaggle ? (batchFiles.length ? batchFiles.length + ' videos selected' : 'Choose a batch of traffic videos') : (file?.name || 'Choose a traffic video')}</strong><small>MP4, AVI, MOV, MKV or M4V · maximum 500 MB per video</small><input type="file" multiple={useKaggle} accept=".mp4,.avi,.mov,.mkv,.m4v,video/*" onChange={(e) => { if (useKaggle) setBatchFiles(Array.from(e.target.files || [])); else setFile(e.target.files?.[0] || null); }}/></label>
          <div className="camera-target"><span>STORE FOOTAGE IN CAMERA FOLDER</span><select required value={uploadCameraId} onChange={(e) => setUploadCameraId(e.target.value)}><option value="">Select existing camera</option>{cameras.map((camera) => <option key={camera.id} value={camera.id}>{camera.name} · {camera.id}</option>)}</select><button type="button" className="create-camera-toggle" onClick={() => setCreateUploadCamera((value) => !value)}>{createUploadCamera ? '− Cancel new camera' : '+ Create new camera'}</button></div>
          {createUploadCamera && <div className="upload-camera-create"><b>New camera details</b><div className="upload-camera-grid"><input minLength="2" placeholder="Camera name" value={uploadCameraForm.name} onChange={(e) => setUploadCameraForm({...uploadCameraForm, name:e.target.value})}/><input minLength="2" placeholder="Location / site" value={uploadCameraForm.location} onChange={(e) => setUploadCameraForm({...uploadCameraForm, location:e.target.value})}/><input type="number" step="any" min="-90" max="90" placeholder="Latitude" value={uploadCameraForm.latitude} onChange={(e) => setUploadCameraForm({...uploadCameraForm, latitude:e.target.value})}/><input type="number" step="any" min="-180" max="180" placeholder="Longitude" value={uploadCameraForm.longitude} onChange={(e) => setUploadCameraForm({...uploadCameraForm, longitude:e.target.value})}/></div><button type="button" className="secondary-action" disabled={creatingUploadCamera || !uploadCameraForm.name.trim() || !uploadCameraForm.location.trim() || uploadCameraForm.latitude === '' || uploadCameraForm.longitude === ''} onClick={handleCreateUploadCamera}>{creatingUploadCamera ? 'CREATING…' : 'CREATE & SELECT CAMERA'}</button></div>}
          <label className="kaggle-toggle"><input type="checkbox" checked={useKaggle} onChange={(e) => { setUseKaggle(e.target.checked); setFile(null); setBatchFiles([]); }}/><span><b>Use Kaggle GPU</b><small>Multi-video batch · sequential GPU chunks</small></span></label>
          <button className="primary-action" type="submit" disabled={(useKaggle ? !batchFiles.length : !file) || !uploadCameraId || uploading || health !== 'online' || !cameras.length}>{uploading ? <Loader2 className="spin" size={16}/> : <Upload size={16}/>} {uploading ? 'UPLOADING…' : 'UPLOAD & PROCESS'}</button>
        </form>
        {batch && <div className="job-card batch-card"><div className="job-title"><div><small>KAGGLE GPU BATCH · {batch.id || batch.batch_id}</small><strong>{batch.total_videos} videos · chunk {batch.current_chunk || 0} / {batch.total_chunks || '—'}</strong></div><span className={'job-status ' + batch.status}>{pretty(batch.status)}</span></div><div className="job-stats"><span>Completed <b>{batch.completed_videos || 0}</b></span><span>Failed <b>{batch.failed_videos || 0}</b></span><span>Total <b>{batch.total_videos}</b></span></div><div className="progress-track"><i style={{width: Math.min(100, (((batch.completed_videos || 0) + (batch.failed_videos || 0)) / Math.max(1, batch.total_videos)) * 100) + '%'}}/></div>{batch.error && <p className="job-error">{batch.error}</p>}<small className="data-note">Per-video results become available when each GPU chunk finishes.</small></div>}
        {job && <div className="job-card"><div className="job-title"><div><small>ACTIVE PROCESSING JOB</small><strong>{job.filename || job.id}</strong></div><span className={'job-status ' + job.status}>{pretty(job.status)}</span></div><div className="job-stats"><span>Frames <b>{job.processed_frames ?? 0} / {job.total_frames || '—'}</b></span><span>Detection records <b>{job.detection_count ?? detections.length}</b></span><span>Created <b>{formatTime(job.created_at)}</b></span></div>{job.total_frames > 0 && <div className="progress-track"><i style={{width: Math.min(100, ((job.processed_frames || 0) / job.total_frames) * 100) + '%'}}/></div>}{['queued', 'processing'].includes(job.status) && !job.cancel_requested && <button className="secondary-action cancel-job-action" onClick={async () => { try { const result = await api.cancelJob(job.id); setJob((current) => current ? { ...current, status: result.status || current.status, cancel_requested: Boolean(result.cancel_requested), error: result.status === 'cancelled' ? result.message : current.error } : current); setNotice(result.message || 'Cancellation requested.'); await loadDashboard(); } catch (err) { setError(err.message || 'Could not cancel this job.'); } }}>STOP JOB</button>}{job.cancel_requested && <p className="job-error">Cancellation requested…</p>}{job.status === 'failed' && <p className="job-error">{job.error}</p>}{job.status === 'completed' && <p className="job-complete"><CheckCircle2 size={14}/> Processing completed. Observations loaded from SQLite.</p>}{job.status === 'completed' && <div className="annotated-video-tools">{annotatedVideo ? <div className="annotated-video-preview"><video controls playsInline preload="metadata" src={annotatedVideo}/><a href={annotatedVideo} download>DOWNLOAD ANNOTATED MP4</a></div> : <button className="secondary-action" onClick={generateAnnotatedVideo} disabled={renderingVideo}>{renderingVideo ? <Loader2 className="spin" size={14}/> : <Video size={14}/>} {renderingVideo ? 'RENDERING VIDEO…' : 'GENERATE ANNOTATED VIDEO'}</button>}</div>}{job.status === 'cancelled' && <p className="job-error">Job cancelled. Previously saved detections remain available.</p>}</div>}
      </section>

      <div className="live-columns">
        <section id="cameras" className="live-panel">
          <div className="panel-heading"><div><small className="eyebrow">02 / CAMERA REGISTRY</small><h2>Camera network</h2><p>Registered locations stored in SQLite.</p></div><span className="panel-tag">{cameras.length} NODES</span></div>
          {cameraPoints.length > 0 ? <CityMap cameras={cameraPoints} active={selectedCamera || cameraPoints[0]?.id} onSelect={setSelectedCamera} zones={false}/> : <div className="empty-map"><MapPin size={24}/><b>No cameras registered</b><span>Add a camera below to populate the map.</span></div>}
          <div className="camera-list">{cameras.map((camera) => <div key={camera.id} className="camera-row"><span className="camera-dot"/><div><b>{camera.name}</b><small>{camera.id} · {camera.location}</small></div><select aria-label={'Status for ' + camera.name} value={camera.status} onChange={async (e) => { try { await api.cameraStatus(camera.id, e.target.value); await loadDashboard(); } catch (err) { setError(err.message); } }}><option>ONLINE</option><option>STANDBY</option><option>OFFLINE</option></select></div>)}</div>
          <form className="camera-register" onSubmit={handleRegisterCamera}><h3>Register a camera</h3><div className="form-grid"><input required minLength="2" placeholder="Camera name" value={cameraForm.name} onChange={(e)=>setCameraForm({...cameraForm,name:e.target.value})}/><input required placeholder="Location" value={cameraForm.location} onChange={(e)=>setCameraForm({...cameraForm,location:e.target.value})}/><input required type="number" step="any" min="-90" max="90" placeholder="Latitude" value={cameraForm.latitude} onChange={(e)=>setCameraForm({...cameraForm,latitude:e.target.value})}/><input required type="number" step="any" min="-180" max="180" placeholder="Longitude" value={cameraForm.longitude} onChange={(e)=>setCameraForm({...cameraForm,longitude:e.target.value})}/></div><button className="secondary-action" disabled={registering}>{registering ? 'SAVING…' : 'ADD CAMERA'}</button></form>
        </section>

        <section id="observations" className="live-panel">
          <div className="panel-heading"><div><small className="eyebrow">03 / DETECTION OUTPUT</small><h2>Observed objects</h2><p>Frame-level records returned by the hybrid detector.</p></div><span className="panel-tag">{detections.length} LOADED</span></div>
          <div className="job-picker"><label>PROCESSING JOB<select value={activeJob} onChange={(e)=>selectJob(e.target.value)}><option value="">Select an active/recent job</option>{jobs.map((item)=><option key={item.id} value={item.id}>{item.filename} · {item.status}</option>)}</select></label><button onClick={loadDashboard}><RefreshCw size={13}/></button></div>
          <div className="observation-filters"><label><Search size={14}/><input placeholder="Search class, track ID or frame" value={searchText} onChange={(e)=>setSearchText(e.target.value)}/></label><select value={objectType} onChange={(e)=>setObjectType(e.target.value)}><option value="all">All objects</option><option value="vehicle">Vehicles</option><option value="person">People</option><option value="traffic_light">Traffic lights</option></select></div>
          <div className="observation-list">{visibleDetections.slice(0,100).map((item,index)=><article key={item.id || index}><div className="observation-icon"><CircleDot size={16}/></div><div><b>{item.class_name}</b><small>{pretty(item.object_type)} · Frame {item.frame} · {Number(item.timestamp_sec).toFixed(2)} sec</small></div><span className="confidence">{(item.confidence*100).toFixed(1)}%</span><span className="track-id">ID {item.track_id ?? '—'}</span></article>)}{!visibleDetections.length && <div className="empty-state">{activeJob ? 'No detections loaded for this job yet.' : 'Upload a video and select its processing job to view detections.'}</div>}</div>
          <small className="data-note">Track IDs are local to a single video job; they are not cross-camera identities.</small>
        </section>
      </div>

      <section id="events" className="live-panel events-panel">
        <div className="panel-heading"><div><small className="eyebrow">04 / EVENT REVIEW</small><h2>Event candidates</h2><p>Rule-generated candidates require human review; they are not confirmed incidents.</p></div><div className="event-actions"><span className="panel-tag">{events.length} RECORDS</span><button className="secondary-action" disabled={!activeJob} onClick={async () => { try { const result = await api.evaluateEvents(activeJob); setNotice(result.warning || 'Event candidates generated.'); await loadDashboard(); } catch (err) { setError(err.message); } }}>GENERATE CANDIDATES</button></div></div>
        <div className="event-list">{events.map((item)=><article key={item.id}><span className={'severity ' + item.severity.toLowerCase()}/><div><b>{pretty(item.event_type)}</b><p>{item.description}</p><small>{item.id} · {formatTime(item.created_at)} · {item.job_id || 'No linked job'}</small></div><span className="event-status">{item.status}</span>{item.status === 'OPEN' && <button onClick={async()=>{try{await api.updateEvent(item.id,'REVIEWED');await loadDashboard();}catch(err){setError(err.message);}}}>MARK REVIEWED <ChevronRight size={13}/></button>}</article>)}{!events.length&&<div className="empty-state">No event candidates have been generated yet.</div>}</div>
      </section>
            <footer className="live-footer"><Shield size={14}/> RESEARCH DEMONSTRATION · Process only footage you are authorized to use. Outputs are not authenticated evidence.</footer>
      </div>

      </div>
    </div>
    <aside className={'footage-sidebar ' + (footageSidebarOpen ? 'is-open' : 'is-collapsed')} aria-label="Completed footage library">
        <div className="footage-sidebar-head">
          {footageSidebarOpen && <div><small className="eyebrow">FOOTAGE LIBRARY</small><h2>Camera folders</h2><p>{completedFootageJobs.length} completed video records</p></div>}
          <button type="button" aria-label={footageSidebarOpen ? 'Collapse footage library' : 'Expand footage library'} title={footageSidebarOpen ? 'Collapse footage library' : 'Expand footage library'} onClick={() => setFootageSidebarOpen((value) => !value)}><ChevronRight size={16} className={footageSidebarOpen ? 'sidebar-chevron open' : 'sidebar-chevron'}/></button>
        </div>
        {footageSidebarOpen && <div className="camera-feed-library">
          <label className="camera-feed-filter"><span>FILTER BY CAMERA</span><select value={footageCameraFilter} onChange={(event) => setFootageCameraFilter(event.target.value)}><option value="all">All cameras</option>{cameras.map((camera) => <option key={camera.id} value={camera.id}>{camera.name}</option>)}</select></label>
          <div className="camera-feed-list">
            {completedFootageJobs.map((item) => {
              const camera = cameras.find((entry) => entry.id === item.camera_id);
              const ready = Boolean(item.annotated_video_ready);
              const videoUrl = ready ? api.annotatedVideoUrl(item.id) : '';
              return <article key={item.id} className={'camera-feed-card ' + (activeJob === item.id ? 'active' : '')}>
                <div className="camera-feed-card-head">
                  <span className="camera-feed-live-dot" />
                  <span className="camera-feed-title"><b>{camera?.name || 'Unassigned camera'}</b><small>{item.filename || item.id}</small></span>
                  <span className="job-status completed">COMPLETED</span>
                </div>
                {ready ? <video className="camera-feed-video" controls playsInline preload="metadata" src={videoUrl} onClick={() => selectJob(item.id)}>Your browser does not support video playback.</video> :
                  <div className="camera-feed-placeholder"><Video size={22}/><b>Video preview not generated</b><small>Generate the annotated MP4 to play it here.</small>
                    <button type="button" className="camera-feed-render" disabled={renderingFeedJob === item.id} onClick={async () => { setRenderingFeedJob(item.id); setError(''); try { await api.createAnnotatedVideo(item.id); await loadDashboard(); setNotice('Annotated camera feed is ready to play.'); } catch (err) { setError(err.message || 'Could not generate this camera feed.'); } finally { setRenderingFeedJob(''); } }}>{renderingFeedJob === item.id ? 'RENDERING…' : 'GENERATE PLAYABLE FEED'}</button>
                  </div>}
                <div className="camera-feed-meta"><span><b>{Number(item.detection_count || 0).toLocaleString()}</b> detections</span><span><b>{Number(item.processed_frames || 0).toLocaleString()}</b> frames</span><span>{formatTime(item.created_at)}</span></div>
                <div className="camera-feed-actions">
                  <button type="button" className="camera-feed-queue" onClick={() => { selectJob(item.id); setNotice('Added to the review queue.'); }}>QUEUE</button>
                  <button type="button" className="camera-feed-open" onClick={() => selectJob(item.id)}>VIEW DETECTIONS & DETAILS <ChevronRight size={13}/></button>
                </div>
              </article>;
            })}
            {!completedFootageJobs.length && <div className="camera-feed-empty">{footageCameraFilter === 'all' ? 'No completed camera footage yet.' : 'No completed footage for this camera.'}</div>}
          </div>
        </div>}
      </aside>
    </div>
  </main>;
}
