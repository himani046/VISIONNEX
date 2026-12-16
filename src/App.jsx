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
  const [anprResult, setAnprResult] = useState(null);
  const [anprBusy, setAnprBusy] = useState(false);
  const [plateQuery, setPlateQuery] = useState('');
  const [plateMatches, setPlateMatches] = useState(null);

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

  useEffect(() => {
    if (!activeJob) {
      setAnprResult(null);
      return undefined;
    }
    let cancelled = false;
    setAnprResult(null);
    const refresh = async () => {
      try {
        const result = await api.anprJob(activeJob);
        if (!cancelled) setAnprResult(result);
      } catch (err) {
        if (!cancelled) setAnprResult({ status: 'unavailable', error: err.message, items: [] });
      }
    };
    refresh();
    const timer = window.setInterval(refresh, 4000);
    return () => { cancelled = true; window.clearInterval(timer); };
  }, [activeJob]);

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
      <nav className="dock-nav"><a className="dock-item active" href="#overview">OVERVIEW</a><a className="dock-item" href="#ingestion">VIDEO INGESTION</a><a className="dock-item" href="#cameras">CAMERAS</a><a className="dock-item" href="#observations">OBSERVATIONS</a><a className="dock-item" href="#anpr">INDIAN ANPR</a><a className="dock-item" href="#events">EVENTS</a></nav>
      <div className="dock-status"><span className={health === 'online' ? 'api-state online' : 'api-state'}><i/> API {health.toUpperCase()}</span><button onClick={loadDashboard}><RefreshCw size={13}/> REFRESH</button></div>
    </header>


    <div className="dashboard-frame">
    <div className="live-shell">

      <section id="overview" className="live-hero live-hero-cinematic">
        <div className="hero-copy"><small className="eyebrow">VIDEO INTELLIGENCE / RESEARCH DEMO</small><h1>See the network.<br/><em>Understand the movement.</em></h1><p>Upload authorized footage, run the hybrid detection pipeline and inspect the observations persisted by VISIONNEX.</p></div>
        <div className="hero-traffic-scene" aria-label="Animated traffic-safety scene: a car approaches a motorcyclist, a simulated collision occurs, and the camera zooms in on the fallen rider." role="img">
          <svg viewBox="0 0 900 420" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
            <defs>
              <linearGradient id="sceneGrass" x1="0" y1="0" x2="0" y2="1"><stop stopColor="#557b58"/><stop offset="1" stopColor="#294d3d"/></linearGradient>
              <linearGradient id="sceneRoad" x1="0" y1="0" x2="1" y2="1"><stop stopColor="#58666a"/><stop offset="1" stopColor="#26343a"/></linearGradient>
              <linearGradient id="sceneCarWhite" x1="0" y1="0" x2="0" y2="1"><stop stopColor="#ffffff"/><stop offset="1" stopColor="#aebfc2"/></linearGradient>
              <linearGradient id="sceneCarYellow" x1="0" y1="0" x2="1" y2="1"><stop stopColor="#ffe76b"/><stop offset="1" stopColor="#d69b18"/></linearGradient>
              <linearGradient id="sceneCarGreen" x1="0" y1="0" x2="1" y2="1"><stop stopColor="#62e18b"/><stop offset="1" stopColor="#168a54"/></linearGradient>
              <linearGradient id="sceneCarDark" x1="0" y1="0" x2="0" y2="1"><stop stopColor="#52616b"/><stop offset="1" stopColor="#101a22"/></linearGradient>
              <filter id="sceneShadow" x="-30%" y="-30%" width="160%" height="170%"><feGaussianBlur stdDeviation="5"/></filter>
              <g id="sceneCar">
                <ellipse cx="0" cy="5" rx="48" ry="24" fill="#071116" opacity=".38" filter="url(#sceneShadow)"/>
                <rect x="-37" y="-24" width="74" height="48" rx="15" fill="currentColor" stroke="#e9f0ec" strokeOpacity=".45" strokeWidth="2"/>
                <path d="M-21-19Q-14-29 8-28Q26-27 30-16L30 16Q22 27 2 27Q-16 27-25 16Z" fill="#18313c" stroke="#a8c5c6" strokeWidth="2"/>
                <path d="M-17-17Q0-22 22-15L22-4H-19Z" fill="#78999e" opacity=".75"/>
                <path d="M-19 5H22L19 16Q0 23-17 15Z" fill="#0e2731" opacity=".9"/>
                <path d="M-34-14h-5v10h5M34-14h5v10h-5" fill="#f8e7b0"/>
                <path d="M-34 13h-5v8h5M34 13h5v8h-5" fill="#ff6556"/>
                <rect x="-28" y="-27" width="14" height="6" rx="3" fill="#11191d"/><rect x="14" y="-27" width="14" height="6" rx="3" fill="#11191d"/>
                <rect x="-28" y="21" width="14" height="6" rx="3" fill="#11191d"/><rect x="14" y="21" width="14" height="6" rx="3" fill="#11191d"/>
              </g>
            </defs>
            <rect width="900" height="420" fill="url(#sceneGrass)"/>
            <path d="M0 0H900V420H0Z" fill="#6b9564" opacity=".12"/>
            <path d="M0 36L180 0H365L0 185Z" fill="#7da26b" opacity=".2"/>
            <path d="M600 0H900V185L725 255L510 55Z" fill="#2e6548" opacity=".28"/>
            <path d="M0 318L235 420H0Z M900 310L690 420H900Z" fill="#254c3b" opacity=".25"/>
            {/* Concrete sidewalks and kerbs */}
            <path d="M0 0L900 0L900 72L0 420Z" fill="#d1d4ce" opacity=".95"/>
            <path d="M0 0L900 0L900 34L0 382Z" fill="#b8c2bd" opacity=".7"/>
            <path d="M0 420L900 70L900 130L160 420Z" fill="#c8cec8" opacity=".95"/>
            <path d="M0 420L900 70L900 92L0 420Z" fill="#aab8b2" opacity=".8"/>
            {/* Crossing road A: upper-left to lower-right */}
            <path d="M-90 58L45 -35L1000 366L855 475Z" fill="#1b2a30" opacity=".35"/>
            <path d="M-90 40L45 -48L1000 354L855 460Z" fill="url(#sceneRoad)" stroke="#899894" strokeWidth="5"/>
            {/* Crossing road B: lower-left to upper-right */}
            <path d="M-70 365L-8 455L980 -55L920 -145Z" fill="#1b2a30" opacity=".35"/>
            <path d="M-82 344L-18 434L998 -76L934 -166Z" fill="url(#sceneRoad)" stroke="#899894" strokeWidth="5"/>
            {/* Lane lines */}
            <path d="M-35 229L930 636M-15 188L950 595" stroke="#dfe6dc" strokeWidth="3" strokeDasharray="22 22" opacity=".62"/>
            <path d="M-20 410L920 -62M-42 370L900 -100" stroke="#e6e8dc" strokeWidth="3" strokeDasharray="22 22" opacity=".62"/>
            {/* Crosswalks */}
            <g fill="#eef1e9" opacity=".82" transform="translate(405 205) rotate(23)">
              {Array.from({length:8},(_,i)=><rect key={i} x={-70+i*19} y="-54" width="11" height="108" rx="1"/>)}
            </g>
            <g fill="#eef1e9" opacity=".82" transform="translate(525 205) rotate(-27)">
              {Array.from({length:8},(_,i)=><rect key={i} x={-70+i*19} y="-54" width="11" height="108" rx="1"/>)}
            </g>
            {/* Traffic lights */}
            <g className="scene-signal" transform="translate(270 112) rotate(-25)">
              <path d="M0 20v42" stroke="#18272c" strokeWidth="6"/><rect x="-12" y="-20" width="24" height="48" rx="7" fill="#111d22" stroke="#b7c5bf" strokeWidth="2"/>
              <circle cx="0" cy="-9" r="5" fill="#ff655b"/><circle cx="0" cy="4" r="5" fill="#e5b64c"/><circle className="scene-green-light" cx="0" cy="17" r="5" fill="#43c77a"/>
            </g>
            <g className="scene-signal scene-signal-two" transform="translate(690 280) rotate(62)">
              <path d="M0 20v42" stroke="#18272c" strokeWidth="6"/><rect x="-12" y="-20" width="24" height="48" rx="7" fill="#111d22" stroke="#b7c5bf" strokeWidth="2"/>
              <circle cx="0" cy="-9" r="5" fill="#ff655b"/><circle cx="0" cy="4" r="5" fill="#e5b64c"/><circle className="scene-green-light" cx="0" cy="17" r="5" fill="#43c77a"/>
            </g>
            {/* Vehicles travel along the two crossing roads */}
            <g className="scene-vehicle scene-vehicle-white" style={{color:"#edf1ed"}}>
              <use href="#sceneCar" transform="translate(0 0) rotate(23)"/>
              <animateMotion dur="12s" repeatCount="indefinite" path="M-100 8 L1000 405"/>
            </g>
            <g className="scene-vehicle scene-vehicle-yellow" style={{color:"#f4c72f"}}>
              <use href="#sceneCar" transform="rotate(203)"/>
              <animateMotion dur="14s" begin="-5s" repeatCount="indefinite" path="M1000 335 L-100 -55"/>
            </g>
            <g className="scene-vehicle scene-vehicle-green" style={{color:"#27bf70"}}>
              <use href="#sceneCar" transform="rotate(-27)"/>
              <animateMotion dur="11s" begin="-3s" repeatCount="indefinite" path="M-90 390 L980 -145"/>
            </g>
            <g className="scene-vehicle scene-vehicle-dark" style={{color:"#24323c"}}>
              <use href="#sceneCar" transform="rotate(153)"/>
              <animateMotion dur="13s" begin="-8s" repeatCount="indefinite" path="M980 -110 L-80 420"/>
            </g>
            {/* Cyclist and pedestrians crossing */}
            <g className="scene-cyclist" transform="translate(420 270)">
              <animateMotion dur="9s" repeatCount="indefinite" path="M-170 45 L180 -45"/>
              <circle cx="-12" cy="8" r="13" fill="none" stroke="#d7e8e5" strokeWidth="3"/>
              <circle cx="28" cy="8" r="13" fill="none" stroke="#d7e8e5" strokeWidth="3"/>
              <path d="M-12 8L0-13L12 8H-12L3-13H15L28 8" fill="none" stroke="#e9f0ed" strokeWidth="4"/>
              <circle cx="4" cy="-35" r="7" fill="#dcae83"/><path d="M3-27L-2-10L13-1M-1-14L-14-8" stroke="#39a9c7" strokeWidth="8" strokeLinecap="round" fill="none"/>
            </g>
            <g className="scene-pedestrian" transform="translate(330 200)">
              <animateMotion dur="10s" begin="-4s" repeatCount="indefinite" path="M-30 75 L75 -70"/>
              <circle cx="0" cy="-13" r="7" fill="#d8aa83"/><path d="M0-5L-2 18M-2 3L-15 15M-2 3L11 13M-2 18L-13 36M-2 18L12 34" stroke="#244b61" strokeWidth="8" strokeLinecap="round" fill="none"/>
            </g>
            {/* Computer vision tracking overlays */}
            <g className="scene-tracking scene-track-yellow" fill="none" stroke="#f4cf48" strokeWidth="3">
              <path d="M92 55h42v-10m-42 10v42m0-42H82m52 0v-10m-42 52h42v10"/>
            </g>
            <g className="scene-tracking scene-track-red" fill="none" stroke="#ff655b" strokeWidth="3">
              <path d="M420 145h42v-10m-42 10v42m0-42h-10m52 0v-10m-42 52h42v10"/>
            </g>
            <g className="scene-tracking scene-track-green" fill="none" stroke="#54db88" strokeWidth="3">
              <path d="M600 270h42v-10m-42 10v42m0-42h-10m52 0v-10m-42 52h42v10"/>
            </g>
            {/* Radar rings pulse around moving vehicles */}
            <g className="scene-radar" fill="none" stroke="#bde8e8" strokeWidth="2" opacity=".7">
              <circle cx="0" cy="0" r="28"/><circle cx="0" cy="0" r="43"/>
              <animateMotion dur="12s" repeatCount="indefinite" path="M-100 8 L1000 405"/>
            </g>
            <g className="scene-radar scene-radar-two" fill="none" stroke="#bde8e8" strokeWidth="2" opacity=".6">
              <circle cx="0" cy="0" r="24"/><circle cx="0" cy="0" r="39"/>
              <animateMotion dur="14s" begin="-5s" repeatCount="indefinite" path="M1000 335 L-100 -55"/>
            </g>
          </svg>
          <div className="hero-scene-vignette"/>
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
          {cameraPoints.length > 0 ? <CityMap cameras={cameraPoints} active={selectedCamera || cameraPoints[0]?.id} onSelect={setSelectedCamera} zones={false} highlightIds={(plateMatches?.items || []).map((item) => item.camera_id).filter(Boolean)}/> : <div className="empty-map"><MapPin size={24}/><b>No cameras registered</b><span>Add a camera below to populate the map.</span></div>}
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
        <section id="anpr" className="live-panel">
          <div className="panel-heading">
            <div><small className="eyebrow">04 / OPTIONAL INDIAN ANPR</small><h2>Number plate recognition</h2><p>Run pretrained Indian plate OCR on the selected completed video. Results are unverified.</p></div>
            <span className="panel-tag">{anprResult?.items?.length || 0} PLATE READS</span>
          </div>
          <div className="job-picker">
            <button type="button" className="secondary-action" disabled={!activeJob || job?.status !== 'completed' || anprBusy || ['queued','processing'].includes(anprResult?.status)} onClick={async () => {
              setAnprBusy(true); setError('');
              try {
                await api.runIndianAnpr(activeJob);
                setAnprResult((prev) => ({ ...prev, status: 'queued', items: prev?.items || [] }));
                setNotice('Indian ANPR queued for the selected video. Existing camera playback is unaffected.');
              } catch (err) { setError(err.message || 'Could not start ANPR.'); }
              finally { setAnprBusy(false); }
            }}>{anprBusy ? 'STARTING…' : 'RUN INDIAN ANPR'}</button>
            <small>Selected job: {job?.filename || 'Choose a video above'} · OCR: {anprResult?.status || 'not started'}</small>
          </div>
          {anprResult?.error && <p className="job-error">{anprResult.error}</p>}
          <div className="observation-list">
            {(anprResult?.items || []).map((item, index) =>
              <article key={item.track_id ?? index}>
                <div className="observation-icon"><Camera size={16}/></div>
                <div><b>{item.plate_text}</b><small>Local plate track {item.track_id} · {item.votes} OCR votes · {item.valid_format ? 'Pattern valid' : 'Format uncertain'}</small></div>
                <span className="confidence">{(Number(item.confidence) * 100).toFixed(1)}%</span>
              </article>
            )}
            {anprResult?.status === 'completed' && !anprResult.items?.length &&
              <div className="empty-state">ANPR completed but no plates were read from this video.</div>}
            {!['completed','queued','processing'].includes(anprResult?.status) && !anprResult?.error &&
              <div className="empty-state">Select a completed video and run ANPR to read its Indian number plates.</div>}
          </div>
          <div className="job-picker">
            <label>SEARCH PLATE ACROSS CAMERA VIDEOS
              <input type="text" placeholder="e.g. TN09AB1234" value={plateQuery} onChange={(e) => setPlateQuery(e.target.value.toUpperCase())} maxLength={20}/>
            </label>
            <button type="button" className="secondary-action" disabled={plateQuery.replace(/[^A-Z0-9]/gi,'').length < 4} onClick={async () => {
              setError(''); setPlateMatches(null);
              try { setPlateMatches(await api.searchIndianPlate(plateQuery)); }
              catch (err) { setError(err.message || 'Plate lookup failed.'); }
            }}><Search size={14}/> FIND MATCHES</button>
          </div>
          {plateMatches && <div className="observation-list">
            {(plateMatches.items || []).map((item, index) =>
              <article key={item.job_id + ':' + item.track_id + ':' + index}>
                <div className="observation-icon"><MapPin size={16}/></div>
                <div><b>{item.plate_text} · {item.camera_name || 'Unassigned camera'}</b><small>{item.camera_location || 'No camera location'} · {item.filename} · {item.votes} OCR votes</small></div>
                <button type="button" className="secondary-action" onClick={() => selectJob(item.job_id)}>VIEW VIDEO</button>
              </article>
            )}
            {!plateMatches.items?.length && <div className="empty-state">No exact valid-format OCR matches found.</div>}
          </div>}
          <small className="data-note">OCR matches are candidate observations, not verified vehicle identities. Plate-local tracks and upload dates do not establish travel routes or passage times. Use authorized footage only.</small>
        </section>
      </div>

      <section id="events" className="live-panel events-panel">
        <div className="panel-heading"><div><small className="eyebrow">05 / EVENT REVIEW</small><h2>Event candidates</h2><p>Rule-generated candidates require human review; they are not confirmed incidents.</p></div><div className="event-actions"><span className="panel-tag">{events.length} RECORDS</span><button className="secondary-action" disabled={!activeJob} onClick={async () => { try { const result = await api.evaluateEvents(activeJob); setNotice(result.warning || 'Event candidates generated.'); await loadDashboard(); } catch (err) { setError(err.message); } }}>GENERATE CANDIDATES</button></div></div>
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
