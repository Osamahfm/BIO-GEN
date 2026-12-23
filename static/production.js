const productionNumber = new Intl.NumberFormat(undefined, { maximumFractionDigits: 6 });
const signedProductionNumber = new Intl.NumberFormat(undefined, {
  maximumFractionDigits: 6, signDisplay: 'exceptZero',
});

function productionBottleneck(row, assumptions) {
  const supply = assumptions.precursor_capacity;
  const baselineCapacity = assumptions.reaction_capacity ?? assumptions.egs1_capacity;
  if (![supply, baselineCapacity, row.capacity_factor, row.flux].every(Number.isFinite)) return '';
  const capacity = baselineCapacity * row.capacity_factor;
  const tolerance = 1e-6;
  if (Math.abs(row.flux - Math.min(supply, capacity)) > tolerance) return '';
  const format = value => productionNumber.format(value);
  if (capacity === 0) return 'Modeled reaction blocked';
  const explanation = Math.abs(supply - capacity) <= tolerance
    ? 'Both limits are equal'
    : capacity < supply ? 'Reaction capacity limits output' : 'Precursor supply limits output';
  return `${explanation} · capacity ${format(capacity)}, supply ${format(supply)}`;
}

function productionInsights(result) {
  const { scenarios, assumptions } = result;
  const baseline = scenarios.find(row => row.name === 'Baseline');
  const increased = scenarios.find(row => row.capacity_factor > 1);
  if (!baseline || !increased) return '';
  const [low, high] = assumptions.precursor_sensitivity_range;
  const comparisons = [
    ['Low', low, baseline.low_supply_flux, increased.low_supply_flux],
    ['Default', assumptions.precursor_capacity, baseline.flux, increased.flux],
    ['High', high, baseline.high_supply_flux, increased.high_supply_flux],
  ];
  if (comparisons.some(([, supply, from, to]) => ![supply, from, to].every(Number.isFinite))) return '';
  const gains = comparisons.map(([, , from, to]) => to - from);
  const tolerance = 1e-6;
  const format = value => productionNumber.format(value);
  const sensitive = Math.max(...gains) - Math.min(...gains) > tolerance;
  const noGain = comparisons.filter((_, index) => Math.abs(gains[index]) <= tolerance);
  let interpretation = 'The modeled change is similar at all three tested supply levels.';
  if (gains.every(gain => Math.abs(gain) <= tolerance)) {
    interpretation = 'Increasing reaction capacity gives no modeled gain at the tested supply levels.';
  } else if (sensitive && noGain.length && gains.some(gain => gain > tolerance)) {
    const levels = noGain.map(([, supply]) => format(supply)).join(' and ');
    interpretation = `The modeled gain disappears at the tested supply of ${levels}.`;
  } else if (sensitive) {
    interpretation = 'The size of the modeled gain changes with precursor supply.';
  }
  const nextCheck = sensitive
    ? 'Check precursor availability before assuming that increasing reaction capacity will improve production.'
    : 'Check the pathway capacity assumptions against measurements for the selected compound and plant part.';
  return `<section class="production-insights" aria-labelledby="productionInsightsTitle">
    <h5 id="productionInsightsTitle">What limits production?</h5>
    <p><strong>${interpretation}</strong> Compare baseline with increased reaction capacity at the same supply.</p>
    <dl class="production-insight-points">${comparisons.map(([label, supply, from, to], index) =>
      `<div><dt>${label} supply · ${format(supply)}</dt><dd>${format(from)} → ${format(to)} <small>(${signedProductionNumber.format(Number(gains[index].toFixed(6)))})</small></dd></div>`).join('')}</dl>
    <p class="production-insight-note"><strong>Next check</strong> ${nextCheck} The model uses illustrative limits and reports flux in arbitrary units.</p>
  </section>`;
}

function productionResults(result) {
  const { scenarios, assumptions, limitations } = result;
  const format = value => productionNumber.format(value);
  const axisMax = Math.max(1, ...scenarios.flatMap(row => [row.flux, row.low_supply_flux, row.high_supply_flux]));
  const ticks = [0, 1, 2, 3, 4].map(index => index * axisMax / 4);
  const [lowSupply, highSupply] = assumptions.precursor_sensitivity_range;
  const [summary, ...details] = limitations;
  const rows = scenarios.map(row => {
    const low = Math.min(row.low_supply_flux, row.high_supply_flux);
    const high = Math.max(row.low_supply_flux, row.high_supply_flux);
    const range = low === high ? format(low) : `${format(low)}–${format(high)}`;
    const delta = signedProductionNumber.format(row.delta);
    const bottleneck = productionBottleneck(row, assumptions);
    return `<div class="flux-row">
      <div class="flux-scenario"><h5>${esc(row.name)}</h5><span>Supply range <b>${range}</b></span>${bottleneck ? `<small class="production-bottleneck">${esc(bottleneck)}</small>` : ''}</div>
      <div class="flux-plot" aria-hidden="true" style="--flux:${100 * row.flux / axisMax}%;--low:${100 * low / axisMax}%;--spread:${100 * (high - low) / axisMax}%">
        <div class="flux-track"><span></span></div>
        <div class="flux-range"><span></span></div>
      </div>
      <div class="flux-value"><strong>${format(row.flux)}</strong>
        <small>${row.name === 'Baseline' ? 'Reference' : `${delta} vs baseline`}</small>
      </div>
    </div>`;
  }).join('');

  return `<section class="production-results" aria-labelledby="productionResultsTitle">
    <div class="flux-heading">
      <div><p>${esc(result.name || result.target.name)} · ${esc(result.gene || result.enzyme)}</p>
      <h4 id="productionResultsTitle">Modeled production by scenario</h4></div>
      <span>${esc(result.method)}</span>
    </div>
    <div class="flux-body">
      <details class="p4-more"><summary>Supply sensitivity and limits</summary>${productionInsights(result)}</details>
      <details class="notice${result.downstream_handoff ? ' green' : ''}">
        <summary>What C4 passes to later processes</summary>
        ${result.downstream_handoff ? `<p><strong>Molecular prediction</strong> can use the linked compound structure. Production scenarios describe potential supply under this model.</p>
        <p><strong>Availability is unverified.</strong> Formulation can use the low, default and high supply scenarios for exploratory comparisons. Physical yield, batch quantities and dosing need measured data.</p>`
        : '<p>This older saved run predates the C4 handoff record.</p>'}
      </details>
      <p class="flux-units">Maximum modeled output in ${esc(result.unit)}</p>
      <ul class="flux-legend" aria-label="Chart legend">
        <li><i class="flux-legend-bar" aria-hidden="true"></i>Nominal supply (${format(assumptions.precursor_capacity)})</li>
        <li><i class="flux-legend-range" aria-hidden="true"></i>Supply sensitivity (${format(lowSupply)}–${format(highSupply)})</li>
      </ul>
      ${rows}
      <div class="flux-axis" aria-hidden="true">
        <div>${ticks.map(tick => `<span>${format(tick)}</span>`).join('')}</div>
      </div>
      <div class="flux-limitations">
        <h5>How to interpret these results</h5>
        <p>${esc(summary)}</p>
        <details><summary>See model limitations</summary>
          <ul>${details.map(text => `<li>${esc(text)}</li>`).join('')}</ul>
        </details>
      </div>
      <div class="flux-provenance">
        <span>Input revision ${result.input_revision}</span>
        <code>${esc(result.model_id)}</code>
        <a href="${esc(safeURL(result.engine_url))}" target="_blank" rel="noopener">COBRApy ${esc(result.engine_version)} ↗</a>
        <span>${esc(result.solver)} solver</span>
      </div>
    </div>
  </section>`;
}

async function renderProduction() {
  const panel = $('processPanel');
  const caseId = current.id;
  const revision = current.revision;
  panel.innerHTML = '<p class="subtle" role="status">Checking pathway coverage…</p>';
  const stillViewing = () => step === 4 && current?.id === caseId && current?.revision === revision;
  let config;
  try {
    config = await api(`/api/cases/${caseId}/production`);
  } catch (error) {
    if (stillViewing()) panel.textContent = error.message;
    return;
  }
  if (!stillViewing()) return;

  const models = config.models;
  const runs = current.production_runs || (current.production ? { eugenol: current.production } : {});
  const searches = current.production_searches || {};
  const latestSearch = Object.values(searches).find(search => search.input_revision + 1 === current.revision);
  const preferred = latestSearch?.compound || current.production?.compound
    || (runs.eugenol ? 'eugenol' : Object.values(models).find(model => model.available)?.compound)
    || 'eugenol';
  const choices=Object.values(models);
  const selected=models[preferred]?preferred:choices.find(m=>m.available)?.compound||choices[0]?.compound;
  if(!choices.length){
    panel.innerHTML='<h3>Production simulation</h3><p>Retrieve compounds in Process 3 to begin.</p><button class="button primary" id="backDiscovery">Open discovery</button>';
    bind('backDiscovery',async()=>{step=3;render()});return;
  }
  panel.innerHTML = `<div class="p4"><div class="section-top"><div>
    <div class="panel-kicker">PROCESS 04 · C3 → C4</div>
    <h3>Genetic &amp; production simulation</h3>
    <p class="subtle">Compare curated pathway scenarios or plan batch recovery for any Process 3 compound using declared material inputs.</p>
    </div><span class="pill" id="productionStatus"></span></div>
    <div class="p4-picker">
      <div class="p4-context"><strong>${esc(current.profile.scientific_name)} · ${esc(current.profile.plant_part)}</strong><span>Process 3 → 4</span></div>
      <div class="p4-fields"><label>Find a compound<input type="search" id="p4Find" placeholder="Search by name"></label>
      <label>Show<select id="p4Scope"><option value="all">All options</option><option value="available">Available</option><option value="saved">Saved runs</option><option value="path">Pathway models</option><option value="batch">Batch plans</option></select></label></div>
      <label>Compound to simulate<select id="productionCompound"></select></label>
      <div class="p4-context"><small id="p4Count" role="status"></small><button type="button" class="button outline" id="p4View">View 3D</button></div>
    </div><div id="productionModel"></div></div>`;
  const picker=$('productionCompound');
  const saved=m=>!!(runs[m.compound]||searches[m.compound]);
  const fill=()=>{
    const q=$('p4Find').value.trim().toLowerCase(),scope=$('p4Scope').value;
    const matches=choices.filter(m=>m.name.toLowerCase().includes(q)&&
      ({all:true,available:m.available,saved:saved(m),path:m.kind!=='material_balance',batch:m.kind==='material_balance'})[scope]);
    const active=picker.value||displayed||selected;
    picker.replaceChildren();
    if(!matches.some(m=>m.compound===active)){const prompt=new Option(matches.length?'Choose a match':'No matches','');prompt.disabled=true;picker.add(prompt);}
    for(const m of matches)picker.add(new Option(m.name+(saved(m)?' · saved':m.available?'':' · unavailable'),m.compound));
    picker.value=matches.some(m=>m.compound===active)?active:'';
    $('p4Count').textContent=matches.length+' of '+choices.length+' options · '+choices.filter(saved).length+' saved';
    $('p4View').hidden=!picker.value||!models[picker.value]?.target?.smiles;
    $('productionModel').hidden=!picker.value;
    if(!picker.value)$('productionStatus').textContent=matches.length?'SELECT':'NO MATCH';
    else if(picker.value!==displayed)showModel();
    else $('productionStatus').textContent=lastStatus;
  };
  let displayed='',lastStatus='';
  $('p4Find').oninput=fill;
  $('p4Scope').onchange=fill;
  function showModel(){
    if(!picker.value)return;
    displayed=picker.value;
    $('productionModel').hidden=false;
    const m=models[displayed],smiles=m.target?.smiles;
    const index=(current.discovery?.compounds||[]).findIndex(c=>smiles&&c.smiles===smiles);
    $('p4View').hidden=index<0;
    $('p4View').onclick=()=>openCompoundModel(current,index);
    renderSelected();
    lastStatus=$('productionStatus').textContent;
    const next=$('continueToMolecular');
    if(next){
      const note=document.createElement('p');
      note.className='p4-next';
      note.textContent=index<0?'No linked structure. Choose a documented compound in Process 5.':'Process 5 uses the structure of '+m.name+'. Simulated output does not change its molecular properties.';
      next.before(note);
      next.onclick=()=>{productionSelection={id:caseId,smiles:index<0?null:smiles};step=5;render()};
    }
    const search=searches[displayed];
    if(search)bindProductionReader(search);
  }
  function renderSelected() {
    const model = models[picker.value];
    const result = runs[model.compound];
    const search = searches[model.compound];
    const branches = (current.production_branches || []).filter(branch => branch.result.compound === model.compound);
    if(model.kind==='material_balance'){renderBatchProduction(model,search,caseId);return;}
    const assumptions = model.assumptions;
    const [lowSupply, highSupply] = assumptions.precursor_sensitivity_range;
    $('productionStatus').textContent = result || search ? 'C4 SAVED' : model.available ? 'READY' : 'HELD';
    $('productionModel').innerHTML = `
      ${model.reason ? `<div class="notice">${esc(model.reason)}</div>` : ''}
      ${model.target ? `<div class="notice green"><strong>${esc(model.name)}</strong> from Process 3 ·
        ${esc(model.species)} · ${esc(model.plant_part)} · ${esc(model.enzyme)}
        ${model.target.source_url ? ` · <a href="${esc(safeURL(model.target.source_url))}" target="_blank" rel="noopener">Compound evidence ↗</a>` : ''}</div>` : ''}
      <details class="notice"><summary>Model assumptions and evidence</summary>
        <p>${esc(model.pathway_description)} ${esc(model.evidence_note)}</p>
        <p>The default reaction capacity for this compound is ${assumptions.reaction_capacity} illustrative flux units.
        The three interventions halve, block or double that capacity.
        Each precursor pool (${esc(model.precursors.join(', '))}) has nominal supply ${assumptions.precursor_capacity},
        with sensitivity checks at ${lowSupply} and ${highSupply}.</p>
        ${model.sources.map(ref => `<p><a href="${esc(safeURL(ref.url))}" target="_blank" rel="noopener">${esc(ref.label)} ↗</a></p>`).join('')}
      </details>
      ${model.available ? '<button class="button primary" id="productionAutoSearch">Find best scenario automatically</button>' : ''}
      ${search ? productionSearchResult(search, model) : ''}
      ${branches.length ? `<label>View saved simulation<select id="productionBranch">
        <option value="">Standard run</option>
        ${branches.map((branch,index)=>`<option value="${index}">${esc(branch.name)} · revision ${branch.parent_revision + 1}</option>`).join('')}
      </select></label>` : ''}
      <div id="productionOutput"></div>
      ${['C4','C5','C6'].includes(current.stage) ? '<button class="button outline full" id="continueToMolecular">Continue to molecular prediction →</button>' : ''}`;
    bind('continueToMolecular', async () => { step = 5; render(); });
    const branchPicker = $('productionBranch');
    function showResult() {
      const branch = branchPicker?.value ? branches[Number(branchPicker.value)] : null;
      const output = $('productionOutput');
      if (!branch) {
        output.innerHTML = result ? (search ? `<details class="p4-more"><summary>Standard scenario breakdown</summary>${productionResults(result)}</details>` : productionResults(result)) : '';
        return;
      }
      const format = value => productionNumber.format(value);
      const reference = branch.reference_assumptions;
      const variant = branch.result.assumptions;
      output.innerHTML = `<section class="notice green" aria-label="Comparison with default assumptions">
        <h4>${esc(branch.name)}</h4>
        <p>Default to what-if · nominal supply ${format(reference.precursor_capacity)} → ${format(variant.precursor_capacity)}
          · reaction capacity ${format(reference.reaction_capacity)} → ${format(variant.reaction_capacity)}</p>
        <p>Modeled output at each run’s nominal supply (arbitrary flux units)</p>
        <ul>${branch.nominal_comparison.map(row => `<li><strong>${esc(row.scenario)}</strong>
          · ${format(row.default_flux)} → ${format(row.branch_flux)} (${signedProductionNumber.format(row.delta)})</li>`).join('')}</ul>
      </section>${productionResults(branch.result)}`;
    }
    if (branchPicker) {
      const latest = branches.findIndex(branch => branch.parent_revision + 1 === current.revision);
      if (latest >= 0) branchPicker.value = String(latest);
      branchPicker.onchange = showResult;
    }
    showResult();
    bind('productionAutoSearch', async () => {
      const button = $('productionAutoSearch');
      button.disabled = picker.disabled = true;
      button.textContent = 'Searching…';
      try {
        const what_if = {
          name: 'Automatic search',
          low_supply: lowSupply,
          nominal_supply: assumptions.precursor_capacity,
          high_supply: highSupply,
          reaction_capacity: assumptions.reaction_capacity,
        };
        await mutate('production', { compound: model.compound, what_if, automatic: true });
        toast('Automatic search saved to C4.');
      } finally {
        button.disabled = picker.disabled = false;
        button.textContent = 'Find best scenario automatically';
      }
    });
  }
  picker.onchange = showModel;
  fill();
}

function productionSearchCurve(search) {
  const format = value => productionNumber.format(value);
  const batch=search.kind==='material_balance';
  const best = search.best;
  const [low, high] = search.assumptions.precursor_sensitivity_range;
  const maxFlux = Math.max(1, best.flux);
  const left = 48, right = 330, top = 19, bottom = 138;
  const x = value => low === high ? (left + right) / 2 : left + (value - low) / (high - low) * (right - left);
  const y = value => bottom - value / maxFlux * (bottom - top);
  const groups = new Map();
  for (const point of search.candidates) {
    if (!groups.has(point.scenario)) groups.set(point.scenario, []);
    groups.get(point.scenario).push(point);
  }
  const ties = search.candidates.filter(point => point.flux === best.flux);
  const supplyTies = ties.filter(point => point.supply === best.supply);
  let reason = '';
  if (ties.length > 1) {
    reason = `${ties.length} combinations reached the highest output. The winner uses the lowest supply among them${supplyTies.length > 1 ? ` and the lowest ${batch?'processing':'reaction'} capacity at that supply` : ''}.`;
  }
  const supplyTicks = low === high ? [low] : [low, (low + high) / 2, high];
  const panels = [...groups].map(([scenario, rows]) => {
    const sorted = rows.sort((a,b) => a.supply - b.supply);
    const winningCurve = scenario === best.scenario;
    const color = winningCurve ? '#18765d' : '#536e8a';
    return `<section class="production-combo-panel">
      <h5>${esc(scenario)}${winningCurve ? ' <span class="pill">Best run</span>' : ''}</h5>
      <p>${batch?'Processing':'Reaction'} capacity ${format(sorted[0].reaction_capacity)} · ${sorted.length} supply combinations</p>
      <svg viewBox="0 0 350 173" role="img" aria-label="${esc(`${scenario}, ${batch?'recovered mass versus available mass':'modeled flux versus precursor supply'}`)}">
        ${[0,.5,1].map(f => `<line x1="${left}" x2="${right}" y1="${y(f*maxFlux)}" y2="${y(f*maxFlux)}" stroke="#dce7df"/>
          <text x="${left-7}" y="${y(f*maxFlux)+4}" text-anchor="end">${format(f*maxFlux)}</text>`).join('')}
        <path d="M ${left} ${top} V ${bottom} H ${right}" fill="none" stroke="#718279"/>
        ${supplyTicks.map(value => `<text x="${x(value)}" y="${bottom+20}" text-anchor="middle">${format(value)}</text>`).join('')}
        <polyline fill="none" stroke="${color}" stroke-width="2.5"
          points="${sorted.map(row => `${x(row.supply)},${y(row.flux)}`).join(' ')}"/>
        ${sorted.map(row => {
          const winner = winningCurve && row.supply === best.supply && row.reaction_capacity === best.reaction_capacity;
          const tied = !winner && row.flux === best.flux;
          return `<circle data-run="${search.candidates.indexOf(row)}" cx="${x(row.supply)}" cy="${y(row.flux)}" r="${winner ? 7 : 4}"
            fill="${tied ? '#fff' : color}" stroke="${winner ? '#fff' : color}" stroke-width="${winner || tied ? 2 : 1}">
            <title>${winner ? 'Best run · ' : ''}Supply ${format(row.supply)} · capacity ${format(row.reaction_capacity)} · ${batch?'recovered mass':'flux'} ${format(row.flux)}</title></circle>`;
        }).join('')}
      </svg>
    </section>`;
  });
  return `<figure class="production-search-curve">
    ${reason ? `<figcaption>${reason}</figcaption>` : ''}
    <p>Each dot is one tested combination. ${batch?'Recoverable compound mass is on the horizontal axis and recovered batch mass is on the vertical axis. Both axes use mg per batch.':'Supply is on the horizontal axis and modeled flux is on the vertical axis.'} Every curve uses the same scale.</p>
    <div class="p4-reader"><label>Inspect a tested run<select id="p4Run">${search.candidates.map((r,i)=>`<option value="${i}">${esc(r.scenario)} · ${format(r.supply)} supply</option>`).join('')}</select></label><output id="p4Reading" aria-live="polite"></output></div>
    <div class="production-combo-grid">${panels.join('')}</div>
  </figure>`;
}

function productionSearchResult(search, model) {
  const format = value => productionNumber.format(value);
  const batch=search.kind==='material_balance';
  const best = search.best;
  const [low, high] = search.assumptions.precursor_sensitivity_range;
  const baseline = search.candidates.find(row => row.scenario === 'Baseline' && row.supply === best.supply);
  const gain = baseline ? best.flux - baseline.flux : null;
  const takeaway = gain > 0
    ? `At the winning supply level, this change raised modeled output from ${format(baseline.flux)} to ${format(best.flux)}.`
    : baseline ? 'At the winning supply level, the baseline already reaches the same modeled output.'
    : 'The highlighted result reaches the highest output among the settings tested.';
  const stable = search.best_worst_case;
  const bottleneckLabels = {reaction_blocked:'The modeled reaction is blocked', both:'Supply and reaction capacity',
    precursor_supply:'Starting material supply', reaction_capacity:'Reaction capacity'};
  return `<section class="result-story" aria-label="Automatic production search result">
    <div class="result-story-hero"><div>
      <p class="result-story-label">Production simulation · ${esc(model.name)}</p>
      <h4>${esc(best.scenario)}</h4><p>${takeaway}</p>
    </div><div class="result-story-number"><strong>${format(best.flux)}</strong><span>Maximum modeled output · ${esc(search.unit)}</span></div></div>
    <div class="result-story-body">
      ${stable ? `<div class="production-decision">
        <div><h5>Best at low supply</h5><p><strong>${esc(stable.scenario)}</strong> · worst tested output ${format(stable.worst)} · peak ${format(stable.peak)}.</p>
          <p>The search compares each intervention’s lowest output across the tested settings. Ties favor the lower ${batch?'processing':'reaction'} capacity.</p></div>
        <div><h5>What to measure next</h5><p><strong>Limit at the winning point:</strong> ${esc(batch?{reaction_blocked:'Processing is blocked',both:'Available mass and processing capacity',precursor_supply:'Recoverable material mass',reaction_capacity:'Processing capacity'}[search.bottleneck]:bottleneckLabels[search.bottleneck])}.</p><p>${esc(search.measure_next)}</p></div>
      </div>` : '<p class="subtle">Run the search again to add stability and measurement guidance to this saved result.</p>'}
      <h5>How the combinations compare</h5>
      <p>Tested ${search.candidates.length} combinations across supply ${format(low)}–${format(high)}. The larger dot marks the selected run.</p>
    ${productionSearchCurve(search)}
    ${search.precursor_grid ? productionPrecursorGrid(search.precursor_grid, best.scenario) : ''}
    <details><summary>See ranked combinations</summary>
      <ol>${search.candidates.map(row => `<li>${esc(row.scenario)} ·
        supply ${format(row.supply)} · ${batch?'processing':'reaction'} capacity ${format(row.reaction_capacity)} ·
        ${batch?'recovered mass':'flux'} ${format(row.flux)}</li>`).join('')}</ol>
    </details>
    <p class="result-story-note"><strong>Input provenance.</strong> ${batch?'Batch quantities are conditional on the entered concentration, recovery bounds and processing capacity. Concentration basis: '+esc(search.planning_inputs?.concentration_basis)+'. Physical availability remains unverified.':'Supply and reaction capacity are illustrative assumptions. The pathway citations support the choice of reactions. The formulation handoff retains these labels and marks physical availability as unverified.'}</p>
    </div>
  </section>`;
}

function productionPrecursorGrid(grid, preferred) {
  const format = value => productionNumber.format(value);
  const scenarios = [...new Set(grid.rows.map(row => row.scenario))];
  return `<details><summary>Independent precursor tests · ${grid.rows.length} combinations</summary>
    <p>Each starting material was varied independently. Compare outputs at the same reaction setting to see which one limits production.</p>
    ${scenarios.map(scenario => `<details ${scenario === preferred ? 'open' : ''}><summary>${esc(scenario)}</summary>
      <div class="research-table-wrap"><table class="research-table"><thead><tr>
        ${grid.names.map(name => `<th scope="col">${esc(name)}</th>`).join('')}<th scope="col">Modeled output</th><th scope="col">Limiting factor</th>
      </tr></thead><tbody>${grid.rows.filter(row=>row.scenario === scenario).map(row => `<tr>
        ${row.supplies.map(value => `<td>${format(value)}</td>`).join('')}<td>${format(row.flux)}</td>
        <td>${esc([...row.limiting_precursors, ...(row.reaction_limited ? ['Reaction capacity'] : [])].join(', ') || '—')}</td>
      </tr>`).join('')}</tbody></table></div></details>`).join('')}
  </details>`;
}


function renderBatchProduction(model,search,caseId){
 const saved=search?.planning_inputs || {};
 const f=value=>value==null?'':esc(value);
 const note=model.target?.part_status==='reported_for_selected_part'?'Compound occurrence is documented for this part; concentration still needs an input.':'The Process 3 record does not verify this selected plant part. This plan does not establish that the compound is present.';
 $('productionStatus').textContent=search?'C4 SAVED':model.available?'INPUTS NEEDED':'HELD';
 $('productionModel').innerHTML=`<section class="notice green"><h4>Batch production planning</h4><p>${esc(model.species || 'Selected plant')} · ${esc(model.plant_part)} · ${esc(model.name)}</p><p>Calculate recoverable compound mass from dry biomass, concentration and recovery. This is a material balance, and does not assert a genetic pathway for this species.</p></section>
 ${model.reason?`<p class="notice">${esc(model.reason)}</p>`:''}
 ${model.available?`<p class="notice">${esc(note)}</p><form id="batchProductionForm"><div class="field-grid">
 <label>Dry plant material (g)<input type="number" name="biomass_g" min="0.001" max="1000000" step="any" value="${f(saved.biomass_g??100)}" required></label>
 <label>Compound concentration (mg per g dry material)<input type="number" name="concentration_mg_g" min="0.000001" max="1000" step="any" value="${f(saved.concentration_mg_g)}" placeholder="Enter a measured, cited or explicit assumed value" required></label>
 <label>Low recovery (%)<input type="number" name="recovery_low" min="0" max="100" step="any" value="${f((saved.recovery_low??.4)*100)}" required></label>
 <label>Nominal recovery (%)<input type="number" name="recovery_nominal" min="0.001" max="100" step="any" value="${f((saved.recovery_nominal??.6)*100)}" required></label>
 <label>High recovery (%)<input type="number" name="recovery_high" min="0" max="100" step="any" value="${f((saved.recovery_high??.8)*100)}" required></label>
 <label>Processing capacity (mg per batch, optional)<input type="number" name="processing_capacity_mg" min="0.000001" max="1000000000" step="any" value="${f(saved.processing_capacity_mg)}" placeholder="Blank uses nominal recovered mass as a reference limit"></label>
 <label>Concentration basis<select name="concentration_basis">${[['assumed','Explicit assumption'],['literature','Published measurement'],['measured','Measured for this batch']].map(([value,label])=>`<option value="${value}" ${(saved.concentration_basis||'assumed')===value?'selected':''}>${label}</option>`).join('')}</select></label>
 <label>Concentration source URL<input type="url" name="reference_url" value="${f(saved.reference_url)}" placeholder="Required for published or batch measurements"></label>
 </div><p class="subtle">The initial recovery percentages and optional reference capacity are scenario assumptions. Input values determine the results; the system does not invent species-specific yields.</p>
 <button class="button primary" type="submit">Find best production scenario automatically →</button></form>`:''}
 ${search?productionSearchResult(search,model):''}
 ${['C4','C5','C6'].includes(current.stage)?'<button class="button outline full" id="continueToMolecular">Continue to molecular prediction →</button>':''}`;
 bind('continueToMolecular',async()=>{step=5;render();});
 const form=$('batchProductionForm');if(!form)return;
 form.onsubmit=event=>{event.preventDefault();return busy(async()=>{
  if(current?.id!==caseId)throw Error('The selected case changed. Reopen the production plan.');
  const values=Object.fromEntries(new FormData(form));const planning={};
  for(const key of ['biomass_g','concentration_mg_g'])planning[key]=Number(values[key]);
  for(const key of ['recovery_low','recovery_nominal','recovery_high'])planning[key]=Number(values[key])/100;
  planning.processing_capacity_mg=values.processing_capacity_mg?Number(values.processing_capacity_mg):null;
  planning.concentration_basis=values.concentration_basis;planning.reference_url=values.reference_url.trim();
  const button=form.querySelector('button');button.disabled=true;button.textContent='Comparing production scenarios…';
  try{
   const response=await api(`/api/cases/${caseId}/production`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({revision:current.revision,compound:model.compound,automatic:true,planning})});
   if(current?.id!==caseId)return;
   current=response;render();await refreshCases();toast('Production planning scenarios saved to C4.');
  }finally{if(button.isConnected){button.disabled=false;button.textContent='Find best production scenario automatically →';}}
 });};
}

let productionSelection=null;
function bindProductionReader(search){
  const select=$('p4Run');
  if(!select)return;
  const points=$('productionModel').querySelectorAll('circle[data-run]');
  const fmt=value=>productionNumber.format(value);
  function inspect(i){
    const row=search.candidates[i];
    if(!row)return;
    select.value=String(i);
    const gap=search.best.flux-row.flux;
    $('p4Reading').textContent=fmt(row.flux)+' '+search.unit+' · '+(Math.abs(gap)<1e-8?'Highest tested output':fmt(gap)+' below peak')+' · Capacity '+fmt(row.reaction_capacity);
    points.forEach(dot=>dot.classList.toggle('inspected',Number(dot.dataset.run)===i));
  }
  select.onchange=()=>inspect(Number(select.value));
  points.forEach(dot=>dot.onclick=()=>inspect(Number(dot.dataset.run)));
  const best=search.best;
  inspect(Math.max(0,search.candidates.findIndex(r=>r.scenario===best.scenario&&r.supply===best.supply&&r.reaction_capacity===best.reaction_capacity)));
}
