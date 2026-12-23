let candidateFocus = {caseId:null,smiles:null};
let candidateAxis = 'hERG';

async function bindCandidateEngine() {
  const container=$('candidateEngine');
  if (!container) return;
  const caseId=current.id;
  const revision=current.revision;
  container.innerHTML='<p class="subtle" role="status">Loading the connected candidate workspace…</p>';
  try {
    const state=await api(`/api/cases/${caseId}/candidate-comparison`);
    if (current?.id !== caseId || current.revision !== revision || !container.isConnected) return;
    renderCandidateEngine(container,state);
  } catch (error) {
    if (container.isConnected) container.innerHTML=`<p class="notice" role="alert">${esc(error.message)}</p>`;
  }
}

function renderCandidateEngine(container,state) {
  const comparison=state.comparison;
  const target=comparison?.target.id || state.targets[0]?.id;
  container.innerHTML=`<section class="candidate-engine" aria-labelledby="candidateHeading">
    <header><div><span class="candidate-eyebrow">CONNECTED DISCOVERY · PROCESSES 4–6</span><h4 id="candidateHeading">Find your next candidate.</h4><p>Compare production scenarios, target predictions, safety signals, and evidence in one place.</p></div><strong>${state.shortlist_count}<small>shortlisted</small></strong></header>
    <div class="candidate-body"><form id="candidateCompareForm">
      <label>Compare every compound against this protein<select id="candidateTarget" required>${state.targets.map(row=>`<option value="${esc(row.id)}" ${row.id===target?'selected':''}>${esc(row.name)} · ${esc(row.organism || row.id)}</option>`).join('')}</select></label>
      <label class="candidate-checkbox"><input id="candidateEvidenceGoal" type="checkbox" ${comparison?.objectives.some(row=>row.key==='evidence')?'checked':''}>Include reviewed safety evidence as an objective</label>
      <p class="subtle">Seek higher activity for the selected target and lower hERG, liver injury, and Ames scores. The run fills missing ADMET results and supported production scenarios.</p>
      <button type="submit" class="button primary" ${state.targets.length?'':'disabled'}>Run connected comparison →</button>
    </form>
    ${state.shortlist_count<2?'<p class="notice">Add another compound to the Process 5 shortlist to explore trade-offs between candidates.</p>':''}
    ${comparison ? `<div id="candidateComparisonResult">${candidateResult(comparison,state)}</div>` : '<div class="candidate-empty"><strong>Your shortlist is ready to connect.</strong><p>Run the comparison to bring the three processes together.</p></div>'}
    </div></section>`;
  $('candidateCompareForm').onsubmit=event=>{
    event.preventDefault();
    const button=event.currentTarget.querySelector('button');
    if(button.disabled)return;
    const payload={target_id:$('candidateTarget').value,evidence_objective:$('candidateEvidenceGoal').checked};
    button.disabled=true;button.textContent='Connecting models and comparing candidates…';
    return busy(async()=>{
      try { await mutate('candidate-comparison',payload); toast('Connected comparison saved.'); }
      finally { if(button.isConnected){button.disabled=false;button.textContent='Run connected comparison →';} }
    });
  };
  if (!comparison) return;
  const showSelection=()=>{
    const row=comparison.candidates.find(item=>item.compound.smiles===candidateFocus.smiles) || comparison.candidates.find(item=>item.frontier) || comparison.candidates[0];
    if(!row)return;
    candidateFocus={caseId:current.id,smiles:row.compound.smiles};
    $('candidateDetail').innerHTML=candidateDetail(row,comparison,state);
    container.querySelectorAll('[data-candidate-key]').forEach(button=>button.setAttribute('aria-pressed',String(button.dataset.candidateKey===row.compound.smiles)));
    const selectButton=$('selectConnectedCandidate');
    if(selectButton) selectButton.onclick=()=>busy(async()=>{
      selectButton.disabled=true;
      try {
        await mutate('candidate-selection',{compound_smiles:row.compound.smiles,comparison_revision:comparison.input_revision,reason:$('candidateReason').value});
        toast('Candidate and formulation inputs saved.');
      } finally {if(selectButton.isConnected)selectButton.disabled=false;}
    });
  };
  if(candidateFocus.caseId!==current.id)candidateFocus={caseId:current.id,smiles:state.selection?.compound.smiles};
  showSelection();
  container.onclick=event=>{
    const button=event.target.closest('[data-candidate-key]');
    if(!button)return;
    candidateFocus={caseId:current.id,smiles:button.dataset.candidateKey};showSelection();
  };
  $('candidateAxis').onchange=event=>{
    candidateAxis=event.target.value;
    $('candidatePlot').innerHTML=candidatePlot(comparison);
    showSelection();
  };
}

function candidateValue(value,percent=false) {
  return value==null?'Unavailable':percent?`${Math.round(value*100)}%`:admetNumber.format(value);
}

function candidateResult(comparison,state) {
  const complete=comparison.candidates.filter(row=>!row.missing.length);
  const front=complete.filter(row=>row.frontier);
  return `${!state.current?'<p class="notice" role="status"><strong>Source results have changed.</strong> Run the comparison again before choosing a candidate.</p>':''}
    ${state.selection?`<p class="candidate-saved" role="status">Selected for formulation · <strong>${esc(state.selection.compound.name)}</strong></p>`:''}
    <div class="candidate-summary"><div><strong>${front.length}</strong><span>${complete.length===1?'complete candidate':'Pareto candidates'}</span></div><div><strong>${comparison.candidates.length-complete.length}</strong><span>missing objective values</span></div><div><strong>${comparison.objectives.length}</strong><span>comparison objectives</span></div></div>
    <p class="subtle">A Pareto candidate has no tested competitor that matches or improves every objective and improves at least one. Different trade-offs can remain equally eligible for research follow-up.</p>
    <div class="candidate-chart-header"><h5>Explore the trade-offs</h5><label>Horizontal axis<select id="candidateAxis">${['hERG','DILI','AMES'].map(key=>`<option value="${key}" ${candidateAxis===key?'selected':''}>${esc(admetLabels[key])} · lower preferred</option>`).join('')}</select></label></div>
    <p class="subtle">Vertical axis shows activity for ${esc(comparison.target.name)}. Highlighted points identify Pareto candidates across all selected objectives.</p>
    <div id="candidatePlot">${candidatePlot(comparison)}</div>
    <div class="research-table-wrap"><table class="research-table candidate-table"><caption>Production context and common-target comparison</caption><thead><tr><th>Candidate</th><th>Process 4 scenario</th><th>Target ↑</th><th>hERG ↓</th><th>Liver ↓</th><th>Ames ↓</th><th>Cited safety reviews</th><th>Trade-off</th></tr></thead><tbody>${comparison.candidates.map(row=>`<tr><th><button type="button" class="candidate-name" data-candidate-key="${esc(row.compound.smiles)}">${esc(row.compound.name)}</button></th><td>${row.production.status==='modeled'?`${candidateValue(row.production.best.flux)} flux units<br><small>${row.production.tested} scenarios</small>`:'Model unavailable'}</td><td>${candidateValue(row.objectives.target_score)}</td><td>${candidateValue(row.objectives.hERG)}</td><td>${candidateValue(row.objectives.DILI)}</td><td>${candidateValue(row.objectives.AMES)}</td><td>${row.evidence.reviewed.length}/3</td><td>${row.missing.length?'Incomplete':row.frontier?(complete.length===1?'Single candidate':'Pareto candidate'):'Dominated'}</td></tr>`).join('')}</tbody></table></div>
    <p class="candidate-context-note">Production values use compound-specific assumptions and arbitrary flux units. Compare production scenarios within a compound. These values provide context outside the cross-compound Pareto objectives.</p>
    <div id="candidateDetail"></div>
    <details><summary>Objectives, evidence and provenance</summary><p>${esc(comparison.algorithm)} · input revision ${comparison.input_revision}.</p><ul>${comparison.objectives.map(row=>`<li>${row.direction==='maximize'?'Increase':'Reduce'} ${esc(row.label)}.</li>`).join('')}${comparison.assumptions.map(note=>`<li>${esc(note)}</li>`).join('')}</ul></details>`;
}

function candidatePlot(comparison) {
  const points=comparison.candidates.filter(row=>row.objectives.target_score!=null && row.objectives[candidateAxis]!=null);
  return `<div class="candidate-chart"><span class="candidate-y-label">Target activity score ↑</span><div class="candidate-chart-area"><span class="candidate-tick top">1</span><span class="candidate-tick middle">0.5</span><span class="candidate-tick bottom">0</span>${points.map(row=>`<button type="button" class="candidate-point ${row.frontier?'frontier':''} ${row.missing.length?'incomplete':''}" style="left:${row.objectives[candidateAxis]*100}%;top:${(1-row.objectives.target_score)*100}%" data-candidate-key="${esc(row.compound.smiles)}" aria-label="Inspect ${esc(row.compound.name)}" title="${esc(row.compound.name)} · target ${candidateValue(row.objectives.target_score)}, ${candidateAxis} ${candidateValue(row.objectives[candidateAxis])}"><span class="candidate-point-label">${esc(row.compound.name)}</span></button>`).join('')}<span class="candidate-x-tick left">0</span><span class="candidate-x-tick center">0.5</span><span class="candidate-x-tick right">1</span></div><span class="candidate-x-label">${esc(admetLabels[candidateAxis])} →</span></div><p class="candidate-chart-legend"><i></i>Pareto candidate <i class="other"></i>Other candidate · select a point or compound name</p>`;
}

function candidateDetail(row,comparison,state) {
  const dominators=comparison.candidates.filter(item=>row.dominated_by.includes(item.compound.smiles));
  const p4=row.production;
  const targetEvidence=row.target_evidence;
  const hasAssay=targetEvidence?.activity?.status==='found' && targetEvidence.activity.rows?.length;
  const hasDisease=targetEvidence?.disease?.status==='found' && targetEvidence.disease.rows?.length;
  return `<article class="candidate-detail"><div class="candidate-detail-heading"><div><span class="candidate-eyebrow">CANDIDATE DETAILS</span><h5>${esc(row.compound.name)}</h5></div><span class="pill">${row.missing.length?'Incomplete':row.frontier?'Pareto candidate':'Dominated'}</span></div>
    <p>${row.missing.length?`Complete these objectives before selection: ${row.missing.map(esc).join(', ')}.`:dominators.length?`Dominated on the selected objectives by ${dominators.map(item=>esc(item.compound.name)).join(', ')}.`:'No compared candidate improves every selected objective while matching or improving the others.'}</p>
    <div class="candidate-process-grid"><section><h6>Production scenario</h6>${p4.status==='modeled'?`<strong>${candidateValue(p4.best.flux)} ${esc(p4.unit)}</strong><p>${esc(p4.best.scenario)} · assumed supply ${candidateValue(p4.best.supply)} · capacity ${candidateValue(p4.best.reaction_capacity)}.</p><p>${esc(p4.measure_next)}</p><details><summary>Production assumptions</summary><p>${esc(JSON.stringify(p4.assumptions))}</p>${p4.sources.map(source=>admetSource(source.url,source.label)).join(' · ')}</details>`:`<p>${esc(p4.reason)}</p>`}</section>
      <section><h6>Target hypothesis</h6><strong>${candidateValue(row.objectives.target_score)} model score</strong><p>${esc(comparison.target.name)} · ${esc(comparison.target.organism || 'Organism unreported')}.</p><p>Exact-compound activity evidence ${hasAssay?'retrieved':'needs review'}. Disease evidence ${hasDisease?'retrieved':'needs review'}.</p><p>Research indication · ${esc(row.research_indication)}.</p>${admetSource(`https://www.ebi.ac.uk/chembl/explore/target/${comparison.target.id}`,'Target record')}</section>
      <section><h6>Safety and evidence</h6><strong>${row.evidence.reviewed.length}/3 cited safety reviews</strong><p>${esc(row.evidence.note)}</p>${row.evidence.conflicting.length?`<p>Conflicting reviews · ${row.evidence.conflicting.map(esc).join(', ')}.</p>`:''}<p>${row.flags.length} follow-up flags across the full endpoint panel.</p></section></div>
    <details><summary>Follow-up flags</summary>${admetFlagList(row.flags)}</details>
    <p class="subtle">Source revisions · shortlist ${row.source_revisions.shortlist}, ADMET ${row.source_revisions.admet}${p4.source_revision!=null?`, production ${p4.source_revision}`:''}.</p>
    <label>Selection note <span class="subtle">(optional)</span><textarea id="candidateReason" maxlength="2000" rows="2" placeholder="Record which trade-offs support the next research step.">${esc(state.selection?.compound.smiles===row.compound.smiles?state.selection.reason:'')}</textarea></label>
    <button type="button" id="selectConnectedCandidate" class="button primary" ${!state.current || row.missing.length?'disabled':''}>Select ${esc(row.compound.name)} for formulation →</button></article>`;
}
