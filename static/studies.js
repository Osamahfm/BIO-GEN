function formulationSummary(b){
  const tablet=b.tablet?.rows[b.tablet.selected];
  const mix=b.ingredients.map(i=>esc(i.name)+' '+i.share+'%').join(' + ');
  return `<div class="study-context"><div class="panel-kicker">C7 · ${b.optimization?'NSGA-II BALANCED':'SAVED FORMULATION'}</div>
    <h3>${esc(b.indication||'Exploratory case')}</h3><strong>${mix}</strong>
    <p>${esc(b.form)} · ${esc(b.anatomy?.label||'Body context unassigned')}${b.anatomy?' ('+esc(b.anatomy.basis)+')':''}
    ${b.optimization?' · Association index '+b.optimization.index.toFixed(4):''}</p>
    ${b.site?'<p>Researcher hypothesis · '+esc(b.site)+'</p>':''}
    ${tablet?`<p>Synthetic tablet · Q45 ${tablet.q45}% · hardness ${tablet.hardness} a.u. · friability ${tablet.friability}%</p>`:''}
    <small>Simulation only · Clinical outcomes are independent assumptions.</small></div>`;
}

const studyKeys={7:'batch',8:'nonclinical',9:'trial',10:'readiness'};
const studyTitles={7:'Formulation',8:'Nonclinical study simulation',9:'Clinical trial simulation',10:'Regulatory readiness & safety monitoring'};

function studyFields(n,a){
  const num=(key,label,value,min=0,max=100,integer=false)=>`<label>${esc(label)}
    <input type="number" required name="${key}" value="${esc(a[key]??value)}" min="${min}" max="${max}" step="${integer?1:'any'}"></label>`;
  const seed=num('seed','Random seed',42,0,4294967295,true);
  if(n===8)return `<p>Assign a hypothetical change from control to each ingredient in arbitrary units. Zero is a neutral starting point. The model weights each change by its C7 share, then tests negative, zero and positive interaction shifts.</p>
    <div class="study-grid">${current.batch.ingredients.map((r,i)=>num('signal'+i,`${r.name} · ${r.share}%`,a.signals?.[i]??0,-100)).join('')}
    ${num('interaction','Interaction shift ±',2)}${num('noise','Within-group standard deviation',5,.0001)}
    ${num('replicates','Virtual replicates per group',20,2,1000,true)}${seed}</div>
    <p class="subtle">Two synthetic groups with independent normal noise. The scenarios share the same random draws. Inputs are assumptions, with no measured exposure or biological calibration.</p>`;
  const referenceRate=current.batch?.disease_id==='MONDO_0005546'?30.8:30;
  if(n===9)return `${current.batch.disease_id==='MONDO_0005546'?'<div class="study-context"><b>Fibromyalgia · published placebo benchmark</b><p>30.8% reached at least 30% pain reduction (95% CI 29.4–32.3%). The separate reference simulation assumes equal responses in both groups. Edit the main assumptions below. <a href="https://pubmed.ncbi.nlm.nih.gov/22120916/" target="_blank" rel="noopener">View meta-analysis ↗</a></p></div>':''}<p>C8 baseline contrast: <b>${current.nonclinical.center} arbitrary units</b>. Human response assumptions are independent. The app never converts this contrast into a clinical effect.</p>
    <h4>Hypothetical outcomes</h4><div class="study-grid">
    ${num('event','Phase I event rate (%)',5)}${num('dropout','Dropout per arm (%)',10,0,90)}
    ${num('control','Control response (%)',referenceRate)}${num('response','Blend response (%)',referenceRate)}
    ${num('threshold','Difference threshold (percentage points)',5,.0001)}${seed}</div>
    <h4>Enrollment and resources</h4><div class="study-grid">
    ${num('n1','Phase I · single group',20,2,10000,true)}${num('n2','Phase II · per arm',60,2,10000,true)}
    ${num('n3','Phase III · per arm',200,2,10000,true)}${num('monthly','Enrollment per month',40,1,10000,true)}
    ${num('cost','Cost units per participant',100,0.01,1000000)}${num('budget','Budget in cost units',70000,.01,1e12)}
    <label>Design carried to C10<select name="design">${['Compact','Base','Expanded'].map((v,i)=>`<option value="${v}" ${(a.design??'Base')===v?'selected':''}>${v} · ${[75,100,125][i]}%</option>`).join('')}</select></label></div>
    <p class="subtle">All defaults are illustrative. Each phase runs independently. Dropout and binary outcomes use binomial draws. Recruitment months assume sequential phases with no follow-up time. Cost covers enrollment only.</p>
    <div id="studyBudget" class="notice"></div>`;
  return `<p>Review <b>${esc(current.trial.assumptions.design)}</b> and test a monitoring rule with synthetic counts only. Leave both counts at zero for no data. This checklist does not grant approval.</p>
    <div class="study-grid">${num('observed','Synthetic records',0,0,1000000,true)}${num('events','Records with an event',0,0,1000000,true)}
    ${num('trigger','Alert threshold (%)',5)}</div>
    <label>Follow-up note · no personal data<textarea name="note" maxlength="1000">${esc(a.note??'')}</textarea></label>`;
}

function studyTable(headers,rows){
  return `<div class="study-table"><table><thead><tr>${headers.map(h=>`<th>${esc(h)}</th>`).join('')}</tr></thead>
    <tbody>${rows.map(r=>`<tr>${r.map(v=>`<td>${esc(v)}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
}

function trialComparison(r){
  const threshold=r.assumptions.threshold;
  const rows=r.designs.map(design=>({design,phase:design.phases.find(p=>p.phase===3)}));
  const valid=rows.filter(({phase})=>phase.valid>0);
  const low=Math.floor(Math.min(0,...valid.map(({phase})=>phase.low)));
  const high=Math.ceil(Math.max(threshold,...valid.map(({phase})=>phase.high)));
  const position=value=>100*(value-low)/(high-low);
  const chart=valid.length?`<div class="trial-ranges" aria-hidden="true">
    <p>Bars show the central 95% of draws, dots mark medians, and the dashed line marks the ${threshold} pp threshold.</p>
    ${rows.map(({design,phase})=>`<div class="trial-range-row"><strong>${esc(design.name)}</strong>
      ${phase.valid?`<div class="trial-range-track">
        <span class="trial-range-threshold" style="left:${position(threshold)}%"></span>
        <span class="trial-range-band" style="left:${position(phase.low)}%;width:${position(phase.high)-position(phase.low)}%"></span>
        <span class="trial-range-median" style="left:${position(phase.median)}%"></span>
      </div>`:'<span>No valid draws</span>'}</div>`).join('')}
    <div class="trial-range-row"><span></span><div class="trial-range-axis"><span>${low} pp</span><span>${high} pp</span></div></div>
  </div>`:'';
  return `<h4>Phase III designs compared</h4>`+chart+
    studyTable(['Design','Total N','Recruitment months','Cost units','Median [central 95%] (pp)','Range width (pp)','At least '+threshold+' pp','Valid draws','Budget / trade-off'],
      rows.map(({design,phase})=>[design.name+(design.name===r.assumptions.design?' · saved':''),design.total,
        design.months,design.cost,phase.valid?`${phase.median} [${phase.low}, ${phase.high}]`:'No valid draws',
        design.width??'—',phase.valid?phase.above+'%':'—',`${phase.valid}/${r.draws}`,
        !design.feasible?'Over budget':design.pareto?'Pareto':'Within budget']))+
    `<p class="subtle">Pareto designs are within budget and cannot be improved on enrollment, recruitment time, cost or Phase III range width without making another measure worse.</p>`;
}

function trialDesignDetails(r,d){
  const allocation=r.formulation&&d.phases[0].allocation?
    '<h4>Simulated blend allocation · '+esc(d.name)+'</h4><p>One abstract unit per virtual blend slot. Control groups excluded.</p>'+
    studyTable(['Phase','Blend slots',...r.formulation.ingredients.map(i=>i.name+' ('+i.share+'%)')],d.phases.map(p=>[p.phase,p.blend_slots,...p.allocation])):'';
  return `<h4>${esc(d.name)} · Phase I–III results</h4>`+
    studyTable(['Phase','N','Median [central 95%]','Scenario frequency','Valid draws'],d.phases.map(p=>[
      p.phase,p.enrolled,p.median==null?'No valid draws':`${p.median} [${p.low}, ${p.high}] ${p.phase===1?'events':'pp'}`,
      p.phase===1?`Any event: ${p.any_event}%`:p.above==null?'—':`At least ${r.assumptions.threshold} pp: ${p.above}%`,
      `${p.valid??r.draws}/${r.draws}`]))+allocation;
}

function scenarioIntervals(scenarios){
  const low=Math.min(0,...scenarios.map(row=>row.low));
  const high=Math.max(0,...scenarios.map(row=>row.high));
  const position=value=>high===low?50:100*(value-low)/(high-low);
  return `<figure class="sim-plot"><figcaption>Simulated change from control</figcaption>
    <small>Each line spans the central 95% of draws. The dot marks the median and the dashed line marks zero.</small>
    ${scenarios.map((row,i)=>`<div class="sim-line"><span>${['Lower','Additive','Upper'][i]}</span>
      <div class="sim-track sim-range" aria-hidden="true">
        <i style="left:${position(row.low)}%;width:${position(row.high)-position(row.low)}%"></i>
        <em style="left:${position(0)}%"></em><b style="left:${position(row.median)}%"></b>
      </div><b>${esc(row.median)}</b></div>`).join('')}
    <div class="sim-scale"><span>${low}</span><span>${high}</span></div>
    <small>Arbitrary units · positive values indicate a higher simulated readout.</small></figure>`;
}

function designCosts(designs,budget){
  const scale=Math.max(budget,...designs.map(d=>d.cost),1);
  const fmt=value=>value.toLocaleString(undefined,{maximumFractionDigits:2});
  return `<figure class="sim-plot"><figcaption>Enrollment cost by design</figcaption>
    <small>Budget marker at ${fmt(budget)} cost units. Amber indicates a budget overrun.</small>
    ${designs.map(d=>`<div class="sim-line"><span>${esc(d.name)} · ${d.total} enrolled</span>
      <div class="sim-track" aria-hidden="true"><i style="width:${100*d.cost/scale}%;background:${d.cost>budget?'#b56b2e':'#18765b'}"></i><em style="left:${100*budget/scale}%"></em></div>
      <b>${fmt(d.cost)}${d.cost>budget?' · over':''}</b></div>`).join('')}</figure>`;
}

function monitoringChart(r){
  const {trigger,observed,events}=r.assumptions;
  const rate=observed?100*events/observed:null;
  const counts=[['Evidence gaps',r.gaps.length],['Alerts',r.alerts.length],['Source-linked reviews',r.sources],['Unresolved reviews',r.unresolved]];
  const scale=Math.max(1,...counts.map(item=>item[1]));
  return `<figure class="sim-plot"><figcaption>Monitoring and evidence review</figcaption>
    ${rate==null?'<p>No synthetic records entered. Monitoring rate unavailable.</p>':`<div class="sim-line"><span>Events · ${events} of ${observed}</span>
      <div class="sim-track" aria-hidden="true"><i style="width:${rate}%;background:${rate>=trigger?'#b56b2e':'#18765b'}"></i><em style="left:${trigger}%"></em></div>
      <b>${r.rate}%</b></div><small>0–100% · Dashed marker at ${trigger}% · ${rate>=trigger?'Alert threshold reached':'Below alert threshold'}</small>`}
    <h4>Review counts</h4>
    ${counts.map(([label,count])=>`<div class="sim-line"><span>${label}</span><div class="sim-track" aria-hidden="true"><i style="width:${100*count/scale}%"></i></div><b>${count}</b></div>`).join('')}
    <small>Bars use the largest count as their scale. Categories can overlap.</small></figure>`;
}

function studyResults(n,r){
  if(!r)return '';
  const range=p=>p.median==null?'No valid draws':`${p.median} [${p.low}, ${p.high}]`;
  const pct=x=>x==null?'No data':x+'%';
  const title=`<h3>Saved C${n} · input revision ${r.input_revision}</h3>`;
  if(n===8)return title+`<p>${r.draws.toLocaleString()} simulations per scenario · weighted contrast ${r.center}</p>`+
    scenarioIntervals(r.scenarios)+
    (r.formulation?studyTable(['Ingredient','Share','Weighted contribution'],r.formulation.ingredients.map((item,i)=>[item.name,item.share+'%',r.contributions[i].toFixed(4)])):'')+
    studyTable(['Scenario','Shift','Median [central 95%]','Above zero'],r.scenarios.map((s,i)=>[['Lower','Additive','Upper'][i],s.shift,range(s),pct(s.positive)]))+
    `<p class="subtle">A positive result means a higher simulated readout. Its biological meaning is unknown.</p>`;
  if(n===9){
    const d=r.designs.find(d=>d.name===r.assumptions.design);
    const reference=r.reference?`<h4>Phase III · no-effect benchmark · ${esc(d.name)}</h4><p>Both arms use the same placebo rate. Threshold crossings show sampling variation.</p>`+
      studyTable(['Both arms','Central 95% range (pp)','Threshold met','Valid draws'],r.reference.scenarios.map(s=>[pct(s.rate),s.valid?s.low+' to '+s.high:'Unavailable',pct(s.above),s.valid])):'';
    return title+`<p><strong>${esc(d.name)}</strong> carried to C10 · ${r.draws} simulations per phase</p>`+
      designCosts(r.designs,r.assumptions.budget)+trialComparison(r)+`<label class="trial-design-picker">Inspect a design
      <select id="trialDesignDetails">${r.designs.map(v=>`<option ${v===d?'selected':''}>${esc(v.name)}</option>`).join('')}</select></label>
      <div id="trialDesignResult" aria-live="polite">${trialDesignDetails(r,d)}</div>
      <p class="subtle">Phase I counts simulated event records after dropout. Phases II–III show blend minus control in percentage points (pp), excluding draws with empty arms. These frequencies are neither statistical power nor predictions of clinical success.</p>`+reference;
  }
  return title+`${formulationSummary(current.batch)}
    <a class="button primary" target="_blank" rel="noopener" href="/api/cases/${current.id}/report">View final report ↗</a>
    ${monitoringChart(r)}
    ${r.flagged_ingredients?.length?'<h4>Ingredient signals · mixture risk unknown</h4>'+studyTable(['Ingredient','Share','Flag','Individual score'],r.flagged_ingredients.map(f=>[f.name,f.share+'%',f.endpoint,f.score.toFixed(4)])):''}
    <details><summary>Compare other conditions at these shares</summary><div id="savedRanking"></div></details>
    <div class="notice"><b>${esc(r.status)}</b> · ${r.gaps.length} gaps · ${r.alerts.length} alerts</div>
    <p>Monitoring rate: ${pct(r.rate)} · ${r.sources} source-linked reviews · ${r.unresolved} unresolved reviews</p>
    <h4>Signals to investigate</h4><ul>${r.alerts.map(x=>`<li>${esc(x)}</li>`).join('')||'<li>No threshold flags in available inputs. Safety remains unknown.</li>'}</ul>
    <h4>Evidence gaps</h4><ul>${r.gaps.map(x=>`<li>${esc(x)}</li>`).join('')}</ul>
    <p>${esc(r.assumptions.note)}</p><p>Recording another review reopens this assessment.</p>
    <a class="button primary" target="_blank" rel="noopener" href="/api/cases/${current.id}/report">Open full report / print</a>
    <a class="button outline" href="/api/cases/${current.id}/export.json">Download case history</a>`;
}

function renderStudy(){
  const n=step, key=studyKeys[n], saved=current[key], batch=current.batch;
  const ready=!!current[studyKeys[n-1]];
  $('processPanel').innerHTML=`<section class="study"><div class="panel-kicker">PROCESS ${String(n).padStart(2,'0')} · C${n-1} → C${n}</div>
    <h3>${studyTitles[n]}</h3><button class="button outline" id="studyBack">← ${n-1} · ${studyTitles[n-1]}</button>
    ${!ready?`<p class="notice">Save Process ${n-1} first. Your earlier work stays in this case.</p>`:`
    ${formulationSummary(batch)}
    <form id="studyForm">${studyFields(n,saved?.assumptions||{})}
    ${current[studyKeys[n+1]]?'<p class="notice">Running again archives later results in case history.</p>':''}
    <button class="button primary">${n===10?'Save readiness review':'Run simulation'} · C${n}</button>
    <p id="studyError" role="alert"></p></form>
    <div id="studyResult">${studyResults(n,saved)}
    ${saved&&n<10?`<button id="studyNext" class="button primary">Continue to ${studyTitles[n+1]} →</button>`:''}</div>`}</section>`;
  const go=i=>{step=i;render();$('processPanel').scrollIntoView({block:'start'})};
  bind('studyBack',async()=>go(n-1));
  bind('studyNext',async()=>go(n+1));
  if(!ready)return;
  if(n===9 && saved)$('trialDesignDetails').onchange=e=>{
    const design=saved.designs.find(d=>d.name===e.target.value);
    $('trialDesignResult').innerHTML=trialDesignDetails(saved,design);
  };
  if(n===10 && saved)showPriorities($('savedRanking'));
  const f=$('studyForm');
  function values(){
    const data=Object.fromEntries(new FormData(f));
    for(const k in data)if(!['note','design'].includes(k))data[k]=Number(data[k]);
    if(n===8)data.signals=batch.ingredients.map((_,i)=>{const x=data['signal'+i];delete data['signal'+i];return x});
    return data;
  }
  function preview(){
    if(n!==9)return;
    const v=values();
    $('studyBudget').textContent=['Compact','Base','Expanded'].map((name,i)=>{
      const size=x=>Math.ceil(x*[.75,1,1.25][i]);
      const cost=(size(v.n1)+2*size(v.n2)+2*size(v.n3))*v.cost;
      return `${name}: ${cost.toFixed(2)} ${cost>v.budget?'(over budget)':''}`;
    }).join(' · ');
  }
  preview();
  f.oninput=()=>{preview();if(saved)$('studyResult').hidden=true};
  f.onsubmit=e=>{
    e.preventDefault();
    const button=f.querySelector('button');
    button.disabled=true;
    busy(async()=>{
      try{await mutate(key,values());$('studyResult')?.scrollIntoView({block:'nearest'})}
      catch(error){if($('studyError'))$('studyError').textContent=error.message;throw error}
      finally{button.disabled=false}
    });
  };
}
