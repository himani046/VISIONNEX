import {useEffect,useMemo,useState} from 'react';
import {api} from '../services/api';
import './police-portal.css';

const tabs=[['cameras','Camera monitoring'],['crowd','Crowd analysis'],['anpr','ANPR records'],['search','Intelligent retrieval']];
export default function PolicePortal(){
 const [tab,setTab]=useState('cameras'),[key,setKey]=useState(sessionStorage.getItem('vx-police-key')||'');
 const [cameras,setCameras]=useState([]),[submissions,setSubmissions]=useState([]),[jobs,setJobs]=useState([]);
 const [crowd,setCrowd]=useState([]),[plates,setPlates]=useState([]),[results,setResults]=useState([]);
 const [filter,setFilter]=useState({camera_id:'',job_id:'',object_type:'',class_name:'',track_id:'',plate_text:'',start_sec:'',end_sec:''});
 const [message,setMessage]=useState('Enter the police API key configured by the VISIONNEX administrator.'),[busy,setBusy]=useState(false);
 const headers={'X-Police-Key':key};
 const load=async()=>{if(!key)return;setBusy(true);try{
  const [c,s,j]=await Promise.all([api.cameras(),api.portalSubmissions(headers),api.jobs()]);
  setCameras(c.items||[]);setSubmissions(s.items||[]);setJobs(j.items||[]);
  setMessage('Police portal connected.');sessionStorage.setItem('vx-police-key',key);
 }catch(e){setMessage(e.message)}finally{setBusy(false)}};
 useEffect(()=>{load()},[]);
 const params=Object.fromEntries(Object.entries(filter).filter(([,v])=>v!==''));
 const run=async()=>{setBusy(true);try{
  if(tab==='crowd'){const r=await api.portalCrowd(params,headers);setCrowd(r.items||[]);setMessage(r.warning)}
  if(tab==='anpr'){const r=await api.portalAnpr(params,headers);setPlates(r.items||[]);setMessage('ANPR records loaded. OCR records require review.')}
  if(tab==='search'){const r=await api.portalRetrieval(params,headers);setResults(r.items||[]);setMessage(r.note)}
 }catch(e){setMessage(e.message)}finally{setBusy(false)}};
 const review=async(id,decision)=>{try{await api.reviewCameraSubmission(id,{decision,review_note:''},headers);await load()}catch(e){setMessage(e.message)}};
 return <main className="vx-police">
  <header><div><small>VISIONNEX / AUTHORISED OPERATIONS</small><h1>Police intelligence portal</h1><p>Approved camera network · analytics · searchable observations</p></div><a href="/">Back to research console</a></header>
  <section className="vx-police-auth"><label>POLICE API KEY<input type="password" value={key} onChange={e=>setKey(e.target.value)} placeholder="Administrator-provided key"/></label><button onClick={load} disabled={!key||busy}>{busy?'CONNECTING…':'CONNECT'}</button><span>{message}</span></section>
  <nav>{tabs.map(([id,label])=><button className={tab===id?'selected':''} key={id} onClick={()=>setTab(id)}>{label}</button>)}</nav>
  {tab==='cameras'&&<section className="vx-portal-grid">
   <article><h2>Approved camera network</h2><div className="vx-table-wrap"><table><thead><tr><th>Camera</th><th>Location</th><th>Status</th><th>Coordinates</th></tr></thead><tbody>{cameras.map(c=><tr key={c.id}><td>{c.name}<small>{c.id}</small></td><td>{c.location}</td><td>{c.status}</td><td>{c.latitude}, {c.longitude}</td></tr>)}</tbody></table></div></article>
   <article><h2>Owner submissions awaiting review</h2>{submissions.filter(s=>s.status==='PENDING').map(s=><div className="vx-submission" key={s.id}><b>{s.name}</b><span>{s.owner_name} · {s.owner_email}</span><span>{s.location} · {s.source_type}</span><div><button onClick={()=>review(s.id,'APPROVE')}>Approve</button><button className="danger" onClick={()=>review(s.id,'REJECT')}>Reject</button></div></div>)}{!submissions.length&&<p>No submissions loaded.</p>}</article>
   <article><h2>Processed camera footage</h2>{jobs.filter(j=>j.status==='completed').map(j=><div className="vx-job" key={j.id}><b>{j.filename}</b><span>{cameras.find(c=>c.id===j.camera_id)?.name||j.camera_id||'Unassigned'} · {j.detection_count} detections</span><a href={api.annotatedVideoUrl(j.id)} target="_blank" rel="noreferrer">Open annotated footage</a></div>)}</article>
  </section>}
  {tab!=='cameras'&&<section className="vx-analytics">
   <div className="vx-filters">
    <select value={filter.camera_id} onChange={e=>setFilter({...filter,camera_id:e.target.value})}><option value="">All cameras</option>{cameras.map(c=><option key={c.id} value={c.id}>{c.name}</option>)}</select>
    <select value={filter.job_id} onChange={e=>setFilter({...filter,job_id:e.target.value})}><option value="">All jobs</option>{jobs.map(j=><option key={j.id} value={j.id}>{j.filename}</option>)}</select>
    {tab==='anpr'?<input placeholder="Filter plate text" value={filter.plate_text} onChange={e=>setFilter({...filter,plate_text:e.target.value})}/>:<><select value={filter.object_type} onChange={e=>setFilter({...filter,object_type:e.target.value})}><option value="">All object types</option><option value="vehicle">Vehicle</option><option value="person">Person</option></select><input placeholder="Class name" value={filter.class_name} onChange={e=>setFilter({...filter,class_name:e.target.value})}/><input placeholder="Track ID" value={filter.track_id} onChange={e=>setFilter({...filter,track_id:e.target.value})}/><input placeholder="Start seconds" value={filter.start_sec} onChange={e=>setFilter({...filter,start_sec:e.target.value})}/><input placeholder="End seconds" value={filter.end_sec} onChange={e=>setFilter({...filter,end_sec:e.target.value})}/></>}
    <button onClick={run} disabled={busy}>{busy?'LOADING…':'SEARCH'}</button>
   </div>
   <p className="vx-notice">{message}</p>
   {tab==='crowd'&&<div className="vx-table-wrap"><table><thead><tr><th>Camera</th><th>Job</th><th>Frame</th><th>Time (s)</th><th>Person detections</th></tr></thead><tbody>{crowd.map((r,i)=><tr key={i}><td>{r.camera_id||'—'}</td><td>{r.job_id}</td><td>{r.frame}</td><td>{Number(r.timestamp_sec).toFixed(2)}</td><td>{r.people}</td></tr>)}</tbody></table></div>}
   {tab==='anpr'&&<div className="vx-table-wrap"><table><thead><tr><th>Plate</th><th>Camera</th><th>Time</th><th>OCR confidence</th><th>Review</th></tr></thead><tbody>{plates.map(p=><tr key={p.id}><td>{p.plate_text}</td><td>{p.camera_id||'—'}</td><td>{p.timestamp_sec??'—'}</td><td>{(p.confidence*100).toFixed(1)}%</td><td>{p.review_status}</td></tr>)}</tbody></table></div>}
   {tab==='search'&&<div className="vx-table-wrap"><table><thead><tr><th>Camera</th><th>Job / file</th><th>Class</th><th>Track</th><th>Timestamp</th><th>Confidence</th><th>Frame</th></tr></thead><tbody>{results.map((r,i)=><tr key={i}><td>{r.camera_id||'—'}</td><td>{r.filename||r.job_id}</td><td>{r.class_name}</td><td>{r.track_id??'—'}</td><td>{Number(r.timestamp_sec).toFixed(2)}s</td><td>{(r.confidence*100).toFixed(1)}%</td><td>{r.frame}</td></tr>)}</tbody></table></div>}
  </section>}
  <footer>Restricted operational data · Use only with lawful authority and authorised camera submissions. All portal searches are audit logged.</footer>
 </main>;
}
