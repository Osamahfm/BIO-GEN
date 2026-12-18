let yoloPreviewMode = 'overlay';

function bindYoloWorkspace() {
  if(step!==2)return; // Detection and region review belong only to Process 2.
  const host=$('visionWorkspace');
  if(!host)return;
  const partInput=$('profilePlantPart');
  const draw=()=>{
    const part=partInput?.value || current.profile.plant_part;
    const data=current.vision?.image===current.profile.image && (current.vision.plant_part||'leaves')===part ? current.vision : null;
    const leaf=part==='leaves';
    const label=leaf?'Leaf':'Region';
    const unavailable=false;
    const ready=true; // Plain-background proposals are available for every part without a trained detector.
    if(!part){host.innerHTML='<p class="notice">Choose a plant part to locate the specimen.</p>';return;}
    const selected=data?.leaves.find(row=>row.id===data.selected_id);
    const requiresConfirmation=!leaf || !!data?.requires_confirmation;
    const confirmed=!requiresConfirmation || (selected?.id != null && data?.confirmed_id===selected.id);
    host.innerHTML=`<section class="yolo-workspace" aria-labelledby="yoloHeading"><header><div><h4 id="yoloHeading">Specimen detection</h4><p>${leaf?'Select a leaf to review its outline and colour.':'Review candidate regions for '+esc(part)+'. A region is not confirmation of a plant part. Confirm visible tissue before measurements are used.'}</p></div><span class="pill">${leaf?'Leaf YOLO':data?.model?.startsWith('UPerNet')?'Supervised organs':'Review required'}</span></header>
      <div class="yolo-body"><form id="yoloDetectForm" class="yolo-controls"><label>Detection method<select name="method"><option value="auto">Automatic · model with background fallback</option><option value="background">Separate from a plain background</option><option value="guided">Guide detection · select specimen area</option></select></label><label>Detection threshold<input name="threshold" type="number" min="0.1" max="0.9" step="0.05" value="${data?.threshold??.25}" required></label><button type="submit" class="button primary" ${!ready?'disabled':''}>${data?'Detect again':'Locate specimen'} →</button></form>
      <div id="guidedSpecimenPanel" hidden><p>Click two opposite corners around the specimen. Include a little background inside the box and leave a margin outside it. Then press Detect again.</p><div style="position:relative;max-width:760px;cursor:crosshair"><img id="guidedSpecimenPhoto" src="${imageURL(current.profile.image)}" alt="Click opposite corners around your target specimen" style="display:block;width:100%"><div id="guidedSpecimenBox" style="position:absolute;border:3px solid #237c61;pointer-events:none;display:none"></div></div><p id="guidedSpecimenStatus" aria-live="polite">Select the first corner.</p><button type="button" id="guidedSpecimenReset" class="button outline">Reset area</button></div>${renderDatasetCoverage(part)}<p class="subtle">If detection misses the specimen, try a plain contrasting background. Confirm the outline before measuring.</p>${!ready?`<p class="notice">${unavailable?'No dataset-trained detector is available for this part. Use the specimen outline in Process 2.':'The specimen checkpoint is unavailable. Restore model assets to enable detection.'}</p>`:''}
      ${data?`<div class="yolo-summary"><div><strong>${data.leaves.length}</strong><span>${leaf?'Located leaves':'Candidate regions'}</span></div><div><strong>${selected?label+' '+selected.id+(confirmed?' · confirmed':' · unverified'):'No confirmed region'}</strong><span>Analysis region</span></div><div><strong>${data.elapsed_ms} ms</strong><span>Detection run time</span></div></div>
      ${data.background_note?`<p class="notice">${esc(data.background_note)}</p>`:''}${data.leaves.length?`<div class="yolo-view-controls" role="group" aria-label="Detection preview"><button type="button" class="button outline" id="yoloShowOverlay" aria-pressed="${yoloPreviewMode==='overlay'}">Segmentation overlay</button><button type="button" class="button outline" id="yoloShowPhoto" aria-pressed="${yoloPreviewMode==='photo'}">Original photo</button></div>
      <div class="yolo-result-grid"><figure class="yolo-image"><img src="${imageURL(yoloPreviewMode==='overlay'?data.overlay:current.profile.image)}" alt="${yoloPreviewMode==='overlay'?'Detected specimen masks and numbered regions':'Original specimen photo'}" draggable="false"><div class="yolo-boxes">${data.leaves.map(row=>`<button type="button" data-yolo-leaf="${row.id}" aria-label="Use ${leaf?'Leaf':'Region'} ${row.id}" aria-pressed="${selected?.id===row.id}" style="left:${row.box[0]*100}%;top:${row.box[1]*100}%;width:${(row.box[2]-row.box[0])*100}%;height:${(row.box[3]-row.box[1])*100}%"><span>${leaf?'Leaf':'Region'} ${row.id}</span></button>`).join('')}</div></figure>
      <div class="yolo-leaf-list" aria-label="Located specimen regions">${data.leaves.map(row=>`<button type="button" class="yolo-leaf" data-yolo-leaf="${row.id}" aria-pressed="${selected?.id===row.id}"><img src="${imageURL(row.crop)}" alt="Isolated specimen crop ${row.id}"><span><strong>${leaf?'Leaf':'Region'} ${row.id}</strong><small>${row.score_kind==='not_applicable'?'Background proposal · no model score':(row.score*100).toFixed(1)+'% detection score'}</small><small>${row.image_percent}% of photo${row.touches_frame?' · touches frame':''}</small></span></button>`).join('')}</div></div>
      <p class="yolo-selection-note">${selected?`${esc(label)} ${selected.id} is selected. ${confirmed?'Process 2 measures visibility within this confirmed mask.':'This candidate is unverified and will not be used for specimen measurements.'}`:'Choose a candidate to inspect. Non-leaf regions require explicit confirmation; you can draw an outline if the mask is wrong.'}</p>
      ${selected?.organ_check?renderOrganCheck(selected.organ_check):''}${selected && requiresConfirmation && !confirmed?`<div class="notice"><label><input type="checkbox" id="confirmSpecimenMask"> I checked that this mask follows visible ${esc(part)} tissue and excludes the pot, soil and other plant parts.</label><button type="button" class="button primary" id="confirmSpecimenRegion" disabled>Confirm specimen region →</button></div>`:''}${selected?'<button type="button" class="button outline" id="yoloUseWholePhoto">Clear selected region</button>':''}`:'<p class="notice">No region passed this threshold. Adjust it or outline the target specimen in Process 2.</p>'}
      <details><summary>Model source and interpretation</summary><p>Scores describe region localization. The separate species classifier supports leaves; other parts use researcher-confirmed identity and references.</p><p>Leaf color indicators are available for leaves. Other parts use neutral visibility measurements and their own condition-review checklist.</p><p>${admetSource(data.source,data.model)} · runtime ${esc(data.runtime_version)} · threshold ${data.threshold}.</p></details>`:''}
      </div></section>`;
    const form=$('yoloDetectForm');
    const methodInput=form.elements.namedItem('method');
    methodInput.value=data?.requested_method || 'auto';
    let corners=data?.selection_box?[[data.selection_box[0],data.selection_box[1]],[data.selection_box[2],data.selection_box[3]]]:[];
    const updateGuide=()=>{
      $('guidedSpecimenPanel').hidden=methodInput.value!=='guided';
      const box=$('guidedSpecimenBox');box.style.display=corners.length===2?'block':'none';
      if(corners.length===2){const [a,b]=corners;box.style.left=Math.min(a[0],b[0])*100+'%';box.style.top=Math.min(a[1],b[1])*100+'%';box.style.width=Math.abs(a[0]-b[0])*100+'%';box.style.height=Math.abs(a[1]-b[1])*100+'%';}
      $('guidedSpecimenStatus').textContent=corners.length===2?'Area selected. Run detection, then inspect the resulting mask.':corners.length?'Select the opposite corner.':'Select the first corner.';
    };
    methodInput.onchange=updateGuide;
    $('guidedSpecimenPhoto').onclick=event=>{const r=event.currentTarget.getBoundingClientRect();if(corners.length===2)corners=[];corners.push([Math.max(.001,Math.min(.999,(event.clientX-r.left)/r.width)),Math.max(.001,Math.min(.999,(event.clientY-r.top)/r.height))]);updateGuide();};
    $('guidedSpecimenReset').onclick=()=>{corners=[];updateGuide();};updateGuide();
    form.onsubmit=event=>{
      event.preventDefault();
      const button=form.querySelector('button');
      if(button.disabled)return;
      if(methodInput.value==='guided' && corners.length!==2){toast('Select two opposite corners around the specimen first.');return;}
      const area=corners.length===2?[Math.min(corners[0][0],corners[1][0]),Math.min(corners[0][1],corners[1][1]),Math.max(corners[0][0],corners[1][0]),Math.max(corners[0][1],corners[1][1])]:null;
      const observations=step===2?readSpecimenObservations():{};
      button.disabled=true;button.textContent='Locating specimen…';
      return busy(async()=>{
        try {
          const saved=await yoloSave('vision',{plant_part:part,threshold:Number(new FormData(form).get('threshold')),method:methodInput.value,box:methodInput.value==='guided'?area:null});
          if(saved && step===2)await yoloSave('quality',{observations});
          toast('Specimen regions saved. Inspect the overlay.');
        } finally {if(button.isConnected){button.disabled=false;button.textContent='Locate specimen →';}}
      });
    };
    host.querySelectorAll('[data-yolo-leaf]').forEach(button=>button.onclick=()=>busy(async()=>{
      button.disabled=true;
      const observations=step===2?readSpecimenObservations():{};
      const saved=await yoloSave('vision-selection',{leaf_id:Number(button.dataset.yoloLeaf)});
      if(saved && step===2)await yoloSave('quality',{observations});
      toast('Target specimen saved.');
    }));
    if($('confirmSpecimenMask'))$('confirmSpecimenMask').onchange=()=>{$('confirmSpecimenRegion').disabled=!$('confirmSpecimenMask').checked;};
    bind('confirmSpecimenRegion',async()=>{if(!$('confirmSpecimenMask')?.checked)return;const observations=step===2?readSpecimenObservations():{};const saved=await yoloSave('vision-selection',{leaf_id:selected.id,confirm_region:true});if(saved && step===2)await yoloSave('quality',{observations});toast('Researcher-confirmed specimen region saved.');});
    bind('yoloUseWholePhoto',async()=>{await yoloSave('vision-selection',{leaf_id:null});toast('Selected region cleared. Choose a specimen region for quality checks.');});
    bind('yoloShowOverlay',async()=>{yoloPreviewMode='overlay';draw();});
    bind('yoloShowPhoto',async()=>{yoloPreviewMode='photo';draw();});
  };
  if(partInput)partInput.addEventListener('change',draw);
  draw();
}

async function yoloSave(action,data) {
  const caseId=current.id;
  const draft=$('profileForm')?new FormData($('profileForm')):null;
  const response=await api(`/api/cases/${caseId}/${action}`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({revision:current.revision,...data})});
  if(current?.id!==caseId)return false;
  current=response;render();await refreshCases();
  if(draft && step===1 && $('profileForm')) {
    for(const [name,value] of draft) {const input=$('profileForm').elements.namedItem(name);if(input)input.value=value;}
    $('profilePlantPart').dispatchEvent(new Event('change'));
  }
  return true;
}

function yoloQualitySummary(result) {
  const region=result.leaf_region || result.specimen_region;
  const leaf=result.plant_part==='leaves';
  const metrics=result.metrics;
  return `<section class="yolo-quality"><div><span class="yolo-eyebrow">SELECTED SPECIMEN ANALYSIS</span><h4>${leaf?'Leaf':esc(result.plant_part)} ${region.id} of ${region.count} detected regions</h4><p>${region.selection_method?.startsWith('largest_detected')?'The largest located region was selected automatically. Choose another region above if needed.':'Measurements follow the researcher-confirmed specimen mask.'}</p></div>
    <div class="yolo-colour-metrics"><div><strong>${(leaf?metrics.green_percent:metrics.foreground_percent)==null?'Unavailable':(leaf?metrics.green_percent:metrics.foreground_percent)+'%'}</strong><span>${leaf?'Green pixels':'Specimen coverage of photo'}</span></div><div><strong>${(leaf?metrics.yellow_brown_percent:metrics.region_bright_percent)==null?'Unavailable':(leaf?metrics.yellow_brown_percent:metrics.region_bright_percent)+'%'}</strong><span>${leaf?'Yellow / brown pixels':'Very bright pixels in region'}</span></div><div><strong>${(leaf?metrics.dark_tissue_percent:metrics.region_dark_percent)==null?'Unavailable':(leaf?metrics.dark_tissue_percent:metrics.region_dark_percent)+'%'}</strong><span>Dark pixels</span></div></div>
    </section>`;
}


function renderOrganCheck(check){
 return `<section class="notice ${check.status==='match'?'green':''}"><strong>${check.status==='match'?'Organ check agrees with your selected part':check.status==='mismatch'?'Organ check disagrees — inspect this region':'Organ check is uncertain'}</strong>${check.suggested_part?`<p>Dataset resemblance: ${esc(check.suggested_part)} · ${(check.score*100).toFixed(1)}% model score.</p>`:''}<details><summary>What this check covers</summary><p>${esc(check.scope)}</p><ul>${check.limitations.map(x=>`<li>${esc(x)}</li>`).join('')}</ul></details></section>`;
}
function renderDatasetCoverage(part){
 const coverage=system.vision?.dataset_coverage?.[part];if(!coverage)return '';
 return `<details class="notice"><summary>Labeled data and model coverage · ${esc(part)}</summary><p>${esc(coverage.model_scope)}</p>${coverage.datasets.map(d=>`<p><a href="${esc(d.url)}" target="_blank" rel="noopener noreferrer">${esc(d.name)} ↗</a> · ${esc(d.annotation)} · ${esc(d.license)}${d.available_locally?' · imported locally':''}</p>`).join('')}${coverage.gap?`<p>${esc(coverage.gap)}</p>`:''}<a href="/api/vision/evaluation" target="_blank" rel="noopener noreferrer">Recorded model evaluation ↗</a></details>`;
}
