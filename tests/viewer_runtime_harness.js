// Execute the real viewer script in Node with a small DOM test double.
// No browser, layout engine or external package.
'use strict';
const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const fixture = JSON.parse(fs.readFileSync(0, 'utf8'));
class Element {
  constructor(tag='div', attrs={}) {
    this.tagName=tag.toUpperCase(); this.children=[]; this.options=[];
    this.value=attrs.value??''; this.checked='checked' in attrs;
    this.min=attrs.min; this.max=attrs.max; this.style={};
    this.hidden=false; this.textContent=''; this.classList={toggle(){},add(){},remove(){}};
    this.width=128; this.height=128;
  }
  replaceChildren(...children){this.children=children;this.options=children;if(children.length)this.value=children.find(x=>x.selected)?.value??children[0].value}
  append(...children){this.children.push(...children)}
  setAttribute(k,v){this[k]=v}
  querySelector(selector){const match=selector.match(/^\[value="([^"]+)"\]$/);return match?this.options.find(o=>String(o.value)===match[1]):null}
  get selectedOptions(){return this.options.filter(o=>o.selected||String(o.value)===String(this.value))}
  getBoundingClientRect(){return {width:128,height:128,left:0,top:0}}
  click(){this.onclick?.({shiftKey:false})}
  focus(){}
  addEventListener(){}
}
class Option extends Element {
  constructor(text,value,def=false,selected=false){super('option',{value:String(value)});this.text=this.textContent=text;this.selected=selected}
}
const elements=new Map(Object.entries(fixture.elements).map(([id,spec])=>{
  const e=new Element(spec.tag,spec.attrs);
  if(spec.options.length){e.replaceChildren(...spec.options.map(o=>new Option(o.text,o.value,false,o.selected)));e.value=spec.options.find(o=>o.selected)?.value??spec.options[0].value}
  return [id,e]
}));
const document={
  getElementById(id){assert(elements.has(id),'Unknown DOM ID '+id);return elements.get(id)},
  createElement(tag){return new Element(tag)},createTextNode(text){return {textContent:text}},addEventListener(){},querySelectorAll(){return []},
  documentElement:{hasAttribute(){return false}},activeElement:new Element('body')
};
class ImageData {constructor(width,height){this.width=width;this.height=height;this.data=new Uint8ClampedArray(width*height*4)}}
const storage=new Map();
const localStorage={setItem(k,v){storage.set(k,v)},getItem(k){return storage.get(k)??null},removeItem(k){storage.delete(k)}};
const context=vm.createContext({console,document,Option,ImageData,localStorage,structuredClone,crypto,window:{addEventListener(){}},
  setTimeout,clearTimeout,setInterval,clearInterval,assert,fixture,storage,readFixtureFile:(name)=>{const b=fs.readFileSync(require("node:path").join(fixture.datasetRoot,name));return b.buffer.slice(b.byteOffset,b.byteOffset+b.byteLength)},fetch:(path,options)=>fetch(new URL(path,fixture.base),options)});
// Browser-free adapter for testing the real Blob Worker source with Node.
if(fixture.nativeWorker){
  const {Worker:Thread}=require('node:worker_threads');
  const {resolveObjectURL}=require('node:buffer');
  class OfflineWorker {
    constructor(url){
      this.queue=[];this.closed=false;
      resolveObjectURL(url).text().then(code=>{
        if(this.closed)return;
        const bridge="const {parentPort}=require('node:worker_threads');global.postMessage=(data,transfer)=>parentPort.postMessage(data,transfer);parentPort.on('message',data=>global.onmessage({data}));";
        this.thread=new Thread(bridge+code,{eval:true});
        this.thread.on('message',data=>this.onmessage?.({data}));
        this.thread.on('error',error=>this.onerror?.(error));
        for(const item of this.queue)this.thread.postMessage(item);
      });
    }
    postMessage(message){if(this.thread)this.thread.postMessage(message);else this.queue.push(message)}
    terminate(){this.closed=true;this.thread?.terminate()}
  }
  Object.assign(context,{Worker:OfflineWorker,Blob,URL,WebAssembly});
}
const src=fs.readFileSync(fixture.viewer,'utf8').split('<script>')[1].split('</script>')[0];
vm.runInContext(src,context,{filename:'viewer/index.html'});
const checks=`
(async()=>{
 if(fixture.nativeWorker){
   schedule=()=>{};updateExposureStatus=()=>{};
   s={width:16,height:16};ds={samples:[]};
   arrays={F062:{meta:{unit:'MJy/sr'},science:Float32Array.from({length:256},(_,i)=>.2+i/400),pressValid:new Uint8Array(256).fill(1)},F213:{meta:{unit:'MJy/sr'},science:Float32Array.from({length:256},(_,i)=>.5+i/300),pressValid:new Uint8Array(256).fill(1)}};
   $('exposureMode').value='fixed';$('exposureCompensation').value=0;
   $('pressEnhance').checked=true;
   assert.equal(nativeT9Image(),null);
   const job=nativeJob;
   for(let i=0;job.pending&&i<300;i++)await new Promise(resolve=>setTimeout(resolve,10));
   assert(!job.pending, 'Worker did not complete');
   assert(job.result, job.error);
   const first=nativeT9Image();assert(first.data.some((v,i)=>i%4!==3&&v>0));
   assert.equal(nativeT9Image(),first);
   $('exposureCompensation').value=1;
   const next=nativeT9Image();assert.notEqual(next,first);assert.equal(nativeJob,job);
   assert(next.data.some((v,i)=>i%4!==3&&v>first.data[i]));
   resetNativeT9();
   const provider=new Map();
   s.bands=Object.entries(arrays).map(([filter,entry])=>{
     const science=filter+'.science',valid=filter+'.valid';
     provider.set(science,{arrayBuffer:async()=>entry.science.buffer});
     provider.set(valid,{arrayBuffer:async()=>entry.pressValid.buffer});
     return {filter,unit:'MJy/sr',layers:{science:{file:science,dtype:'<f4'},valid:{file:valid,dtype:'u1'}}};
   });
   ds={samples:[s]};files=provider;$('exposureMode').value='dataset';
   assert.equal(nativeT9Image(),null);
   const automatic=nativeJob;
   for(let i=0;automatic.pending&&i<1600;i++)await new Promise(resolve=>setTimeout(resolve,10));
   assert(!automatic.pending,'Dataset auto rendering did not finish');
   assert(automatic.result,automatic.error);
   assert(nativeDataset?.dataset===ds);
   assert(nativeT9Image().data.some((v,i)=>i%4!==3&&v>0));
   resetNativeT9();
   console.log('Viewer runtime assertions passed');return;
 }
 if(fixture.recipeOnly){
   // Exercise the actual selection/load path, recipe dropdown and REST setter.
   const provider={get:name=>({arrayBuffer:async()=>readFixtureFile(name)})};
   schedule=()=>{};paint=()=>{};flushRender=()=>{pressRender(false);paintedRevision=revision};
   const data=fixture.dataset;
   data.samples[0].bands=data.samples[0].bands.filter(b=>b.filter!=='F146');
   await select(0,{dataset:data,provider});
   assert.equal($('preset').value,'lmc_press');
   assert.equal($('secondPanel').value,'orion');
   assert.equal($('derived').value,'comparison_a');
   assert.equal($('a').value,'F213');
   assert.equal($('preset').querySelector('[value="orion_press"]').disabled,false);
   assert.equal(pressBandPlan(arrays).join(','),'F213,F106,F062,F158');
   assert(arrays.F158.pressValid);
   await setDisplay({preset:'all'});
   $('preset').value='orion_press';
   await $('preset').onchange();
   assert.equal($('preset').value,'orion_press');
   assert.equal(mapping.F158[3],1);
   assert.equal($('exposureMode').value,'dataset');
   assert.equal(Number($('exposureCompensation').value),0);
   const job=exposureJob;
   for(let i=0;!job.complete&&i<100;i++)await new Promise(resolve=>setTimeout(resolve,5));
   assert.equal(exposureState().status,'ready');
   const auto=exposureState().automatic_stops;
   await select(0,{dataset:data,provider});
   assert.equal(exposureJob,job);
   assert.equal(exposureState().automatic_stops,auto);
   assert.notEqual(pressRender(false,0),pressRender(false,1));
   await setDisplay({exposureMode:'fixed',exposureCompensation:1});
   assert.equal(exposureState().effective_stops,1);
   assert.equal($('exposureStatus').textContent,'Fixed');
   $('resetExposure').click();
   assert.equal(controlValue('exposureCompensation'),0);
   const base=pressPixel(.8,.3,.1,.3);
   for(const gain of [.5,2]){
     const changed=pressPixel(.8,.3,.1,.3,gain);
     assert.equal(gain>1,changed[1]>base[1]);
     assert(Math.abs(changed[2]/changed[1]-base[2]/base[1])<1e-12);
   }
   assert.equal(await estimateExposure({samples:[]},provider,PRESS_EXPOSURE_PROFILE,()=>true),null);
   // Hold an old estimate in flight, then replace the dataset before it resolves.
   exposureJob=null;
   let release;
   const held=new Promise(resolve=>{release=resolve});
   files={get:name=>({arrayBuffer:async()=>{await held;return readFixtureFile(name)}})};
   await setDisplay({exposureMode:'dataset'});
   const stale=exposureJob;
   const other={...data,dataset_id:'other-exposure-fixture'};
   await select(0,{dataset:other,provider});
   const fresh=exposureJob;
   release();
   for(let i=0;!fresh.complete&&i<100;i++)await new Promise(resolve=>setTimeout(resolve,5));
   assert.equal(exposureJob,fresh);
   assert.equal(fresh.dataset,other);
   assert.equal(stale.complete,false);
   assert.equal($('preset').value,'lmc_press');
   await setDisplay({preset:'orion_press'});
   for(let i=0;!exposureJob.complete&&i<100;i++)await new Promise(resolve=>setTimeout(resolve,5));
   assert.equal(exposureState().status,'ready');


   await setDisplay({preset:'all'});
   await execute({type:'set_display',args:{preset:'orion_press'},dataset_id:ds.dataset_id,sample_id:s.sample_id,expected_revision:revision});
   assert.equal($('preset').value,'orion_press');
   console.log('Viewer runtime assertions passed');return;
 }
 // Use an actual dataset sample and registry. Only the graphics calls are stubbed.
 ds=fixture.dataset;s=ds.samples[0];arrays={F213:{science:new Float32Array(s.width*s.height).fill(1)}};
 taxonomy=fixture.taxonomy;changeTarget();
 // Real pixel-processing functions operate on typed arrays without a canvas.
 const binary=new Float32Array(s.width*s.height);
 binary[1]=1;binary[2]=NaN;
 const rgba=grayRender(binary,false,true).data;
 assert.deepEqual(Array.from(rgba.slice(0,12)),[0,0,0,255,255,255,255,255,0,0,0,255]);
 arrays.F213.meta={unit:'MJy/sr'};
 arrays.F158={science:new Float32Array(s.width*s.height).fill(.5),meta:{unit:'MJy/sr'}};
 $('a').value='F213';$('b').value='F158';$('derived').value='difference';$('alpha').value='1';
 assert.equal(derivedArray()[0],.5);
 arrays.F158.meta.unit='other';assert.equal(derivedArray(),null);
 // Existing display-only interpolation now applies to ordinary science views.
 const savedScience=arrays.F213.science;
 const n=s.width*s.height,center=Math.floor(s.height/2)*s.width+Math.floor(s.width/2);
 const science=new Float32Array(n).fill(1),valid=new Uint8Array(n).fill(1);
 science.fill(0,0,Math.max(1,Math.floor(n*.02)));science[center]=NaN;
 valid[center]=0;valid[0]=0;
 arrays.F213.science=science;arrays.F213.pressValid=valid;
 $('pressEnhance').checked=true;
 const gray=grayRender(science,false,false,[0,1]).data;
 const color=colorRender({F213:[1,1,1,0]},'all').data;
 assert(gray[center*4]>0);assert(color[center*4]>0);
 assert.equal(gray[0],0);assert.equal(color[0],0);
 assert(Number.isNaN(science[center]));assert.equal(valid[center],0);
 assert.equal(grayRender(valid,false,true).data[center*4],0);
 $('pressEnhance').checked=false;
 assert.equal(grayRender(science,false,false,[0,1]).data[center*4],0);
 assert.equal(colorRender({F213:[1,1,1,0]},'all').data[center*4],0);
 $('pressEnhance').checked=true;arrays.F213.science=savedScience;delete arrays.F213.pressValid;
 delete arrays.F158;
 paint=()=>{paintedRevision=revision;paintedPhase=blinkState};
 flushRender=paint;showShapes();
 if(fixture.base){
   pairOwner=fixture.token;
   ({token:tabToken}=await (await request('tab/pair',{token:pairOwner,body:{}})).json());
   const path='datasets/'+encodeURIComponent(ds.dataset_id)+'/reviews';
   const receipt=await (await request(path)).json();
   assert.equal(receipt.reviews,null);
   diskState={id:ds.dataset_id,path,version:receipt.version,conflict:false,status:'Disk ready'};
 }
 const target=()=>({dataset_id:ds.dataset_id,sample_id:s.sample_id,expected_revision:revision});
 async function command(type,args){
   const body={id:crypto.randomUUID(),type,args,...target()};
   if(!fixture.base){remoteActor=true;try{return await execute(body)}finally{remoteActor=false}}
   await request('actions',{token:pairOwner,body});
   const {action}=await (await request('tab/poll')).json();
   assert.equal(action.id,body.id);
   let reply;
   try{remoteActor=true;reply=await execute(action)}catch(error){reply={error:{code:error.code??'viewer_error',message:error.message}}}finally{remoteActor=false}
   await request('tab/result',{body:{id:action.id,...reply}});
   const op=await (await request('operations/'+action.id,{token:pairOwner})).json();
   if(op.status==='failed')throw Error(op.error.message);
   assert.equal(op.status,'succeeded');return op.result;
 }
 const shape=()=>review().shapes;
 const exposureReply=await command('set_display',{exposureMode:'fixed',exposureCompensation:0.5});
 const display=exposureReply.result?.display??exposureReply.display;
 assert.equal(display.exposureCompensation,0.5);
 assert.equal(display.exposureMode,'fixed');
 await command('batch_create',{objects:[{kind:'box',points:[[1,1],[20,20]],label:'jet'},{kind:'box',points:[[25,25],[40,40]],label:'planetary_nebula'}]});
 assert.equal(shape().length,2);assert.notEqual(shape()[0].object_id,shape()[1].object_id);
 const [a,b]=shape().map(x=>x.object_id);const initial=annotationRevision;
 assert.equal($('objectList').children.length,2);
 await command('select_objects',{object_ids:[a]});assert.equal(annotationRevision,initial);
 assert.equal($('shapeLabel').value,'jet');
 await command('patch_object',{object_id:a,patch:{association:'supported',confirmed_bands:['F213'],eligibility:'eligible'}});
 assert.equal(shape()[0].eligibility,'eligible');assert.equal(shape()[1].label,'planetary_nebula');
 const verified=JSON.stringify(shape());
 await assert.rejects(command('patch_object',{object_id:b,patch:{eligibility:'eligible',confirmed_bands:['F213']}}),/Missing evidence/);
 await assert.rejects(command('patch_object',{object_id:b,patch:{confirmed_bands:['F999']}}),/Invalid confirmed bands/);
 assert.equal(JSON.stringify(shape()),verified);
 const before=JSON.stringify(shape());
 await assert.rejects(command('batch_create',{objects:[{kind:'box',points:[[1,1],[2,2]],label:'jet'},{kind:'box',points:[[1,1],[1,2]],label:'jet'}]}),/Invalid batch/);
 assert.equal(JSON.stringify(shape()),before);
 await command('set_object_lock',{object_ids:[a],locked:true});
 await assert.rejects(command('update_geometry',{object_id:a,points:[[2,2],[22,22]]}),/Locked/);
 await command('set_object_lock',{object_ids:[a],locked:false});
 await command('update_geometry',{object_id:a,points:[[2,2],[22,22]]});
 assert.equal(shape()[0].eligibility,'candidate');assert.equal(shape()[0].confirmed_bands.length,0);
 await command('patch_object',{object_id:b,patch:{label:'galaxy'}});assert.equal(shape()[1].label,'galaxy');
 await command('undo_edit',{});assert.equal(shape()[1].label,'planetary_nebula');
 await command('redo_edit',{});assert.equal(shape()[1].label,'galaxy');
 await command('set_object_visibility',{object_ids:[b],hidden:true});assert(hiddenObjects.has(b));
 await command('mark_region',{kind:'box',points:[[1,1],[50,50]],classes:['jet'],status:'adjudicated'});
 assert.equal(review().review_regions.length,1);
 const scoped={session_epoch:sessionEpoch,annotation_revision:annotationRevision,
   dataset_id:ds.dataset_id,sample_id:s.sample_id};
 const old=target();await command('set_overlay',{mode:'hidden'});
 // A presentation-only change leaves the annotation guard usable.
 assert.equal(annotationRevision,scoped.annotation_revision);
 remoteActor=true;try{await execute({type:'patch_object',args:{object_id:b,patch:{notes:'scope survives overlay'}},...scoped})}finally{remoteActor=false}
 assert.equal(shape()[1].notes,'scope survives overlay');

 await assert.rejects(execute({type:'delete_objects',args:{object_ids:[b]},...old}),/revision or target changed/);
 await pauseHuman(true);await assert.rejects(command('delete_objects',{object_ids:[b]}),/Human controls|Human has paused/);await pauseHuman(false);
 await command('save',{});const disk=JSON.parse(storage.get(storageKey()));
 assert.equal(disk.annotations[s.sample_id].shapes[1].object_id,b);
 // Invoke the actual human selector handler and compare with REST selection.
 $('objectList').children[0].click();assert.equal(selectedIds[0],a);
 if(fixture.base){
   const receipt=await (await request(diskState.path,{token:pairOwner})).json();
   assert.equal(receipt.reviews.annotations[s.sample_id].shapes[1].object_id,b);
   assert.equal(receipt.reviews.annotations[s.sample_id].shapes[1].label,'galaxy');
   assert.equal(diskState.conflict,false);
   await request('tab/disconnect',{body:{}});
 }
 console.log('Viewer runtime assertions passed');
})()`;
vm.runInContext(checks,context,{filename:'viewer-runtime-checks.js'}).catch(err=>{console.error(err);process.exitCode=1});
