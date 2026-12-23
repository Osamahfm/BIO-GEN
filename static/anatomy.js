const anatomyOrgans = [
  {id:'brain', name:'Brain', x:50, y:6, kind:'Exposure model',
    description:'Explore the predicted ability of this compound to cross the blood–brain barrier.',
    endpoints:['BBB_Martins'], evidence:'BBB_Martins',
    interpretation:'Blood–brain barrier penetration describes brain exposure. Direct neurological injury requires separate evidence.',
    action:'Review brain exposure against the intended research indication and look for measured brain distribution or neurological safety data.'},
  {id:'lungs', name:'Lungs', x:39, y:36, kind:'Evidence gap', endpoints:[],
    description:'Pulmonary safety is an open question for this candidate.',
    interpretation:'The current endpoint panel has no direct lung injury prediction.',
    action:'Look for pulmonary toxicity and inhalation exposure studies if the intended formulation makes these relevant.'},
  {id:'heart', name:'Heart', x:57, y:42, kind:'Toxicity model', endpoints:['hERG'], evidence:'hERG',
    description:'Inspect the predicted blocking of the hERG cardiac ion channel.',
    interpretation:'The hERG score supports follow-up on an ion-channel mechanism. Dose, exposure, and broader cardiac effects require evidence.',
    action:'Look for functional hERG measurements and review assay conditions and exposure with a specialist.'},
  {id:'liver', name:'Liver', x:42, y:49, kind:'Toxicity & metabolism',
    endpoints:['DILI','CYP3A4_Veith','CYP2D6_Veith','Clearance_Hepatocyte_AZ','Clearance_Microsome_AZ'], evidence:'DILI',
    description:'Inspect liver injury, selected enzyme inhibition, and hepatic clearance predictions.',
    interpretation:'Injury, enzyme inhibition, and clearance are separate endpoints. Interpret each against its own dataset and experimental context.',
    action:'Review liver injury studies, metabolic interactions, and measured clearance before carrying estimates forward.'},
  {id:'stomach', name:'Stomach', x:59, y:51, kind:'Oral delivery context', endpoints:['Solubility_AqSolDB','Bioavailability_Ma'], evidence:'Solubility_AqSolDB',
    description:'Explore properties relevant to an orally administered compound.',
    interpretation:'Aqueous solubility and oral bioavailability provide delivery context. Gastric irritation, stomach injury, pH, and formulation effects need separate assessment.',
    action:'Review measured solubility and formulation conditions, including pH and the specific solid form.'},
  {id:'pancreas', name:'Pancreas', x:52, y:56, kind:'Evidence gap', endpoints:[],
    description:'Pancreatic safety requires additional evidence.',
    interpretation:'The current endpoint panel has no direct pancreatic injury prediction.',
    action:'Search for exact-compound pancreatic toxicity evidence and record any unresolved findings for expert review.'},
  {id:'kidneys', name:'Kidneys', x:37, y:57, kind:'Evidence gap', endpoints:[],
    description:'Renal safety requires a dedicated assessment.',
    interpretation:'The current panel has no direct kidney injury endpoint. Its clearance estimates come from hepatic systems.',
    action:'Review measured renal clearance and kidney toxicity evidence for the exact compound and exposure.'},
  {id:'intestines', name:'Intestines', x:50, y:68, kind:'Absorption model',
    endpoints:['HIA_Hou','Caco2_Wang','Pgp_Broccatelli'], evidence:'HIA_Hou',
    description:'Explore intestinal absorption, permeability, and transport-related predictions.',
    interpretation:'These endpoint models describe absorption and transport properties. Intestinal injury and extract effects require their own evidence.',
    action:'Compare intestinal absorption and permeability evidence before selecting formulation assumptions.'},
  {id:'bladder', name:'Bladder', x:50, y:80, kind:'Evidence gap', endpoints:[],
    description:'Urinary bladder safety is outside the current endpoint coverage.',
    interpretation:'A bladder injury prediction is unavailable in this model panel.',
    action:'Review urinary exposure and bladder toxicity studies when relevant to the planned research.'},
];
function anatomyPreview(){
  return {preview:true,compound:{name:'Anatomy preview'},endpoints:[],flags:[]};
}
let anatomySelection = 'heart';

const organRiskEndpoints = {
  heart: {id:'hERG', label:'hERG blocking'},
  liver: {id:'DILI', label:'Drug-induced liver injury (DILI)'}
};
const organRiskCutoff = 0.5;
function organScreeningScore(value) {
  const rounded = value.toFixed(3);
  return value < organRiskCutoff && Number(rounded) === organRiskCutoff ? '<0.500' : rounded;
}
const riskPalette = {review:'#ffad56', modeled:'#3dddd1', context:'#7daaff', gap:'#8898ad'};

function anatomyOrganState(organ, result) {
  if (result.preview) return {key:'gap', label:'Preview only'};
  const endpoint = organRiskEndpoints[organ.id];
  if (!endpoint) {
    const hasContext = organ.endpoints.some(id => result.endpoints.some(row =>
      row.id === id && row.status === 'modeled' && Number.isFinite(row.value)));
    return hasContext
      ? {key:'context', label:'Context only', why:'Blue marks available exposure or disposition estimates. Direct injury is outside this model’s coverage.'}
      : {key:'gap', label:'No usable injury score', why:'Slate marks a gap in direct injury coverage for this organ.'};
  }
  const row = result.endpoints.find(item => item.id === endpoint.id);
  if (row?.status !== 'modeled' || !Number.isFinite(row.value) || row.value < 0 || row.value > 1) {
    return {key:'gap', label:'No usable injury score', why:'Slate marks an unavailable '+endpoint.label+' score for this compound.'};
  }
  const flagged = row.value >= organRiskCutoff;
  return {
    key: flagged ? 'review' : 'modeled',
    label: flagged ? 'Follow-up flag' : 'Below review cutoff',
    why: (flagged ? 'Amber' : 'Teal')+' marks a '+endpoint.label+' model score of '+organScreeningScore(row.value)+
      (flagged ? ', at or above ' : ', below ')+ 'the 0.5 screening cutoff. The score is for screening this endpoint. Clinical risk depends on additional evidence.'
  };
}

function anatomyExplorer(result) {
  return `<section class="anatomy-explorer" aria-labelledby="anatomyHeading">
    <div class="anatomy-heading"><div><p class="anatomy-eyebrow">EXPLORE THE BODY</p>
      <h5 id="anatomyHeading">Interactive anatomy</h5>
      <p>${result.preview?'Anatomy preview · No compound predictions loaded. Select an organ to explore its shape.':'Select an organ to explore '+esc(result.compound.name)+' and its available evidence.'}</p></div>
      <button type="button" class="button outline anatomy-expand" id="anatomyExpand">Enlarge 2D ↗</button></div>
    <div class="anatomy-layout">
      <div class="atlas-shell">
      <div class="atlas-bar"><button type="button" id="body3" aria-pressed="true">3D body</button><button type="button" id="body2" aria-pressed="false">2D map</button><button type="button" id="atlasLarge">Expand</button></div>
      <div class="atlas" id="bodyAtlas">
        <div class="atlas-stage"><span role="status" class="atlas-label">Loading anatomy…</span></div>
        <div class="atlas-bar atlas-toolbar">
          ${result.preview?'':'<select data-atlas="colors" aria-label="Organ colors"><option value="anatomy">Natural tissue</option><option value="risk">Prediction colors</option></select>'}<button type="button" data-atlas="body">Full body</button>
          <select data-atlas="view" aria-label="Camera angle"><option value="front">Front</option><option value="side">Side</option><option value="back">Back</option></select><button type="button" data-atlas="out" aria-label="Zoom out" title="Zoom out">&minus;</button><button type="button" data-atlas="in" aria-label="Zoom in">+</button><button type="button" data-atlas="reset">Reset view</button></div>
        <p>Drag to rotate. Select an organ to isolate it. ${result.preview?'':'Choose Prediction colors to see the model results on the body.'}</p>
        ${result.preview?'':`<ul class="atlas-key" aria-label="Organ color legend" hidden>
          <li class="review">Follow-up flag</li><li class="modeled">Below cutoff</li><li class="context">Context only</li><li class="gap">No usable injury score</li>
        </ul>`}
        <small><a href="/static/atlas/LICENSE.txt" target="_blank" rel="noopener">BodyParts3D · DBCLS · CC BY-SA 2.1 Japan ↗</a></small>
      </div>
      <p id="atlasError" hidden>3D unavailable. Use the 2D map or enable WebGL.</p>
      <div class="anatomy-visual" hidden><div class="anatomy-figure" id="anatomyFigure">
        <img src="/static/images/anatomy-human-v1.png" alt="Illustration of a front-facing human body with the major internal organs visible" width="1024" height="1536">
        ${anatomyOrgans.map((organ,index)=>{
          const state=anatomyOrganState(organ,result);
          return `<button type="button" class="anatomy-pin ${state.key}" data-anatomy-organ="${organ.id}"
            style="--pin-x:${organ.x}%;--pin-y:${organ.y}%" aria-label="Explore ${organ.name}" aria-pressed="${organ.id===anatomySelection}" title="${organ.name} · ${state.label}"><span>${index+1}</span></button>`;
        }).join('')}
      </div><div class="anatomy-legend" ${result.preview?"hidden":""}><span><i class="modeled"></i>Below cutoff</span><span><i class="review"></i>Follow-up flag</span><span><i class="context"></i>Context only</span><span><i class="gap"></i>No usable injury score</span></div>
      <p class="anatomy-caption">AI-generated anatomy illustration · markers show model coverage and review flags.</p></div></div>
      <div class="anatomy-inspector"><div class="anatomy-organ-list" role="group" aria-label="Choose an organ">
        ${anatomyOrgans.map((organ,index)=>`<button type="button" class="anatomy-organ-button" data-anatomy-organ="${organ.id}" aria-pressed="${organ.id===anatomySelection}"><span>${index+1}</span>${organ.name}</button>`).join('')}
      </div><div id="anatomyDetail" class="anatomy-detail" aria-live="polite" aria-atomic="true"></div></div>
    </div>
    <div class="anatomy-systemic" ${result.preview?"hidden":""}><div><span class="anatomy-eyebrow">ACROSS THE BODY</span><strong>Genetic toxicity</strong><p>Ames mutagenicity is an assay-level signal.</p></div>
      <div><strong>${esc(safetyReading(result.endpoints.find(row=>row.id==='AMES')))}</strong><span>Model score</span></div>
      <button type="button" class="button outline" data-anatomy-evidence="AMES">Review evidence ↗</button></div>
    <dialog id="anatomyDialog" class="anatomy-dialog" aria-labelledby="anatomyDialogTitle"><div class="anatomy-dialog-header"><h4 id="anatomyDialogTitle">Human anatomy</h4><button type="button" class="button outline" id="anatomyClose">Close ×</button></div><div id="anatomyEnlarged"></div></dialog>
  </section>`;
}

function anatomyDetail(organ,result) {
  if(result.preview)return `<span class="anatomy-eyebrow">Anatomy preview</span><h4>${esc(organ.name)}</h4><p>${esc(organ.interpretation)}</p><p>Run a shortlisted compound to see available predictions and evidence.</p>`;
  const state=anatomyOrganState(organ,result);
  const rows=organ.endpoints.map(id=>result.endpoints.find(row=>row.id===id)).filter(Boolean);
  const flags=(result.flags || rows.filter(row=>['hERG','DILI'].includes(row.id) && row.status==='modeled' && row.value >= .5).map(row=>({
    endpoint:row.id, title:row.name+' follow-up',
    reason:'Model score '+organScreeningScore(row.value)+' meets the 0.5 research review cutoff.',
    action:organ.action
  }))).filter(flag=>organ.endpoints.includes(flag.endpoint));
  const evidenceEndpoint=organ.id==='heart'||organ.id==='liver' ? organ.evidence : 'organ_'+organ.id;
  const evidence=result.endpoint_evidence?.[evidenceEndpoint];
  const compareEndpoint=organ.evidence;
  const comparisonAvailable=Object.hasOwn(admetLabels,compareEndpoint);
  return `<div class="anatomy-detail-heading"><div><span class="anatomy-eyebrow">${esc(organ.kind)}</span><h4>${esc(organ.name)}</h4></div><span class="anatomy-status ${state.key}">${state.label}</span></div>
    <div class="organ-color-note ${state.key}"><strong>Why this prediction color?</strong><p>${esc(state.why)}</p></div>
    <p>${esc(organ.description)}</p>
    ${rows.length ? `<div class="anatomy-endpoints">${rows.map(row=>`<article><div><strong>${esc(row.name)}</strong><span>${row.task==='classification'?'Screening score (0 to 1)':esc(row.units || 'Model estimate')}</span></div><b>${esc(row.id===organRiskEndpoints[organ.id]?.id && state.key!=='gap' ? organScreeningScore(row.value) : safetyReading(row))}</b>
      ${row.task==='classification' && row.status==='modeled' && row.value!=null ? `<div class="anatomy-meter ${row.id===organRiskEndpoints[organ.id]?.id ? 'with-cutoff '+state.key : ''}" aria-hidden="true"><span style="width:${Math.min(100,Math.max(0,row.value*100))}%"></span></div>` : ''}
      ${row.id===organRiskEndpoints[organ.id]?.id && state.key!=='gap' ? '<small>Review cutoff 0.500</small>' : ''}
      <a href="${esc(safeURL(row.dataset_url))}" target="_blank" rel="noopener">Endpoint dataset ↗</a></article>`).join('')}</div>`
      : '<div class="anatomy-gap"><strong>No direct endpoint available</strong><p>Keep this question open for research review.</p></div>'}
    <p class="anatomy-interpretation">${esc(organ.interpretation)}</p>
    ${flags.length ? admetFlagList(flags) : ''}
    <div class="anatomy-next"><strong>What to investigate next</strong><p>${esc(organ.action)}</p></div>
    ${evidence?.review ? `<p class="anatomy-review"><strong>${esc(admetReviewLabel(evidence.review.outcome))}</strong> · ${esc(evidence.review.reviewer)}<br>${esc(evidence.review.notes)}</p>` : ''}
    <button class="button primary" type="button" data-anatomy-evidence="${evidenceEndpoint}">Search ${esc(organ.name.toLowerCase())} evidence</button>
    ${comparisonAvailable?`<button type="button" class="button outline" data-organ-compare="${compareEndpoint}">Compare ${esc(admetLabels[compareEndpoint])} across compounds</button>`:''}
`;
}

function bindAnatomy(result) {
  const explorer=document.querySelector('.anatomy-explorer');
  const detail=$('anatomyDetail');
  if (!explorer || !detail) return;
  const select=(id)=>{
    const organ=anatomyOrgans.find(item=>item.id===id);
    if (!organ) return;
    anatomySelection=id;
    explorer.querySelectorAll('[data-anatomy-organ]').forEach(button=>button.setAttribute('aria-pressed',String(button.dataset.anatomyOrgan===id)));
    detail.innerHTML=anatomyDetail(organ,result);
  };
  select(anatomySelection);
  const root=$('bodyAtlas'),map=explorer.querySelector('.anatomy-visual');
  let viewer,loading=false,pending=null;
  function view3(on){
    root.hidden=!on;map.hidden=on;
    $('body3').setAttribute('aria-pressed',String(on));
    $('body2').setAttribute('aria-pressed',String(!on));
    $('atlasLarge').hidden=!on;
    $('anatomyExpand').hidden=on;
    if(!on){explorer.classList.remove('atlas-wide');$('atlasLarge').textContent='Expand'}
  }
  view3(true);
  $('body2').onclick=()=>view3(false);
  $('body3').onclick=()=>{view3(true);pending=anatomySelection;viewer?.focus(pending)};
  $('atlasLarge').onclick=e=>{e.currentTarget.textContent=explorer.classList.toggle('atlas-wide')?'Collapse':'Expand'};
  const load=new IntersectionObserver(async entries=>{
    if(!entries.some(e=>e.isIntersecting)||loading)return;
    loading=true;load.disconnect();
    try{
      const module=await import('/static/atlas/view.js?v=site-theme');
      if(!root.isConnected)return;
      const colorByOrgan=Object.fromEntries(anatomyOrgans.map(organ =>
        [organ.id, riskPalette[anatomyOrganState(organ,result).key]]));
      viewer=await module.mount(root,id=>{select(id);viewer.focus(id)},colorByOrgan);
      if(pending)viewer?.focus(pending);
    }catch(error){
      if(!root.isConnected)return;
      console.warn(error);view3(false);$('body3').disabled=true;$('atlasError').hidden=false;
    }
  });
  load.observe(root);
  const watch=new MutationObserver(()=>{if(!root.isConnected){load.disconnect();watch.disconnect()}});
  watch.observe($('processPanel'),{childList:true,subtree:true});
  explorer.onclick=event=>{
    const organButton=event.target.closest('[data-anatomy-organ]');
    if (organButton) {
      select(organButton.dataset.anatomyOrgan);
      pending=anatomySelection;
      if(!root.hidden)viewer?.focus(pending);
      if(!root.hidden && (explorer.classList.contains('atlas-wide') || root.clientWidth>=explorer.clientWidth*.85))root.scrollIntoView({block:'nearest'});
      if ($('anatomyDialog').open) { $('anatomyDialog').close(); detail.scrollIntoView({block:'nearest'}); }
      return;
    }
    const comparison=event.target.closest('[data-organ-compare]');
    if(comparison){
      showSafetyView('compare');
      const metric=$('reviewMetric');
      metric.value=comparison.dataset.organCompare;
      metric.onchange();metric.focus();return;
    }
    const evidenceButton=event.target.closest('[data-anatomy-evidence]');
    if (!evidenceButton) return;
    const endpoint=$('admetEvidenceEndpoint');
    if (!endpoint) return;
    showSafetyView('evidence');
    endpoint.value=evidenceButton.dataset.anatomyEvidence;
    endpoint.dispatchEvent(new Event('change',{bubbles:true}));
    $('anatomyDialog').close();
    $('admetEvidenceTitle').scrollIntoView({behavior:window.matchMedia('(prefers-reduced-motion: reduce)').matches?'instant':'smooth',block:'start'});
    endpoint.focus({preventScroll:true});
  };
  $('anatomyExpand').onclick=()=>{
    const figure=$('anatomyFigure').cloneNode(true);
    figure.removeAttribute('id');
    $('anatomyEnlarged').replaceChildren(figure);
    $('anatomyDialog').showModal();
  };
  $('anatomyClose').onclick=()=>$('anatomyDialog').close();
}
