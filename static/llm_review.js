function openLLMReview(){
  const snapshot=current;
  if(!snapshot||snapshot.stage==='C0')return;
  const dialog=$('llmDraftDialog'), generate=$('llmGenerate');
  const status=$('llmDraftStatus'), output=$('llmDraftOutput');
  const config=system?.llm_review;
  const provider=config?.provider||(config?.enabled?'OpenAI':null);
  $('llmDraftSnapshot').textContent=`Saved ${snapshot.stage} · revision ${snapshot.revision}`;
  $('llmDraftProvider').textContent=provider||'the configured provider';
  generate.textContent=provider?`Generate with ${provider}`:'Generate draft';
  output.replaceChildren();
  generate.disabled=!config?.enabled;
  status.textContent=config?.enabled
    ? `Model ${config.model}. Review the draft and its sources before recording a decision.`
    : 'Use Start BIO-GEN with Groq.cmd or Start BIO-GEN with OpenAI.cmd to configure a key.';
  let activeRequest;
  dialog.onclose=()=>activeRequest?.abort();
  generate.onclick=async()=>{
    const request=new AbortController();
    activeRequest=request;
    generate.disabled=true;
    output.replaceChildren();
    status.textContent='Drafting from the saved case…';
    try{
      const result=await api(`/api/cases/${encodeURIComponent(snapshot.id)}/evidence-draft`,{
        method:'POST',signal:request.signal,headers:{'Content-Type':'application/json'},
        body:JSON.stringify({revision:snapshot.revision}),
      });
      if(request.signal.aborted||!dialog.open)return;
      if(current?.id!==snapshot.id||current.revision!==result.revision){
        status.textContent='The case changed. Reopen the draft dialog to use the current revision.';
        return;
      }
      output.innerHTML=renderLLMReview(result);
      status.textContent=`${result.provider||provider} draft · ${result.model} · ${result.stage} revision ${result.revision}`;
    }catch(error){
      if(!request.signal.aborted)status.textContent=error.message;
    }finally{
      if(!request.signal.aborted)generate.disabled=false;
    }
  };
  dialog.showModal();
}

function renderLLMReview({draft,evidence}){
  const sections=[['Findings',draft.findings],['Uncertainties',draft.uncertainties],
    ['Questions for expert review',draft.expert_questions]];
  const cited=new Set(sections.flatMap(([,items])=>items.flatMap(item=>item.evidence_ids)));
  const notes=sections.map(([heading,items])=>`<h3>${heading}</h3><ul>${items.map(item=>
    `<li>${esc(item.text)} <small>[${item.evidence_ids.map(esc).join(', ')}]</small></li>`).join('')}</ul>`).join('');
  const sources=evidence.filter(record=>cited.has(record.id)).map(record=>{
    const label=`${record.id} · ${record.stage} · ${record.kind} · ${record.label}`;
    const details=Object.entries(record.data).filter(([,value])=>value!=null).map(([key,value])=>
      `<li>${esc(key.replaceAll('_',' '))} — ${esc(Array.isArray(value)?value.join(' · '):value)}</li>`).join('');
    return `<dt>${esc(label)}</dt><dd><ul>${details}</ul>${record.url?
      `<a href="${esc(safeURL(record.url))}" target="_blank" rel="noopener noreferrer">Open source ↗</a>`:''}</dd>`;
  }).join('');
  return notes+`<details><summary>Inspect cited evidence</summary><dl>${sources}</dl></details>`;
}
