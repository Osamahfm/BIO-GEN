function conditionComparisonChart(rows){
  const bar=(label,value,kind)=>`<div class="rank-bar ${kind}">
    <div class="sim-track" aria-hidden="true"><i style="width:${100*value}%"></i></div>
    <span><span class="rank-sr">${label} </span>${value.toFixed(4)}</span></div>`;
  return `<figure class="sim-plot rank-chart">
    <figcaption>Top conditions by weighted score</figcaption>
    <div class="rank-key"><span>Current shares</span><span>Equal shares</span></div>
    ${rows.map((row,i)=>`<div class="rank-pair">
      <div><b>${i+1}</b> ${esc(row.name)}</div>
      <div>${bar('Current shares',row.score,'weighted')}${bar('Equal shares',row.equal,'equal')}</div>
    </div>`).join('')}
    <small>Association index on a 0–1 scale. Both bars match when the shares are equal.</small>
  </figure>`;
}

function screeningColumns(stats,labels){
  return `<figure class="sim-plot screen-chart">
    <figcaption>Highest individual screening scores</figcaption>
    <small>Dashed line at 0.5 · Amber marks scores at or above the review cutoff.</small>
    <div class="screen-columns">
      ${Object.entries(stats).map(([id,row])=>{
        const value=row.maximum;
        const available=Number.isFinite(value);
        return `<div class="screen-column">
          <div class="screen-scale" aria-hidden="true">
            ${available?`<i class="${value>=.5?'flagged':''}" style="height:${100*value}%"></i>`:''}
          </div>
          <div>${esc(labels[id]||id)}<strong>${available?value.toFixed(4):'No data'}</strong></div>
        </div>`;
      }).join('')}
    </div>
    <small>Scale 0–1 · Each column shows the highest available score among the saved ingredients.</small>
  </figure>`;
}

function blendEvidence(c) {
  const n = c.keys.length;
  const names = keys => keys.map(k => esc(current.admet_runs[k].compound.name)).join(' + ');
  const labels = {hERG:'Heart · hERG', DILI:'Liver · DILI', AMES:'Mutagenicity · Ames'};
  return `<h3>Saved screen · ${names(c.keys)}</h3>
    <p>${n} ingredients · ${c.targets} distinct human targets · ${c.shared} shared by multiple ingredients</p>
    ${screeningColumns(c.stats,labels)}
    <div style="overflow:auto"><table><thead><tr><th>Individual screen</th><th>Flagged / available</th><th>Missing</th><th>Max score</th></tr></thead>
    <tbody>${Object.entries(c.stats).map(([id,s])=>`<tr><td>${labels[id]}</td><td>${s.flagged} / ${s.available}</td><td>${n-s.available}</td><td>${s.maximum??'—'}</td></tr>`).join('')}</tbody></table></div>
    <p class="subtle">Review cutoff ≥ 0.5 per ingredient. Missing scores are excluded. Mixture toxicity, interactions, synergy and clinical benefit are unknown.</p>
    ${associationLauncher(c)}`;
}

function renderBlend(runs) {
  const c = current.combination;
  const total=Object.keys(current.safety_shortlist||{}).length;
  $('blend').innerHTML = `<hr><h3>Combination screen</h3>
    <p>${runs.length} / ${total} shortlisted compounds screened.</p>
    ${total<2?'<p class="notice">Shortlist one more compound in Step 5. Then return here and run all shortlisted compounds.</p><button type="button" class="button outline" id="addAnother">Add another compound in Step 5 →</button>':
      runs.length<2?'<p class="notice">Use Run all shortlisted compounds above to screen at least two compounds.</p>':''}
    <p id="selectedCount" role="status"></p>
    <form id="blendForm">${runs.map((r,i)=>`<label><input style="width:auto" type="checkbox" name="ingredient" value="${i}" ${(!c||c.keys.includes(r.compound.smiles))?'checked':''}> ${esc(r.compound.name)}</label>`).join('')}
    <label><input type="checkbox" style="width:auto" name="expand" ${c?.searched?'checked':''}> Explore additional diseases online via ChEMBL, UniProt and Open Targets using public target and compound identifiers</label>
    <button class="button primary" ${runs.length<2?'disabled':''}>Save C6 screen</button>
    ${current.batch?'<p>Saving a new screen archives C7 and later scenarios in case history.</p>':''}</form>
    ${c?blendEvidence(c)+'<button class="button primary" id="toBatch">Simulate saved blend → 07</button>':''}<hr>`;
  bind('addAnother',async()=>{step=5;render()});
  const form=$('blendForm');
  const next=$('nextScreen');
  next.innerHTML=`<div><strong>Process 7</strong><small id="blendProgress" role="status"></small></div>
    <button type="button" class="button primary" id="continueSeven"></button>`;
  const go=$('continueSeven');
  const selectedKeys=()=>new FormData(form).getAll('ingredient').map(i=>runs[i].compound.smiles);
  function savedSelection(){
    const keys=selectedKeys();
    return c && c.keys.length===keys.length && keys.every(key=>c.keys.includes(key)) &&
      Boolean(c.searched)===form.elements.expand.checked;
  }
  function updateSelection(){
    const count=form.querySelectorAll('input[name=ingredient]:checked').length;
    const ready=savedSelection();
    go.textContent=total<2?'Add compound in Process 5 →':runs.length<2?'Run all predictions →':count<2?'Choose compounds →':ready?'Continue to Process 7 →':'Save & continue to Process 7 →';
    $('blendProgress').textContent=total<2?'Two shortlisted compounds required':runs.length<2?'Screen at least two compounds':count<2?'Select at least two compounds':ready?count+' compounds saved':count+' compounds selected';
    form.querySelector('button').disabled=count<2;
    $('selectedCount').textContent=count+' selected · '+(count<2?'Select at least two saved predictions.':'Ready to save the combination.');
  }
  form.onchange=updateSelection;
  updateSelection();
  bindAssociations(c);
  bind('toBatch', async()=>{step=7;render()});
  bind('continueSeven',async()=>{
    if(total<2){step=5;render();return}
    if(runs.length<2){$('admetBatch').click();return}
    const keys=selectedKeys();
    if(keys.length<2){
      showSafetyView('compare');
      form.scrollIntoView({block:'center'});
      form.querySelector('input[name=ingredient]').focus({preventScroll:true});
      return;
    }
    if(!savedSelection()){
      if(current.batch&&!confirm('Saving this selection archives Process 7 and later scenarios in case history. Continue?'))return;
      const caseId=current.id;
      go.disabled=true;
      try{
        await mutate('combination',{keys,search:form.elements.expand.checked});
      }finally{go.disabled=false}
      if(current?.id!==caseId||step!==6||!current.combination)return;
    }
    step=7;
    render();
    $('processPanel').scrollIntoView({block:'start'});
  });
  $('blendForm').onsubmit = e=>{
    e.preventDefault();
    const data = new FormData(e.target);
    const keys = data.getAll('ingredient').map(i=>runs[i].compound.smiles);
    if(keys.length<2)return toast('Select two or more ingredients.',true);
    busy(async()=>{await mutate('combination',{keys,search:data.has('expand')});$('blend')?.scrollIntoView()});
  };
}

function shareColor(index){
  const colors=['#18765b','#4584a0','#bf7843','#7765a4','#63874b'];
  return colors[index] || `hsl(${index*137.5%360} 44% 38%)`;
}

function batchChart(combination,weights,units,loss){
  const retained=units*(1-loss/100);
  const format=n=>Number(n.toPrecision(5)).toLocaleString(undefined,{maximumSignificantDigits:5});
  const rows=weights.map((weight,i)=>({
    name:current.admet_runs[combination.keys[i]].compound.name,
    value:retained*weight/100,color:shareColor(i)
  }));
  rows.push({name:'Assumed loss',value:units*loss/100,color:'#a4693a'});
  return `<figure class="sim-plot batch-plot"><figcaption>Where the input units go</figcaption>
    ${rows.map(row=>`<div class="sim-line"><span>${esc(row.name)}</span>
      <div class="sim-track"><i style="width:${100*row.value/units}%;background:${row.color}"></i></div>
      <b>${format(row.value)}</b></div>`).join('')}
    <small>Each bar shows a share of ${format(units)} input units. Ingredient bars show retained amounts.</small></figure>`;
}

function renderBatch() {
  const c=current.combination, b=current.batch;
  const panel=$('processPanel');
  panel.innerHTML=`<div class="batch-heading"><div><div class="panel-kicker">PROCESS 07 · C6 → C7</div>
    <h3>Tablet formulation studio</h3></div>
    <button class="button outline" id="toBlend">← Edit combination</button></div>`;
  bind('toBlend',async()=>{if(!pendingFormulation()){step=6;render()}});
  if(!c){panel.insertAdjacentHTML('beforeend','<p class="notice">Save a combination in Process 6 first.</p>');return}
  const equal=Math.floor(10000/c.keys.length)/100;
  panel.insertAdjacentHTML('beforeend',`<form id="batchForm">
    <div class="tablet-topline"><strong>${c.keys.length} active ingredients from Process 6</strong><label>Simulation<select name="form">${['Tablet','Capsule','Powder'].map(f=>`<option value="${f}" ${b?.form===f?'selected':''}>${f==='Tablet'?'Tablet · Bayesian optimization':f+' · mass balance only'}</option>`).join('')}</select></label></div>
    <div id="tabletStudy"></div>
    <details class="batch-card" ${b?.disease_id?"open":""}><summary>Research context &amp; active blend settings</summary>
      <label for="pickDisease">Disease hypothesis</label>
      <div class="assoc-pick"><button id="pickDisease" type="button" aria-haspopup="dialog"></button>
        <button type="button" id="clearDisease" hidden>Clear</button></div>
      <input type="hidden" name="disease_id" value="${esc(b?.disease_id||'')}">
      <p class="subtle" id="anatomyHint"></p>
      <div>
        <label>Body site · researcher hypothesis<input name="site" maxlength="120" value="${esc(b?.site)}"></label>
      </div>
    </details>
    <section class="batch-card">
      <div class="batch-heading"><h4>Compound shares</h4>
        <button type="button" class="button outline" id="balanceShares">Balanced</button>
      </div>
      <p class="subtle">These shares divide the active blend. Drag a divider to keep the total at 100%.</p>
      <div class="share-labels">${c.keys.map((k,i)=>`<div><span><i class="batch-dot" style="background:${shareColor(i)}"></i>${esc(current.admet_runs[k].compound.name)}</span>
        <strong data-weight="${i}"></strong><input hidden name="share" type="number" min="0.000001" max="100" step="any" required value="${b?.ingredients[i].share??(i===0?(100-equal*(c.keys.length-1)).toFixed(2):equal)}"></div>`).join('')}</div>
      <div class="share-rail"><div id="mixBar" class="mix-bar" aria-hidden="true"></div>
        ${c.keys.slice(0,-1).map((key,i)=>`<input type="range" class="mix-handle" min="0" max="100" step="0.01" data-split="${i}" aria-label="Balance ${esc(current.admet_runs[key].compound.name)} and ${esc(current.admet_runs[c.keys[i+1]].compound.name)}">`).join('')}
      </div>
      <div id="splitStatus" role="status" class="subtle">${b?.optimization?'Saved NSGA-II split · index '+b.optimization.index.toFixed(4):'Select a scored condition to apply its NSGA-II split automatically.'}</div>
    </section>
    <section class="batch-card"><h4>Batch settings</h4><div class="batch-fields">
      <label>Input units<input type="number" name="units" min="1" max="1000000" required value="${b?.units??100}"></label>
      <label>Assumed loss (%)<input type="number" name="loss" min="0" max="99.999999" step="any" required value="${b?.loss??0}"></label>
    </div>
    <div id="batchVisual"></div><p id="balance" role="status"></p>
    <p class="subtle">Active blend only · abstract units with uniform loss. Capsule and powder support mass balance only. Compatibility, stability, dosing and efficacy are untested.</p>
    </section>
    <div id="batchDraft" class="batch-draft" hidden><span id="draftText"></span>
      <button type="button" id="restoreBatch" class="button outline">Reset draft</button>
    </div>
    <div class="batch-actions">
      <button type="submit" class="button primary" id="throughReport">Save &amp; run through Step 10</button>
      <button type="submit" class="button outline" id="saveOnly">Save C7 only</button>
    </div>
    <details><summary>Quick run assumptions</summary><p class="subtle">Quick run uses illustrative defaults with zero ingredient signals, equal response assumptions (30.8% for fibromyalgia from the placebo benchmark, 30% illustrative elsewhere), the Base design and no monitoring records. Save C7 only to customize each step.</p></details>
    ${current.nonclinical?'<p class="notice">Saving a new formulation archives previous C8–C10 results in case history.</p>':''}
    <p id="runState" role="status"></p><details class="study batch-card"><summary>Optional · Compare active shares with NSGA-II</summary>
    <p class="subtle">Selecting a disease applies the balanced shares. You can adjust them before saving.</p>
    <div id="searchResult" aria-live="polite"></div>
    <button type="button" class="button outline" id="searchAgain">Run NSGA-II again</button></details>
    <details class="batch-card"><summary>Compare conditions at these shares</summary><div id="blendRanking" aria-live="polite"></div></details></form>
    ${b?`<details class="batch-card"><summary>Saved formulation · ${b.retained} units retained</summary><h3>Saved · ${esc(b.form)} · ${b.retained} units retained</h3><p>${esc(b.indication||'Exploratory')} · ${esc(b.site||'Site unassigned')}</p>${b.ingredients.map(r=>`<p>${esc(r.name)} · ${r.share}% → ${r.retained} units</p>`).join('')}</details>`:''}
    <details class="batch-card"><summary>Process 6 · Saved screening results</summary>${blendEvidence(c)}</details>`);
  if(b){
    $('batchForm').insertAdjacentHTML('afterend','<button class="button primary" id="nextStudy">Continue to nonclinical simulation → 08</button>');
    bind('nextStudy',async()=>{step=8;render()});
  }
  const form=$('batchForm');
  const shares=Array.from(form.querySelectorAll('input[name=share]'));
  $('balanceShares').onclick=()=>{
    shares.forEach((input,i)=>{
      input.value=i===0?(100-equal*(shares.length-1)).toFixed(2):equal;
    });
    shares[0].dispatchEvent(new Event('input',{bubbles:true}));
  };
  const handles=Array.from(form.querySelectorAll('.mix-handle'));
  const readings=Array.from(form.querySelectorAll('[data-weight]'));
  function updateShares(weights){
    let boundary=0;
    weights.forEach((weight,i)=>{
      readings[i].textContent=weight+'%';
      boundary+=weight;
      if(handles[i]){
        handles[i].value=boundary;
        handles[i].setAttribute('aria-valuetext',weight+'% and '+weights[i+1]+'%');
      }
    });
  }
  handles.forEach((handle,i)=>{
    handle.oninput=event=>{
      event.stopPropagation();
      const before=shares.slice(0,i).reduce((sum,input)=>sum+input.valueAsNumber,0);
      const pair=shares[i].valueAsNumber+shares[i+1].valueAsNumber;
      const minimum=Math.min(.01,pair/2);
      const left=Math.min(pair-minimum,Math.max(minimum,handle.valueAsNumber-before));
      shares[i].value=left.toFixed(6);
      shares[i+1].value=(pair-left).toFixed(6);
      shares[i].dispatchEvent(new Event('input',{bubbles:true}));
    };
  });
  const studio=bindTabletStudio(form,b?.tablet,()=>{if(form.dataset.initialized)preview(false)});
  const initialDraft=JSON.stringify([...new FormData(form)]);
  if(b?.optimization)form.dataset.optimal=JSON.stringify(b.ingredients.map(i=>i.share));
  $('restoreBatch').onclick=()=>{renderBatch();$('balanceShares').focus()};
  let previewTimer, previewRequest;
  function preview(updateRanking=true){
    const data=new FormData(form), weights=data.getAll('share').map(Number);
    const total=weights.reduce((a,b)=>a+b,0), units=Number(data.get('units')), loss=Number(data.get('loss'));
    const valid=Math.abs(total-100)<=1e-6 && form.checkValidity();
    $('balance').textContent=`Total ${Number(total.toFixed(6))}% · `+(valid?`${(units*(1-loss/100)).toFixed(3)} units retained`:'Check inputs and total 100%');
    const tablet=studio.selection();
    $('saveOnly').disabled=$('throughReport').disabled=!valid||!tablet;
    updateShares(weights);
    $('mixBar').innerHTML=weights.map((w,i)=>`<span style="flex:${w};background:${shareColor(i)}">${w>=12?w+'%':''}</span>`).join('');

    $('batchVisual').innerHTML=valid?batchChart(c,weights,units,loss):'';
    const optimized=JSON.stringify(weights)===form.dataset.optimal;
    if(form.dataset.optimal){
      $('splitStatus').textContent=optimized?'NSGA-II applied · '+weights.map((w,i)=>current.admet_runs[c.keys[i]].compound.name+' '+w+'%').join(' + '):'Manual shares · edit the split or reapply the balanced option.';
    }
    const selected=c.diseases.find(d=>d.id===data.get('disease_id'));
    $('anatomyHint').textContent=selected?'Disease context: '+(selected.site_label||selected.sites.join(', ')||'Unmapped')+' · '+(selected.site_basis||'')+'. Researcher hypothesis is separate.':'';
    const output=$('blendRanking');
    clearTimeout(previewTimer);
    previewRequest?.abort();
    if(!valid){
      output.textContent='Enter positive shares totaling 100% to preview the ranking.';
    }else if(updateRanking){
      output.textContent='Updating research priorities…';
      const request=previewRequest=new AbortController();
      previewTimer=setTimeout(()=>{
        if(output.isConnected)showPriorities(output,weights,request.signal);
      },180);
    }
    const changed=!b ? JSON.stringify([...data])!==initialDraft : optimized!==Boolean(b.optimization)||weights.some((w,i)=>w!==b.ingredients[i].share)||units!==b.units||loss!==b.loss||
        data.get('form')!==b.form||data.get('site')!==b.site||data.get('disease_id')!==b.disease_id;
    const dirty=changed||studio.changed();
    form.dataset.dirty=dirty?'yes':'no';
    $('batchDraft').hidden=!dirty;
    $('draftText').textContent=dirty?'Unsaved draft · '+(selected?.name||'Exploratory case'):'';
    if($('nextStudy')){
      $('nextStudy').disabled=dirty;
      $('nextStudy').textContent=dirty?'Save changes before continuing':'Continue to nonclinical simulation → 08';
    }
    return {...tablet,optimized,weights,units,loss,form:data.get('form'),site:data.get('site'),disease_id:data.get('disease_id')};
  }
  form.addEventListener('keydown',e=>{if(e.key==='Enter' && e.target.tagName==='INPUT')e.preventDefault()});
  form.oninput=e=>{
    if(e.target.name==='form')studio.sync();
    if(e.target.id!=='tradeIndex' && !e.target.closest('#tabletStudy'))preview();
  };
  form.dataset.initialized="yes";
  bindAssociations(c,form);
  bindBlendSearch(form);
  preview();
  form.onsubmit=e=>{
    e.preventDefault();
    if(form.dataset.running)return;
    const batch=preview(false);
    const full=e.submitter?.id==='throughReport';
    if($('saveOnly').disabled)return;
    busy(async()=>{
      form.dataset.running='yes';
      const progress=$('runState');
      const original=current;
      try{
        form.inert=true;
        progress.textContent=full?'Running C7–C10 and preparing the report…':'Saving the formulation…';
        const action=full?'batch-through-report':'batch';
        const result=await api('/api/cases/'+original.id+'/'+action,{method:'POST',
          headers:{'Content-Type':'application/json'},body:JSON.stringify({revision:original.revision,...batch})});
        if(current===original){
          current=result;
          step=full?10:7;
          render();
          $('processPanel').scrollIntoView({block:'start'});
          if(full)$('studyResult')?.scrollIntoView({block:'start'});
          toast(full?'C7–C10 saved. Your report is ready.':'Formulation saved to C7.');
        }
      }catch(err){
        progress.textContent=err.message;
        if(form.isConnected)preview();
        throw err;
      }finally{
        delete form.dataset.running;
        form.inert=false;
        await refreshCases();
      }
    });
  };
}

function loadAssociationRanks(weights=null,signal){
  const {id,revision}=current;
  return api(`/api/cases/${id}/ranking-preview`,{
    method:'POST',signal,headers:{'Content-Type':'application/json'},
    body:JSON.stringify({revision,weights})
  });
}

async function showPriorities(output,weights=null,signal){
  try{
    const rows=await loadAssociationRanks(weights,signal);
    if(!output.isConnected||signal?.aborted)return;
    if(!rows.length){
      output.textContent='No shared condition has scores for every ingredient. Check online discovery in Process 6.';
      return;
    }
    const body=r=>[r.name,r.label+' · '+r.basis,r.score.toFixed(4),r.low.toFixed(4)+'–'+r.peak.toFixed(4),r.equal.toFixed(4)+' (#'+r.baseline+')',r.activity+'/'+current.combination.keys.length];
    const headings=['Condition / symptom','Body context','Weighted','Target range','Equal shares','Activity records¹'];
    const table=group=>studyTable(headings,group.map(body));
    const changed=rows.filter((r,i)=>r.baseline!==i+1).length;
    output.innerHTML=`<section class="study"><div class="study-context">
      <div class="panel-kicker">${weights?'LIVE SHARE PREVIEW':'SAVED C7 SHARES'} · ${rows.length} CONDITIONS</div>
      <strong>First for follow-up · ${esc(rows[0].name)}</strong>
      <p>${changed} ranks differ from equal shares. ${rows.filter(r=>r.basis==='Unknown').length} without body context.</p></div>
      ${conditionComparisonChart(rows.slice(0,5))}
      ${table(rows.slice(0,5))}
      ${rows.length>5?`<details><summary>View remaining ${rows.length-5} conditions</summary>${table(rows.slice(5))}</details>`:''}
      <p class="subtle">The geometric index combines ingredient averages across scored targets, weighted within each ingredient by relative prediction scores. Missing model scores trigger equal weighting. The target range compares weakest and strongest links. It does not measure statistical confidence. Shares change the calculation only. No dose response or clinical benefit is established. Ontology classes and body systems are indirect context, not confirmed sites of action.</p>
      <p class="subtle">¹ Ingredients with retrieved activity records / total ingredients. Unscored or partial matches are excluded.</p></section>`;
  }catch(error){if(output.isConnected&&!signal?.aborted)output.textContent=error.message}
}
