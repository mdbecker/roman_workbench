// Native T9f. The function is self-contained so the standalone viewer can
// execute it in a worker and the offline harness can use the same renderer.
function nativeT9Engine() {
  const bands=[62,87,106,129,146,158,184,213], clamp=(x,a,b)=>Math.max(a,Math.min(b,x));
  const quant=(v,p)=>{const k=(v.length-1)*p,i=Math.floor(k);return v[i]+(v[Math.min(i+1,v.length-1)]-v[i])*(k-i)};
  function samples(a,mask,stride,ps) {
    const v=[];let j=0;
    for(let i=0;i<a.length;i++)if(mask[i]&&j++%stride===0)v.push(a[i]);
    if(!v.length)throw Error('No jointly valid LMC pixels');
    v.sort((a,b)=>a-b);return ps.map(p=>quant(v,p));
  }
  function resize(a,w,h,nw,nh) {
    if(w===nw&&h===nh)return a;
    const out=new Float32Array(nw*nh),tmp=new Float32Array(nw*h);
    for(let y=0;y<h;y++)for(let x=0;x<nw;x++){
      const l=x*w/nw,r=(x+1)*w/nw;let v=0;
      for(let j=Math.floor(l);j<Math.ceil(r)&&j<w;j++)v+=a[y*w+j]*Math.max(0,Math.min(r,j+1)-Math.max(l,j));
      tmp[y*nw+x]=v/(r-l);
    }
    for(let y=0;y<nh;y++)for(let x=0;x<nw;x++){
      const l=y*h/nh,r=(y+1)*h/nh;let v=0;
      for(let j=Math.floor(l);j<Math.ceil(r)&&j<h;j++)v+=tmp[j*nw+x]*Math.max(0,Math.min(r,j+1)-Math.max(l,j));
      out[y*nw+x]=v/(r-l);
    }return out;
  }
  function field(entries,w,h,preview=false){
    const width=preview?384:w,height=preview?384:h,n=width*height,mask=new Uint8Array(n).fill(1),available=[];
    for(const entry of entries){
      const signal=new Float32Array(w*h),good=new Float32Array(w*h);
      for(let i=0;i<signal.length;i++)if(entry.valid[i]&&Number.isFinite(entry.science[i])){signal[i]=entry.science[i];good[i]=1}
      const data=resize(signal,w,h,width,height),support=resize(good,w,h,width,height),valid=new Uint8Array(n);
      for(let i=0;i<n;i++){valid[i]=support[i]>.8;mask[i]&=valid[i];data[i]/=Math.max(support[i],1e-6)}
      const median=samples(data,valid,1,[.5])[0];
      for(let i=0;i<n;i++)data[i]=Math.asinh(valid[i]?data[i]:median);
      available.push({band:entry.band,data});
    }
    available.sort((a,b)=>a.band-b.band);
    if(!available.length)throw Error('No calibrated bands');
    const data=bands.map(b=>{
      let hi=available.findIndex(a=>a.band>=b);if(hi<0)hi=available.length-1;
      let lo=hi;if(available[hi].band>b&&hi>0)lo=hi-1;
      if(lo===hi)return available[hi].data;
      const l=available[lo],r=available[hi],t=(b-l.band)/(r.band-l.band);
      return Float32Array.from(l.data,(v,i)=>(1-t)*v+t*r.data[i]);
    });
    const anchor=available.reduce((a,b)=>Math.abs(b.band-184)<Math.abs(a.band-184)?b:a).data;
    return {data,anchor,mask,width,height};
  }
  const stats=f=>f.data.map(a=>samples(a,f.mask,5,[.1,.5,.9,.99]));
  function map(v,q,p){
    if(v<q[0])return p[0]+(v-q[0])*clamp((p[1]-p[0])/Math.max(q[1]-q[0],.0001),.25,4);
    if(v>q[3])return p[3]+(v-q[3])*clamp((p[3]-p[2])/Math.max(q[3]-q[2],.0001),.25,4);
    let j=0;while(j<3&&v>=q[j+1])j++;
    return j===3?p[3]:p[j]+(v-q[j])*(p[j+1]-p[j])/Math.max(q[j+1]-q[j],1e-12);
  }
  function normalize(f,source,target,trigger){
    const data=f.data.map(()=>new Float32Array(f.mask.length)),delta=new Float32Array(8);
    for(let i=0;i<f.mask.length;i++){
      let mean=0;for(let b=0;b<8;b++){const v=f.data[b][i];delta[b]=map(v,source[b],target[b])-v;mean+=delta[b]/8}
      for(let b=0;b<8;b++)data[b][i]=f.data[b][i]+.5*delta[b]-.5*trigger*mean;
    }return data;
  }
  function reflect(i,n){if(n===1)return 0;const p=2*n-2;i=((i%p)+p)%p;return i<n?i:p-i}
  function box(a,w,h,k){
    const r=k>>1,tmp=new Float32Array(w*h),out=new Float32Array(w*h);
    for(let y=0;y<h;y++){let sum=0;for(let j=-r;j<=r;j++)sum+=a[y*w+reflect(j,w)];
      for(let x=0;x<w;x++){tmp[y*w+x]=sum/k;sum+=a[y*w+reflect(x+r+1,w)]-a[y*w+reflect(x-r,w)]}}
    for(let x=0;x<w;x++){let sum=0;for(let j=-r;j<=r;j++)sum+=tmp[reflect(j,h)*w+x];
      for(let y=0;y<h;y++){out[y*w+x]=sum/k;sum+=tmp[reflect(y+r+1,h)*w+x]-tmp[reflect(y-r,h)*w+x]}}
    return out;
  }
  const silu=x=>x/(1+Math.exp(-x)),softplus=x=>Math.log1p(Math.exp(x));
  function dot(a,ai,b,bi,n){
    let s0=0,s1=0,s2=0,s3=0,j=0;
    for(;j+3<n;j+=4){s0+=a[ai+j]*b[bi+j];s1+=a[ai+j+1]*b[bi+j+1];s2+=a[ai+j+2]*b[bi+j+2];s3+=a[ai+j+3]*b[bi+j+3]}
    let s=s0+s1+s2+s3;for(;j<n;j++)s+=a[ai+j]*b[bi+j];return s;
  }
  function convJS(input,w,h,ic,oc,k,weight,bias,activation){
    const out=new Float32Array(w*h*oc),patch=new Float32Array(k*k*ic),r=k>>1;
    for(let y=0;y<h;y++)for(let x=0;x<w;x++){
      const i=y*w+x;let a=input,offset=i*ic;
      if(k>1){patch.fill(0);let p=0;
        for(let dy=-r;dy<=r;dy++)for(let dx=-r;dx<=r;dx++,p+=ic){
          if(y+dy>=0&&y+dy<h&&x+dx>=0&&x+dx<w){let j=((y+dy)*w+x+dx)*ic;for(let c=0;c<ic;c++)patch[p+c]=input[j+c]}
        }a=patch;offset=0;
      }
      for(let o=0;o<oc;o++){const v=dot(a,offset,weight,o*patch.length,patch.length)+bias[o];out[i*oc+o]=activation?silu(v):v}
    }return out;
  }
  // SIMD matrix kernel. Standalone CPU fallback uses the identical weights.
  let wasm=null;
  try{wasm=new WebAssembly.Instance(new WebAssembly.Module(new Uint8Array([0, 97, 115, 109, 1, 0, 0, 0, 1, 11, 1, 96, 7, 127, 127, 127, 127, 127, 127, 127, 0, 3, 2, 1, 0, 5, 3, 1, 0, 1, 7, 19, 2, 6, 109, 101, 109, 111, 114, 121, 2, 0, 6, 109, 97, 116, 109, 117, 108, 0, 0, 10, 219, 1, 1, 216, 1, 2, 5, 127, 1, 123, 65, 0, 33, 7, 2, 64, 3, 64, 32, 7, 32, 4, 79, 13, 1, 65, 0, 33, 8, 2, 64, 3, 64, 32, 8, 32, 5, 79, 13, 1, 32, 0, 32, 7, 32, 6, 108, 65, 4, 108, 106, 33, 10, 32, 1, 32, 8, 32, 6, 108, 65, 4, 108, 106, 33, 11, 253, 12, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 33, 12, 65, 0, 33, 9, 2, 64, 3, 64, 32, 9, 32, 6, 79, 13, 1, 32, 12, 32, 10, 32, 9, 65, 4, 108, 106, 253, 0, 0, 0, 32, 11, 32, 9, 65, 4, 108, 106, 253, 0, 0, 0, 253, 230, 1, 253, 228, 1, 33, 12, 32, 9, 65, 4, 106, 33, 9, 12, 0, 11, 11, 32, 2, 32, 7, 32, 5, 108, 32, 8, 106, 65, 4, 108, 106, 32, 12, 253, 31, 0, 32, 12, 253, 31, 1, 146, 32, 12, 253, 31, 2, 146, 32, 12, 253, 31, 3, 146, 32, 3, 32, 8, 65, 4, 108, 106, 42, 2, 0, 146, 56, 2, 0, 32, 8, 65, 1, 106, 33, 8, 12, 0, 11, 11, 32, 7, 65, 1, 106, 33, 7, 12, 0, 11, 11, 11])),{}).exports}catch(error){}
  function conv(input,w,h,ic,oc,k,weight,bias,activation){
    if(!wasm)return convJS(input,w,h,ic,oc,k,weight,bias,activation);
    const rows=w*h,depth=k*k*ic,weightAt=rows*depth,biasAt=weightAt+oc*depth,outAt=biasAt+oc,required=(outAt+rows*oc)*4;
    if(wasm.memory.buffer.byteLength<required)wasm.memory.grow(Math.ceil((required-wasm.memory.buffer.byteLength)/65536));
    const memory=new Float32Array(wasm.memory.buffer);
    if(k===1)memory.set(input,0);
    else{
      memory.fill(0,0,weightAt);
      const r=k>>1;
      for(let y=0;y<h;y++)for(let x=0;x<w;x++){
        let p=(y*w+x)*depth;
        for(let dy=-r;dy<=r;dy++)for(let dx=-r;dx<=r;dx++,p+=ic)if(y+dy>=0&&y+dy<h&&x+dx>=0&&x+dx<w){
          const j=((y+dy)*w+x+dx)*ic;memory.set(input.subarray(j,j+ic),p);
        }
      }
    }
    memory.set(weight,weightAt);memory.set(bias,biasAt);
    wasm.matmul(0,weightAt*4,outAt*4,biasAt*4,rows,oc,depth);
    const out=memory.slice(outAt,outAt+rows*oc);
    if(activation)for(let i=0;i<out.length;i++)out[i]=silu(out[i]);
    return out;
  }
  function decodeModel(model){
    if(model.decoded)return model.decoded;
    const decoded={};
    for(const [key,value] of Object.entries(model)){
      // Base64 decoding without DOM or runtime dependencies.
      const abc='ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/',bytes=new Uint8Array(value.length*3/4|0);
      let acc=0,bits=0,n=0;for(const ch of value){if(ch==='=')break;acc=(acc<<6)|abc.indexOf(ch);bits+=6;if(bits>=8){bits-=8;bytes[n++]=(acc>>bits)&255}}
      decoded[key]=new Float32Array(bytes.buffer,0,n/4);
    }Object.defineProperty(model,'decoded',{value:decoded});return decoded;
  }
  function infer(data,f,models,idx,originalWidth){
    const w=f.width,h=f.height,n=w*h,planes=data.slice(),constants=[];
    for(const k of [129,513])for(const a of data)planes.push(box(a,w,h,Math.max(3,Math.round(k*w/originalWidth))|1));
    const q=data.map(a=>samples(Float32Array.from(a,Math.sinh),f.mask,8,[.1,.9]));
    constants.push(...q.map(v=>Math.asinh(v[0])),...q.map(v=>Math.log1p(v[1]-v[0])));
    const out=new Float32Array(n*3);
    for(let top=0;top<h;top+=128)for(let left=0;left<w;left+=128){
      const x0=Math.max(0,left-2),y0=Math.max(0,top-2),x1=Math.min(w,left+130),y1=Math.min(h,top+130),tw=x1-x0,th=y1-y0;
      const feat=new Float32Array(tw*th*40),star=new Float32Array(tw*th*16),diff=new Float32Array(tw*th*32);
      for(let y=y0;y<y1;y++)for(let x=x0;x<x1;x++){
        const i=y*w+x,j=(y-y0)*tw+x-x0;
        for(let b=0;b<24;b++)feat[j*40+b]=planes[b][i];
        feat.set(constants,j*40+24);
        for(let b=0;b<8;b++){star[j*16+b]=feat[j*40+b];star[j*16+8+b]=feat[j*40+b]-feat[j*40+8+b]}
        for(let b=0;b<32;b++)diff[j*32+b]=feat[j*40+8+b];
      }
      for(const [modelIndex,blend] of [[0,.65],[idx+1,.35]]){
        const m=decodeModel(models[modelIndex]);
        let d=conv(diff,tw,th,32,96,1,m['diffuse.0.weight'],m['diffuse.0.bias'],true);
        d=conv(d,tw,th,96,64,1,m['diffuse.2.weight'],m['diffuse.2.bias'],true);
        d=conv(d,tw,th,64,3,1,m['diffuse.4.weight'],m['diffuse.4.bias'],false);
        let st=conv(star,tw,th,16,32,3,m['stars.0.weight'],m['stars.0.bias'],true);
        st=conv(st,tw,th,32,32,3,m['stars.2.weight'],m['stars.2.bias'],true);
        st=conv(st,tw,th,32,3,1,m['stars.4.weight'],m['stars.4.bias'],false);
        const p=key=>m['recipe.'+key],mix=Array.from(p('mix'),softplus),steps=Array.from(p('steps'),softplus),lum=Array.from(p('luminance'),Math.exp),sum=lum.reduce((s,v)=>s+v,0),gains=Array.from(p('gain'),Math.exp),finish=Array.from(p('finish'),Math.exp),detail=Array.from(p('detail'),Math.tanh),sat=Array.from(p('saturation'),Math.tanh);
        const shaped=new Float64Array(8),rgb=new Float64Array(3);
        for(let y=top;y<Math.min(h,top+128);y++)for(let x=left;x<Math.min(w,left+128);x++){
          const i=y*w+x,j=(y-y0)*tw+x-x0,o=j*40;let structure=0,compact=0;
          for(let b=0;b<8;b++){
            const sub=p('subtraction')[b],v=feat[o+b],g=gains[b]*Math.exp(-sub*feat[o+32+b]*.25),flux=Math.max(0,v-p('floor')[b]-sub*feat[o+24+b])*g;
            let s=0;for(let k=0;k<6;k++)s+=steps[b*6+k]*clamp(flux/((k+1)*.35),0,1);shaped[b]=s;
            structure+=(v-feat[o+8+b]+.5*(feat[o+8+b]-feat[o+16+b]))*lum[b]/sum;compact+=Math.max(0,v-feat[o+8+b])*.5;
          }
          let gray=0;for(let c=0;c<3;c++){rgb[c]=dot(shaped,0,mix,c*8,8)+structure*detail[c];gray+=rgb[c]/3}
          for(let c=0;c<3;c++){const v=rgb[c]+(rgb[c]-gray)*sat[c],base=clamp(Math.pow(-Math.expm1(-Math.max(v,1e-6)),finish[c]),.002,.998);
            const logit=Math.log(base/(1-base))+d[j*3+c]+clamp(compact,0,1)*st[j*3+c];
            out[i*3+c]+=blend/(1+Math.exp(-logit));
          }
        }
      }
    }return out;
  }
  function luminance(rgb,f){
    const gray=new Float32Array(f.mask.length);for(let i=0;i<gray.length;i++)gray[i]=rgb[i*3]*.2126+rgb[i*3+1]*.7152+rgb[i*3+2]*.0722;
    const q=samples(f.anchor,f.mask,5,[.1,.5,.9,.99]),p=samples(gray,f.mask,5,[.1,.5,.9,.99]);
    for(let i=0;i<gray.length;i++){const observed=clamp(map(f.anchor[i],q,p),0,1),ratio=clamp((.5*gray[i]+.5*observed+.015)/(gray[i]+.015),.5,2);for(let c=0;c<3;c++)rgb[i*3+c]=clamp(rgb[i*3+c]*ratio,0,1)}
    return rgb;
  }
  function gaussian(a,w,h,sigma){
    const r=Math.round(4*sigma),k=Array.from({length:2*r+1},(_,i)=>Math.exp(-.5*((i-r)/sigma)**2)),sum=k.reduce((s,v)=>s+v,0);
    const tmp=new Float32Array(w*h),out=new Float32Array(w*h);
    for(let y=0;y<h;y++)for(let x=0;x<w;x++){let v=0;for(let j=-r;j<=r;j++)v+=a[y*w+reflect(x+j,w)]*k[j+r];tmp[y*w+x]=v/sum}
    for(let y=0;y<h;y++)for(let x=0;x<w;x++){let v=0;for(let j=-r;j<=r;j++)v+=tmp[reflect(y+j,h)*w+x]*k[j+r];out[y*w+x]=v/sum}return out;
  }
  function render(entries,w,h,source,config,auto=true){
    const preview=field(entries,w,h,true),q=stats(preview),target=config.target,span=target.map(v=>Math.max(v[3]-v[0],.1));
    const distances=config.stats.slice(1).map(s=>s.reduce((sum,v,b)=>sum+v.reduce((a,x,j)=>a+((x-q[b][j])/span[b])**2,0),0));
    const idx=distances.indexOf(Math.min(...distances)),ds=auto?source:target;
    let trigger=0;
    if(auto){
      const previewRgb=luminance(infer(normalize(preview,ds,target,0),preview,config.models,idx,w),preview);
      const gray=Float32Array.from(preview.mask,(v,i)=>v*(.299*previewRgb[i*3]+.587*previewRgb[i*3+1]+.114*previewRgb[i*3+2]));
      const blur=gaussian(gray,384,384,5),coverage=gaussian(preview.mask,384,384,5);
      let bright=0,n=0;
      for(let i=0;i<gray.length;i++)if(preview.mask[i]){n++;if(blur[i]/Math.max(coverage[i],.001)>.65)bright++}
      trigger=clamp((bright/n-.04)/.35,0,1);
    }
    const full=field(entries,w,h);
    const input=auto?normalize(full,ds,target,trigger):full.data;
    const rgb=luminance(infer(input,full,config.models,idx,w),full);
    return {rgb,mask:full.mask,idx,trigger};
  }
  return {field,stats,render,conv,convJS,dot,resize};
}
