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
let admetSelection = {};
let admetEvidenceSelection = 'hERG';

function renderSafety() {
  const panel = $('processPanel');
  const shortlist = Object.values(current.safety_shortlist || {});
  const runs = new Map(Object.values(current.admet_runs || {}).map(row => [row.compound.smiles, row]));
  const latest = [...runs.values()].sort((a,b) => b.input_revision - a.input_revision)[0];
  const preferred = (admetSelection.caseId === current.id && admetSelection.smiles) || latest?.compound.smiles || current.molecular_prediction?.compound.smiles;
  const found = shortlist.findIndex(row => row.compound.smiles === preferred);
  panel.innerHTML = `<div class="section-top"><div><div class="panel-kicker">PROCESS 06 · C5 → C6</div>
    <h3>ADMET &amp; Organ-Risk Prediction</h3>
    <p class="subtle">See what the model predicts about absorption, clearance, and safety signals for a shortlisted compound.</p></div>
    <span class="pill" id="admetStatus"></span></div>
    ${shortlist.length ? `<form id="admetForm">
      <label>Compound from your Process 5 shortlist<select id="admetCompound">${shortlist.map((item,index) =>
        `<option value="${index}" ${index === Math.max(found,0) ? 'selected' : ''}>${esc(item.compound.name)}${runs.has(item.compound.smiles) ? ' · saved' : ''}</option>`).join('')}</select></label>
      <p class="subtle">ADMET-AI calculates predictions from the compound’s structure. Shortlisted protein targets travel with the case as research context.</p>
      <div class="admet-actions"><button type="submit" class="button primary">Run ADMET prediction</button>
        <button type="button" class="button outline" id="admetBatch">Run all shortlisted compounds (${shortlist.length})</button></div>
    </form>${admetComparison(shortlist,runs)}<div id="admetOutput"></div>
    ${formulationIntake(current.formulation_input)}` : `<div class="notice"><strong>No shortlisted compounds yet.</strong> In Process 5, select a target and save the compound to the Process 6 shortlist.</div>
      <button type="button" class="button outline" id="backToMolecular">Go to Process 5 →</button>`}`;
  bind('backToMolecular', async () => { step = 5; render(); });
  const form = $('admetForm');
  if (!form) { $('admetStatus').textContent = 'PENDING'; return; }
  const picker = $('admetCompound');
  const candidate = () => shortlist[Number(picker.value)];
  function showResult() {
    const result = runs.get(candidate().compound.smiles);
    $('admetStatus').textContent = result ? 'C6 SAVED' : 'READY';
    $('admetOutput').innerHTML = result ? safetyResults(result) + safetyEvidencePanel(result) : '';
    if (result) bindSafetyEvidence(result);
  }
  picker.onchange = () => {
    admetSelection = {caseId:current.id, smiles:candidate().compound.smiles};
    showResult();
  };
  showResult();
  const buttons = [...form.querySelectorAll('button')];
  function run(action, data, button) {
    if (button.disabled) return;
    const label = button.textContent;
    buttons.forEach(item => item.disabled = true);
    button.textContent = 'Running ADMET-AI…';
    return busy(async () => {
      try {
        await mutate(action, data);
        toast('ADMET predictions saved to C6.');
      } finally {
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
      <div class="result-story-number"><strong>${result.endpoints.length}</strong><span>Model endpoints</span></div>
    </div>
    <div class="result-story-body">
      <h5>Organ and toxicity signals</h5>
      <p>Scores run from 0 to 1 within each endpoint. A higher score favors that endpoint’s positive class, such as channel blocking.</p>
      <div class="admet-signal-grid">${result.signals.map(signal => {
        const reading = signal.endpoint;
        const score = reading?.value;
        return `<article class="admet-signal"><h6>${esc(signal.name)}</h6><strong>${esc(safetyReading(reading))}</strong>
          ${score != null ? `<div class="target-score-track" aria-hidden="true"><span style="width:${Math.max(0,Math.min(100,score*100))}%"></span></div>` : ''}
          <p>${esc(signal.explanation)}</p></article>`;
      }).join('')}</div>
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

function admetComparison(shortlist, runs) {
  if (shortlist.length < 2) return '';
  const columns = ['HIA_Hou','Solubility_AqSolDB','hERG','DILI','AMES'];
  return `<section class="admet-workspace" aria-labelledby="admetCompare">
    <h4 id="admetCompare">Compare shortlisted compounds</h4>
    <p class="subtle">Compare values down the same column. Each column describes a different endpoint.</p>
    <div class="research-table-wrap"><table class="research-table">
      <thead><tr><th scope="col">Compound</th>${columns.map(id =>
        `<th scope="col">${admetLabels[id]}</th>`).join('')}</tr></thead>
      <tbody>${shortlist.map(item => {
        const run = runs.get(item.compound.smiles);
        return `<tr><th scope="row">${esc(item.compound.name)}</th>${columns.map(id => {
          const endpoint = run?.endpoints.find(row => row.id === id);
          return `<td>${esc(run ? safetyReading(endpoint) : 'Pending')}</td>`;
        }).join('')}</tr>`;
      }).join('')}</tbody>
    </table></div></section>`;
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
    <h4 id="admetEvidenceTitle">Check the evidence</h4>
    <p class="subtle">Find assay records or papers to review for the selected compound and endpoint.</p>
    <form id="admetLookupForm" class="admet-actions">
      <label>Endpoint<select id="admetEvidenceEndpoint">${Object.entries(admetLabels).map(([id,label]) =>
        `<option value="${id}" ${id === admetEvidenceSelection ? 'selected' : ''}>${label}</option>`).join('')}</select></label>
      <button class="button outline" type="submit">Find evidence</button>
    </form>
    <div id="admetEvidenceRows"></div>
  </section>
  <section class="admet-workspace">
    <h4>Send ${esc(result.compound.name)} to Process 7</h4>
    <p class="subtle">Save absorption, solubility, permeability, evidence, and follow-up flags for formulation study.</p>
    <button class="button primary" type="button" id="sendFormulationInput">Save formulation inputs</button>
  </section>`;
}

function bindSafetyEvidence(result) {
  const form = $('admetLookupForm');
  const endpoint = $('admetEvidenceEndpoint');
  const compound = {compound_smiles:result.compound.smiles};
  const renderEvidence = () => {
    admetEvidenceSelection = endpoint.value;
    $('admetEvidenceRows').innerHTML = safetyEvidenceRows(result.endpoint_evidence?.[endpoint.value]);
    $('admetEvidenceReview').onsubmit = event => {
      event.preventDefault();
      const fields = Object.fromEntries(new FormData(event.currentTarget));
      return busy(async () => {
        await mutate('admet-evidence-review', {...compound, endpoint:endpoint.value, ...fields});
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
  const assay = record?.lookup?.measurements;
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
      literature_review_required:'Review the papers for an exact-compound measurement.'};
    measurements = `<p>${esc(message[assay.status])}</p>`;
  }
  return `${measurements}${papers ? `<h5>Literature leads · Europe PMC</h5>
    ${papers.rows.length ? `<p>Verify the exact compound, assay and result in the paper.</p><ul>${papers.rows.map(row =>
      `<li>${admetSource(row.url,row.title || 'Article')} ${esc([row.journal,row.year].filter(Boolean).join(' · '))}</li>`).join('')}</ul>`
      : `<p>${papers.status === 'source_unavailable' ? 'Europe PMC was unavailable. Try the search again.' : 'No papers matched this name and endpoint search.'}</p>`}` : ''}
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
        ${Object.entries(handoff.endpoint_evidence).map(([id,record]) => `<li><strong>${esc(admetLabels[id] || id)}</strong>
          ${record.review ? `· ${esc(admetReviewLabel(record.review.outcome))}. ${esc(record.review.notes)} ${record.review.citation_url ? admetSource(record.review.citation_url,'Citation') : ''}` : '· researcher review pending'}
          ${record.lookup?.literature.rows.map(row => admetSource(row.url,row.title || 'Article')).join(' · ') || ''}
          ${record.lookup?.measurements.rows.map(row => admetSource(row.url,'ChEMBL assay')).join(' · ') || ''}</li>`).join('')}</ul>
      ${admetFlagList(handoff.flags)}
    </details></section>`;
}
