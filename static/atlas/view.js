import * as T from '../three.module.js';
import {OrbitControls} from '../OrbitControls.js';

// A translucent silhouette with brighter edges keeps the organ surfaces in view.
function silhouetteMaterial(){
 return new T.ShaderMaterial({
   transparent:true,depthWrite:false,side:T.FrontSide,
   uniforms:{fade:{value:1}},
   vertexShader:`
     varying vec3 surfaceNormal;
     varying vec3 eyeDirection;
     void main(){
       vec4 viewPosition=modelViewMatrix*vec4(position,1.0);
       surfaceNormal=normalize(normalMatrix*normal);
       eyeDirection=normalize(-viewPosition.xyz);
       gl_Position=projectionMatrix*viewPosition;
     }`,
   fragmentShader:`
     uniform float fade;
     varying vec3 surfaceNormal;
     varying vec3 eyeDirection;
     void main(){
       float facing=abs(dot(normalize(surfaceNormal),normalize(eyeDirection)));
       float rim=pow(1.0-facing,2.6);
       vec3 color=mix(vec3(0.22,0.47,0.36),vec3(0.18,0.39,0.29),rim);
       gl_FragColor=vec4(color,fade*(0.085+0.42*rim));
     }`
 });
}

// Anatomical display colors are illustrative and use the source mesh coordinates in millimeters.
const tissue = {
 brain:0xbf8e86, lungs:0xb47277, heart:0x90383f, liver:0x693735,
 stomach:0xbb8071, pancreas:0xc99868, kidneys:0x853d43,
 intestines:0xb27a70, bladder:0xc99382
};
let displayMode='anatomy';

function organMaterial(name,riskColor){
 const material=new T.MeshPhysicalMaterial({
   color:tissue[name]??0xb2867c,roughness:.66,
   clearcoat:.11,clearcoatRoughness:.48,side:T.DoubleSide
 });
 const tissueDetail={value:1};
 material.onBeforeCompile=shader=>{
   shader.uniforms.tissueDetail=tissueDetail;
   shader.vertexShader=shader.vertexShader.replace('#include <common>',
     '#include <common>\nvarying vec3 tissuePosition;').replace('#include <begin_vertex>',
     '#include <begin_vertex>\ntissuePosition=position;');
   shader.fragmentShader=shader.fragmentShader.replace('#include <common>',`
     #include <common>
     varying vec3 tissuePosition;
     uniform float tissueDetail;
     float tissueNoise(vec3 p){
       vec3 i=floor(p), f=fract(p);
       f=f*f*(3.0-2.0*f);
       vec4 h=vec4(dot(i,vec3(1.0,37.0,113.0)))+vec4(0.0,1.0,37.0,38.0);
       vec4 a=fract(sin(h)*43758.5453);
       vec4 b=fract(sin(h+113.0)*43758.5453);
       vec4 n=mix(a,b,f.z);
       return mix(mix(n.x,n.y,f.x),mix(n.z,n.w,f.x),f.y);
     }`).replace('#include <color_fragment>',`
     #include <color_fragment>
     float broad=tissueNoise(tissuePosition*0.075)-0.5;
     float fine=tissueNoise(tissuePosition*0.31)-0.5;
     diffuseColor.rgb *= 1.0+tissueDetail*(0.23*broad+0.07*fine);
   `);
 };
 material.userData.setDisplay=mode=>{
   const natural=mode==='anatomy';
   material.color.set(natural?(tissue[name]??0xb2867c):riskColor);
   material.emissive.set(natural?0x000000:riskColor);
   material.emissiveIntensity=natural?0:.18;
   tissueDetail.value=natural?1:0;
 };
 return material;
}

let asset;
export async function mount(root,select,colorByOrgan){
 const stage=root.querySelector('.atlas-stage'),label=root.querySelector('.atlas-label');
 const data=await (asset??=fetch('/static/atlas/body.bin').then(r=>{if(!r.ok)throw Error();return r.arrayBuffer()}).catch(e=>{asset=null;throw e}));
 if(!root.isConnected)return;
 const renderer=new T.WebGLRenderer({alpha:true,antialias:true});
 const scene=new T.Scene(),camera=new T.PerspectiveCamera(32,1,.1,12000);
 const canvas=renderer.domElement;
 renderer.toneMapping=T.ACESFilmicToneMapping;
 renderer.toneMappingExposure=1.05;
 renderer.setPixelRatio(Math.min(devicePixelRatio,2));
 stage.prepend(canvas);
 const controls=new OrbitControls(camera,canvas);
 controls.enablePan=false;
 const parts={},view=new DataView(data);
 for(let offset=0;offset<data.byteLength;){
   const id=new TextDecoder().decode(new Uint8Array(data,offset,12)).split('\0')[0];
   const count=view.getUint32(offset+12,true),indices=view.getUint32(offset+16,true);
   offset+=20;
   const g=new T.BufferGeometry();
   g.setAttribute('position',new T.BufferAttribute(new Float32Array(data,offset,count*3),3));offset+=count*12;
   g.setIndex(new T.BufferAttribute(new Uint32Array(data,offset,indices),1));offset+=indices*4;
   g.computeVertexNormals();g.computeBoundingBox();g.computeBoundingSphere();
   const color=new T.Color(colorByOrgan[id] || '#8898ad');
   const material=id==='body'
     ? silhouetteMaterial()
     : organMaterial(id,color);
   const mesh=new T.Mesh(g,material);mesh.name=id;parts[id]=mesh;scene.add(mesh);
 }
 const light=new T.DirectionalLight(0xfaf8f2,2.0);light.position.set(-2,4,5);
 const rim=new T.DirectionalLight(0xb4dcff,1.85);rim.position.set(3,2,-4);
 scene.add(light,rim,new T.HemisphereLight(0xd8edff,0x66748a,1.6));
 let active='body',down,disposed=false,frame=0;
 const reducedMotion=matchMedia('(prefers-reduced-motion: reduce)');
 const draw=()=>{if(!disposed&&stage.clientWidth)renderer.render(scene,camera)};
 controls.addEventListener('change',draw);
 const directions={front:new T.Vector3(0,0,1),side:new T.Vector3(1,0,0),back:new T.Vector3(0,0,-1)};
 const viewPicker=root.querySelector('[data-atlas=view]');
 const colorPicker=root.querySelector('[data-atlas=colors]');
 const legend=root.querySelector('.atlas-key');
 function applyDisplay(mode){
   root.dataset.display=mode;
   if(legend)legend.hidden=mode!=='risk';
   for(const mesh of Object.values(parts))mesh.material.userData.setDisplay?.(mode);
   draw();
 }
 if(colorPicker){
   colorPicker.value=displayMode;
   colorPicker.onchange=()=>{displayMode=colorPicker.value;applyDisplay(displayMode)};
 }
 applyDisplay(colorPicker?displayMode:'anatomy');

 function framing(viewName=viewPicker.value){
   const mesh=parts[active];
   const center=mesh.geometry.boundingBox.getCenter(new T.Vector3());
   const size=mesh.geometry.boundingBox.getSize(new T.Vector3());
   const direction=directions[viewName];
   const side=viewName==='side';
   const vertical=Math.tan(T.MathUtils.degToRad(camera.fov/2));
   const contentWidth=side?size.z:size.x;
   const depth=side?size.x:size.z;
   const distance=1.20*Math.max(size.y/(2*vertical),contentWidth/(2*vertical*camera.aspect))+depth/2;
   return {center,direction,distance,minDistance:Math.max(distance*.32,depth*.55)};
 }

 function setFraming({center,direction,distance,minDistance}){
   controls.target.copy(center);
   camera.position.copy(center).addScaledVector(direction,distance);
   controls.minDistance=minDistance;
   controls.maxDistance=distance*2.5;
   controls.update();
   draw();
 }

 function opacity(mesh,value){
   mesh.visible=value>0;
   if(mesh.name==='body'){
     mesh.material.uniforms.fade.value=value;
   }else{
     mesh.material.opacity=value;
     mesh.material.transparent=value<1;
     mesh.material.depthWrite=value===1;
   }
 }

 const visibleInView=mesh=>active==='body'||mesh.name===active;
 function stopTransition(){
   cancelAnimationFrame(frame);
   frame=0;
   for(const mesh of Object.values(parts))opacity(mesh,visibleInView(mesh)?1:0);
 }

 function fit(){
   stopTransition();
   setFraming(framing());
 }

 function animateFraming(){
   const destination=framing();
   const startCenter=controls.target.clone();
   const startOffset=camera.position.clone().sub(startCenter);
   const startDistance=startOffset.length();
   const startDirection=startOffset.normalize();
   const rotation=new T.Quaternion().setFromUnitVectors(startDirection,destination.direction);
   const partialRotation=new T.Quaternion();
   const direction=new T.Vector3();
   const visibility=Object.values(parts).map(mesh=>({
     mesh,
     from:mesh.visible?(mesh.name==='body'?mesh.material.uniforms.fade.value:mesh.material.opacity):0,
     to:visibleInView(mesh)?1:0
   }));
   const duration=active==='body'?700:820;
   const started=performance.now();
   controls.minDistance=0;
   controls.maxDistance=Infinity;

   function tick(now){
     const progress=Math.min(1,(now-started)/duration);
     const eased=progress*progress*(3-2*progress);
     for(const {mesh,from,to} of visibility){
       const phase=to===0?Math.min(1,progress/.7):T.MathUtils.smoothstep(progress,.18,1);
       opacity(mesh,T.MathUtils.lerp(from,to,phase));
     }
     if(progress===1){
       frame=0;
       setFraming(destination);
       return;
     }
     controls.target.lerpVectors(startCenter,destination.center,eased);
     partialRotation.identity().slerp(rotation,eased);
     direction.copy(startDirection).applyQuaternion(partialRotation);
     const distance=startDistance*(destination.distance/startDistance)**eased;
     camera.position.copy(controls.target).addScaledVector(direction,distance);
     controls.update();
     draw();
     frame=requestAnimationFrame(tick);
   }
   frame=requestAnimationFrame(tick);
 }

 viewPicker.onchange=()=>fit();
 let width=0,height=0;
 function resize(){
   if(!stage.clientWidth||disposed)return;
   const w=stage.clientWidth,h=stage.clientHeight;
   if(w===width&&h===height)return;
   width=w;height=h;renderer.setSize(w,h);camera.aspect=w/h;camera.updateProjectionMatrix();fit();
 }
 const observer=new ResizeObserver(resize);observer.observe(stage);
 const ray=new T.Raycaster();
 controls.addEventListener('start',()=>{
   if(frame){
     stopTransition();
     const destination=framing();
     const currentDistance=camera.position.distanceTo(controls.target);
     controls.minDistance=Math.min(currentDistance,destination.minDistance);
     controls.maxDistance=Math.max(currentDistance,destination.distance*2.5);
     draw();
   }
 });
 canvas.onpointerdown=e=>{down=[e.clientX,e.clientY]};
 canvas.onpointerup=e=>{
   if(!down||active!=='body'||Math.hypot(e.clientX-down[0],e.clientY-down[1])>5)return;
   const b=canvas.getBoundingClientRect();
   ray.setFromCamera(new T.Vector2(2*(e.clientX-b.left)/b.width-1,1-2*(e.clientY-b.top)/b.height),camera);
   const hit=ray.intersectObjects(Object.values(parts).filter(p=>p.name!=='body'),false)[0];
   if(hit)select(hit.object.name);
 };
 function focus(id,animate=true){
   if(!parts[id])return;
   cancelAnimationFrame(frame);
   frame=0;
   const changed=id!==active;
   if(changed)viewPicker.value='front';
   active=id;
   label.textContent=id==='body'?'Full body':id[0].toUpperCase()+id.slice(1);
   root.dataset.focus=id;
   root.querySelector('[data-atlas=body]').disabled=id==='body';
   if(animate&&changed&&!reducedMotion.matches&&width)animateFraming();
   else fit();
 }
 root.querySelector('[data-atlas=body]').onclick=()=>focus('body');
 root.querySelector('[data-atlas=reset]').onclick=()=>{viewPicker.value='front';fit()};
 for(const [action,factor] of [['in',.78],['out',1.28]])root.querySelector('[data-atlas='+action+']').onclick=()=>{
   if(frame)stopTransition();
   camera.position.sub(controls.target).multiplyScalar(factor).add(controls.target);controls.update();draw();
 };
 resize();focus('body',false);
 const cleanup=new MutationObserver(()=>{
   if(root.isConnected)return;
   disposed=true;cancelAnimationFrame(frame);observer.disconnect();cleanup.disconnect();controls.dispose();
   for(const m of Object.values(parts)){m.geometry.dispose();m.material.dispose()}
   renderer.dispose();renderer.forceContextLoss();
 });
 cleanup.observe(document.getElementById('processPanel'),{childList:true,subtree:true});
 return {focus};
}
