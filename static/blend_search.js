function bindBlendSearch(form){
  const picker=form.elements.namedItem('disease_id');
  const box=$('searchResult'), button=$('searchAgain');
  const inputs=Array.from(form.querySelectorAll('input[name=share]'));
  let request=0,timer;
  function compare(delay){
    clearTimeout(timer);
    const seq=++request;
    const weights=inputs.map(i=>i.valueAsNumber);
    const disease_id=picker.value;
    button.disabled=true;
    if(!disease_id){box.textContent='Choose a disease above to start the search automatically.';return}
    if(weights.some(x=>!Number.isFinite(x)||x<=0)||Math.abs(weights.reduce((a,b)=>a+b,0)-100)>1e-6){
      box.textContent='Set positive shares totaling 100% before comparing.';return;
    }
    const d=current.combination.diseases.find(x=>x.id===disease_id);
    if(d.linked.length!==weights.length){
      box.textContent='Only some ingredients have target links. Choose a condition under “All ingredients” to compare shares.';return;
    }
    const id=current.id, revision=current.revision;
    box.textContent='NSGA-II is comparing whole-percent splits…';
    timer=setTimeout(async()=>{
      if(!box.isConnected||seq!==request)return;
      try{
        const result=await api(`/api/cases/${id}/blend-search`,{method:'POST',
          headers:{'Content-Type':'application/json'},body:JSON.stringify({revision,disease_id,weights})});
        if(seq!==request||!box.isConnected||revision!==current.revision||id!==current.id)return;
        renderSearch(box,result,weights=>{
          inputs.forEach((input,i)=>input.value=weights[i]);
          form.dataset.optimal=JSON.stringify(result.balanced.weights);
          inputs[0].dispatchEvent(new Event('input',{bubbles:true}));
        });
      }catch(err){if(seq===request)box.textContent=err.message}
      finally{if(seq===request)button.disabled=false}
    },delay);
  }
  picker.addEventListener('change',()=>compare(0));
  inputs.forEach(i=>i.addEventListener('input',()=>compare(450)));
  button.onclick=()=>compare(0);
  compare(0);
}

function renderSearch(box,r,apply){
  const best=r.balanced,front=r.front,first=front[0],last=front[front.length-1];
  const split=row=>row.weights.map((w,i)=>`${esc(r.ingredients[i])} ${w}%`).join(' · ');
  const score=row=>row.score.toFixed(4);
  const flags=Object.entries(r.flags).map(([id,num])=>`${esc(id)} × ${num}`).join(', ')||'None flagged';
  const index=front.findIndex(x=>x.weights.join()===best.weights.join());
  const point=x=>[30+370*(x.largest-first.largest)/(last.largest-first.largest||1),116-96*(x.score-first.score)/(last.score-first.score||1)];
  const v=r.verification;
  box.innerHTML=`<div class="study-context"><div class="panel-kicker">${esc(r.name)} · ${esc(r.anatomy.label)}</div>
    <h3>Balanced scenario</h3><strong>${split(best)}</strong>
    <p>Association index ${score(best)} · current inputs ${score(r.baseline)}</p>
    <button type="button" class="button primary" id="tryBalanced" ${best.weights.every((x,i)=>x===r.baseline.weights[i])?'disabled':''}>${best.weights.every((x,i)=>x===r.baseline.weights[i])?'Balanced shares applied':'Apply balanced shares'}</button></div>
    <p class="notice">${r.records}/${r.ingredients.length} ingredients with retrieved activity records for this condition. Ingredient flags: ${flags}. This search cannot estimate treatment benefit, dose, interactions or safety. No changes are saved automatically.</p>
    <h4>Association versus largest ingredient share</h4>
    <p>Higher curves indicate a higher target index. Moving right puts more weight on a single ingredient. Each dot is a trade-off.</p>
    <svg viewBox="0 0 430 148" style="display:block;width:100%;max-width:610px" role="img" aria-label="Trade-offs from ${first.largest}% to ${last.largest}% largest share">
      <path d="M30 14V116H405" fill="none" stroke="#b8cec7"/>
      <polyline points="${front.map(x=>point(x).join(',')).join(' ')}" fill="none" stroke="#327b60" stroke-width="2"/>
      ${front.map(x=>`<circle cx="${point(x)[0]}" cy="${point(x)[1]}" r="2.3" fill="#327b60"/>`).join('')}
      <circle id="selectedPoint" r="5" fill="#e58128" stroke="white" stroke-width="1.5"/>
      <g font-size="11" fill="#335c4e"><text x="30" y="136">${first.largest}%</text><text x="400" text-anchor="end" y="136">${last.largest}%</text><text x="215" text-anchor="middle" y="136">Largest share</text><text x="38" y="17">${score(last)} maximum index</text></g></svg>
    <label>Explore ${front.length} trade-offs<input type="range" id="tradeIndex" min="0" max="${front.length-1}" step="1" value="${index}" style="width:100%;accent-color:#267353"></label>
    <p id="tradeCaption"></p><button type="button" class="button outline" id="tryTrade">Preview selected shares</button>
    <details><summary>Method, scores and verification</summary>
      <p>NSGA-II · population ${r.population} · ${r.generations} generations · seed ${r.seed} · ${r.evaluated} distinct allocations. Every ingredient keeps at least 1% on a whole-percent grid. This is a modeling constraint.</p>
      <p>Each ingredient averages its scored associations using relative prediction scores, or equal weights when incomplete. The search favors a higher weighted geometric index and a smaller maximum share. ${best.harmonic!=null?'It also maximizes the harmonic mean, which emphasizes weaker links. Balanced harmonic index '+best.harmonic.toFixed(4)+'.':'The harmonic objective is disabled because prediction weights are incomplete.'} The balanced choice minimizes the largest relative loss over these objectives. These are research assumptions. Safety is evaluated separately.</p>
      ${studyTable(['Ingredient','Strongest target','Scored paths','Mean association'],r.ingredients.map((name,i)=>[name,r.targets[i],r.paths[i].count,r.scores[i].toFixed(4)]))}
      <p>${v?`Checked all ${v.count} splits. NSGA-II found ${v.found} of ${v.total} trade-offs. ${v.matched?'The balanced split matched the exhaustive check.':'The exhaustive check corrected the choice.'} The chart uses the verified set.`:'Checked each feasible maximum share by allocating remaining points in descending association order.'}</p>
    </details>`;
  const slider=$('tradeIndex');
  slider.oninput=()=>{
    const choice=front[Number(slider.value)], [x,y]=point(choice);
    $('selectedPoint').setAttribute('cx',x);
    $('selectedPoint').setAttribute('cy',y);
    $('tradeCaption').innerHTML=`${split(choice)} · index ${score(choice)}`;
  };
  slider.oninput();
  $('tryBalanced').onclick=()=>apply(best.weights);
  $('tryTrade').onclick=()=>apply(front[Number(slider.value)].weights);
}
