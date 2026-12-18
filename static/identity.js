function renderIdentityReview(record) {
  const result=record.prediction || record.identity_review;
  if(!result)return '';
  const review=result.evidence_review;
  if(!review)return '';
  const consistent=['consistent_suggestion','part_model_suggestion'].includes(result.identity_status);
  const partModel=result.part_model;
  const unsupported=result.identity_status==='unsupported_image_model';
  const heading=unsupported?'Reference review · no image species model':consistent?(partModel?'Part-specific suggestion · confirm the identity':'Image views agree · confirm the identity'):'Identity needs review';
  const views=result.crop_views || [];
  return `<section id="identityReviewPanel" data-plant-part="${esc(result.plant_part)}" data-species-hint="${esc(result.species_hint || '')}" class="identity-review" aria-label="Evidence-assisted identity review"><div class="notice ${consistent?'green':''}"><div class="panel-kicker">PROCESS 1 · ${unsupported?'REFERENCE RETRIEVAL':partModel?'PART-SPECIFIC SPECIES MODEL + EVIDENCE':'YOLO + SPECIES MODEL + RETRIEVED EVIDENCE'}</div><h4>${heading}</h4><p>${unsupported?esc(result.message):partModel?'A species classifier trained for this plant part ranks the photo against its supported species. The researcher confirms the identity.':'YOLO locates leaves, the species model compares views, and retrieved records provide cited context. The app does not automatically confirm a species.'}</p>${(result.review_reasons||[]).length?`<ul>${result.review_reasons.map(reason=>`<li>${esc(reason)}</li>`).join('')}</ul>`:''}</div>
  ${!unsupported && !partModel?`<details><summary>Image cross-check · ${views.length} leaf crop${views.length===1?'':'s'}</summary><p>${esc(result.localisation?.model || 'Leaf localisation unavailable')} · ${esc(result.localisation?.status || 'not run')}</p>${views.map(view=>`<p>Leaf crop ${view.region_id}: <strong>${esc(view.predictions[0]?.display_name || view.predictions[0]?.label)}</strong> · ${((view.predictions[0]?.score || 0)*100).toFixed(1)}% model score.</p>`).join('')}<p>Crop predictions are a cross-check, not independent proof. Process 2 masks and condition results are separate.</p></details>`:''}
  ${result.secondary_species_check?`<details><summary>Additional medicinal-leaf species check · ${result.secondary_species_check.part_model.labels.length} supported species</summary><p>This separately trained head is limited to ${result.secondary_species_check.part_model.labels.map(esc).join(', ')}. It cannot rule out other species.</p>${result.secondary_species_check.predictions.map(row=>`<p><strong>${esc(row.scientific_name)}</strong> · ${(row.score*100).toFixed(1)}% model score.</p>`).join('')}<p>${esc(result.secondary_species_check.identity_status.replaceAll('_',' '))} · validation temperature scaling; confirm the species independently.</p></details>`:''}
  <h4>Retrieved identity evidence</h4><p class="subtle">${esc(review.ranking_policy)}</p><div class="identity-evidence-grid">${review.candidates.map(candidate=>`<article class="identity-evidence-card"><strong>${esc(candidate.display_name)}</strong><p>${esc(candidate.summary.replace(/\s*\[identity-[a-f0-9]+\]/g,''))}</p>${candidate.evidence.map(doc=>`<p><a href="${esc(safeURL(doc.url))}" target="_blank" rel="noopener noreferrer">${esc(doc.title)} ↗</a><small class="subtle">${esc(doc.kind==='taxonomy'?'Taxonomic name record · not specimen authentication':'Curated reference image · not automatically compared')}</small></p>`).join('')}${candidate.gaps.length?`<ul class="subtle">${candidate.gaps.map(gap=>`<li>${esc(gap)}</li>`).join('')}</ul>`:''}</article>`).join('')}</div>${!review.candidates.length?'<p>Enter a scientific name to retrieve identity references for this plant part.</p>':''}<details><summary>Scope and limitations</summary><p>${esc(review.method)}. Synthesis uses retrieved fields and fixed templates; no generative language model is used.</p><ul>${review.limitations.map(note=>`<li>${esc(note)}</li>`).join('')}</ul><p>The leaf classifier covers 40 dataset labels. Other parts use only their own installed species heads. A missing part-specific head never falls back to the leaf classifier.</p></details></section>`;
}

function renderQualityIdentityStatus(record) {
  const result=record.prediction || record.identity_review;
  if(!result?.identity_status)return '';
  return `<p class="subtle">Process 1 identity review: ${esc(result.identity_status.replaceAll('_',' '))}. This quality step uses the researcher-saved identity; specimen detection does not establish a species.</p>`;
}

function renderSpeciesTrainingCoverage(part){
 const m=system.species_models?.[part];
 if(!part)return '';
 if(part==='leaves' && !m?.ready)return '<p class="subtle">Leaf recognition uses the existing 40-label dataset model. Some common-name labels still need exact scientific confirmation.</p>';
 if(!m?.ready)return '<p class="notice">No species-trained image model is installed for this plant part. You can retrieve references for a supplied scientific name; organ detection is separate.</p>';
 return `<details class="notice green"><summary>${esc(part)} species training · ${m.species_count} species · ${m.images} labelled images</summary><p>Training ${m.split_counts.train} · validation ${m.split_counts.validation} · test ${m.split_counts.test}. Held-out accuracy ${(m.test_accuracy*100).toFixed(1)}% · macro F1 ${m.test_macro_f1.toFixed(3)}. These are internal held-out results, not independent field validation.</p><p>Supported names: ${(m.supported_labels || m.labels).map(esc).join(', ')}.</p>${m.sources.map(s=>`<p><a href="${esc(safeURL(s.url))}" target="_blank" rel="noopener noreferrer">${esc(s.name)} ↗</a></p>`).join('')}<p>${esc(m.scope)}</p></details>`;
}
