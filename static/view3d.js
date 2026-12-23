const openCompoundModel=(()=>{
  let library,viewer,request=0;
  const dialog=document.createElement('dialog');
  dialog.id='compoundModel';
  dialog.setAttribute('aria-labelledby','modelTitle3d');
  dialog.innerHTML=`<div class="section-top"><div><div class="panel-kicker">3D STRUCTURE</div><h3 id="modelTitle3d"></h3></div><button type="button" class="button outline">Close</button></div>
    <p role="status"></p><div class="model-stage"></div><ul class="element-key" aria-label="Elements and atom counts"></ul>
    <div class="model-tools"><select aria-label="Display style"><option value="ball">Ball and stick</option><option value="stick">Sticks</option><option value="space">Space filling</option></select>
    <button type="button" class="button outline" data-action="spin" aria-pressed="false">Auto-rotate</button>
    <button type="button" class="button outline" data-action="reset">Reset view</button></div>
    <p class="subtle">One possible shape calculated by RDKit from the saved structure. Unspecified stereochemistry may vary. No experimental geometry is implied.</p>`;
  document.body.append(dialog);
  const el=q=>dialog.querySelector(q),stage=el('.model-stage'),status=el('[role=status]'),tools=el('.model-tools'),spin=el('[data-action=spin]'),style=el('select');
  el('button').onclick=()=>dialog.close();
  function stop(){viewer?.spin(false);spin.setAttribute('aria-pressed','false')}
  dialog.onclose=()=>{request++;stop();viewer?.clear()};
  spin.onclick=()=>{
    if(spin.getAttribute('aria-pressed')==='true')stop();
    else{viewer.spin('y',0.7);spin.setAttribute('aria-pressed','true')}
  };
  const key=el('.element-key');
  const elementNames={"H": "Hydrogen", "He": "Helium", "Li": "Lithium", "Be": "Beryllium", "B": "Boron", "C": "Carbon", "N": "Nitrogen", "O": "Oxygen", "F": "Fluorine", "Ne": "Neon", "Na": "Sodium", "Mg": "Magnesium", "Al": "Aluminium", "Si": "Silicon", "P": "Phosphorus", "S": "Sulfur", "Cl": "Chlorine", "Ar": "Argon", "K": "Potassium", "Ca": "Calcium", "Sc": "Scandium", "Ti": "Titanium", "V": "Vanadium", "Cr": "Chromium", "Mn": "Manganese", "Fe": "Iron", "Co": "Cobalt", "Ni": "Nickel", "Cu": "Copper", "Zn": "Zinc", "Ga": "Gallium", "Ge": "Germanium", "As": "Arsenic", "Se": "Selenium", "Br": "Bromine", "Kr": "Krypton", "Rb": "Rubidium", "Sr": "Strontium", "Y": "Yttrium", "Zr": "Zirconium", "Nb": "Niobium", "Mo": "Molybdenum", "Tc": "Technetium", "Ru": "Ruthenium", "Rh": "Rhodium", "Pd": "Palladium", "Ag": "Silver", "Cd": "Cadmium", "In": "Indium", "Sn": "Tin", "Sb": "Antimony", "Te": "Tellurium", "I": "Iodine", "Xe": "Xenon", "Cs": "Caesium", "Ba": "Barium", "La": "Lanthanum", "Ce": "Cerium", "Pr": "Praseodymium", "Nd": "Neodymium", "Pm": "Promethium", "Sm": "Samarium", "Eu": "Europium", "Gd": "Gadolinium", "Tb": "Terbium", "Dy": "Dysprosium", "Ho": "Holmium", "Er": "Erbium", "Tm": "Thulium", "Yb": "Ytterbium", "Lu": "Lutetium", "Hf": "Hafnium", "Ta": "Tantalum", "W": "Tungsten", "Re": "Rhenium", "Os": "Osmium", "Ir": "Iridium", "Pt": "Platinum", "Au": "Gold", "Hg": "Mercury", "Tl": "Thallium", "Pb": "Lead", "Bi": "Bismuth", "Po": "Polonium", "At": "Astatine", "Rn": "Radon", "Fr": "Francium", "Ra": "Radium", "Ac": "Actinium", "Th": "Thorium", "Pa": "Protactinium", "U": "Uranium", "Np": "Neptunium", "Pu": "Plutonium", "Am": "Americium", "Cm": "Curium", "Bk": "Berkelium", "Cf": "Californium", "Es": "Einsteinium", "Fm": "Fermium", "Md": "Mendelevium", "No": "Nobelium", "Lr": "Lawrencium", "Rf": "Rutherfordium", "Db": "Dubnium", "Sg": "Seaborgium", "Bh": "Bohrium", "Hs": "Hassium", "Mt": "Meitnerium", "Ds": "Darmstadtium", "Rg": "Roentgenium", "Cn": "Copernicium", "Nh": "Nihonium", "Fl": "Flerovium", "Mc": "Moscovium", "Lv": "Livermorium", "Ts": "Tennessine", "Og": "Oganesson"};
  function renderKey(atoms){
    const groups=new Map();
    for(const {elem,color} of atoms){
      if(!groups.has(elem))groups.set(elem,{color,count:0});
      groups.get(elem).count++;
    }
    key.replaceChildren();
    for(const [symbol,{color,count}] of groups){
      const item=document.createElement('li'),dot=document.createElement('i'),label=document.createElement('b');
      dot.style.backgroundColor='#'+(color & 0xffffff).toString(16).padStart(6,'0');
      label.textContent=symbol;
      item.append(dot,label,(elementNames[symbol]||symbol)+' × '+count);
      key.append(item);
    }
  }
  function draw(){
    const styles={ball:{stick:{radius:0.13},sphere:{scale:0.27}},stick:{stick:{radius:0.21}},space:{sphere:{scale:1}}};
    viewer.setStyle({},styles[style.value]);viewer.render();
  }
  style.onchange=draw;
  new ResizeObserver(()=>{if(dialog.open && stage.clientWidth)viewer?.resize()}).observe(stage);
  function load(){
    if(!library)library=new Promise((resolve,reject)=>{
      const script=document.createElement('script');
      script.src='/static/3dmol.min.js';
      script.onload=()=>resolve(window.$3Dmol||window['3Dmol']);
      script.onerror=()=>{library=null;reject(Error())};
      document.head.append(script);
    });
    return library;
  }
  return async(record,index)=>{
    const id=++request;
    el('h3').textContent=record.discovery.compounds[index].name;
    status.textContent='Calculating 3D coordinates…';
    key.replaceChildren();tools.hidden=stage.hidden=true;
    dialog.showModal();
    try{
      const [lib,response]=await Promise.all([load(),fetch('/api/cases/'+record.id+'/structure/'+index+'?revision='+record.revision)]);
      const data=await response.json();
      if(id!==request)return;
      if(!response.ok){status.textContent=data.detail||'Structure unavailable.';return}
      stage.hidden=tools.hidden=false;
      viewer??=lib.createViewer(stage,{backgroundColor:'#102d30'});
      viewer.clear();viewer.resize();
      const model=viewer.addModel(data.mol,'sdf',{keepH:true});
      if(!model.selectedAtoms({}).length)throw Error();
      style.value='ball';draw();viewer.zoomTo();viewer.render();
      renderKey(model.selectedAtoms({}));
      const initial=viewer.getView().slice();
      el('[data-action=reset]').onclick=()=>{stop();viewer.setView(initial.slice());viewer.render()};
      status.textContent='Drag to rotate · Scroll or pinch to zoom';
    }catch(error){
      if(id!==request)return;
      key.replaceChildren();tools.hidden=stage.hidden=true;status.textContent='Unable to display 3D. Check WebGL support or use the 2D diagram.';
      console.warn(error);
    }
  };
})();
