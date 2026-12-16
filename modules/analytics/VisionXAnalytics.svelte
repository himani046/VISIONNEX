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
  {#if error}<p class="error">{error}</p>{/if}
</section>
<style>
.vx{position:fixed;inset:5%;z-index:10000;overflow:auto;background:#10191f;color:#e0f0f4;border:1px solid #427985;padding:24px;font:14px system-ui;letter-spacing:normal}
header{display:flex;justify-content:space-between;align-items:center}h1{font-size:28px;margin:8px 0}h2{font-size:18px}small{color:#9ab9c2} .metrics{display:grid;grid-template-columns:repeat(auto-fit,minmax(145px,1fr));gap:12px;margin:20px 0}.columns{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:16px}article{background:#17252d;border:1px solid #35505a;padding:16px}strong{display:block;font-size:28px;margin-top:8px}button,select,input{margin:8px 0;color:inherit;background:#233942;border:1px solid #527986;padding:8px}button{cursor:pointer}button:disabled{opacity:.5}label{display:block}img{width:100%;max-height:350px;object-fit:contain}a{color:#8ed8e9}.error{color:#ffb2a5}
</style>
