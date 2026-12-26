// The scenario screen and tablet optimizer use separate percentage bases.
function tabletStudioMarkup(){
  return `<section class="tablet-lab" aria-label="Tablet formulation experiment">
    <div class="tablet-intro"><div class="panel-kicker">SYNTHETIC EXPERIMENT</div>
      <h4>Explore tablet performance</h4>
      <p>Compare release at 45 minutes, resistance to breaking and weight lost through abrasion.</p>
      <div class="tablet-controls"><label>Optimization goal<select id="tabletMode">
        <option value="tradeoff">Balance all three properties</option>
        <option value="release">Maximize release at 45 minutes</option>
      </select></label><button class="button primary" type="button" id="runTablet">Run optimization →</button></div>
      <div id="tabletState" role="status"></div>
    </div>
    <div id="tabletResults"></div>
    <details><summary>Model assumptions and source</summary>
      <p>Each synthetic tablet contains 30% active blend and 70% excipients by mass. Changing the active split updates the ingredient breakdown. All blends share the same illustrative response curves.</p>
      <p>HPMC (hypromellose) 0–20%, MCC (microcrystalline cellulose) 20–60%, CCS (croscarmellose sodium) 1–8%, MgSt (magnesium stearate) 0.25–2%. PVP K30 (povidone) fills the remaining mass within 0–10%.</p>
      <p>Gaussian processes start with 10 simulated observations and select 6 additional experiments from a pool of 192. LogEI targets higher Q45. qLogNEHVI favors higher release and hardness and lower friability. The balanced pick minimizes distance to the best observed values after scaling each range equally.</p>
      <a href="https://github.com/mondalsou/formulation-bayesian-optimization" target="_blank" rel="noopener">Reference project ↗</a>
    </details>
  </section>`;
}

function tabletPlot(study,selected){
  const release=study.mode==='release';
  const left=52, bottom=213, width=388, height=185;
  const x=index=>left+width*(index+0.5)/study.rows.length;
  const y=value=>bottom-height*value/100;
  let peak=0;
  const trend=study.rows.map((row,i)=>{
    peak=Math.max(peak,row.q45);
    return x(i)+','+y(peak);
  });
  return `<figure class="tablet-plot">
    <figcaption>${release?'Best release so far':'Dissolution and tablet hardness'}</figcaption>
    <svg viewBox="0 0 464 255" role="img" aria-label="Simulated formulation results. All values are available in the experiment log.">
      ${[0,25,50,75,100].map(v=>`<path d="M52 ${y(v)}h388" stroke="#d9e6de"/><text x="44" y="${y(v)+4}" text-anchor="end">${v}%</text>`).join('')}
      <text x="52" y="15">Q45</text>
      ${release?`<polyline points="${trend.join(' ')}" stroke="#196853" stroke-width="2.5" fill="none"/>`:''}
      ${[0,1,2,3,4].map(i=>`<text x="${release?x(Math.round(i*(study.rows.length-1)/4)):left+width*i/4}" y="230" text-anchor="middle">${release?Math.round(i*(study.rows.length-1)/4)+1:25*i}</text>`).join('')}
      <text x="246" y="249" text-anchor="middle">${release?'Experiment number':'Hardness (arbitrary units)'}</text>
      ${study.rows.map((row,i)=>{
        const cx=release?x(i):left+width*row.hardness/100;
        const cy=y(row.q45);
        return `<g data-tablet-point="${i}"><title>Run ${i+1} · Q45 ${row.q45}% · hardness ${row.hardness} · friability ${row.friability}%</title>
          ${selected===i?`<circle cx="${cx}" cy="${cy}" r="10" fill="none" stroke="#154039" stroke-width="2"/>`:''}
          <circle cx="${cx}" cy="${cy}" r="5.5" stroke="white" fill="${i<study.initial?'#7288a2':'#167658'}"/></g>`;
      }).join('')}
    </svg>
    <small>Blue · initial design &nbsp; Green · optimizer picks &nbsp; Ring · selected run</small>
  </figure>`;
}

function tabletResults(study,index){
  const row=study.rows[index];
  const initial=Math.max(...study.rows.slice(0,study.initial).map(r=>r.q45));
  const best=Math.max(...study.rows.map(r=>r.q45));
  const fields=Object.keys(row.excipients);
  return `<div class="tablet-controls"><label>Selected experiment<select id="tabletChoice">
    ${study.rows.map((r,i)=>`<option value="${i}" ${i===index?'selected':''}>Run ${i+1} · ${r.q45}% Q45${i===study.recommended?' · Suggested':''}${r.pareto?' · Pareto':''}</option>`).join('')}</select></label>
    <button class="button outline" type="button" id="tabletPick">Use suggested run</button></div>
    <div class="tablet-outcomes">${[['Q45 · dissolved',row.q45+'%'],['Hardness',row.hardness+' a.u.'],['Friability',row.friability+'%']].map(([k,v])=>`<div><small>${k}</small><strong>${v}</strong></div>`).join('')}</div>
    ${tabletPlot(study,index)}
    <p>Highest Q45 across runs · ${initial}% initially → ${best}% after optimization.</p>
    <h4>Tablet composition by mass</h4>
    <div class="tablet-parts">${[['Active blend',study.active_percent],...Object.entries(row.excipients)].map(([key,value],i)=>`<div><i style="background:${shareColor(i)}"></i>${esc(key)} <b>${value}%</b></div>`).join('')}</div>
    <details><summary>Experiment log · ${study.rows.length} runs · ${esc(study.method)}</summary>
    <p>Pareto marks trials where improving one objective requires a trade-off among the tested runs. Percentages include the fixed 30% active blend.</p>
    ${studyTable(['Run','Source','Q45 (%)','Hardness (a.u.)','Friability (%)','Pareto',...fields.map(k=>k+' (%)')],study.rows.map((r,i)=>[i+1,i<study.initial?'Initial':'Bayesian',r.q45,r.hardness,r.friability,r.pareto?'Yes':'—',...fields.map(k=>r.excipients[k])]))}
    <button type="button" class="button outline" id="tabletExport">Download experiments CSV</button></details>`;
}

function bindTabletStudio(form,saved,preview){
  const host=$('tabletStudy');
  host.innerHTML=tabletStudioMarkup();
  const mode=$('tabletMode'),run=$('runTablet'),output=$('tabletResults'),status=$('tabletState');
  const caseRef=current;
  let study=saved,index=saved?.selected,request=0;
  mode.value=saved?.mode||'tradeoff';
  function selectRow(i){
    index=i;
    output.innerHTML=tabletResults(study,index);
    $('tabletChoice').onchange=e=>selectRow(Number(e.target.value));
    $('tabletPick').onclick=()=>selectRow(study.recommended);
    output.querySelectorAll('[data-tablet-point]').forEach(point=>{
      point.onclick=()=>selectRow(Number(point.dataset.tabletPoint));
    });
    $('tabletExport').onclick=()=>{
      const columns=Object.keys(study.rows[0].excipients);
      const rows=study.rows.map((r,j)=>[j+1,study.method,study.seed,j<study.initial?'initial':'bayesian',j===index,r.pareto,r.q45,r.hardness,r.friability,study.active_percent,...columns.map(k=>r.excipients[k])]);
      const csv=[['run','method','seed','source','selected','pareto','Q45_pct','hardness_au','friability_pct','active_pct',...columns],...rows].map(r=>r.join(',')).join('\r\n');
      const link=document.createElement('a');
      link.href=URL.createObjectURL(new Blob([csv],{type:'text/csv'}));
      link.download='BIO-GEN-synthetic-tablets.csv';
      link.click();
      setTimeout(()=>URL.revokeObjectURL(link.href),1000);
    };
    status.textContent=study.method+' · Seed '+study.seed+' · Run '+(i+1)+' selected for saving';
    preview();
  }
  function sync(){
    const tablet=form.elements.namedItem('form').value==='Tablet';
    host.hidden=!tablet;
    if(!tablet)return;
    if(study?.mode===mode.value)selectRow(index);
    else{
      output.replaceChildren();
      status.textContent='Run the synthetic study before saving a tablet.';
    }
  }
  mode.onchange=()=>{request++;run.disabled=false;sync();preview()};
  run.onclick=async()=>{
    const id=++request;
    run.disabled=true;
    status.textContent='Fitting models and comparing tablet designs…';
    try{
      const result=await api('/api/cases/'+caseRef.id+'/tablet-experiment',{method:'POST',
        headers:{'Content-Type':'application/json'},body:JSON.stringify({revision:caseRef.revision,mode:mode.value})});
      if(id!==request||!form.isConnected||caseRef!==current)return;
      study=result;
      selectRow(study.recommended);
    }catch(error){
      if(id===request)status.textContent=error.message;
    }finally{
      if(id===request)run.disabled=false;
    }
  };

  sync();
  return {
    sync,
    selection(){
      if(host.hidden)return {};
      return study?.mode===mode.value?{tablet_mode:study.mode,tablet_index:index}:null;
    },
    changed(){
      return !host.hidden && (mode.value!==(saved?.mode||'tradeoff') || index!==saved?.selected);
    }
  };
}
