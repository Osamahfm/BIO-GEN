function renderMolecular() {
 const panel = $('processPanel');
 const result = current.molecular_prediction;
 const ready = ['C4','C5','C6','C7','C8','C9','C10'].includes(current.stage);
 const compounds = (current.discovery?.compounds || [])
   .map((compound,index) => ({...compound,index}))
   .filter(compound => compound.smiles);
 const latestSearch = Object.values(current.production_searches || {})
   .sort((a,b) => b.input_revision - a.input_revision)[0];
 const linked=productionSelection?.id===current.id?productionSelection.smiles:null;
 productionSelection=null;
 const preferred = linked || result?.compound.smiles || latestSearch?.compound_smiles || current.production?.target?.smiles;
 const selected = compounds.find(c => c.smiles === preferred) || compounds.find(c => c.selected) || compounds[0];
 panel.innerHTML = `<div class="section-top"><div><div class="panel-kicker">PROCESS 05 · C4 → C5</div>
   <h3>Molecular &amp; therapeutic prediction</h3>
   <p class="subtle">Which proteins might this plant compound interact with?</p></div>
   <span class="pill">${result ? 'C5 SAVED' : ready && selected ? 'READY' : 'PENDING'}</span></div>
   <p><strong>Research indication</strong> · ${esc(current.profile.target_disease || 'Exploratory screening')}</p>
   ${ready && selected ? `<form id="molecularForm">
     <label>Compound structure<select id="molecularCompound">${compounds.map(c =>
       `<option value="${c.index}" ${c.index === selected.index ? 'selected' : ''}>${esc(c.name)}${c.part_status === 'reported_for_selected_part' ? ' · selected-part evidence' : ''}</option>`).join('')}</select></label>
     <label class="check-label"><input id="molecularHumanOnly" type="checkbox" ${result?.human_only === false ? '' : 'checked'}> Show human targets only</label>
     <p class="subtle">The model uses the compound’s structure to rank proteins for further study.</p>
     <button type="submit" class="button primary">Predict protein targets</button>
   </form>` : '<div class="notice">Save a Process 4 production search to unlock prediction using the case’s documented compound structures.</div>'}
   ${result && selected?.smiles!==result.compound.smiles?`<p class="notice">Saved prediction for ${esc(result.compound.name)}. Run prediction to update results for the selected structure.</p>`:''}
   ${result ? molecularResults(result, compounds.find(c => c.smiles === result.compound.smiles)?.svg,
    Object.values(current.safety_shortlist || {}).find(item => item.compound.smiles === result.compound.smiles)) : ''}
   ${Object.keys(current.safety_shortlist || {}).length ? `<details class="notice green"><summary>Saved Process 6 shortlist · ${Object.keys(current.safety_shortlist).length} compound(s)</summary>
   <ul>${Object.values(current.safety_shortlist).map(item => `<li><strong>${esc(item.compound.name)}</strong> · ${item.targets.map(target=>esc(target.name)).join(', ')}
      <p>${item.unresolved_questions.map(esc).join(' ')}</p></li>`).join('')}</ul></details><button type="button" class="button outline full" id="continueToSafety">Continue to ADMET &amp; Organ-Risk Prediction →</button>` : ''}`;
 bind('continueToSafety',async()=>{step=6;render()});
 const form = $('molecularForm');
 if (form) form.onsubmit = event => {
   event.preventDefault();
   const button = form.querySelector('button');
   if (button.disabled) return;
   button.disabled = true;
   button.textContent = 'Predicting targets…';
   return busy(async () => {
     try {
       await mutate('molecular', {compound_index:Number($('molecularCompound').value), human_only:$('molecularHumanOnly').checked});
       toast('Target predictions saved to C5.');
     } finally {
       button.disabled = false;
       button.textContent = 'Predict protein targets';
     }
   });
 };
 const checked = () => [...panel.querySelectorAll('[name="safetyTarget"]:checked')].map(input => input.value);
 bind('saveSafetyShortlist', async () => {
   await mutate('safety-shortlist', {target_ids:checked()});
   toast('Process 6 shortlist updated.');
 });
}

function molecularResults(result, structureSvg, shortlisted) {
 const labels = {mw:'Molecular weight (Da)', logp:'LogP', qed:'QED', tpsa:'Polar surface area (Å²)'};
 const top = result.targets[0];
 if (!top) return '';
 const selectedTargets = new Set((shortlisted?.targets || []).map(target => target.id));
 function targetRows(targets, start) {
   return `<ol class="target-rank-list" start="${start}">${targets.map((target,index) => {
     const query = encodeURIComponent(`"${target.name.replaceAll('"','')}" AND "${result.indication.replaceAll('"','')}"`);
     return `<li>
       <span class="target-rank" aria-hidden="true">${start+index}</span>
       <div class="target-rank-info"><a href="${esc(safeURL(target.source_url))}" target="_blank" rel="noopener">${esc(target.name)} ↗</a>
         <small>${target.organism === 'Homo sapiens' ? 'Human' : esc(target.organism || 'Organism unlabelled')} · ${esc(target.id)}</small>
         ${result.indication && target.name !== target.id ? `<a class="subtle" href="https://pubmed.ncbi.nlm.nih.gov/?term=${esc(query)}" target="_blank" rel="noopener">Search research for this condition ↗</a>` : ''}
         <label class="check-label"><input type="checkbox" name="safetyTarget" value="${esc(target.id)}" ${selectedTargets.has(target.id) ? 'checked' : ''}> Shortlist for safety</label></div>
       <div class="target-rank-score"><strong>${target.score.toFixed(3)}</strong><small>Model score</small>
         <div class="target-score-track" aria-hidden="true"><span style="width:${Math.max(0,Math.min(100,target.score*100))}%"></span></div>
       </div>
</li>`;
   }).join('')}</ol>`;
 }
 return `<section class="result-story molecular-results" aria-labelledby="targetResultsTitle">
   <div class="result-story-hero"><div>
     <p class="result-story-label">Target prediction · ${esc(result.compound.name)}</p>
     <h4 id="targetResultsTitle">${esc(top.name)}</h4>
     <p>Highest-ranked protein among ${result.ranked_target_count} ${result.human_only ? 'human targets' : 'targets'} scored by the model.</p>
   </div>${structureSvg ? `<figure class="result-molecule"><img alt="Chemical structure of ${esc(result.compound.name)}"
     src="data:image/svg+xml,${esc(encodeURIComponent(structureSvg))}"><figcaption>${esc(result.compound.name)}</figcaption></figure>`
     : `<div class="result-story-number"><strong>${top.score.toFixed(3)}</strong><span>Top model score</span></div>`}</div>
   <div class="result-story-body">
     <h5>Proteins to investigate first</h5>
     <p>Scores run from 0 to 1. A higher score places a protein higher in this model’s ranking. Confirming activity or a treatment effect requires separate evidence.</p>
     ${targetRows(result.targets.slice(0,3),1)}
     ${result.targets.length > 3 ? `<details><summary>See all ${result.targets.length} ranked targets</summary>${targetRows(result.targets.slice(3),4)}</details>` : ''}
     <div class="form-actions"><span>Save selected targets, sources and evidence gaps for Process 6.</span>
       <button type="button" class="button primary" id="saveSafetyShortlist">Save Process 6 shortlist</button></div>
     <details><summary>Molecular properties and model evidence</summary>
       <div class="metrics">${Object.entries(result.properties).map(([key,value]) =>
         `<div class="metric"><b>${esc(value)}</b><small>${esc(labels[key])}</small></div>`).join('')}</div>
       ${result.limitations.map(text=>`<p>${esc(text)}</p>`).join('')}
       <a href="${esc(safeURL(result.model_source))}" target="_blank" rel="noopener">Model and training documentation ↗</a>
     </details>
   </div>
 </section>`;
}
