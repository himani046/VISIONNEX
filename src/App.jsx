import {useEffect,useMemo,useState} from 'react';
import {AnimatePresence,motion} from 'framer-motion';
import {Activity,AlertTriangle,Archive,ArrowLeftRight,Camera,Crosshair,Map as MapIcon,Radio,Search,Shield,Users,Video,X,ChevronRight,Maximize2,SlidersHorizontal,Play,Pause,ScanEye,LocateFixed,Clock3,Wifi,Command as CommandIcon} from 'lucide-react';
import CityMap from './features/CityMap';
import CameraWall from './features/CameraWall';
import './styles/command.css';

const cams=[
{id:'CAM-01',name:'Rajwada Chowk',lat:22.7196,lng:75.8577,n:18,status:'ONLINE'},
{id:'CAM-02',name:'Vijay Nagar Square',lat:22.7533,lng:75.8937,n:12,status:'ONLINE'},
{id:'CAM-03',name:'Bhawarkua',lat:22.6908,lng:75.8651,n:23,status:'ONLINE'},
{id:'CAM-04',name:'Palasia',lat:22.7278,lng:75.8872,n:9,status:'ONLINE'},
{id:'CAM-05',name:'Sarwate Bus Stand',lat:22.7174,lng:75.8628,n:14,status:'STANDBY'}];
const cars=[
{id:'VX-2041',plate:'MP09-AB-4821',kind:'Passenger vehicle',cam:'CAM-04',time:'14:32:08',score:98.4,route:['CAM-01','CAM-04','CAM-02']},
{id:'VX-2042',plate:'MH12-QX-1094',kind:'Heavy vehicle',cam:'CAM-02',time:'14:29:51',score:96.7,route:['CAM-03','CAM-02']},
{id:'VX-2043',plate:'DL8C-KT-7720',kind:'Passenger vehicle',cam:'CAM-01',time:'14:26:17',score:94.1,route:['CAM-01','CAM-05']}];
const alerts=[
['AL-042','Crowd density threshold exceeded','Rajwada Gate 2','14:32:04','CRITICAL'],
['AL-041','Vehicle entered restricted geofence','Palasia Square','14:29:18','WARNING'],
['AL-039','Flagged registration detected','Bhawarkua','14:24:52','CRITICAL']];
const modes=[['command',Crosshair,'COMMAND'],['tracking',ArrowLeftRight,'TRACKING'],['crowd',Users,'CROWD / TRAFFIC'],['evidence',Archive,'EVIDENCE']];
const rise={hidden:{opacity:0,y:18},show:{opacity:1,y:0,transition:{duration:.5,ease:[.22,1,.36,1]}}};
function Metric({label,value,detail,icon:Icon}){return <motion.div className="hero-metric" variants={rise}><span className="metric-icon"><Icon size={15}/></span><div><small>{label}</small><strong>{value}</strong><em>{detail}</em></div></motion.div>}
export default function App(){
const[mode,M]=useState('command'),[cam,C]=useState('CAM-01'),[vehicle,V]=useState(cars[0]),[plate,P]=useState(''),[kind,K]=useState('ALL'),[threshold,T]=useState(.5),[clock,Q]=useState(new Date()),[drawer,D]=useState(false),[paused,PauseFeed]=useState(false),[mapExpanded,MapExpanded]=useState(false),[showZones,Zones]=useState(true),[toast,Toast]=useState('');
useEffect(()=>{let t=setInterval(()=>Q(new Date()),1000);return()=>clearInterval(t)},[]);
useEffect(()=>{let f=e=>{if((e.metaKey||e.ctrlKey)&&e.key.toLowerCase()==='k'){e.preventDefault();M('evidence')}if(e.key==='Escape'){D(false);MapExpanded(false)}};window.addEventListener('keydown',f);return()=>window.removeEventListener('keydown',f)},[]);
const found=useMemo(()=>cars.filter(x=>(!plate||x.plate.toLowerCase().includes(plate.toLowerCase()))&&(kind==='ALL'||kind==='CAR'&&x.kind==='Passenger vehicle'||kind==='TRUCK'&&x.kind==='Heavy vehicle')),[plate,kind]);
const notify=(s)=>{Toast(s);window.setTimeout(()=>Toast(''),2400)};
const selectCamera=id=>{C(id);notify(cams.find(x=>x.id===id)?.name+' selected')};
return <main className="vx">
<header className="top-dock">
  <a className="dock-brand" href="#command-section" onClick={e=>{e.preventDefault();M('command');document.getElementById('command-section')?.scrollIntoView({behavior:'smooth'})}}>
    <span className="dock-mark"><Crosshair size={20}/></span><span><b>VISIONNEX</b><small>INDORE / CITY INTELLIGENCE</small></span>
  </a>
  <nav className="dock-nav" aria-label="Primary navigation">
    {modes.map(([id,I,label])=><motion.button key={id} className={mode===id?'dock-item active':'dock-item'} onClick={()=>{M(id);document.getElementById(id+'-section')?.scrollIntoView({behavior:'smooth',block:'start'})}} whileHover={{y:-4,scale:1.07}} whileTap={{scale:.96}} transition={{type:'spring',stiffness:420,damping:24}}>
      <I size={17}/><span>{label}</span>{mode===id&&<motion.i layoutId="dockActive" transition={{type:'spring',stiffness:400,damping:32}}/>}
    </motion.button>)}
  </nav>
  <div className="dock-status"><span><i/> 04 / 05 NODES</span><time>{clock.toLocaleTimeString('en-IN',{hour12:false})} IST</time><button onClick={()=>{M('evidence');document.getElementById('evidence-section')?.scrollIntoView({behavior:'smooth'})}}><Search size={15}/> ARCHIVE <kbd>⌘ K</kbd></button></div>
</header>

<section className="main">
<div id="command-section" className="command-page">
<section className="scene-stage">
<div className="stage-toolbar"><span className="stage-brand">CITY NETWORK <b>/</b> INDORE</span><div className="stage-search"><Search size={14}/><input placeholder="Search camera, vehicle or location" value={plate} onChange={e=>P(e.target.value)}/></div><span className="stage-pill">LIVE NETWORK <i/> 04 / 05</span></div>
<aside className="camera-selector"><div className="selector-heading">CAMERA LOCATIONS <small>05 NODES</small></div>{cams.map((c,i)=><button key={c.id} className={cam===c.id?'camera-choice selected':'camera-choice'} onClick={()=>selectCamera(c.id)}><span className="camera-thumb"><Video size={18}/><i/></span><span className="camera-choice-copy"><b>{c.name}</b><small>{c.id} · {c.status}</small></span><em>{c.n}</em></button>)}</aside>
<div className="feature-visual">
<div className="feature-feed"><video key={cam} autoPlay muted loop playsInline><source src={'https://videos.pexels.com/video-files/'+(['3121459','854213','3129671','854213','3121459'][cams.findIndex(x=>x.id===cam)])+'/'+(['3121459','854213','3129671','854213','3121459'][cams.findIndex(x=>x.id===cam)])+'-hd_1920_1080_25fps.mp4'}/></video><div className="feed-overlay"/><div className="feed-ident"><span><i/> {cam} / {cams.find(x=>x.id===cam)?.name}</span><b>LIVE · 14:32:08 IST</b></div><div className="feed-detection"><span>VEHICLE 0.98</span><b>{vehicle.id}</b></div><div className="feed-caption"><small>VISIONNEX / LIVE SURVEILLANCE</small><h2>See every movement.<br/><em>Connect every camera.</em></h2><p>Cross-camera tracking · Traffic intelligence · Incident response</p><button onClick={()=>M('tracking')}><ArrowLeftRight size={15}/> TRACE SELECTED VEHICLE</button></div><div className="feed-bottom"><span>22.7196° N / 75.8577° E</span><span>YOLO · BYTE TRACK · DEMO OVERLAY</span></div></div>
<div className="view-switch"><span>CAMERA VIEW</span><button className="selected">LIVE</button><button onClick={()=>M('crowd')}>TRAFFIC</button><button onClick={()=>M('tracking')}>TRACK ROUTE</button></div>
</div>
</section>
<section className="analytics-strip">
<article className="analytics-card metric-analytics"><header><span><AlertTriangle size={14}/> INCIDENT & SAFETY</span><small>LAST 60 MIN</small></header><div className="analytics-number">03 <small>OPEN INCIDENTS</small></div><div className="safety-scale"><span>LOW</span><i/><i/><i/><i/><i/><span>HIGH</span></div><div className="analytics-foot"><span>CRITICAL EVENTS</span><b>02</b></div><div className="analytics-foot"><span>WARNINGS</span><b>01</b></div><div className="analytics-foot"><span>RESPONSE STATUS</span><b>MONITORING</b></div></article>
<article className="analytics-card traffic-analytics"><header><span><Activity size={14}/> TRAFFIC FLOW</span><small>LIVE SNAPSHOT</small></header><div className="analytics-number">1,284 <small>ESTIMATED PEDESTRIANS</small></div><div className="mini-bars">{[32,52,41,70,48,83,60,45,72,56,90,62,74,49,67,86].map((n,i)=><i key={i} style={{height:n+'%'}}/>)}</div><div className="analytics-foot"><span>DENSITY INDEX</span><b>0.78 / ELEVATED</b></div><div className="analytics-foot"><span>VEHICLES TRACKED</span><b>076</b></div></article>
<article className="analytics-card route-analytics"><header><span><MapIcon size={14}/> CAMERA NETWORK MAP</span><button onClick={()=>M('crowd')}>EXPAND <Maximize2 size={11}/></button></header><div className="route-map-preview"><CityMap cameras={cams} active={cam} onSelect={selectCamera} route={vehicle.route} zones={false}/></div><div className="analytics-foot"><span>ACTIVE ROUTE</span><b>{vehicle.route.join(' → ')}</b></div></article>
</section>
</div><div className="workspace-sections">
<section id="tracking-section" className="workspace-section"><div className="section-heading"><div><small>IDENTITY CORRELATION / 02</small><h2>Cross-camera tracking</h2><p>Follow a vehicle's observed path across the city network.</p></div><b>TRACKING</b></div><div className="cards">{cars.map(x=><motion.button layout key={x.id} className={vehicle.id===x.id?'chosen':''} onClick={()=>{V(x);C(x.route.at(-1));notify(x.id+' selected')}}><small>{x.id} / {x.score}% MATCH</small><h3>{x.plate}</h3><div className="hops">{x.route.map((id,i)=><span key={id}>{id}{i<x.route.length-1?' → ':''}</span>)}</div><p>{x.kind} · {x.time}</p></motion.button>)}</div><div className="section-map"><CityMap cameras={cams} active={cam} onSelect={selectCamera} route={vehicle.route}/></div></section>
<section id="crowd-section" className="workspace-section"><div className="section-heading"><div><small>BEHAVIOURAL INTELLIGENCE / 03</small><h2>Crowd & traffic intelligence</h2><p>Density, activity zones and emerging events across monitored locations.</p></div><b>LIVE SNAPSHOT</b></div><div className="crowd-layout"><div className="section-map"><CityMap cameras={cams} active={cam} onSelect={selectCamera} heat/></div><div className="alerts"><div className="big-metric"><small>ESTIMATED PEDESTRIANS</small><strong>1,284</strong><span>+34% / 90 SEC</span></div><div className="big-metric"><small>TRAFFIC DENSITY INDEX</small><strong>0.78</strong><span>RAJWADA / ELEVATED</span></div>{alerts.map(a=><article key={a[0]}><i className={a[4].toLowerCase()}/><div><b>{a[1]}</b><small>{a[2]} · {a[3]}</small><p>{a[0]} / {a[4]}</p></div></article>)}</div></div></section>
<section id="evidence-section" className="workspace-section"><div className="section-heading"><div><small>FORENSIC RETRIEVAL / 04</small><h2>Evidence archive</h2><p>Search demonstration records by registration and object class.</p></div><b>DEMO RECORDS</b></div><div className="filters"><label>REGISTRATION<input value={plate} onChange={e=>P(e.target.value)} placeholder="MP09-AB-4821"/></label><label>OBJECT CLASS<select value={kind} onChange={e=>K(e.target.value)}><option value="ALL">ALL OBJECTS</option><option value="CAR">CAR</option><option value="TRUCK">TRUCK</option></select></label><button onClick={()=>{P('');K('ALL')}}><X size={14}/> CLEAR FILTERS</button></div><div className="results">{found.map(x=><article key={x.id}><div className="clip"><Video/>DEMO RECORD</div><div><small>{x.id} · {x.cam} · {x.time}</small><h3>{x.plate}</h3><p>{x.kind} · similarity {x.score}%</p></div><button onClick={()=>{V(x);D(true)}}>INSPECT <ChevronRight/></button></article>)}{!found.length&&<p className="empty-state">No demonstration records match those filters.</p>}</div></section></div>
</section>

<aside className="inspector">
<header className="track-panel-head"><small>OBJECT INTELLIGENCE</small><h2>Tracked objects <span>03</span></h2><p>Vehicles identified across the camera network</p></header>
<div className="track-stack">{cars.map(x=><button key={x.id} className={vehicle.id===x.id?'track-card selected-track':'track-card'} onClick={()=>{V(x);C(x.cam)}}><div className="track-card-visual"><Video size={18}/><span>DETECTED</span></div><div className="track-card-info"><small>{x.id} · {x.score}% MATCH</small><b>{x.plate}</b><span>{x.kind} · {x.cam}</span></div><ChevronRight size={14}/></button>)}</div>
<div className="selected-details"><div className="detail-title"><span>SELECTED OBJECT</span><b>{vehicle.id}</b></div><div className="plate-card"><small>ANPR / REGISTRATION</small><strong>{vehicle.plate}</strong><span>DEMO RECORD · INDIA</span></div><div className="facts"><span>OBJECT CLASS<b>{vehicle.kind}</b></span><span>SIMILARITY<b>{vehicle.score}%</b></span><span>LAST CAMERA<b>{vehicle.cam}</b></span><span>LAST SEEN<b>{vehicle.time}</b></span></div><div className="threshold"><label>DETECTION THRESHOLD <b>{threshold.toFixed(2)}</b></label><input type="range" min=".5" max=".99" step=".01" value={threshold} onChange={e=>T(+e.target.value)}/></div></div>
<footer><Shield size={14}/> DEMONSTRATION DATA · NOT AUTHENTICATED EVIDENCE</footer></aside>
<AnimatePresence>{drawer&&<motion.div className="scrim" initial={{opacity:0}} animate={{opacity:1}} exit={{opacity:0}} onClick={()=>D(false)}><motion.div className="drawer" initial={{x:400}} animate={{x:0}} exit={{x:400}} onClick={e=>e.stopPropagation()}><button onClick={()=>D(false)}><X/></button><small>OBJECT DOSSIER / {vehicle.id}</small><h2>{vehicle.plate}</h2><div className="clip large"><Video/>NO SOURCE CLIP CONNECTED</div><p>This prototype contains synthetic metadata only. It does not export authenticated evidence.</p></motion.div></motion.div>}</AnimatePresence>
<AnimatePresence>{toast&&<motion.div className="toast" initial={{opacity:0,y:12}} animate={{opacity:1,y:0}} exit={{opacity:0,y:8}}><Activity size={14}/>{toast}</motion.div>}</AnimatePresence>
</main>
}