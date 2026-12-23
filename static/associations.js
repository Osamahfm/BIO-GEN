function associationLauncher(c){
  const shared=c.diseases.filter(d=>d.linked.length===c.keys.length).length;
  return `<section class="assoc-launch">
    <div><span class="panel-kicker">TARGET EVIDENCE</span><h3>Disease associations</h3>
    <p>${c.diseases.length?`<b>${c.diseases.length}</b> conditions · <b>${shared}</b> linked through all ingredients`:'No links retrieved. Review Process 5 targets or enable online discovery in Process 6.'}</p></div>
    ${c.diseases.length?'<button type="button" class="button outline" id="browseLinks" aria-haspopup="dialog">Explore associations ↗</button>':''}
    </section>
    ${c.unavailable.length?`<p class="notice">Incomplete lookup for ${esc(c.unavailable.join(', '))}. Saved evidence retained.</p>`:''}`;
}

function bindAssociations(c,form){
  if(!c)return;
  const picker=form?.elements.namedItem('disease_id');
  const site=d=>d.site_label||d.sites.join(', ')||'Unmapped';
  const linked=d=>d.linked.length===c.keys.length;
  const names=keys=>keys.map(k=>esc(current.admet_runs[k].compound.name)).join(' + ');
  function updateButton(){
    const d=c.diseases.find(x=>x.id===picker.value);
    $('pickDisease').innerHTML=`<span>${d?esc(d.name):'Exploratory / unassigned'}</span><span>${d?'Change':'Choose condition'} ▾</span>`;
    $('clearDisease').hidden=!d;
  }
  let fallback=null;
  function choose(id,proposal){
    const inputs=Array.from(form.querySelectorAll('input[name=share]'));
    const original=inputs.map(i=>i.value);
    const split=proposal?.weights;
    if(split && !fallback)fallback=original;
    if(split||fallback){
      inputs.forEach((input,i)=>input.value=(split||fallback)[i]);
    }
    form.dataset.optimal=split?JSON.stringify(split):'';
    if(!split)fallback=null;
    if(picker.value!==id)form.elements.namedItem('site').value='';
    $('splitStatus').textContent=split?'NSGA-II applied · '+split.map((w,i)=>current.admet_runs[c.keys[i]].compound.name+' '+w+'%').join(' + ')+'. Edit any share to switch to manual.':
      id?(proposal?.reason||'No complete score for this condition. Manual shares only.'):'Exploratory · manual shares';

    picker.value=id;
    updateButton();
    picker.dispatchEvent(new Event('input',{bubbles:true}));
    picker.dispatchEvent(new Event('change',{bubbles:true}));
    $('pickDisease').scrollIntoView({block:'center'});
    $('pickDisease').focus({preventScroll:true});
  }
  if(picker){
    form.addEventListener('input',e=>{
      if(e.target.name==='share')fallback=null;
    });
    updateButton();
    $('pickDisease').onclick=openExplorer;
    $('clearDisease').onclick=()=>choose('');
  }
  if($('browseLinks'))$('browseLinks').onclick=openExplorer;

  async function openExplorer(){
    const weights=form?new FormData(form).getAll('share').map(Number):null;
    const saved=current.batch?.ingredients||[];
    const mix=weights||c.keys.map(k=>saved.find(i=>i.smiles===k)?.share??100/c.keys.length);
    const caption=c.keys.map((k,i)=>esc(current.admet_runs[k].compound.name)+' '+Number(mix[i].toFixed(4))+'%').join(' · ');
    const ranks=new Map(), single=new Map();
    for(const d of c.diseases){
      const scores=Object.values(d.scores||{}).filter(v=>Number.isFinite(v)&&v>=0&&v<=1);
      if(scores.length)single.set(d.id,Math.max(...scores));
    }
    let warning='';
    let searchWeights=weights;
    const revision=current.revision;
    try{
      if(mix.some(v=>v<=0||!Number.isFinite(v))||Math.abs(mix.reduce((a,b)=>a+b,0)-100)>1e-6)
        {searchWeights=null;warning='Invalid draft shares. Using the saved or equal-share baseline until you select a condition.';}
      const rows=await loadAssociationRanks(searchWeights);
      rows.forEach((r,i)=>ranks.set(r.id,{...r,rank:i+1}));
    }catch(err){warning=err.message}
    if(current?.combination!==c||current.revision!==revision||document.querySelector('.assoc-modal'))return;
    const optimized=new Map(),positions=new Map();
    function inlineSplit(id){
      const item=optimized.get(id);
      if(!item)return '';
      if(item.tied)return '<small class="assoc-weights">All splits tied · no preferred percentages</small>';
      if(!item.weights)return '<small>Split unavailable</small>';
      return '<small class="assoc-weights">'+item.weights.map((w,i)=>
        `<span>${names([c.keys[i]])} <b>${w}%</b></span>`).join('')+'</small>';
    }
    function resultMarkup(id,detail=false){
      const item=optimized.get(id);
      if(!item)return detail?'Comparing splits…':'…';
      if(item.tied)return detail?esc(item.reason):item.optimized.toFixed(4)+' =';
      if(item.reason)return detail?esc(item.reason):'—';
      const shares=item.weights.map((w,i)=>names([c.keys[i]])+' '+w+'%').join(' · ');
      const delta=(item.difference>0?'+':'')+item.difference.toFixed(4);
      if(detail)return `<b>NSGA-II balanced split</b><br>${shares}<br>Index change ${delta} · ${item.verification?'Checked all 99 splits':'Checked each share cap'}`;
      return item.optimized.toFixed(4);
    }
    function scoreBadge(d){
      const r=ranks.get(d.id);
      if(r)return `<span class="assoc-scores"><span class="assoc-score"><b>${r.score.toFixed(4)}</b><small>Current</small></span>
        <span class="assoc-score optimized"><b data-opt="${esc(d.id)}">${resultMarkup(d.id)}</b><small>Optimized</small></span></span>`;
      const best=single.get(d.id);
      return `<span class="assoc-score partial"><b>${best==null?'—':best.toFixed(4)}</b><small>${best==null?'Unscored':'Target only'}</small></span>`;
    }
    const dialog=document.createElement('dialog');
    dialog.className='assoc-modal';
    dialog.setAttribute('aria-labelledby','assocHeading');
    const all=[...c.diseases];
    function sortResults(){
      all.sort((a,b)=>{
        const x=optimized.get(a.id)?.optimized,y=optimized.get(b.id)?.optimized;
        if(Number.isFinite(x)||Number.isFinite(y)){
          return (y??-1)-(x??-1)||a.name.localeCompare(b.name)||a.id.localeCompare(b.id);
        }
        return Number(linked(b))-Number(linked(a))||(single.get(b.id)??-1)-(single.get(a.id)??-1)||a.name.localeCompare(b.name);
      });
      all.forEach((d,i)=>{if(Number.isFinite(optimized.get(d.id)?.optimized))positions.set(d.id,i+1)});
    }
    const count=all.filter(linked).length;
    const scope=[['All',all.length],['All ingredients',count],['Partial links',all.length-count]];
    dialog.innerHTML=`<div class="assoc-inner"><div class="assoc-head"><div><span class="panel-kicker">EVIDENCE EXPLORER</span>
      <h2 id="assocHeading">Disease associations</h2></div><button type="button" aria-label="Close disease explorer" class="assoc-x">×</button></div>
      <div class="assoc-mix" role="status">${warning?esc(warning):`<b>Optimized score ↓ · Current shares</b> &nbsp; ${caption}`}</div>
      <div class="assoc-controls"><input type="search" autofocus aria-label="Search disease or body site" placeholder="Search a condition, organ or target…">
      <select aria-label="Filter by body context"><option value="">All body sites</option>
      ${[...new Set(all.map(site))].sort((a,b)=>a.localeCompare(b)).map(x=>`<option>${esc(x)}</option>`).join('')}</select></div>
      <div class="assoc-tabs">${scope.map(([text,num],i)=>`<button type="button" data-scope="${i}">${text} <small>${num}</small></button>`).join('')}</div>
      <div class="assoc-progress" role="status"></div><div class="assoc-list"></div>
      <div class="assoc-pages"><span aria-live="polite"></span><button type="button" aria-label="Previous conditions">←</button><button type="button" aria-label="Next conditions">→</button></div>
      <div class="assoc-note">Current scores use your shares. NSGA-II balances association strength, sensitivity to weaker links when model scores are complete, and the largest share, so the optimized score can be lower. Percentages are model scenarios. Target-only links are unranked. Scores do not establish benefit or safety.</div></div>`;
    document.body.append(dialog);
    dialog.onclose=()=>dialog.remove();
    const find=s=>dialog.querySelector(s);
    const query=find('input'),area=find('select'),list=find('.assoc-list');
    const [prev,next]=dialog.querySelectorAll('.assoc-pages button');
    const tabs=[...dialog.querySelectorAll('[data-scope]')];
    let filter=0,page=0;
    const targets=new Map();
    for(const k of c.keys)for(const t of current.admet_runs[k].shortlisted_targets)targets.set(t.id,t.name);
    const index=new Map(all.map(d=>[d.id,[d.name,site(d),d.id,...d.areas,...d.indirect,...Object.keys(d.targets).flatMap(t=>[t,targets.get(t)])].join(' ').toLowerCase()]));
    function details(d){
      const r=ranks.get(d.id);
      return `<div class="assoc-info"><p>${r?`<b>Current rank #${r.rank}</b> · weighted ${r.score.toFixed(4)} · equal shares ${r.equal.toFixed(4)} (#${r.baseline})<br>Weakest to strongest target choices · ${r.low.toFixed(4)}–${r.peak.toFixed(4)} (ranks #${r.low_rank} / #${r.peak_rank}). These are sensitivity scenarios.`:`<b>Unranked</b> · ${warning?'Blend ranking unavailable.':'A scored link is required for every ingredient.'}`}</p>${r?`<p class="assoc-split" data-split="${esc(d.id)}">${resultMarkup(d.id,true)}</p>`:''}<p><b>Body context</b> ${esc(site(d))} · ${esc(d.site_basis||'Unspecified')}</p>
        <p><b>Sources</b> C5 evidence${c.searched?` + up to ${c.search_limit||10} Open Targets links per target`:' · online discovery off'}</p>
        <p><b>Indirect locations</b> ${esc(d.indirect.join(', ')||'None listed')}</p>
        <p><b>Therapeutic areas</b> ${esc(d.areas.join(', ')||'Unmapped')}</p>
        <p><b>Linked ingredients</b> ${names(d.linked)}</p>
        <p><b>Activity records</b> ${names(d.activity)||'None retrieved'}</p>
        ${Object.entries(d.targets).map(([tid,g])=>`<p><a target="_blank" rel="noopener" href="https://platform.opentargets.org/evidence/${encodeURIComponent(g)}/${encodeURIComponent(d.id)}">${esc(targets.get(tid)||tid)} ↗</a> · ${Number.isFinite(d.scores?.[tid])?d.scores[tid].toFixed(4)+" · ":""}${names(d.linked.filter(k=>current.admet_runs[k].shortlisted_targets.some(t=>t.id===tid)))}</p>`).join('')}
        ${d.site_reference?`<a href="${esc(safeURL(d.site_reference))}" target="_blank" rel="noopener">Anatomy source ↗</a>`:''}</div>`;
    }
    function paint(){
      const q=query.value.trim().toLowerCase();
      const rows=all.filter(d=>(!filter||linked(d)===(filter===1))&&(!area.value||site(d)===area.value)&&index.get(d.id).includes(q));
      const start=page*5,view=rows.slice(start,start+5);
      tabs.forEach((b,i)=>b.setAttribute('aria-pressed',String(i===filter)));
      if(optimized.size<ranks.size){
        list.innerHTML='<p class="assoc-loading">Calculating optimized scores before ranking…</p>';
        prev.disabled=next.disabled=true;
        find('.assoc-pages span').textContent='';
        return;
      }
      list.innerHTML=view.map((d,i)=>`<div class="assoc-row">
        <details><summary>${positions.has(d.id)?`<span class="assoc-rank">#${positions.get(d.id)}</span>`:''}<span class="assoc-title"><strong>${esc(d.name)}</strong><small>${esc(site(d))} · ${d.linked.length}/${c.keys.length} linked · ${d.activity.length} with records</small>${inlineSplit(d.id)}</span>${scoreBadge(d)}</summary>${details(d)}</details>
        ${picker?`<button type="button" data-choice="${i}" aria-label="Select ${esc(d.name)}">${picker.value===d.id?'Selected':'Select'}</button>`:''}</div>`).join('')||
        '<p>No matching conditions. <button type="button" class="assoc-reset">Clear filters</button></p>';
      list.scrollTop=0;
      find('.assoc-pages span').textContent=rows.length?`${start+1}–${start+view.length} of ${rows.length} conditions`:'0 conditions';
      prev.disabled=!page;
      next.disabled=start+5>=rows.length;
      list.querySelectorAll('[data-choice]').forEach(b=>b.onclick=()=>{const id=view[+b.dataset.choice].id;dialog.close();choose(id,optimized.get(id))});
      list.querySelectorAll('details').forEach(el=>el.ontoggle=()=>{
        if(el.open){
          list.querySelectorAll('details[open]').forEach(other=>{if(other!==el)other.open=false});
          el.scrollIntoView({block:'nearest'});
        }
      });
      if(find('.assoc-reset'))find('.assoc-reset').onclick=()=>{query.value='';area.value='';filter=0;page=0;paint();query.focus()};
    }
    tabs.forEach((b,i)=>b.onclick=()=>{filter=i;page=0;paint()});
    query.oninput=area.onchange=()=>{page=0;paint()};
    prev.onclick=()=>{page--;paint()};
    next.onclick=()=>{page++;paint()};
    find('.assoc-x').onclick=()=>dialog.close();
    dialog.onclick=e=>{if(e.target===dialog)dialog.close()};
    async function optimizeAll(){
      const status=find('.assoc-progress');
      const pending=new Set(ranks.keys());
      if(!pending.size){status.hidden=true;sortResults();paint();return}
      const caseId=current.id;
      status.textContent='NSGA-II · Comparing ingredient shares…';
      while(pending.size&&dialog.open){
        const ids=[...pending].slice(0,5);
        try{
          const results=await api(`/api/cases/${caseId}/association-search`,{
            method:'POST',headers:{'Content-Type':'application/json'},
            body:JSON.stringify({revision,weights:searchWeights,disease_ids:ids})
          });
          if(!dialog.open)return;
          for(const id of ids){
            optimized.set(id,results[id]||{reason:'Result unavailable.'});
            pending.delete(id);
          }
        }catch(error){
          for(const id of pending)optimized.set(id,{reason:error.message});
          pending.clear();
          status.textContent='Comparison interrupted. '+error.message;
        }
        const completed=[...optimized.values()].filter(x=>!x.reason).length;
        const ties=[...optimized.values()].filter(x=>x.tied).length;
        if(!status.textContent.startsWith('Comparison interrupted'))
          status.textContent=`NSGA-II · ${completed} optimized${ties?' · '+ties+' tied':''} · ${optimized.size}/${ranks.size} checked${pending.size?'…':picker?' · Select to apply available percentages':' · Preview only'}`;
      }
      sortResults();
      paint();
    }
    paint();
    dialog.showModal();
    optimizeAll();
  }
}
