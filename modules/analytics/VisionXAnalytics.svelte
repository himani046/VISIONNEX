<script lang="ts">
  import { onMount } from 'svelte'
  import { api } from '../lib/api'
  import { cameras, detections, activeCam } from '../lib/stores'
  let { onclose }: { onclose: () => void } = $props()
  let cases = $state<number | null>(null)
  let alerts = $state<any[]>([])
  let error = $state('')
  let busy = $state(false)
  let kind = $state('accident')
  let threshold = $state(0.5)
  let file = $state<File | null>(null)
  let result = $state<any>(null)
  let recent = $state(false)
  let observation = $state<any>(null)
  let report = $state<any>(null)
  let selected = $state<any>(null)
  let filed = $state<number | null>(null)
  let filing = $state(false)
  let lab = $state(false)
  let breakdown = $derived(Object.entries(alerts.reduce((acc: Record<string, number>, a: any) => { const k = String(a.type || 'Unknown'); acc[k] = (acc[k] || 0) + 1; return acc }, {} as Record<string, number>) as Record<string, number>))
  async function observeCamera() {
    if (!$activeCam || busy) return
    busy = true; error = ''; observation = null; report = null; selected = null; filed = null
    try {
      const r = await fetch(api.base + '/api/visionx/observe/' + encodeURIComponent($activeCam) + '?threshold=' + threshold, {method:'POST'})
      if (!r.ok) throw new Error(await r.text())
      observation = await r.json()
      report = {type:'Accident observation', cam: observation.camera, ts:observation.timestamp, summary:observation.status, confidence:observation.peak, severity:'Unverified', count:observation.count, threshold:observation.threshold}
    } catch(e) { error = String(e) }
    finally { busy = false }
  }
  function observeAlert(a: any) {
    selected = a; filed = null; report = {...a, confidence:null}; observation = null
  }
  async function fileCase() {
    if (!report || filing || filed !== null) return
    filing = true; error = ''
    try {
      if (selected) filed = (await api.caseFromAlert(selected)).id
      else {
        const r = await fetch(api.base + '/api/cases', {method:'POST', headers:{'content-type':'application/json'}, body:JSON.stringify({name:'Accident observation — review', notes:JSON.stringify(report), threat:'low'})})
        if (!r.ok) throw new Error(await r.text())
        filed = (await r.json()).id
      }
      await refresh()
    } catch(e) { error = String(e) }
    finally { filing = false }
  }
  function downloadReport() {
    if (!report) return
    const data = {...report, internalCaseId:filed, reviewStatus:'Unverified candidate; human review required', generatedAt:new Date().toISOString()}
    const url = URL.createObjectURL(new Blob([JSON.stringify(data,null,2)], {type:'application/json'}))
    const a = document.createElement('a'); a.href=url; a.download='visionx-observation.json'; a.click(); setTimeout(()=>URL.revokeObjectURL(url),1000)
  }
  async function refresh() {
    try { cases = (await api.cases()).length; alerts = await api.alerts(200); recent = true }
    catch { error = 'Could not load native case/alert data.' }
  }
  onMount(() => { refresh() })
  async function analyze() {
    if (!file || busy) return
    busy = true; error = ''; result = null
    try {
      const r = await fetch(api.base + '/api/visionx/analyze/' + kind + '?threshold=' + threshold, {method:'POST', body:file})
      if (!r.ok) throw new Error(await r.text())
      result = await r.json()
    } catch(e) { error = String(e) }
    finally { busy = false }
  }
</script>
<section class="vx" role="dialog" aria-label="VisionX analytics">
  <header><div><small>VISIONX / OPERATIONS</small><h1>Analytics overview</h1></div><button onclick={onclose}>CLOSE ×</button></header>
  <div class="metrics">
    <article><small>REGISTERED CAMERAS</small><strong>{$cameras.length}</strong></article>
    <article><small>FILED INTERNAL CASES</small><strong>{cases ?? '—'}</strong></article>
    <article><small>RECENT ALERTS (MAX 200)</small><strong>{recent ? alerts.length : '—'}</strong></article>
    <article><small>ACTIVE VIEW DETECTIONS</small><strong>{$activeCam ? $detections.length : '—'}</strong></article>
    <article><small>PEOPLE IN ACTIVE VIEW</small><strong>{$activeCam ? $detections.filter(d => d.cls === 'person').length : '—'}</strong></article>
  </div>
  <nav class="tabs"><button onclick={() => lab=false}>OPERATIONS</button><button onclick={() => lab=true}>RECORDED VIDEO LAB</button></nav>
  {#if !lab}
  <div class="columns">
    <article><small>ACCIDENT INTELLIGENCE</small><h2>Observe active camera</h2>
      <p>Analyze the latest available frame. On-demand observation, not continuous monitoring.</p>
      <label>Confidence threshold {threshold.toFixed(2)} <input type="range" min="0.1" max="0.95" step="0.05" bind:value={threshold}/></label>
      <button disabled={!$activeCam || busy} onclick={observeCamera}>{busy ? 'Observing…' : 'Observe camera'}</button>
      {#if !$activeCam}<p>Select a camera in the main interface first.</p>{/if}
      {#if observation}<p>{observation.status} · {observation.count} candidate boxes</p>{#if observation.preview}<img alt="Annotated observed frame" src={'data:image/jpeg;base64,'+observation.preview}/>{/if}{/if}
      <h2>Recent alert distribution</h2>
      {#each breakdown as [name,count]}<div class="distribution"><span>{name} · {count} ({(100*count/alerts.length).toFixed(1)}%)</span><div class="bar"><div style:width={(100*count/alerts.length)+'%'}></div></div></div>{/each}
      {#if !breakdown.length}<p>No alert distribution available.</p>{/if}
    </article>
    <article><small>INCIDENT REGISTER</small><h2>Observe and investigate</h2><button onclick={refresh}>Refresh</button>
      {#each alerts.slice(0,20) as a}<div class="incident"><b>{a.type}</b> · {a.cam} · {a.severity}<p>{a.summary}</p><button onclick={() => observeAlert(a)}>Observe</button></div>{/each}
      {#if recent && !alerts.length}<p>No recorded alerts returned.</p>{/if}
    </article>
  </div>
  {#if report}
    <article class="report"><small>OBSERVATION REPORT / HUMAN REVIEW</small><h2>{report.type}</h2>
      <p>Camera: {report.cam || 'Unknown'} · {new Date(report.ts).toLocaleString()}</p><p>Severity: {report.severity || 'Unspecified'}</p><p>{report.summary}</p>
      <p>Model confidence: {report.confidence == null ? 'Not available' : (report.confidence*100).toFixed(1)+'%'}</p>
      {#if selected?.snapshot}<img alt="Incident evidence" src={new URL(selected.snapshot, api.base).href}/>{/if}
      <p>Review required. A prediction is not a confirmed accident or offense.</p>
      <button onclick={downloadReport}>Download report (JSON)</button>
      <button onclick={fileCase} disabled={filing || filed !== null || (!selected && !observation?.count)}>{filed !== null ? 'Internal case #'+filed : filing ? 'Filing…' : 'Create internal case'}</button>
    </article>
  {/if}
  {:else}
  <div class="columns">
    <article><h2>Recorded video analysis</h2><p>Authorized footage only. Predictions require review.</p>
      <select bind:value={kind} disabled={busy}><option value="accident">Accident detection</option><option value="crowd">Crowd counting</option></select>
      <input type="file" accept="video/*" disabled={busy} onchange={e => file = e.currentTarget.files?.[0] ?? null}/>
      <label>Detection threshold {threshold.toFixed(2)} <input type="range" min="0.1" max="0.95" step="0.05" bind:value={threshold}/></label>
      <button disabled={!file || busy} onclick={analyze}>{busy ? 'Analyzing…' : 'Analyze clip'}</button>
      {#if result}
        <h3>{result.kind} summary</h3>
        <p>{result.frames} frames read · {result.sampled} sampled · {result.flagged} positive samples</p>
        <p>Peak detection confidence: {(result.peak*100).toFixed(1)}% · {result.events.length} candidate events</p>
        {#if result.kind === 'crowd'}<p>Peak people count: {result.peak_people} · Demo crowd threshold: 10 people</p>{/if}
        {#if result.truncated}<p>Frame limit reached; result is partial.</p>{/if}
        {#if result.preview}<img alt="Annotated analysis sample" src={'data:image/jpeg;base64,'+result.preview}/>{/if}
        {#each result.events as event}<p>{event.seconds ?? 'Unknown'} s · {(event.confidence*100).toFixed(1)}% · Review required</p>{/each}
      {/if}
    </article>
    <article><h2>Native incident feed</h2><button onclick={refresh}>Refresh</button>
      {#each alerts.slice(0,20) as a}<p><b>{a.type}</b> · {a.cam} · {a.severity}<br/>{a.summary}</p>{/each}
      {#if recent && !alerts.length}<p>No recorded alerts returned.</p>{/if}
      <h2>Module coverage</h2>
      <p>Accident / crowd: recorded video analysis</p><p>Camera tracking: existing Overseer tools; no verified cross-camera match count</p>
      <p>General anomaly: <a href="http://127.0.0.1:8004" target="_blank" rel="noreferrer">existing local review dashboard</a> (start separately; binary scores, unvalidated)</p>
      <p>Cases: native Overseer internal records, not police filings.</p>
    </article>
  </div>
  {/if}
  {#if error}<p class="error">{error}</p>{/if}
</section>
<style>
.vx{position:fixed;inset:5%;z-index:10000;overflow:auto;background:#10191f;color:#e0f0f4;border:1px solid #427985;padding:24px;font:14px system-ui;letter-spacing:normal}
header{display:flex;justify-content:space-between;align-items:center}h1{font-size:28px;margin:8px 0}h2{font-size:18px}small{color:#9ab9c2} .metrics{display:grid;grid-template-columns:repeat(auto-fit,minmax(145px,1fr));gap:12px;margin:20px 0}.columns{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:16px}article{background:#17252d;border:1px solid #35505a;padding:16px}strong{display:block;font-size:28px;margin-top:8px}button,select,input{margin:8px 0;color:inherit;background:#233942;border:1px solid #527986;padding:8px}button{cursor:pointer}button:disabled{opacity:.5}label{display:block}img{width:100%;max-height:350px;object-fit:contain}a{color:#8ed8e9}.error{color:#ffb2a5}
.tabs{display:flex;gap:12px;margin-bottom:16px}.incident{border-bottom:1px solid #35505a;padding:10px 0}.report{margin-top:16px}.distribution{margin:12px 0}.bar{height:7px;background:#263c46;margin-top:6px}.bar>div{height:100%;background:#63b9cc}
</style>
