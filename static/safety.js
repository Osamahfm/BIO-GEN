const admetNumber = new Intl.NumberFormat(undefined, {maximumSignificantDigits: 4});
const admetGroups = {
  Absorption: 'Absorption · How the compound can enter the body',
  Distribution: 'Distribution · Where it may go',
  Metabolism: 'Metabolism · Interactions with enzymes',
  Excretion: 'Excretion · How long it may remain and how it is cleared',
  Toxicity: 'Toxicity · Assay and model signals',
};

const admetLabels = { hERG:'hERG blocking', DILI:'Liver injury', AMES:'Ames mutagenicity',
  HIA_Hou:'Intestinal absorption', Solubility_AqSolDB:'Aqueous solubility',
  Caco2_Wang:'Caco-2 permeability', Half_Life_Obach:'Half-life' };
const organEvidenceLabels = {
  organ_brain:'Brain exposure and toxicity', organ_lungs:'Lung injury',
  organ_stomach:'Stomach injury', organ_pancreas:'Pancreatic injury',
  organ_kidneys:'Kidney injury', organ_intestines:'Intestinal injury and permeability',
  organ_bladder:'Bladder injury'
};
const evidenceLabels = {...admetLabels,...organEvidenceLabels};
let comparisonEndpoint = 'hERG';
let admetSelection = {};
let admetEvidenceSelection = 'hERG';
let reviewCaseId,activeDraftKey,comparisonOpen=false;
const reviewDrafts=new Map();
function rememberReview(){
  const form=$('admetEvidenceReview');
  if(activeDraftKey && form?.dataset.edited==='true'){
    reviewDrafts.set(activeDraftKey,Object.fromEntries(new FormData(form)));
  }
}

let safetyView='compare';
function showSafetyView(view){
  const root=$('safetyStudio');
  if(!root)return;
  safetyView=view;
  root.querySelectorAll('[data-safety-page]').forEach(page=>page.hidden=page.dataset.safetyPage!==view);
  root.querySelectorAll('[data-safety-view]').forEach(btn=>btn.setAttribute('aria-pressed',String(btn.dataset.safetyView===view)));
  const pending=$('safetyPending');
  if(pending)pending.hidden=view==='compare'||view==='body';
}
function safetyNavigation(){
  const items=[
    ['compare','Compare','M4 20V10h3v10z M11 20V4h3v16z M18 20V7h3v13z'],
    ['evidence','Evidence','M4 4h12v7M4 4v16h8 M7 8h6 M7 12h3 M19 19l3 3 M20 16a4 4 0 1 1-8 0 4 4 0 1 1 8 0'],
    ['body','3D anatomy','M2 12h5l3-8 4 16 3-8h5'],
    ['readings','Endpoints','M4 6h16M4 12h16M4 18h16M8 4v16'],
    ['handoff','Formulation','M9 3h6 M10 3v7L4 20h16L14 10V3 M8 14h8']
  ];
  return `<div class="safety-switch" role="group" aria-label="Process 6 views">${items.map(([id,title,path])=>`<button type="button" data-safety-view="${id}"><svg aria-hidden="true" viewBox="0 0 24 24"><path d="${path}"/></svg>${title}</button>`).join('')}</div>`;
}

function renderSafety() {
  if(reviewCaseId!==current.id){
    reviewCaseId=current.id;reviewDrafts.clear();activeDraftKey=null;comparisonOpen=false;safetyView='compare';
  }else rememberReview();
  const panel = $('processPanel');
  const shortlist = Object.values(current.safety_shortlist || {});
  const runs = new Map(Object.values(current.admet_runs || {}).map(row => [row.compound.smiles, row]));
  const latest = [...runs.values()].sort((a,b) => b.input_revision - a.input_revision)[0];
  const preferred = (admetSelection.caseId === current.id && admetSelection.smiles) || latest?.compound.smiles || current.molecular_prediction?.compound.smiles;
  const found = shortlist.findIndex(row => row.compound.smiles === preferred);
  panel.innerHTML = `<div id="safetyStudio"><div class="section-top"><div><div class="panel-kicker">PROCESS 06 · C5 → C6</div>
    <h3>ADMET &amp; organ risk</h3>
    <p class="subtle">Compare predictions, inspect organ coverage and review supporting studies.</p></div>
    <span class="pill" id="admetStatus"></span></div>
    ${shortlist.length ? `<div id="nextScreen"></div><form id="admetForm">
      <label>Process 5 shortlist<select id="admetCompound">${shortlist.map((item,index) =>
        `<option value="${index}" ${index === Math.max(found,0) ? 'selected' : ''}>${esc(item.compound.name)}${runs.has(item.compound.smiles) ? ' · saved' : ''}</option>`).join('')}</select></label>
      <p class="subtle">ADMET-AI uses molecular structure. Protein targets provide research context.</p>
      <div class="admet-actions"><button type="submit" class="button primary">Run ADMET prediction</button>
        <button type="button" class="button outline" id="admetBatch">Run all (${shortlist.length})</button></div>
    </form><div id="screeningSummary"></div>${safetyNavigation()}
    <div data-safety-page="compare">${admetComparison(shortlist,runs)}
    <details class="advanced-comparison"><summary>Compare target activity, production and safety across Processes 4–6</summary><div id="candidateEngine"></div></details></div>
    <div data-safety-page="compare" id="blend"></div>
    <div id="admetOutput"></div>
    <div data-safety-page="handoff">${formulationIntake(current.formulation_input)}</div>` : `<div class="notice"><strong>No shortlisted compounds yet.</strong> In Process 5, select a target and save the compound to the Process 6 shortlist.</div>
      <button type="button" class="button outline" id="backToMolecular">Go to Process 5 →</button>`}</div>`;
  bind('backToMolecular', async () => { step = 5; render(); });
  const form = $('admetForm');
  if (!form) {
    $('admetStatus').textContent='PENDING';
    const preview=anatomyPreview();
    $('safetyStudio').insertAdjacentHTML('beforeend',anatomyExplorer(preview));
    bindAnatomy(preview);return;
  }
  panel.querySelectorAll('[data-safety-view]').forEach(btn=>btn.onclick=()=>showSafetyView(btn.dataset.safetyView));
  const picker = $('admetCompound');
  const candidate = () => shortlist[Number(picker.value)];
  const metric=$('reviewMetric');
  const refreshBoard=()=>drawReviewMatrix(shortlist,runs,Number(picker.value));
  bind('addShortlist',async()=>{step=5;render()});
  function showResult() {
    rememberReview();
    refreshBoard();
    const result = runs.get(candidate().compound.smiles);
    $('admetStatus').textContent = result ? 'C6 SAVED' : 'READY';
    const usable=result?.endpoints.filter(row=>row.status==='modeled' && row.value!=null).length;
    const searched=Object.keys(evidenceLabels).filter(id=>result?.endpoint_evidence?.[id]?.lookup).length;
    const reviewed=Object.keys(evidenceLabels).filter(id=>result?.endpoint_evidence?.[id]?.review).length;
    $('screeningSummary').innerHTML=result?`<div><small>Modeled endpoints</small><strong>${usable} / ${result.endpoints.length}</strong></div>
      <div><small>Follow-up flags</small><strong>${result.flags?.length??'—'}</strong></div>
      <div><small>Evidence topics searched</small><strong>${searched} / ${Object.keys(evidenceLabels).length}</strong><small>${reviewed} manually reviewed</small></div>`:'';
    const preview=result||anatomyPreview();
    $('admetOutput').innerHTML = result ? `<div data-safety-page="evidence">${safetyEvidencePanel(result)}</div>
      <div data-safety-page="body">${anatomyExplorer(result)}</div>
      <div data-safety-page="readings">${safetyResults(result)}</div>
      <section data-safety-page="handoff"  class="admet-workspace">
    <h4>Send ${esc(result.compound.name)} to Process 7</h4>
    <p class="subtle">Save absorption, solubility, permeability, evidence, and follow-up flags for formulation study.</p>
    <button class="button primary" type="button" id="sendFormulationInput">Save formulation inputs</button>
  </section>` : `<p id="safetyPending" class="notice">Run the selected prediction to review its results and sources.</p><div data-safety-page="body">${anatomyExplorer(preview)}</div>`;
    showSafetyView(safetyView);
    if(result)bindSafetyEvidence(result,refreshBoard);
    bindAnatomy(preview);
  }
  picker.onchange = () => {
    admetSelection = {caseId:current.id, smiles:candidate().compound.smiles};
    showResult();
  };
  showResult();
  metric.onchange=()=>{
    comparisonEndpoint=admetEvidenceSelection=metric.value;
    const endpoint=$('admetEvidenceEndpoint');
    if(endpoint){endpoint.value=metric.value;endpoint.onchange()}else refreshBoard();
  };
  $('reviewMatrix').onclick=e=>{
    const line=e.target.closest('[data-index]');
    if(!line||picker.disabled)return;
    if(picker.value!==line.dataset.index){picker.value=line.dataset.index;picker.onchange()}
    if($('admetEvidenceTitle')){
      const endpoint=$('admetEvidenceEndpoint');
      endpoint.value=comparisonEndpoint;
      endpoint.onchange();
      showSafetyView('evidence');
    }
    const target=$('admetEvidenceTitle')||picker;
    target.scrollIntoView({block:'center'});
    ($('admetEvidenceEndpoint')||picker).focus({preventScroll:true});
  };
  const advanced=panel.querySelector('.advanced-comparison');
  advanced.open=comparisonOpen;
  advanced.ontoggle=()=>{if(advanced.isConnected)comparisonOpen=advanced.open};
  renderBlend([...runs.values()]);
  bindCandidateEngine();
  const buttons = [...form.querySelectorAll('button')];
  function run(action, data, button) {
    if (button.disabled) return;
    const label = button.textContent;
    picker.disabled=true;
    buttons.forEach(item => item.disabled = true);
    button.textContent = 'Running ADMET-AI…';
    return busy(async () => {
      try {
        await mutate(action, data);
        toast('ADMET predictions saved to C6.');
      } finally {
        picker.disabled=false;
        buttons.forEach(item => item.disabled = false);
        button.textContent = label;
      }
    });
  }
  form.onsubmit = event => {
    event.preventDefault();
    return run('admet', {compound_smiles:candidate().compound.smiles}, event.submitter || buttons[0]);
  };
  $('admetBatch').onclick = event => run('admet-batch', {}, event.currentTarget);
}

function safetyReading(row) {
  if (!row) return 'No direct model';
  if (row.status === 'outside_endpoint_range') return 'Outside valid range';
  if (row.value == null) return 'Unavailable';
  return admetNumber.format(row.value) + (row.units ? ' ' + row.units : '');
}

function safetyResults(result) {
  const unavailable = result.endpoints.filter(row => row.status !== 'modeled').length;
  return `<section class="result-story" aria-labelledby="admetTitle">
    <div class="result-story-hero"><div><p class="result-story-label">ADMET &amp; safety screening</p>
      <h4 id="admetTitle">${esc(result.compound.name)}</h4>
      <p>Predicted signals for follow-up. Each endpoint describes a different biological test or property.</p></div>
      <div class="result-story-number"><strong>${result.endpoints.length-unavailable}/${result.endpoints.length}</strong><span>Modeled endpoints</span></div>
    </div>
    <div class="result-story-body">
      ${admetFollowUp(result)}
      ${unavailable ? `<p class="result-story-note">${unavailable} endpoint(s) returned no usable value. Raw out-of-range outputs are labelled in the details below.</p>` : ''}
      ${Object.entries(admetGroups).map(([category,label]) => {
        const rows = result.endpoints.filter(row=>row.category === category);
        return `<details><summary>${esc(label)} · ${rows.length}</summary>
          <div class="research-table-wrap"><table class="research-table"><thead><tr><th scope="col">Endpoint</th><th scope="col">Predicted result</th><th scope="col">Training data</th></tr></thead>
          <tbody>${rows.map(row=>`<tr><td>${esc(row.name)}</td>
            <td>${esc(safetyReading(row))}${row.status === 'outside_endpoint_range' ? ` <small>(raw: ${esc(admetNumber.format(row.raw_value) + (row.units ? ' ' + row.units : ''))})</small>`
              : row.task === 'classification' && row.value != null ? ' <small>model score</small>' : ''}</td>
            <td><a href="${esc(safeURL(row.dataset_url))}" target="_blank" rel="noopener">${esc(row.species === '-' ? 'Dataset' : row.species)} ↗</a></td></tr>`).join('')}</tbody></table></div>
        </details>`;
      }).join('')}
      <details><summary>Shortlist context and model limits</summary>
        <p>Research indication: ${esc(result.indication)}. Shortlisted targets: ${result.shortlisted_targets.map(row=>esc(row.name)).join(', ')}.</p>
        ${[...result.limitations,...result.unresolved_questions].map(note=>`<p>${esc(note)}</p>`).join('')}
        <p><a href="${esc(safeURL(result.model_source))}" target="_blank" rel="noopener">ADMET-AI ${esc(result.model_version)} ↗</a>
        · <a href="${esc(safeURL(result.citation))}" target="_blank" rel="noopener">Method paper ↗</a></p>
      </details>
    </div></section>`;
}

function reviewState(record){
  if(record?.review)return [record.review.outcome,admetReviewLabel(record.review.outcome)];
  const lookup=record?.lookup;
  if(!lookup)return ['new','Not searched'];
  if(lookup.measurements?.rows?.length)return ['found','Assays to review'];
  if(lookup.literature?.rows?.length)return ['found','Papers to review'];
  if(lookup.compound_context?.rows?.length || lookup.related_context?.rows?.length)return ['gap','Background only'];
  return [ 'gap',[lookup.measurements,lookup.literature].some(r=>r?.status==='source_unavailable')?'Source unavailable':'No compound-specific hits'];
}

function admetComparison(shortlist,runs){
  const list=Object.entries(admetLabels);
  const count=shortlist.filter(item=>runs.has(item.compound.smiles)).length;
  return `<section class="review-board" aria-label="Shortlist comparison">
    <div class="review-head"><div><h4>Compare compounds</h4></div>
    <strong>${count} / ${shortlist.length} screened</strong></div>
    <div class="review-body"><label>Compare the same endpoint across compounds<select id="reviewMetric">${list.map(([key,label])=>`<option value="${key}" ${key===comparisonEndpoint?'selected':''}>${label}</option>`).join('')}</select></label>
    <p class="subtle">Select a compound to review sources. Scores do not estimate the probability of harm.</p>
    <div id="reviewMatrix"></div>
    ${shortlist.length===1?'<button type="button" class="button outline" id="addShortlist">Add another compound in Process 5 →</button>':''}
    </div></section>`;
}

function drawReviewMatrix(shortlist,runs,index){
  const key=$('reviewMetric').value;
  $('reviewMatrix').innerHTML=shortlist.map((item,i)=>{
    const run=runs.get(item.compound.smiles);
    const endpoint=run?.endpoints.find(r=>r.id===key);
    const [state,label]=reviewState(run?.endpoint_evidence?.[key]);
    const reviewed=Object.keys(admetLabels).filter(k=>run?.endpoint_evidence?.[k]?.review).length;
    const score=endpoint?.task==='classification' && endpoint.status==='modeled' && Number.isFinite(endpoint.value);
    return `<button class="review-line" type="button" data-index="${i}" aria-pressed="${index===i}">
      <span><b>${esc(item.compound.name)}</b><small>${reviewed} / ${Object.keys(admetLabels).length} reviewed</small></span>
      <span><small>${esc(admetLabels[key])}</small><b>${run?esc(safetyReading(endpoint)):'Pending'}</b>
      ${score?`<meter min="0" max="1" value="${endpoint.value}" aria-label="Model score"></meter>`:''}</span>
      <span class="review-badge" data-state="${state}">${run?esc(label):'Run prediction'}</span></button>`;
  }).join('');
}

function admetFlagList(flags) {
  return `<ul class="admet-followup">${flags.map(flag =>
    `<li><strong>${esc(flag.title)}</strong><p>${esc(flag.reason)} ${esc(flag.action)}</p></li>`).join('')}</ul>`;
}

function admetFollowUp(result) {
  return `<h5>Follow-up flags</h5>
    <p class="subtle">The prototype flags hERG, DILI, and Ames scores of 0.5 or higher for research review.</p>
    ${result.flags?.length ? admetFlagList(result.flags)
      : result.flags ? '<p>None of the screening rules triggered.</p>'
        : '<p>Rerun this saved prediction to apply the current checks.</p>'}`;
}

function safetyEvidencePanel(result) {
  return `<section class="admet-workspace" aria-labelledby="admetEvidenceTitle">
    <h4 id="admetEvidenceTitle">Evidence review · ${esc(result.compound.name)}</h4>
    <p class="subtle">Compare the prediction with assay records and published studies.</p>
    <form id="admetLookupForm" class="admet-actions">
      <label>Endpoint or organ topic<select id="admetEvidenceEndpoint">${Object.entries(evidenceLabels).map(([id,label]) =>
        `<option value="${id}" ${id === admetEvidenceSelection ? 'selected' : ''}>${label}</option>`).join('')}</select></label>
      <button class="button outline" type="submit">Find evidence</button>
    </form>
    <div id="reviewSummary"></div><div id="admetEvidenceRows"></div>
  </section>
`;
}

function bindSafetyEvidence(result,refreshBoard) {
  const form = $('admetLookupForm');
  const endpoint = $('admetEvidenceEndpoint');
  const compound = {compound_smiles:result.compound.smiles};
  const renderEvidence = () => {
    rememberReview();
    activeDraftKey=JSON.stringify([result.compound.smiles,endpoint.value]);
    admetEvidenceSelection = endpoint.value;
    if(Object.hasOwn(admetLabels,endpoint.value)){
      comparisonEndpoint=endpoint.value;
      $('reviewMetric').value=endpoint.value;
    }
    refreshBoard();
    const row=result.endpoints.find(r=>r.id===endpoint.value);
    const record=result.endpoint_evidence?.[endpoint.value];
    const [state,label]=reviewState(record);
    const assays=record?.lookup?.measurements,papers=record?.lookup?.literature;
    const sourceCount=[assays?.status==='literature_review_required'?'Literature only':assays?.status==='source_unavailable'?'ChEMBL unavailable':(assays?.rows?.length||0)+' assays',papers?.status==='source_unavailable'?'Europe PMC unavailable':(papers?.rows?.length||0)+' papers'].join(' · ');
    $('reviewSummary').innerHTML=`<div><small>Predicted result</small><strong>${esc((Object.hasOwn(organEvidenceLabels,endpoint.value)?'Literature search topic':safetyReading(row)))}${row?.task==='classification'&&row.status==='modeled'?' · model score':''}</strong></div>
     <div><small>Retrieved sources</small><strong>${record?.lookup?esc(sourceCount):'Not searched'}</strong></div>
     <div><small>Evidence status</small><strong data-state="${state}">${esc(label)}</strong></div>`;
    form.querySelector('button').textContent=record?.lookup?'Refresh evidence':'Find evidence';
    $('admetEvidenceRows').innerHTML = safetyEvidenceRows(result.endpoint_evidence?.[endpoint.value]);
    const reviewForm=$('admetEvidenceReview');
    const draft=reviewDrafts.get(activeDraftKey);
    if(draft){
      for(const [field,value] of Object.entries(draft))reviewForm.elements.namedItem(field).value=value;
      reviewForm.dataset.edited='true';
      reviewForm.closest('details').open=true;
    }
    reviewForm.oninput=()=>{reviewForm.dataset.edited='true'};
    reviewForm.onsubmit = event => {
      const savedKey=activeDraftKey;
      event.preventDefault();
      const fields = Object.fromEntries(new FormData(event.currentTarget));
      return busy(async () => {
        await mutate('admet-evidence-review', {...compound, endpoint:endpoint.value, ...fields});
        reviewDrafts.delete(savedKey);
        if(activeDraftKey===savedKey){
          const updated=$('admetEvidenceReview');
          if(updated)updated.dataset.edited='false';
        }
        toast('Evidence review saved.');
      });
    };
  };
  endpoint.onchange = renderEvidence;
  renderEvidence();
  form.onsubmit = event => {
    event.preventDefault();
    const button = form.querySelector('button');
    if (button.disabled) return;
    button.disabled = true;
    button.textContent = 'Searching…';
    return busy(async () => {
      try {
        await mutate('admet-evidence', {...compound, endpoint:endpoint.value});
        toast('Evidence search saved to this case.');
      } finally {
        button.disabled = false;
        button.textContent = 'Find evidence';
      }
    });
  };
  bind('sendFormulationInput', async () => {
    await mutate('formulation-input', compound);
    $('formulationIntake')?.scrollIntoView({block:'nearest'});
    toast('Formulation inputs saved.');
  });
}

function admetSource(url,label) {
  return `<a href="${esc(safeURL(url))}" target="_blank" rel="noopener">${esc(label)} ↗</a>`;
}

function safetyEvidenceRows(record) {
  const lookup=record?.lookup;
  const context=lookup?.compound_context;
  const related=lookup?.related_context;
  const assay = lookup?.measurements;
  const papers = record?.lookup?.literature;
  const review = record?.review;
  let measurements = '';
  if (assay?.status === 'found') {
    measurements = `<h5>Exact-structure hERG measurements · ChEMBL</h5><ul>${assay.rows.map(row =>
      `<li><strong>${esc([row.metric,row.relation,row.value,row.units].filter(item => item != null).join(' '))}</strong>
        · ${esc(row.species || 'Assay organism unreported')}<p>${esc(row.assay || 'Assay description unreported')}</p>
        ${admetSource(row.url,'Assay')}${row.citation_url ? ' · ' + admetSource(row.citation_url,'Citation record') : ''}</li>`).join('')}</ul>`;
  } else if (assay) {
    const message = {source_unavailable:'ChEMBL was unavailable for this lookup.',
      no_measurements:'No exact-structure hERG measurements were found in this search.',
      literature_review_required:'This topic uses literature search.'};
    measurements = `<p>${esc(message[assay.status])}</p>`;
  }
  const sources=lookup?.searched_names?`<details><summary>Search details · ${lookup.searched_names.length} name(s)</summary>
    <p>${esc(lookup.searched_names.join(' · '))}</p>
    ${lookup.pubchem_cid?admetSource('https://pubchem.ncbi.nlm.nih.gov/compound/'+lookup.pubchem_cid,'PubChem synonyms'):lookup.synonym_status==='source_unavailable'?'PubChem unavailable. Searched the saved name.':''}
    ${papers?.query?admetSource('https://europepmc.org/search?query='+encodeURIComponent(papers.query),'Open Europe PMC search'):''}
    ${assay?.molecule_id?admetSource('https://www.ebi.ac.uk/chembl/explore/compound/'+encodeURIComponent(assay.molecule_id),'ChEMBL · '+assay.molecule_id):''}
    ${assay?.match?`<p>${assay.match==='no_exact_structure'?'No exact ChEMBL structure matched.':assay.match==='structure_key_unavailable'?'Structure identifier unavailable.':'ChEMBL hERG records checked: '+assay.examined+' of '+assay.available+'.'}</p>`:''}
    <p>Names are search leads. Verify the exact structure and stereochemistry in each paper.</p></details>`:'';
  return `${lookup&&!lookup.searched_names?'<p class="subtle">Earlier search saved. Refresh evidence to include PubChem synonyms.</p>':''}${sources}${measurements}${papers ? `<h5>Compound and endpoint matches · Europe PMC</h5>
    ${papers.rows.length ? `<p>Verify the exact compound, assay and result in the paper.</p><ul>${papers.rows.map(row =>
      `<li>${admetSource(row.url,row.title || 'Article')} ${esc([row.journal,row.year].filter(Boolean).join(' · '))}</li>`).join('')}</ul>`
      : `<p>${papers.status === 'source_unavailable' ? 'Europe PMC was unavailable. Try the search again.' : 'No compound-specific papers matched this endpoint search.'}</p>`}` : ''}
    ${context?.rows?.length?`<details><summary>Compound background · ${context.rows.length} papers</summary><p>These papers matched a compound name only. They do not count as endpoint evidence.</p><ul>${context.rows.map(row=>`<li>${admetSource(row.url,row.title||'Article')}</li>`).join('')}</ul></details>`:''}
    ${related?.rows?.length?`<section class="notice green"><h5>Related papers · organ or endpoint background</h5><p>These reviews cover the selected topic. They provide general context and do not validate the selected compound’s prediction.</p><ul>${related.rows.map(row=>`<li>${admetSource(row.url,row.title||'Article')} ${esc([row.journal,row.year].filter(Boolean).join(' · '))}</li>`).join('')}</ul></section>`:related?.status==='source_unavailable'?'<p>Related-paper search was unavailable. Try refreshing the evidence.</p>':''}
    ${review ? `<p class="notice"><strong>${esc(admetReviewLabel(review.outcome))} · ${esc(review.reviewer)}</strong><br>${esc(review.notes)}
      ${review.citation_url ? admetSource(review.citation_url,'Citation') : ''}</p>` : ''}
    <details><summary>${review ? 'Update the evidence review' : 'Record an evidence review'}</summary>
      <form id="admetEvidenceReview">
        <div class="admet-actions">
          <label>Reviewer<input name="reviewer" minlength="2" maxlength="120" value="${esc(review?.reviewer || '')}" required></label>
          <label>Outcome<select name="outcome">${['measured','conflicting','insufficient'].map(outcome =>
            `<option value="${outcome}" ${(review?.outcome || 'insufficient') === outcome ? 'selected' : ''}>${admetReviewLabel(outcome)}</option>`).join('')}</select></label>
        </div>
        <label>Evidence notes<textarea name="notes" minlength="5" maxlength="2000" required placeholder="Record the assay, species, measured value, units, or what remains uncertain.">${esc(review?.notes || '')}</textarea></label>
        <label>Citation URL<input name="citation_url" type="url" maxlength="1000" value="${esc(review?.citation_url || '')}" placeholder="https://…"></label>
        <button class="button outline" type="submit">Save evidence review</button>
      </form></details>`;
}

function admetReviewLabel(outcome) {
  return {measured:'Measured evidence recorded',conflicting:'Conflicting evidence',insufficient:'Insufficient evidence'}[outcome];
}

function formulationIntake(handoff) {
  if (!handoff) return '';
  return `<section class="admet-workspace admet-intake" id="formulationIntake">
    <h4>Process 7 intake · ${esc(handoff.compound.name)}</h4>
    <p class="subtle">Saved from Process 6 input revision ${esc(handoff.input_revision)} · ${esc(handoff.model)} ${esc(handoff.model_version)}.</p>
    <dl>${handoff.estimates.map(row => `<div><dt>${esc(row.name)}</dt><dd>${esc(safetyReading(row))}
      · ${admetSource(row.dataset_url,'Dataset')}</dd></div>`).join('')}</dl>
    <details><summary>Evidence and open questions</summary>
      <ul>${handoff.uncertainty.map(note => `<li>${esc(note)}</li>`).join('')}
        ${Object.entries(handoff.endpoint_evidence).map(([id,record]) => `<li><strong>${esc(evidenceLabels[id] || id)}</strong>
          ${record.review ? `· ${esc(admetReviewLabel(record.review.outcome))}. ${esc(record.review.notes)} ${record.review.citation_url ? admetSource(record.review.citation_url,'Citation') : ''}` : '· researcher review pending'}
          ${record.lookup?.literature.rows.map(row => admetSource(row.url,row.title || 'Article')).join(' · ') || ''}
          ${record.lookup?.measurements.rows.map(row => admetSource(row.url,'ChEMBL assay')).join(' · ') || ''}</li>`).join('')}</ul>
      ${admetFlagList(handoff.flags)}
    </details></section>`;
}
