function speciesPartsForInput(){
 const name=plantScientificName($('speciesInput')?.value||'');
 return Object.entries(system.photo_identity?.species_parts||{}).find(([species])=>species.toLowerCase()===name.toLowerCase())?.[1]||[];
}
function filterSpeciesParts(){
 const input=$('profilePlantPart');if(!input)return;
 const previous=input.value,parts=speciesPartsForInput();
 input.innerHTML='<option value="" disabled>Select supported plant part</option>'+parts.map(p=>`<option value="${esc(p)}">${esc(p)} — ${p==='leaves' && system.condition_screening?.accuracy_target_met && (system.condition_screening?.species||[]).some(name=>name.toLowerCase()===plantScientificName($('speciesInput').value).toLowerCase())?'disease screening + visual checks':'visual checks'}</option>`).join('');
 input.value=parts.includes(previous)?previous:parts.length===1?parts[0]:'';
 input.disabled=!parts.length;
 const nameHint=$('plantNameHint');if(nameHint)nameHint.textContent=(system.photo_identity?.species_count||0)+' photo-trained species; parts are filtered to actual training coverage.';
 const hint=$('speciesPartHint');if(hint)hint.textContent=parts.length?'Supported for this species: '+parts.join(', ')+'. Choose the part visible in your specimen photo.':'Identify or select a supported species to see its available plant parts.';
}
function renderPhotoFirstReview(result){
 return `<section class="notice ${result.primary_suggestion?'green':''}" aria-label="Photo-first plant identification"><div class="panel-kicker">PHOTO → PLANT → SUPPORTED PART</div><h4>${result.primary_suggestion?'Suggested plant: '+esc(result.primary_suggestion):'Confirm the plant identity'}</h4><p>${result.primary_suggestion?'Review this suggestion before saving the research case.':'Select a candidate name to review it. An uncertain image does not establish the species.'}</p>${(result.review_reasons||[]).length?'<ul>'+result.review_reasons.map(r=>'<li>'+esc(r)+'</li>').join('')+'</ul>':''}${result.evidence_review?.candidates?.length?'<details><summary>Cited scientific-name references</summary>'+result.evidence_review.candidates.map(candidate=>'<p><strong>'+esc(candidate.scientific_name)+'</strong></p>'+candidate.evidence.map(doc=>'<p><a href="'+esc(safeURL(doc.url))+'" target="_blank" rel="noopener noreferrer">'+esc(doc.title)+' ↗</a></p>').join('')).join('')+'</details>':''}</section>`;
}
function renderConditionScreening(s){
 const healthy=s.status==='healthy_appearance',suspected=s.status==='disease_suspected';
 return `<section class="notice ${healthy?'green':''}" aria-label="Plant condition screening"><div class="panel-kicker">PLANT HEALTH SCREENING</div><h4>${healthy?'Healthy-looking specimen':suspected?'Possible '+esc(s.label):'Plant condition unknown'}</h4><p>${esc(s.message)}</p>${s.score!=null?`<p>${(s.score*100).toFixed(1)}% model score · ${esc(s.species)} · ${esc(s.part)}</p>`:''}${s.predictions?.length?`<details><summary>Compared visual patterns</summary>${s.predictions.map(r=>`<p>${esc(r.label)} · ${(r.score*100).toFixed(1)}% model score</p>`).join('')}</details>`:''}${s.evaluation?`<details><summary>Evaluation and supported conditions</summary><p>${s.evaluation.test_images} grouped held-out source images; accuracy ${(s.evaluation.accuracy*100).toFixed(1)}%, macro F1 ${s.evaluation.macro_f1.toFixed(3)}. This is an internal source-data evaluation.</p><p>${esc(s.scope)}</p><a href="${esc(s.source)}" target="_blank" rel="noopener noreferrer">Training dataset ↗</a></details>`:''}<p class="subtle">A healthy-looking photo cannot establish that the whole plant is fully healthy or free of hidden disease. Disease-like patterns need expert assessment.</p></section>`;
}
