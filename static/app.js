const $=id=>document.getElementById(id);
const supportedPlantParts=['leaves','root','bark','seed','flower','fruit'];
let current=null, step=1, system=null, plantCatalog=[];
const esc=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const safeURL=u=>/^https?:\/\//i.test(u||'')?u:'#';
function plantOption(value){const text=String(value||'').trim().toLowerCase();if(!text)return null;const matches=plantCatalog.filter(p=>[p.botanical_name,p.display_name,...p.common_names,...(p.training_labels||[])].filter(Boolean).some(x=>x.toLowerCase()===text));return matches.length===1?matches[0]:null;}
function plantDisplayName(name){if(!name)return '';const plant=plantOption(name);return plant?.display_name||name;}
function plantScientificName(value){const text=String(value||'').trim();const plant=plantOption(text);if(plant?.requires_scientific_confirmation)return plant.display_name;return plant?.botanical_name||text;}
function toast(message,error=false){$('toast').textContent=message;$('toast').className=error?'error':'';$('toast').style.display='block';clearTimeout(window.toastTimer);window.toastTimer=setTimeout(()=>$('toast').style.display='none',6500)}
async function api(url,options={}){const r=await fetch(url,options);if(!r.ok){const d=await r.json().catch(()=>({detail:r.statusText}));throw Error(typeof d.detail==='string'?d.detail:JSON.stringify(d.detail))}return r.json()}
async function busy(fn){document.body.classList.add('busy');try{await fn()}catch(e){toast(e.message,true)}finally{document.body.classList.remove('busy')}}
async function mutate(action,data){current=await api(`/api/cases/${current.id}/${action}`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({revision:current.revision,...data})});render();await refreshCases()}
function imageURL(name){return `/api/images/${encodeURIComponent(name)}`}
function date(x){return new Date(x).toLocaleString(undefined,{month:'short',day:'numeric',hour:'2-digit',minute:'2-digit'})}
async function refreshCases() {
 const cases = await api('/api/cases');
 const list = $('caseList');
 $('caseCount').textContent = cases.length;
 list.innerHTML = cases.map(c => {
   const title = c.profile.title || c.profile.scientific_name || 'Research case';
   return `<div class="case-list-row"><button type="button" class="case-item ${c.id === current?.id ? 'active' : ''}" data-case="${esc(c.id)}"><b>${esc(title)}</b><small>${esc(c.stage)} · revision ${c.revision} · ${date(c.updated_at)}</small></button><div class="case-actions"><button type="button" class="case-action" data-rename-case="${esc(c.id)}" aria-label="Rename ${esc(title)}">Rename</button><button type="button" class="case-action case-delete" data-delete-case="${esc(c.id)}" aria-label="Delete ${esc(title)}">Delete</button></div></div>`;
 }).join('');
 list.querySelectorAll('[data-case]').forEach(button => {
   button.onclick = () => busy(async () => {
     if(pendingFormulation())return;
     current = await api('/api/cases/' + button.dataset.case);
     step = Math.min(10, Number(current.stage.slice(1)) || 1);
     render();
     await refreshCases();
   });
 });
 list.querySelectorAll('[data-rename-case]').forEach(button => {
   button.onclick = () => openRenameDialog(cases.find(c => c.id === button.dataset.renameCase));
 });
 list.querySelectorAll('[data-delete-case]').forEach(button => {
   button.onclick = () => {
     const target = cases.find(c => c.id === button.dataset.deleteCase);
     const dialog = $('deleteCaseDialog');
     $('deleteCaseName').textContent = target.profile.title || target.profile.scientific_name || 'Research case';
     $('deleteCaseForm').onsubmit = event => {
       event.preventDefault();
       dialog.close();
       busy(async () => {
         const result = await api(`/api/cases/${encodeURIComponent(target.id)}?revision=${target.revision}`, {method:'DELETE'});
         if (current?.id === target.id) {
           current = null;
           step = 1;
           render();
         }
         await refreshCases();
         toast(result.image_cleanup_pending ? 'Case deleted. Some image files could not be removed.' : 'Case deleted.');
       });
     };
     dialog.showModal();
   };
 });
}
function openRenameDialog(target) {
 const dialog = $('renameCaseDialog');
 const form = $('renameCaseForm');
 const input = $('renameCaseInput');
 const error = $('renameCaseError');
 const submit = $('saveCaseName');
 const cancel = $('cancelCaseRename');
 input.value = target.profile.title || target.profile.scientific_name || '';
 error.textContent = '';
 form.onsubmit = async event => {
   event.preventDefault();
   const title = input.value.trim();
   if (!title) {
     error.textContent = 'Enter a case title.';
     input.focus();
     return;
   }
   error.textContent = '';
   submit.disabled = cancel.disabled = true;
   try {
     const renamed = await api(`/api/cases/${encodeURIComponent(target.id)}`, {
       method: 'PATCH', headers: {'Content-Type':'application/json'},
       body: JSON.stringify({title, revision:target.revision}),
     });
     if (current?.id === target.id) {
       current = renamed;
       renderCaseHeader();
       summary();
     }
     dialog.close();
     await refreshCases();
     toast('Case renamed.');
   } catch (failure) {
     if (dialog.open) error.textContent = failure.message;
     else toast(failure.message, true);
   } finally {
     submit.disabled = cancel.disabled = false;
   }
 };
 dialog.oncancel = event => { if (submit.disabled) event.preventDefault(); };
 dialog.showModal();
 input.select();
}

async function newCase(title){const data=new FormData();data.set('title',title);current=await api('/api/cases',{method:'POST',body:data});step=1;render();await refreshCases()}
function bind(id,fn){const e=$(id);if(e)e.onclick=()=>busy(fn)}
function summary(){if(!current){$('caseSummary').innerHTML='<p class="subtle">Every result belongs to a saved research case. Create one to connect your inputs, evidence and decisions.</p>';$('uncertainty').innerHTML='<p class="subtle">Missing data and unresolved questions will appear here.</p>';$('timeline').innerHTML='<p class="subtle">Your research trail starts with C0.</p>';return}
 const p=current.profile;$('caseSummary').innerHTML=[['Case',current.id.slice(0,8).toUpperCase()],['Stage',current.stage],['Plant',p.display_label||plantDisplayName(p.scientific_name)||p.plant_label||'Not supplied'],['Species',p.species_confirmed===false?'Unconfirmed':plantDisplayName(p.scientific_name)||'Not confirmed'],['Plant part',p.plant_part||'Not supplied'],['Target disease',p.target_disease||'Not supplied'],['Researcher',p.researcher||'Not supplied']].map(([a,b])=>`<div class="summary-row"><span>${a}</span><b>${esc(b)}</b></div>`).join('');
 let flags=[];if(p.species_confirmed===false)flags.push('Training label saved. Exact species remains unconfirmed; image-quality testing is available and compound discovery is held.');if(!p.confirmed)flags.push('Plant identity needs researcher confirmation.');if(current.prediction?.plant_part==='leaves')flags.push('Verify tentative leaf matches against the specimen or a reliable source.');if(needsPartQualityUpdate(current.quality,p.plant_part))flags.push('Rerun Process 2 for the selected plant part.');else if(current.quality)flags.push(...current.quality.flags.map(f=>f.message));if(current.discovery){flags.push('Compounds are literature reported, not measured in this specimen.');flags.push(...current.discovery.evidence_gaps)}if(current.production || Object.keys(current.production_searches||{}).length)flags.push('Production scenarios use assumed pathway capacities. Experimental validation is needed before recommendations.');
 if(current.molecular_prediction)flags.push('Predicted target activity requires experimental confirmation and separate evidence for the selected indication.');
 if(Object.keys(current.admet_runs||{}).length)flags.push('ADMET predictions are model signals. Safety requires laboratory and clinical evidence.');
 if(current.nonclinical)flags.push('C8–C10 scenarios are hypothetical. No experimental or clinical evidence is generated.');
 if(current.readiness)flags.push(current.readiness.status+' · '+current.readiness.gaps.length+' gaps · '+current.readiness.alerts.length+' alerts');
 $('uncertainty').innerHTML=flags.map(f=>`<div class="flag">${esc(f)}</div>`).join('')+(current.reviews||[]).slice(-3).map(r=>`<div class="review-note"><b>${esc(r.reviewer)} · ${esc(r.role)}</b><span class="pill amber">${esc(r.outcome.replaceAll('_',' '))}</span><p>${esc(r.note)}</p>${r.source_url?`<a href="${esc(safeURL(r.source_url))}" target="_blank" rel="noopener">Review evidence ↗</a>`:''}</div>`).join('');
 $('timeline').innerHTML=[...current.events].reverse().slice(0,7).map(e=>`<div class="timeline-item">${esc(e.action)}<small>${date(e.at)}${e.revision!=null?' · revision '+e.revision:''}</small></div>`).join('');}
function renderCaseHeader(){const p=current?.profile||{};$('caseCrumb').textContent=p.title||'Overview';$('revisionStat').textContent=current?.stage||'C0';$('revisionLabel').textContent=current?'Revision '+current.revision+' · saved locally':'Versioned case record';$('savedStatus').textContent=current?'Saved '+date(current.updated_at):'Create a case to begin';$('exportButton').disabled=!current;$('reviewButton').disabled=!current;$('llmDraftAction').hidden=!current||current.stage==='C0';}
function render(){const p=current?.profile||{};renderCaseHeader();
 const completed=[false,p.confirmed,current?.quality,current?.discovery,
   current?.production||Object.keys(current?.production_searches||{}).length,
   current?.molecular_prediction,current?.combination,current?.batch,current?.nonclinical,current?.trial,current?.readiness];
 document.querySelectorAll('[data-step]').forEach(button=>{
   const n=Number(button.dataset.step);
   button.classList.toggle('active',n===step);
   if(n===step)button.setAttribute('aria-current','step');
   else button.removeAttribute('aria-current');
   const badge=$('step'+n+'State');
   badge.classList.toggle('done',Boolean(completed[n]));
   badge.title=completed[n]?'Saved':n===6&&Object.keys(current?.admet_runs||{}).length?'Save a combination to continue':'Pending';
 });
 summary();
 if(!current){$('processPanel').innerHTML=`<div class="empty"><span class="empty-symbol">✳</span><div class="eyebrow">TURN AN IDEA INTO A RESEARCH CASE</div><h2>Give your discovery a starting point.</h2><p>Create a case, add a medicinal plant and follow the evidence through identity, visual quality and chemical exploration.</p><button class="button primary" id="welcomeNew">＋ Create your first case</button><p><button class="button outline" id="exampleCase">Explore a sourced Tulsi example →</button></p></div>`;bind('welcomeNew',async()=>$('newDialog').showModal());bind('exampleCase',example);return}
 if(step!==1 && p.plant_part && !supportedPlantParts.includes(p.plant_part)){$('processPanel').innerHTML='<div class="notice"><h3>Select a supported plant part</h3><p>This saved case uses a removed option. Update its plant part in Process 1 to continue. Previous results remain available in the case export.</p><button class="button primary" id="chooseSupportedPart">Edit Process 1 →</button></div>';bind('chooseSupportedPart',async()=>{step=1;render()});return;}
 const missing=completed.findIndex((done,n)=>n>0&&n<step&&!done);
 if(missing>0){
   const instructions=['','Confirm the plant and plant part.','Run the specimen quality check.',
     'Retrieve the plant compounds.','Run a production scenario or search.',
     'Predict molecular targets and shortlist compounds.',
     'Screen at least two shortlisted compounds and save the combination.',
     'Save a formulation.','Save the nonclinical simulation.','Save a trial scenario.'];
   $('processPanel').innerHTML=`<section class="notice"><h3>Step ${step} needs Step ${missing}</h3>
     <p>${instructions[missing]}</p><button class="button primary" id="resumeProcess">Go to Step ${missing} →</button></section>`;
   bind('resumeProcess',async()=>{step=missing;render()});
   return;
 }
 if(step===1)renderProfile();else if(step===2)renderQuality();else if(step===3)renderDiscovery();else if(step===4)renderProduction();else if(step===5)renderMolecular();else if(step===6)renderSafety();else if(step===7)renderBatch();else renderStudy();}
function renderProfile(){const saved=current.profile;const p=current.prediction?.photo_first && !saved.confirmed?{...saved,scientific_name:current.prediction.primary_suggestion||'',display_label:current.prediction.primary_suggestion||'',plant_part:''}:saved;const retired=!!p.plant_part && !supportedPlantParts.includes(p.plant_part);$('processPanel').innerHTML=`<div class="profile-workspace"><div class="section-top"><div><div class="panel-kicker">PROCESS 01 · C0 → C1</div><h3>Plant &amp; disease profile</h3><p class="subtle">Confirm the species, plant part and research context. Process 2 checks specimen quality.</p></div><span class="pill">${p.confirmed?(p.species_confirmed===false?'LABEL SAVED':'CONFIRMED'):'DRAFT'}</span></div>
 <div class="profile-photo">${p.image?`<div class="specimen"><img src="${imageURL(p.image)}" alt="Uploaded specimen"><div><b>Specimen photo</b><p class="subtle">Replacing the image resets identity confirmation and later results.</p><button type="button" class="button outline" id="predictButton">Review plant identity →</button></div></div>`:''}
 <div class="upload-box"><span>↥</span><label>${p.image?'Replace specimen image':'Add a specimen image'}<input type="file" id="imageInput" accept="image/jpeg,image/png,image/webp"></label></div></div>
 ${!system?.model?.ready?'<div class="notice">The image classifier is not available yet. You can record a researcher-confirmed species while it is being prepared.</div>':''}
 ${!retired && current.prediction?.predictions?.length?`<div class="predictions" id="profilePredictions"><b class="subtle">${current.prediction.photo_first?'Plant suggestions from your photo':current.prediction.part_model?esc(current.prediction.plant_part)+' species-model suggestions':'Whole-photo species suggestions'}</b><p class="subtle">Model scores · ${esc(current.prediction.image_scope || 'Whole photograph')}</p>${current.prediction.predictions.map((r,i)=>`<div class="prediction-row"><small>${String(i+1).padStart(2,"0")}</small><button type="button" data-prediction="${i}">${esc(r.display_name || plantDisplayName(r.scientific_name))}</button><meter aria-label="Model score" min="0" max="1" value="${Number(r.score)}"></meter><span>${(r.score * 100).toFixed(1)}%</span></div>`).join('')}<p class="subtle">${current.prediction.photo_first?'Choose a plant name to see only its supported parts. Scores require researcher review.':current.prediction.part_model?'This model only ranks its listed training species. Other species can still receive incorrect scores; review the sources before confirming.':'The leaf model ranks 40 dataset labels and can mislabel species outside that list. Verify the scientific name against the source.'}</p></div>`:''}
 <div id="speciesTrainingCoverage"></div>
 ${retired?'<p class="notice">This case uses a removed plant part. Select one of the six supported parts below and save the profile.</p>':current.prediction?.photo_first?renderPhotoFirstReview(current.prediction):renderIdentityReview(current)}
 <form id="profileForm"><h4>Plant identity</h4><div class="field-grid"><label>Plant name (scientific + common)<input name="scientific_name" id="speciesInput" list="plantNames" value="${esc(p.display_label||plantDisplayName(p.scientific_name)||p.plant_label)}" placeholder="e.g. Ocimum tenuiflorum (Holy Basil)" required><datalist id="plantNames">${plantCatalog.filter(p=>p.photo_identification_trained).map(p=>`<option value="${esc(p.display_name)}">${esc(p.photo_identification_trained?'Photo-trained: '+p.supported_parts.join(', '):p.species_training_parts?.length?'Species trained: '+p.species_training_parts.join(', '):p.training_labels?.length?'Leaf trained: '+p.training_labels.join(', '):'Reference profile only')} · ${esc(p.common_names.join(', '))}</option>`).join('')}</datalist><span id="plantNameHint" class="subtle">${system.photo_identity?.species_count||0} distinct photo-trained species. Choose a species to see its supported parts.</span></label><label>Plant part<select name="plant_part" id="profilePlantPart" required><option value="" disabled ${supportedPlantParts.includes(p.plant_part)?'':'selected'}>Select plant part</option>${supportedPlantParts.map(x=>`<option ${p.plant_part===x?'selected':''}>${x}</option>`).join('')}</select><span id="speciesPartHint" class="subtle"></span></label></div><h4>Research context</h4><div class="field-grid"><label>Target human disease / research indication<input name="target_disease" value="${esc(p.target_disease||'')}" placeholder="e.g. Type 2 diabetes — exploratory research" required></label><label>Confirming researcher<input name="researcher" value="${esc(p.researcher||'')}" placeholder="Your name" required minlength="2"></label><details class="span2 profile-notes" ${p.collection_notes?"open":""}><summary>Collection &amp; environmental notes <small>Optional</small></summary><label><span hidden>Collection and environmental notes</span><textarea aria-label="Collection and environmental notes" name="collection_notes" rows="3" placeholder="Location, date, growing conditions, specimen limitations…">${esc(p.collection_notes||'')}</textarea></label></details></div><div class="form-actions"><span>Save the plant profile as C1</span><button class="button primary">Save profile & continue →</button></div></form></div>`;
 $('imageInput').onchange=()=>busy(async()=>{
   const file=$('imageInput').files[0];if(!file)return;
   const data=new FormData();data.set('file',file);data.set('revision',current.revision);
   current=await api(`/api/cases/${current.id}/image`,{method:'POST',body:data});render();
   current=await api(`/api/cases/${current.id}/identify`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({revision:current.revision,photo_first:true})});
   render();await refreshCases();toast('Photo analysed. Review the plant and choose a supported part.');
 });
 bind('predictButton',async()=>{
   const draft=new FormData($('profileForm'));
   current=await api(`/api/cases/${current.id}/identify`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({revision:current.revision,photo_first:true})});
   render();for(const name of ['target_disease','researcher','collection_notes'])$('profileForm').elements.namedItem(name).value=draft.get(name)||'';
   await refreshCases();toast('Review the species suggestions, then choose a supported plant part.');
 });
 $('speciesInput').addEventListener('input',()=>{filterSpeciesParts();const option=plantOption($('speciesInput').value);$('plantNameHint').textContent=option?.photo_identification_trained?'Photo-trained species. Supported parts: '+option.supported_parts.join(', '):option?.requires_scientific_confirmation?'You can save this label and test image quality. An exact scientific species will be needed for compound discovery.':option?.training_labels?.length?'Model training label: '+option.training_labels.join(', '):'Reference or manually entered plant; it may not be a trained image class.'});
 document.querySelectorAll('[data-prediction]').forEach(b=>b.onclick=()=>{$('speciesInput').value=current.prediction.predictions[+b.dataset.prediction].display_name||plantDisplayName(current.prediction.predictions[+b.dataset.prediction].scientific_name);$('speciesInput').dispatchEvent(new Event('input'))});
 filterSpeciesParts();
 setupProfileVisibility();
 $('profileForm').onsubmit=e=>{e.preventDefault();if(!speciesPartsForInput().includes($('profilePlantPart').value)){toast('Choose a supported species and one of its available visible parts.',true);return;}busy(async()=>{const values=Object.fromEntries(new FormData(e.target));values.scientific_name=plantScientificName(values.scientific_name);await mutate('profile',values);step=2;render();toast('C1 saved. Continue with specimen quality.')})};}
function setupProfileVisibility() {
 const form = $('profileForm');
 const part = $('profilePlantPart');
 function updateVisibility() {
   const selectedPart = part.value;
   const coverage=$('speciesTrainingCoverage');if(coverage)coverage.innerHTML=current.prediction?.photo_first?'':renderSpeciesTrainingCoverage(selectedPart);
   const predict = $('predictButton');
   if (predict) {
     predict.textContent = 'Identify plant from photo →';
   }
   const identityPanel=$('identityReviewPanel');
   if(identityPanel)identityPanel.hidden=!current.prediction?.photo_first && identityPanel.dataset.plantPart!==selectedPart || (!!identityPanel.dataset.speciesHint && plantScientificName($('speciesInput').value)!==identityPanel.dataset.speciesHint);
   const predictions = $('profilePredictions');
   if (predictions) predictions.hidden = !current.prediction?.photo_first && selectedPart !== current.prediction?.plant_part;
 }
 part.addEventListener('change', updateVisibility);
 form.elements.scientific_name.addEventListener('input', updateVisibility);
 updateVisibility();
}

function isLeafPart(part) {
 return !part || ['leaf', 'leaves'].includes(part.trim().toLowerCase());
}

function needsPartQualityUpdate(result, part) {
 return Boolean(result && (!isLeafPart(part) && (!result.plant_part || (result.specimen_region && result.specimen_region.confirmed !== true)) || (result.plant_part && result.plant_part !== part)));
}

function bindLeafOutline(saved) {
 const editor = $('leafOutlineEditor');
 if (!editor) return () => null;
 const points = (saved || []).slice();
 const polygon = $('leafOutlinePolygon');
 function update() {
   polygon.setAttribute('points', points.map(([x,y]) => `${x * 100},${y * 100}`).join(' '));
   $('leafOutlinePoints').innerHTML = points.map(([x,y]) => `<circle cx="${x * 100}" cy="${y * 100}" r="0.6" fill="white" stroke="#163f33" stroke-width="0.25"/>`).join('');
   $('leafOutlineStatus').textContent = points.length >= 3 ? 'Outline ready to analyse.' : points.length ? `${points.length} points marked. Add at least 3.` : 'Automatic detection selected.';
   $('leafOutlineUndo').disabled = $('leafOutlineClear').disabled = !points.length;
 }
 editor.onclick = event => {
   if (points.length >= 80) return;
   const rect = editor.getBoundingClientRect();
   points.push([(event.clientX - rect.left) / rect.width, (event.clientY - rect.top) / rect.height]
     .map(value => Math.max(0, Math.min(1, value))));
   update();
 };
 $('leafOutlineUndo').onclick = () => { points.pop(); update(); };
 $('leafOutlineClear').onclick = () => { points.length = 0; update(); };
 update();
 return () => {
   if (points.length && points.length < 3) throw Error('Mark at least three points around the specimen, or clear the outline.');
   return points.length ? points : null;
 };
}

function renderQuality() {
 const p = current.profile;
 if(!p.confirmed || !p.image){
   $('processPanel').innerHTML='<div class="panel-kicker">PROCESS 02 · C1 → C2</div><h3>Plant health &amp; quality</h3><p>Complete Process 1 first: attach a specimen photo and save the plant identity and research context.</p><button class="button primary" id="qualityReturnToProfile">Complete plant profile →</button>';
   bind('qualityReturnToProfile',async()=>{step=1;render();});return;
 }
 const previous = current.quality;
 const needsRerun = needsPartQualityUpdate(previous, p.plant_part);
 const q = needsRerun ? null : previous;
 const leaf = isLeafPart(p.plant_part);
 let content;
 if (q) {
   const m = q.metrics;
   const flags = q.flags || [];
   const uncertainLeafArea = leaf && flags.some(flag => ['segmentation', 'framing'].includes(flag.code));
   const percent = value => value == null ? '—' : value + '%';
   const dimensions = `${m.image_width} × ${m.image_height} px`;
   const leafAreaLabel = q.outline ? 'Outlined leaf area (% of photo)' : 'Detected leaf area (% of photo)';
   const colourLabel = q.outline ? 'Yellow or brown (% of outlined area)' : 'Yellow or brown (% of detected leaf)';
   const metrics = leaf
     ? [[dimensions, 'Photo dimensions'], [percent(m.foreground_percent), uncertainLeafArea ? 'Detected area (% of photo, uncertain)' : leafAreaLabel], [uncertainLeafArea ? 'Unavailable' : percent(m.yellow_brown_percent), colourLabel]]
     : [[dimensions, 'Photo dimensions'], [percent(m.foreground_percent), 'Selected specimen (% of photo)'], [percent(m.region_dark_percent), 'Very dark pixels in specimen']];
   content = `<h4 class="quality-title">Photo comparison &amp; measurements</h4><div class="image-pair"><figure><img src="${imageURL(p.image)}" alt="Original specimen"><figcaption>Original specimen</figcaption></figure>${q.overlay ? `<figure><img src="${imageURL(q.overlay)}" alt="Detected area overlay"><figcaption>${uncertainLeafArea ? 'Review the detected area. The overlay may include surrounding objects or miss part of the leaf.' : leaf ? 'Green marks the selected leaf. Amber marks detected yellow or brown areas.' : 'Green marks the selected specimen region. Check its boundary against the original.'}</figcaption></figure>` : ''}</div>
   <div class="metrics">${metrics.map(([value, label]) => `<div class="metric"><b>${esc(value)}</b><small>${label}</small></div>`).join('')}</div>
   ${q.leaf_region || q.specimen_region?yoloQualitySummary(q):''}${!q.condition_screening && q.visual_pattern?renderVisualPattern(q.visual_pattern):''}${q.vision_note?`<p class="notice">${esc(q.vision_note)}</p>`:''}
   `;
 } else if (needsRerun) {
   content = `<div class="notice">The saved analysis does not have a confirmed mask for this plant part. Select Rerun analysis to check the ${esc(p.plant_part)} photo.</div>`;
 } else {
   content = `<div class="quality-tip"><b>Photo checklist</b><p>${leaf ? 'Check whether the leaf is visible and framed clearly, and review any highlighted yellow or brown areas.' : 'Locate or outline the specimen, check its visibility and complete the part-specific condition review.'}</p></div>`;
 }
 $('processPanel').innerHTML = `<div class="quality-workspace"><div class="section-top"><div><div class="panel-kicker">PROCESS 02 · C1 → C2</div><h3>Plant health &amp; quality</h3><p class="subtle">Locate the specimen, check the photo and record visible concerns.</p></div><span class="pill ${needsRerun || q?.flags.length ? 'amber' : ''}">${needsRerun ? 'RERUN NEEDED' : q ? 'ANALYSED' : 'PENDING'}</span></div>
 <div class="quality-identity"><div><strong>${esc(p.display_label || plantDisplayName(p.scientific_name) || p.plant_label || 'Complete Process 1 first')} · ${esc(p.plant_part || 'specimen')}</strong><small>Identity saved in Process 1</small>${renderQualityIdentityStatus(current)}</div><button type="button" class="button outline" id="editIdentityFromQuality">Edit identity →</button></div>
 ${p.image?'<div id="visionWorkspace"></div>':''}
 ${content}${p.image && p.confirmed ? `<details class="quality-outline"><summary>Outline the target specimen${q?.outline ? ' · saved outline' : ''}</summary>
 <p>Click around the edge of the target specimen in order, then choose ${previous ? 'Rerun analysis' : 'Analyse specimen'}. The last point connects to the first.</p>
 <div class="leaf-outline-editor" id="leafOutlineEditor"><img src="${imageURL(p.image)}" alt="Specimen photo for tracing the target specimen" draggable="false"><svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true"><polygon id="leafOutlinePolygon" vector-effect="non-scaling-stroke"/><g id="leafOutlinePoints"></g></svg></div>
 <div class="leaf-outline-controls"><button type="button" class="button outline" id="leafOutlineUndo">Undo point</button><button type="button" class="button outline" id="leafOutlineClear">Clear outline</button><span id="leafOutlineStatus" aria-live="polite"></span></div></details>` : ''}
 <div class="quality-checks">${specimenReviewForm(p.plant_part,q)}</div><div class="form-actions"><span>Images do not reveal chemical purity.</span><button class="button primary" id="analyseButton" ${!p.confirmed || !p.image ? 'disabled' : ''}>${previous ? 'Rerun analysis' : 'Analyse specimen'} →</button></div>
 ${q ? '<button class="button outline full" id="nextDiscovery" style="margin-top:15px">Continue to phytochemical discovery →</button>' : ''}
 ${!p.confirmed || !p.image ? '<p class="subtle">Upload an image and confirm the plant in Process 1 to continue.</p>' : ''}</div>`;
 bind('editIdentityFromQuality',async()=>{step=1;render();});
 bindYoloWorkspace();
 const getOutline = bindLeafOutline(q?.outline);
 bind('analyseButton', async () => { await mutate('quality', {outline:getOutline(),observations:readSpecimenObservations()}); toast('Photo suitability assessment saved to C2.'); });
 bind('nextDiscovery', async () => { step = 3; render(); });
}
let discoveryPage=1, discoveryQuery='', discoveryView=null, discoveryCaseId=null;
let compoundSort='', compareKeys=new Set();
const compoundKey=c=>c.inchikey||c.smiles||c.name;
function renderDiscovery(){
 const d=current.discovery,p=current.profile,f=d?.filters||{},coverage=d?.coverage,db=coverage?.database||system?.compound_database;
 if (needsPartQualityUpdate(current.quality, p.plant_part)) {
   $('processPanel').innerHTML = '<h3>Update specimen photo checks</h3><p>Rerun Process 2 for the selected plant part before continuing.</p><button class="button primary" id="updatePartQuality">Return to Process 2 →</button>';
   bind('updatePartQuality', async () => { step = 2; render(); });
   return;
 }
 if(p.species_confirmed===false){$('processPanel').innerHTML=`<div class="panel-kicker">PROCESS 03 · SPECIES CONFIRMATION NEEDED</div><h3>Choose an exact species for compound discovery</h3><p class="subtle">Your ${esc(p.display_label||p.plant_label||'plant')} case is saved. You can test image identification and visual quality with this label.</p><div class="notice">This training label does not identify one exact species. Compound discovery is paused so records from different plants are not mixed. Return to Process 1 and enter a confirmed scientific species when available.</div><button class="button primary" id="resolveSpecies">Return to plant profile →</button>`;bind('resolveSpecies',async()=>{step=1;render()});return;}
 if (discoveryCaseId !== current.id) {
   discoveryCaseId = current.id; compoundSort=''; compareKeys.clear();
   discoveryPage = 1;
   discoveryQuery = '';
   discoveryView = null;
 }
 const view = discoveryView === 'selected' && !f.applied
   ? 'all'
   : discoveryView ?? (f.applied ? 'selected' : 'all');
 let rows=d?.compounds||[];
 if(discoveryQuery.trim()){const q=discoveryQuery.trim().toLowerCase();rows=rows.filter(c=>[c.name,c.smiles,c.inchikey,c.descriptors?.formula,...(c.alternative_names||[])].join(' ').toLowerCase().includes(q))}
 if(view==='selected')rows=rows.filter(c=>c.selected);
 if(view==='part')rows=rows.filter(c=>c.part_status==='reported_for_selected_part');
 const all=d?.compounds||[];
 const visibleGaps=(d?.evidence_gaps||[]).filter(g=>g!=='Some database occurrences are reported for the species without a plant part. They are not verified for the selected part or specimen.');
 const partCount=all.filter(c=>c.part_status==='reported_for_selected_part').length;
 const partShare=all.length?100*partCount/all.length:0;
 const sorts={'':'Original order',name:'Name A–Z',mw:'MW · lowest first',logp:'LogP · lowest first',qed:'QED · highest first'};
 if(compoundSort)rows=[...rows].sort((a,b)=>{
   if(compoundSort==='name')return a.name.localeCompare(b.name);
   const x=a.descriptors[compoundSort],y=b.descriptors[compoundSort];
   if(x==null||y==null)return Number(x==null)-Number(y==null);
   return (x-y)*(compoundSort==='qed'?-1:1);
 });
 const pages=Math.max(1,Math.ceil(rows.length/24));discoveryPage=Math.min(discoveryPage,pages);
 const shown=rows.slice((discoveryPage-1)*24,discoveryPage*24);
 $('processPanel').innerHTML=`<div class="discovery-workspace"><div class="section-top"><div><div class="panel-kicker">PROCESS 03 · C2 → C3</div><h3>Phytochemical discovery</h3><p class="subtle">${esc(plantDisplayName(p.scientific_name)||'Unconfirmed species')} · ${esc(p.plant_part||'not supplied')}</p></div><span class="pill">${d?d.compounds.length+' STRUCTURES':'PENDING'}</span></div>
 <p class="subtle">Search all matching records. Reported compounds have not been measured in this specimen by BIO-GEN.</p>
 <details class="source-info" ${!db?.ready?'open':''}><summary>Database coverage${coverage?.fallback?' · COCONUT'+(coverage.fallback.complete?'':' · Partial coverage'):''}</summary>
 <p class="subtle">${db?.ready?esc(db.release)+' · '+Number(db.occurrences).toLocaleString()+' referenced occurrences across '+Number(db.organism_labels).toLocaleString()+' organism labels.':'Compound database unavailable. Local references alone cannot provide broad coverage.'}</p>

 ${coverage?.fallback?`<div class="notice green">Additional source: COCONUT · ${coverage.fallback.verified_taxon_records||0} exact-species records · ${coverage.fallback.complete?'source query complete':'partial source coverage'}${coverage.fallback.cache_used?' · cached':''}. Retrieved ${esc(coverage.fallback.retrieved_at||'not available')}.</div>`:''}
 ${coverage?.fallback&&!coverage.fallback.complete?`<details class="notice"><summary>Why is source coverage partial?</summary><p>The source advertised ${coverage.fallback.records_reported??'an unknown number of'} search hits. BIO-GEN recovered ${coverage.fallback.unique_candidates_retrieved??'an unknown number of'} unique candidates and verified ${coverage.fallback.verified_taxon_records??0} for this exact plant. Other candidate records can refer to similar plant names. ${coverage.fallback.unreconciled_search_hits!=null?coverage.fallback.unreconciled_search_hits+' source hits remain unreconciled.':''} Your verified results remain available; this is not an input error.</p></details>`:''}
 </details>${d&&!coverage?'<div class="notice">These are older demonstration results. Choose “Retrieve all documented compounds” to replace the five-record lookup for this case.</div>':''}
 <form id="filterForm"><h4 class="discovery-heading">Search options</h4>
 ${coverage?.fallback?'<label class="check-label"><input type="checkbox" name="refresh_external"> Refresh external source (requires internet)</label>':''}
 <label class="check-label"><input type="checkbox" name="include_part_unverified" ${coverage?.include_part_unverified!==false?'checked':''}> Include species records whose plant part is unverified</label>
 <p class="subtle">Records without evidence for this part are marked “Part unverified”.</p>
 <label class="check-label"><input type="checkbox" name="apply_property_filters" aria-controls="propertyLimits" aria-describedby="propertyFilterHelp" ${f.applied?'checked':''}> Apply optional molecular-property filters</label>
 <div id="propertyLimits" hidden><p class="subtle" id="propertyFilterHelp">Set the limits and apply them to show matching compounds.</p>
 <div class="filters"><label>Maximum MW<input type="number" name="max_mw" value="${f.max_mw??750}" min="50" max="3000" step="any" required></label><label>Maximum LogP<input type="number" name="max_logp" value="${f.max_logp??7}" min="-10" max="20" step="any" required></label><label>Minimum QED<input type="number" name="min_qed" value="${f.min_qed??0}" min="0" max="1" step="any" required></label></div>
 </div>
 ${current.production||Object.keys(current.production_runs||{}).length?'<p class="subtle">Rerunning compound discovery resets the current production results.</p>':''}
 <button type="submit" class="button primary full" id="retrieveCompounds" ${!current.quality?'disabled':''}></button></form>
 ${d?.recommendations_held?'<div class="notice">Recommendations held: a critical specimen-image issue remains. Database chemistry can still be explored.</div>':''}
 ${d?`<h4 class="discovery-heading">Compound library</h4><div class="metrics"><div class="metric"><b>${d.compounds.length}</b><small>Valid unique structures</small></div><div class="metric"><b>${d.part_supported_structures??'—'}</b><small>Selected-part support</small></div><div class="metric"><b>${d.invalid.length}</b><small>Unanalysed records retained</small></div>
 <div class="part-share"><span>Selected-part evidence · ${partCount} of ${all.length} structures</span><div><i style="width:${partShare}%"></i></div></div></div>
 <details class="source-info"><summary>Retrieval details · ${f.applied?d.compounds.filter(c=>c.selected).length+" meet filters":"Filters off"}</summary><p class="subtle">${Number(d.raw_records_retrieved??d.compounds.length).toLocaleString()} source structure records retrieved · ${d.duplicates.length} duplicate structures merged with their references. ${f.applied?d.compounds.filter(c=>c.selected).length+' meet optional filters.':'Property filters are off; all retrieved structures remain eligible for exploration.'} ${coverage?.matched_database_names?.length?'Database names matched: '+esc(coverage.matched_database_names.join('; '))+'.':''}</p>
 </details>
 ${visibleGaps.length?`<div class="notice">${visibleGaps.map(g=>`<p>${esc(g)}</p>`).join('')}</div>`:''}
 <div class="browse-controls"><label>Search these results<input id="compoundSearch" value="${esc(discoveryQuery)}" placeholder="Name, formula, SMILES or InChIKey"></label><label>Show<select id="compoundView"><option value="all" ${view==='all'?'selected':''}>All compounds</option>${f.applied?`<option value="selected" ${view==='selected'?'selected':''}>Meet property filters</option>`:''}<option value="part" ${view==='part'?'selected':''}>Selected-part evidence</option></select></label><label>Sort by<select id="compoundSort">${Object.entries(sorts).map(([key,label])=>`<option value="${key}" ${key===compoundSort?'selected':''}>${label}</option>`).join('')}</select></label></div>
 <section class="compare-zone"><div><strong id="compareCount" aria-live="polite"></strong><button class="button outline" id="clearCompare" type="button">Clear</button></div><div id="compareTable"></div></section>
 <div class="pagination"><span>${rows.length?'Showing '+((discoveryPage-1)*24+1)+'–'+Math.min(discoveryPage*24,rows.length)+' of '+rows.length:(view==='selected'&&!discoveryQuery.trim()?'No compounds meet these limits. Adjust the limits or choose All compounds.':'No compounds match this view')}</span><button class="button outline" aria-label="Previous page" id="prevCompounds" ${discoveryPage<=1?'disabled':''}>←</button><span>Page ${discoveryPage} / ${pages}</span><button class="button outline" aria-label="Next page" id="nextCompounds" ${discoveryPage>=pages?'disabled':''}>→</button></div>
 <div class="compound-grid">${shown.map((c,index)=>`<article class="compound"><div class="compound-heading"><details class="compound-name"><summary aria-label="Show full compound name: ${esc(c.name)}"><span>${esc(c.name)}</span></summary><div>${esc(c.name)}</div></details><span class="pill ${!c.selected?'amber':''}">${f.applied?(c.selected?'MEETS FILTERS':'FILTERED'):'DOCUMENTED'}</span></div><div class="compound-buttons"><button type="button" class="show-model" data-model="${all.indexOf(c)}">View 3D</button><button class="compare-toggle" data-compare="${index}" type="button" aria-label="Compare ${esc(c.name)}"></button></div>${c.svg}
 <span class="pill ${c.part_status!=='reported_for_selected_part'?'amber':''}">${c.part_status==='reported_for_selected_part'?'SELECTED-PART EVIDENCE':'PART UNVERIFIED'}</span>
 <div class="chemical-data"><span>MW <b>${c.descriptors.mw}</b></span><span>LogP <b>${c.descriptors.logp}</b></span><span>QED <b>${c.descriptors.qed}</b></span><span>TPSA <b>${c.descriptors.tpsa}</b></span></div><div class="chemical-data"><span>${esc(c.descriptors.formula)}</span><span>HBD ${c.descriptors.hbd}</span><span>HBA ${c.descriptors.hba}</span></div>
 <details><summary>SMILES structure</summary><code>${esc(c.smiles)}</code></details><a href="${esc(safeURL(c.structure_source))}" target="_blank" rel="noopener">Structure source ↗</a>
 <details class="compound-evidence"><summary>Evidence (${(c.references||[]).length||1})</summary>${(c.references?.length?c.references:[{source_url:c.source_url,source:'Reference'}]).map(r=>`<p><a href="${esc(safeURL(r.source_url))}" target="_blank" rel="noopener">${esc(r.source)} · ${esc(r.reported_species||p.scientific_name)} ↗</a><br><small>${r.plant_part?esc(r.plant_part):'Plant part unverified'}</small></p>`).join('')}
 <p class="subtle">${esc(c.evidence_note||'')}${c.exclusion_reasons.length?' '+esc(c.exclusion_reasons.join('; ')):''}</p></details></article>`).join('')}</div>
 ${d.invalid.length?`<details class="notice"><summary>View ${d.invalid.length} records that could not be analysed</summary>${d.invalid.map(r=>`<p><b>${esc(r.name)}</b> · ${esc(r.reason)} · <a href="${esc(safeURL(r.source_url))}" target="_blank" rel="noopener">Source ↗</a></p>`).join('')}</details>`:''}
 <div class="form-actions"><span>Exports include all results, not just this page.</span><a class="button outline" href="/api/cases/${current.id}/compounds.csv">Download all compounds CSV ↗</a></div><button class="button primary full" id="continueToProduction">Continue to production simulation →</button>`:'<div class="empty"><span class="empty-symbol">◈</span><p>Retrieve all documented structures for this species, retain every reference, and calculate properties using IMPPAT and RDKit.</p></div>'}</div>`;
 const form = $('filterForm');
 const applyFilters = form.elements.apply_property_filters;
 const propertyNames = ['max_mw', 'max_logp', 'min_qed'];
 function updateFilterControls() {
   $('propertyLimits').hidden = !applyFilters.checked;
   for (const name of propertyNames) form.elements[name].disabled = !applyFilters.checked;
   $('retrieveCompounds').textContent = applyFilters.checked
     ? (d ? 'Apply property filters →' : 'Retrieve compounds and apply filters →')
     : 'Retrieve all documented compounds →';
 }
 applyFilters.onchange = updateFilterControls;
 updateFilterControls();
 form.onsubmit = event => {
   event.preventDefault();
   busy(async () => {
     const data = new FormData(form);
     const enabled = data.has('apply_property_filters');
     const values = {
       max_mw: enabled ? Number(data.get('max_mw')) : (f.max_mw ?? 750),
       max_logp: enabled ? Number(data.get('max_logp')) : (f.max_logp ?? 7),
       min_qed: enabled ? Number(data.get('min_qed')) : (f.min_qed ?? 0),
       apply_property_filters: enabled,
       include_part_unverified: data.has('include_part_unverified'),
       refresh_external: data.has('refresh_external'),
     };
     discoveryPage = 1;
     discoveryQuery = '';
     discoveryView = null;
     compareKeys.clear();
     await mutate('discovery', values);
     const result = current.discovery;
     const message = result.filters.applied
       ? result.compounds.filter(compound => compound.selected).length + ' of ' + result.compounds.length + ' compounds meet the filters.'
       : 'C3 saved with ' + result.compounds.length + ' compounds.';
     toast(message + (result.coverage?.retrieval_complete_for_query ? '' : ' Source coverage is incomplete.'));
   });
 };

 if(d){
  document.querySelectorAll('#processPanel [data-model]').forEach(btn=>btn.onclick=()=>openCompoundModel(current,Number(btn.dataset.model)));
  const names=document.querySelectorAll('.compound-name summary span');
  const measureName=span=>{
    const box=span.closest('details');
    const clipped=span.scrollWidth>span.clientWidth;
    box.classList.toggle('fits',!clipped);
    if(!clipped)box.open=false;
    span.parentElement.setAttribute('aria-label',clipped?'Full name: '+span.textContent:span.textContent);
  };
  if(window.ResizeObserver){
    const observer=new ResizeObserver(entries=>entries.forEach(entry=>measureName(entry.target)));
    names.forEach(span=>observer.observe(span));
  }else names.forEach(measureName);
  $('compoundSort').onchange=e=>{compoundSort=e.target.value;discoveryPage=1;renderDiscovery()};
  const toggles=document.querySelectorAll('#processPanel [data-compare]');
  function refreshCompare(){
    const items=all.filter(c=>compareKeys.has(compoundKey(c)));
    $('compareCount').textContent='Compare compounds · '+items.length+' / 3';
    $('clearCompare').hidden=!items.length;
    toggles.forEach(btn=>{
      const active=compareKeys.has(compoundKey(shown[+btn.dataset.compare]));
      btn.setAttribute('aria-pressed',String(active));
      btn.textContent=active?'✓ Added to comparison':'+ Compare';
      btn.disabled=!active && items.length>=3;
    });
    const columns={formula:'Formula',mw:'MW',logp:'LogP',qed:'QED',tpsa:'TPSA',hbd:'HBD',hba:'HBA',part:'Part evidence'};
    $('compareTable').innerHTML=items.length?`<table><thead><tr><th>Property</th>${items.map((c,i)=>`<th scope="col">${esc(c.name)} <button type="button" data-remove-compound="${i}" aria-label="Remove ${esc(c.name)}">×</button></th>`).join('')}</tr></thead><tbody>${Object.entries(columns).map(([key,label])=>`<tr><th scope="row">${label}</th>${items.map(c=>`<td>${esc(String(key==='part'?(c.part_status==='reported_for_selected_part'?'Reported':'Unverified'):(c.descriptors[key]??'—')))}</td>`).join('')}</tr>`).join('')}</tbody></table>`:'';
    $('compareTable').querySelectorAll('button').forEach(b=>b.onclick=()=>{compareKeys.delete(compoundKey(items[+b.dataset.removeCompound]));refreshCompare()});
  }
  toggles.forEach(btn=>btn.onclick=()=>{
    const key=compoundKey(shown[+btn.dataset.compare]);
    if(compareKeys.has(key))compareKeys.delete(key);else if(compareKeys.size<3)compareKeys.add(key);
    refreshCompare();
  });
  $('clearCompare').onclick=()=>{compareKeys.clear();refreshCompare()};
  refreshCompare();
  $('compoundSearch').onchange=e=>{discoveryQuery=e.target.value;discoveryPage=1;renderDiscovery()};
  $('compoundView').onchange=e=>{discoveryView=e.target.value;discoveryPage=1;renderDiscovery()};
  bind('continueToProduction',async()=>{step=4;render()});
  bind('prevCompounds',async()=>{discoveryPage--;renderDiscovery()});
  bind('nextCompounds',async()=>{discoveryPage++;renderDiscovery()});
 }
}
async function example(){await newCase('Tulsi leaf · exploratory phytochemical case');const image=await fetch('/static/demo-tulsi.jpg');if(!image.ok)throw Error('Example image is not ready yet. Upload your own leaf image.');const f=new FormData();f.set('revision',current.revision);f.set('file',await image.blob(),'tulsi-reference.jpg');current=await api(`/api/cases/${current.id}/image`,{method:'POST',body:f});current=await api(`/api/cases/${current.id}/profile`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({revision:current.revision,scientific_name:'Ocimum tenuiflorum',plant_part:'leaves',target_disease:'Exploratory phytochemical screening',researcher:'Example case — dataset label',identity_basis:'Dataset folder label Tulasi; not an independent botanical authentication',source_url:'https://doi.org/10.17632/748f8jkphb.3',collection_notes:'Example image from the CC BY 4.0 medicinal-leaf dataset. Source label used for a reproducible demonstration.'})});render();await refreshCases();toast('Sourced example loaded. Run Process 2 to inspect the leaf.')}
$('newCase').onclick=()=>{if(!pendingFormulation())$('newDialog').showModal()};$('newForm').onsubmit=e=>{e.preventDefault();busy(async()=>{await newCase(new FormData(e.target).get('title'));$('newDialog').close();e.target.reset()})};
$('reviewButton').onclick=()=>$('reviewDialog').showModal();$('reviewForm').onsubmit=e=>{e.preventDefault();busy(async()=>{await mutate('reviews',Object.fromEntries(new FormData(e.target)));$('reviewDialog').close();e.target.reset();toast('Review recorded with the current case stage.')})};
$('llmDraftButton').onclick=openLLMReview;
$('exportButton').onclick=()=>{if(current&&!pendingFormulation())window.open(`/api/cases/${current.id}/report`,'_blank','noopener')};$('aboutButton').onclick=()=>$('aboutDialog').showModal();
function pendingFormulation(){
 const form=$('batchForm');
 if(step!==7||!form||form.dataset.dirty!=='yes')return false;
 $('batchDraft').scrollIntoView({block:'center'});
 toast('Save or reset the Step 7 draft before leaving or exporting.',true);
 return true;
}
document.querySelectorAll('[data-step]').forEach(b=>b.onclick=()=>{
 if(+b.dataset.step!==step && pendingFormulation())return;
 if(+b.dataset.step!==step){step=+b.dataset.step;render()}
});
(async()=>{try{[system,plantCatalog]=await Promise.all([api('/api/status'),api('/api/plant-options')]);$('plantCount').textContent=system.photo_identity?.species_count||plantCatalog.length;$('modelState').textContent=system.model.ready?'Ready':'Manual entry';const caseId=new URLSearchParams(location.search).get('case');if(caseId&&/^[a-f0-9]{32}$/.test(caseId)){current=await api('/api/cases/'+caseId);step=Math.max(1,Math.min(10,Number(current.stage.slice(1))))}render();await refreshCases()}catch(e){toast(e.message,true)}})();


const specimenChecks = {
  leaves:['Tears, holes or visible lesions','Wilting or drying','Surface debris or visible growth'],
  root:['Visible rot or damaged sections','Soil and foreign material','Shrivelling or drying'],
  bark:['Visible growth or surface contamination','Cracks and damaged sections','Mixed or unidentified fragments'],
  seed:['Broken or shrivelled seeds','Visible growth or insect damage','Mixed seeds or foreign material'],
  flower:['Wilting or crushed petals','Visible growth or foreign material','Harvest stage documented'],
  fruit:['Bruising, splits or damaged skin','Visible growth or decay','Ripeness and harvest stage documented'],
};
function specimenReviewForm(part,q) {
  const checks=q?.review_checks || specimenChecks[part] || [];
  return `<section class="notice green"><h4 class="quality-title">Condition review · ${esc(part || 'Specimen')}</h4><p>Record only what you can verify. Analysis saves your observations and keeps unresolved checks visible.</p><div class="field-grid">${checks.map(key=>`<label>${esc(key)}<select data-specimen-check="${esc(key)}">${[['not_assessed','Not assessed'],['clear','Reviewed — no concern'],['concern','Concern / follow-up needed']].map(([value,text])=>`<option value="${value}" ${(q?.observations?.[key]||'not_assessed')===value?'selected':''}>${text}</option>`).join('')}</select></label>`).join('')}</div></section>`;
}
function readSpecimenObservations(){return Object.fromEntries([...document.querySelectorAll('[data-specimen-check]')].map(input=>[input.dataset.specimenCheck,input.value]));}

function renderVisualPattern(p){
 return `<section class="notice green"><div class="panel-kicker">TURMERIC-SPECIFIC VISUAL MODEL</div><h4>${p.status==='pattern_suggested'?'Dataset pattern: '+esc(p.label):'Pattern needs review'}</h4><p>${esc(p.scope)}</p>${p.reason?`<p>${esc(p.reason)}</p>`:''}${p.predictions.map(r=>`<p>${esc(r.label)} · ${(r.score*100).toFixed(1)}% model score</p>`).join('')}<details><summary>Measured evaluation and scope</summary><p>${p.dataset_images} labeled raw images; ${p.test_images} images in a near-duplicate-grouped internal holdout. Macro F1: ${Number(p.test_macro_f1).toFixed(3)}. This is a single-source result, not field accuracy for all plants.</p><ul>${p.limitations.map(s=>`<li>${esc(s)}</li>`).join('')}</ul><a href="${esc(p.source)}" target="_blank" rel="noopener noreferrer">Labeled source dataset ↗</a></details></section>`;
}
