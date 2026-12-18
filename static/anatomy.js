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
let anatomySelection = 'heart';

function anatomyOrganState(organ,result) {
  if (!organ.endpoints.length) return {key:'gap',label:'Evidence gap'};
  const values=organ.endpoints.map(id=>result.endpoints.find(row=>row.id===id));
  if (values.some(row => !row || row.value == null || row.status !== 'modeled')) return {key:'review',label:'Review estimate'};
  if (values.some(row => ['hERG','DILI'].includes(row.id) && row.value >= .5)) return {key:'review',label:'Follow-up flag'};
  return {key:'modeled',label:'Model available'};
}

function anatomyExplorer(result) {
  return `<section class="anatomy-explorer" aria-labelledby="anatomyHeading">
    <div class="anatomy-heading"><div><p class="anatomy-eyebrow">EXPLORE THE BODY</p>
      <h5 id="anatomyHeading">One compound. A closer look at each organ.</h5>
      <p>Select an organ to explore ${esc(result.compound.name)} and its available evidence.</p></div>
      <button type="button" class="button outline anatomy-expand" id="anatomyExpand">Enlarge figure ↗</button></div>
    <div class="anatomy-layout">
      <div class="anatomy-visual"><div class="anatomy-figure" id="anatomyFigure">
        <img src="/static/images/anatomy-human-v1.png" alt="Illustration of a front-facing human body with the major internal organs visible" width="1024" height="1536">
        ${anatomyOrgans.map((organ,index)=>{
          const state=anatomyOrganState(organ,result);
          return `<button type="button" class="anatomy-pin ${state.key}" data-anatomy-organ="${organ.id}"
            style="--pin-x:${organ.x}%;--pin-y:${organ.y}%" aria-label="Explore ${organ.name}" aria-pressed="${organ.id===anatomySelection}" title="${organ.name} · ${state.label}"><span>${index+1}</span></button>`;
        }).join('')}
      </div><div class="anatomy-legend"><span><i class="modeled"></i>Model available</span><span><i class="review"></i>Review</span><span><i class="gap"></i>Evidence gap</span></div>
      <p class="anatomy-caption">AI-generated anatomy illustration · markers show model coverage and review flags.</p></div>
      <div class="anatomy-inspector"><div class="anatomy-organ-list" role="group" aria-label="Choose an organ">
        ${anatomyOrgans.map((organ,index)=>`<button type="button" class="anatomy-organ-button" data-anatomy-organ="${organ.id}" aria-pressed="${organ.id===anatomySelection}"><span>${index+1}</span>${organ.name}</button>`).join('')}
      </div><div id="anatomyDetail" class="anatomy-detail" aria-live="polite" aria-atomic="true"></div></div>
    </div>
    <div class="anatomy-systemic"><div><span class="anatomy-eyebrow">ACROSS THE BODY</span><strong>Genetic toxicity</strong><p>Ames mutagenicity is an assay-level signal.</p></div>
      <div><strong>${esc(safetyReading(result.endpoints.find(row=>row.id==='AMES')))}</strong><span>Model score</span></div>
      <button type="button" class="button outline" data-anatomy-evidence="AMES">Review evidence ↗</button></div>
    <dialog id="anatomyDialog" class="anatomy-dialog" aria-labelledby="anatomyDialogTitle"><div class="anatomy-dialog-header"><h4 id="anatomyDialogTitle">Human anatomy</h4><button type="button" class="button outline" id="anatomyClose">Close ×</button></div><div id="anatomyEnlarged"></div></dialog>
  </section>`;
}

function anatomyDetail(organ,result) {
  const state=anatomyOrganState(organ,result);
  const rows=organ.endpoints.map(id=>result.endpoints.find(row=>row.id===id)).filter(Boolean);
  const flags=(result.flags || rows.filter(row=>['hERG','DILI'].includes(row.id) && row.status==='modeled' && row.value >= .5).map(row=>({
    endpoint:row.id, title:row.name+' follow-up',
    reason:'Model score '+admetNumber.format(row.value)+' meets the 0.5 research review cutoff.',
    action:organ.action
  }))).filter(flag=>organ.endpoints.includes(flag.endpoint));
  const evidenceEndpoint=organ.evidence;
  const evidence=result.endpoint_evidence?.[evidenceEndpoint];
  const evidenceSupported=Object.hasOwn(admetLabels,evidenceEndpoint);
  const paperQuery='"'+result.compound.name.replaceAll('"','')+'" '+organ.name+' toxicity';
  return `<div class="anatomy-detail-heading"><div><span class="anatomy-eyebrow">${esc(organ.kind)}</span><h4>${esc(organ.name)}</h4></div><span class="anatomy-status ${state.key}">${state.label}</span></div>
    <p>${esc(organ.description)}</p>
    ${rows.length ? `<div class="anatomy-endpoints">${rows.map(row=>`<article><div><strong>${esc(row.name)}</strong><span>${row.task==='classification'?'Model score · 0–1':esc(row.units || 'Model estimate')}</span></div><b>${esc(safetyReading(row))}</b>
      ${row.task==='classification' && row.status==='modeled' && row.value!=null ? `<div class="anatomy-meter" aria-hidden="true"><span style="width:${Math.min(100,Math.max(0,row.value*100))}%"></span></div>` : ''}
      <a href="${esc(safeURL(row.dataset_url))}" target="_blank" rel="noopener">Endpoint dataset ↗</a></article>`).join('')}</div>`
      : '<div class="anatomy-gap"><strong>No direct endpoint available</strong><p>Keep this question open for research review.</p></div>'}
    <p class="anatomy-interpretation">${esc(organ.interpretation)}</p>
    ${flags.length ? admetFlagList(flags) : ''}
    <div class="anatomy-next"><strong>What to investigate next</strong><p>${esc(organ.action)}</p></div>
    ${evidence?.review ? `<p class="anatomy-review"><strong>${esc(admetReviewLabel(evidence.review.outcome))}</strong> · ${esc(evidence.review.reviewer)}<br>${esc(evidence.review.notes)}</p>` : ''}
    ${evidenceSupported ? `<button class="button primary" type="button" data-anatomy-evidence="${evidenceEndpoint}">Check ${esc(organ.name.toLowerCase())} evidence ↗</button>`
      : `<a class="button outline" href="https://pubmed.ncbi.nlm.nih.gov/?term=${esc(encodeURIComponent(paperQuery))}" target="_blank" rel="noopener">Search organ evidence ↗</a>`}
    <p class="anatomy-caption">Prediction scores depend on their endpoint. A review flag uses the prototype 0.5 cutoff for hERG or DILI.</p>`;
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
  explorer.onclick=event=>{
    const organButton=event.target.closest('[data-anatomy-organ]');
    if (organButton) {
      select(organButton.dataset.anatomyOrgan);
      if ($('anatomyDialog').open) { $('anatomyDialog').close(); detail.scrollIntoView({block:'nearest'}); }
      return;
    }
    const evidenceButton=event.target.closest('[data-anatomy-evidence]');
    if (!evidenceButton) return;
    const endpoint=$('admetEvidenceEndpoint');
    if (!endpoint) return;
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
