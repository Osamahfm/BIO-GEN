/* Research-only Process 7 and 8 panels. Existing case mutation and versioning. */
function devNum(n){return Number(n).toLocaleString(undefined,{maximumSignificantDigits:5});}
function devField(name,label,min,max,saved,positive=false){
 return '<label>'+esc(label)+'<input type="number" name="'+name+'" min="'+min+'" max="'+max+'" step="any" required value="'+esc(saved?.[name]??'')+'"></label>';
}
function devEvidence(saved){
 return `<label>Input basis<select name="basis"><option value="assumed">Explicit scenario assumption</option><option value="literature" ${saved?.basis==='literature'?'selected':''}>Literature</option><option value="measured" ${saved?.basis==='measured'?'selected':''}>Measured (researcher supplied)</option></select></label>
 <label>Evidence link (required if measured or literature)<input name="reference_url" type="url" value="${esc(saved?.reference_url||'')}" placeholder="https://…"></label><label>Assumption notes<textarea name="notes" minlength="5" maxlength="2000" rows="3" required placeholder="Explain input basis and limitations">${esc(saved?.notes||'')}</textarea></label>`;
}
function devBind(id,action,numbers){
 $(id).onsubmit=e=>{e.preventDefault();const inputs=Object.fromEntries(new FormData(e.currentTarget));for(const n of numbers)inputs[n]=Number(inputs[n]);busy(async()=>{await mutate(action,{inputs});toast('Scenario saved in case history.');});};
}
function devGaps(result){
 return `<div class="notice"><strong>Research progression held</strong><p>${esc(result.hold_reason)}</p></div>
 <details open><summary>Uncertainty, evidence and remaining questions</summary><ul>${result.uncertainty.map(x=>'<li>'+esc(x)+'</li>').join('')}${(result.study_evidence_gaps||[]).map(x=>'<li>'+esc(x)+'</li>').join('')}</ul>
 ${result.flags.length?'<h5>Inherited C6 follow-up flags</h5><ul>'+result.flags.map(x=>'<li>'+esc(x.title)+': '+esc(x.reason)+'</li>').join('')+'</ul>':''}
 <p>${result.references.map(x=>'<a href="'+esc(safeURL(x))+'" target="_blank" rel="noopener">Method reference ↗</a>').join(' · ')}</p></details>`;
}
function devPlot(id,curve,series,yLabel,maxY=1){
 const canvas=$(id);if(!canvas)return;const ctx=canvas.getContext('2d'),w=canvas.width,h=canvas.height;
 const l=66,r=w-18,t=25,b=h-42,maxX=curve.at(-1).time_h;
 ctx.clearRect(0,0,w,h);ctx.font='12px Segoe UI';ctx.textAlign='right';ctx.fillStyle='#254738';
 for(let i=0;i<=4;i++){let y=b-(b-t)*i/4;ctx.strokeStyle='#dce8dc';ctx.beginPath();ctx.moveTo(l,y);ctx.lineTo(r,y);ctx.stroke();ctx.fillText(devNum(maxY*i/4),l-8,y+4);}
 ctx.textAlign='center';for(let i=0;i<=4;i++){let x=l+(r-l)*i/4;ctx.fillText(devNum(maxX*i/4),x,b+18);}
 ctx.fillText('Time (h)',(l+r)/2,h-5);ctx.textAlign='left';ctx.fillText(yLabel,l,14);
 for(const [key,color] of series){ctx.strokeStyle=color;ctx.lineWidth=2.8;ctx.beginPath();curve.forEach((row,i)=>{let x=l+row.time_h/maxX*(r-l),y=b-row[key]/maxY*(b-t);i?ctx.lineTo(x,y):ctx.moveTo(x,y);});ctx.stroke();}
}
function renderFormulation(){
 const h=current.formulation_input,r=current.formulation;
 $('processPanel').innerHTML=`<div class="section-top"><div><div class="panel-kicker">PROCESS 07 · C6 → C7</div><h3>Formulation &amp; manufacturing simulation</h3><p class="subtle">Explore hypothetical batch recovery and first-order release. No manufacturing recipe or verified product is generated.</p></div><span class="pill">${r?'SAVED':'DRAFT'}</span></div>`+
 (!h?`<div class="notice">Complete Process 6 and save formulation inputs for a selected compound.</div><button class="button primary" id="goSix">Go to Process 6 →</button>`:
 `<h4>Candidate: ${esc(h.compound.name)}</h4><p class="subtle">C6 ADMET source revision ${esc(h.input_revision)} · ${esc(h.model)} ${esc(h.model_version)}. Endpoint predictions are not manufacturing parameters.</p>
 <dl>${h.estimates.map(x=>'<div class="summary-row"><dt>'+esc(x.name)+'</dt><dd>'+esc(x.status==='modeled'?devNum(x.value)+' '+(x.units||''):'Unavailable')+'</dd></div>').join('')}</dl>
 ${h.production_context?'<details><summary>Process 4 production context (not an automatic mass conversion)</summary><pre style="white-space:pre-wrap">'+esc(JSON.stringify(h.production_context,null,2))+'</pre></details>':''}
 <form id="formulationScenario"><h4>Batch assumptions</h4><p class="subtle">Enter explicit values; fractions are between 0 and 1. Input mass is hypothetical active material, not plant biomass or a patient dose.</p><div class="field-grid">
 ${devField('input_mass_g','Input active mass (g)',0.000001,1e6,r?.assumptions)}
 ${devField('active_fraction','Target active fraction of hypothetical product',0.000001,1,r?.assumptions)}
 ${devField('recovery_low','Recovery fraction · low',0,1,r?.assumptions)}
 ${devField('recovery_nominal','Recovery fraction · nominal',0,1,r?.assumptions)}
 ${devField('recovery_high','Recovery fraction · high',0,1,r?.assumptions)}
 ${devField('release_half_time_h','Assumed release half-time (h)',0.1,100,r?.assumptions)}
 </div>${devEvidence(r?.assumptions)}<button class="button primary" type="submit">Simulate batch &amp; release</button></form>
 ${r?`<h4>Batch sensitivity results</h4><div class="research-table-wrap"><table class="research-table"><thead><tr><th>Scenario</th><th>Recovered active (g)</th><th>Active lost (g)</th><th>Product mass (g)</th><th>Other material (g)</th></tr></thead><tbody>${r.batches.map(x=>'<tr><th>'+esc(x.scenario)+'</th>'+['recovered_active_g','active_lost_g','formulated_product_g','other_material_g'].map(k=>'<td>'+devNum(x[k])+'</td>').join('')+'</tr>').join('')}</tbody></table></div>
 <h4>Hypothetical release curve</h4><canvas id="releasePlot" width="680" height="245" style="width:100%;height:auto" role="img" aria-label="Idealized released fraction over time; approaches one"></canvas><p class="subtle">Model: released fraction = 1 − exp(−ln(2) × time / half-time). Curve values are included in JSON export.</p>${devGaps(r)}<button id="goEight" class="button primary">Continue to Process 8 →</button>`:''}`);
 bind('goSix',async()=>{step=6;render()});bind('goEight',async()=>{step=8;render()});
 if(h)devBind('formulationScenario','formulation',['input_mass_g','active_fraction','recovery_low','recovery_nominal','recovery_high','release_half_time_h']);
 if(r)devPlot('releasePlot',r.release_curve,[['released_fraction','#267756']],'Released fraction');
}
function renderNonclinical(){
 const f=current.formulation,r=current.nonclinical;
 $('processPanel').innerHTML=`<div class="section-top"><div><div class="panel-kicker">PROCESS 08 · C7 → C8</div><h3>Nonclinical study simulation</h3><p class="subtle">Compare normalized exposure after hypothetical first-order transfer and elimination. This is not a species-specific PK model or laboratory study.</p></div><span class="pill">${r?'SAVED':'DRAFT'}</span></div>`+
 (!f?`<div class="notice">Save Process 7 batch and release results first.</div><button id="goSeven" class="button primary">Go to Process 7 →</button>`:
 `<h4>${esc(f.compound.name)}</h4><p class="subtle">C7 release half-time: ${devNum(f.assumptions.release_half_time_h)} h (effective input assumption). C6 toxicity flags remain attached.</p>
 <form id="nonclinicalScenario"><h4>Virtual nonclinical model assumptions</h4><p class="subtle">Supply independent transfer fractions, not ADMET classification scores. Model amount is normalized to one virtual input unit; no dose is entered.</p><div class="field-grid">
 ${devField('transfer_fraction_low','Transfer fraction · low',0,1,r?.assumptions)}
 ${devField('transfer_fraction_nominal','Transfer fraction · nominal',0,1,r?.assumptions)}
 ${devField('transfer_fraction_high','Transfer fraction · high',0,1,r?.assumptions)}
 ${devField('elimination_half_time_h','Assumed elimination half-time (h)',0.1,100,r?.assumptions)}
 ${devField('duration_h','Simulation duration (h)',1,240,r?.assumptions)}
 </div>${devEvidence(r?.assumptions)}<button class="button primary" type="submit">Simulate virtual exposure</button></form>
 ${r?`<h4>Normalized exposure sensitivity</h4><canvas id="exposurePlot" width="680" height="245" style="width:100%;height:auto" role="img" aria-label="Low, nominal and high normalized exposure curves"></canvas><p><span style="color:#176944">● Nominal</span> · <span style="color:#2365ac">● Low</span> · <span style="color:#a66b19">● High</span></p>
 <div class="research-table-wrap"><table class="research-table"><thead><tr><th>Scenario</th><th>Peak fraction</th><th>Peak time (h)</th><th>AUC (fraction·h)</th></tr></thead><tbody>${r.metrics.map(x=>'<tr><th>'+esc(x.scenario)+'</th><td>'+devNum(x.peak_fraction)+'</td><td>'+devNum(x.peak_time_h)+'</td><td>'+devNum(x.auc_fraction_h)+'</td></tr>').join('')}</tbody></table></div>
 ${devGaps(r)}<p class="subtle">Processes 9 and 10 remain future work. C8 is not clearance to initiate a clinical trial.</p>`:''}`);
 bind('goSeven',async()=>{step=7;render()});
 if(f)devBind('nonclinicalScenario','nonclinical',['transfer_fraction_low','transfer_fraction_nominal','transfer_fraction_high','elimination_half_time_h','duration_h']);
 if(r)devPlot('exposurePlot',r.curve,[['low','#2365ac'],['high','#a66b19'],['nominal','#176944']],'Normalized amount',Math.max(0.01,...r.curve.map(x=>x.high)));
}
