"""Offline JavaScript parity checks for the calibrated display-only Orion recipe."""
import json
import math
from pathlib import Path
import shutil
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]
JSC = Path("/System/Library/Frameworks/JavaScriptCore.framework/Versions/A/Helpers/jsc")
ENGINE = shutil.which("node") or (str(JSC) if JSC.exists() else None)

@unittest.skipUnless(ENGINE, "JavaScript engine unavailable")
class PressRecipeTest(unittest.TestCase):
    def test_calibration_and_mask(self):
        html = (ROOT / "viewer/index.html").read_text()
        code = html[html.index("const PRESS_BANDS="):html.index("function updatePressNote()")]
        params = [.05959662237118367,.682215242945254,.9569026622500835,.3704532944784557,3.201792280841709,
                  .967915422027815,.058206245319825156,.02249137159157169,2.2380515970728294,2.296928116525898,2.315521743723303]
        def reference(values):
            l0, scale, gamma, w, chroma, *rest = params
            u = max((values[3]-l0)*math.exp(scale),0)
            t = w*(-math.expm1(-u**gamma))+(1-w)*(-math.expm1(-(u*.07)**gamma))
            c = [math.log1p(max(v-o,0)*math.exp(g)) for v,o,g in zip(values,rest[:3],rest[3:])]
            d = [v/(.35+sum(c)/3) for v in c]
            y = sum(v*k for v,k in zip(d,[.2126,.7152,.0722]))
            return [math.floor(255*max(0,min(1,t*(1+chroma*(v-y)*(1-t))))+.5) for v in d]+[255]
        samples = [[1.3,.33,.25,.35],[2.8,1.6,2.4,1.7],[100,80,70,90],[-1,-2,-3,0],[1.5,.5,.7,.55],[1.5,.5,.7,.55]]
        expected = sum([reference(v) for v in samples[:-1]], []) + [0,0,0,255]
        js = """
const clamp=(x,l,h)=>Math.min(h,Math.max(l,x)),byte=x=>Math.round(clamp(x,0,1)*255);
class ImageData{constructor(w,h){this.data=new Uint8ClampedArray(w*h*4)}}
const s={width:6,height:1}, arrays={};
""" + code + "\nconst samples=" + json.dumps(samples) + """;
for(let j=0;j<4;j++) arrays[PRESS_BANDS[j]]={meta:{unit:'MJy/sr',layers:{valid:{}}},science:samples.map(v=>v[j]),pressValid:[1,1,1,1,1,1]};
arrays.F062.pressValid[5]=0;
const before=Array.from(pressRender().data);
arrays.F158={science:samples.map(()=>1e9)};
const after=Array.from(pressRender().data);
if(JSON.stringify(before)!==JSON.stringify(after))throw Error('Inactive F158 changed composite');
if(!pressCompatible(arrays))throw Error('Compatible data rejected');
arrays.F106.meta.unit='counts';
if(pressCompatible(arrays))throw Error('Wrong units accepted');
""" + "\nconst expected=" + json.dumps(expected) + ";if(JSON.stringify(before)!==JSON.stringify(expected))throw Error(JSON.stringify(before));"
        subprocess.run([ENGINE,"-e",js],check=True,capture_output=True,text=True)

    def test_press_recipe_adapts_to_available_bands(self):
        html = (ROOT / "viewer/index.html").read_text()
        code = html[html.index("const PRESS_BANDS="):html.index("function updatePressNote()")]
        js = """
const clamp=(x,l,h)=>Math.min(h,Math.max(l,x)),byte=x=>Math.round(clamp(x,0,1)*255);
class ImageData{constructor(w,h){this.data=new Uint8ClampedArray(w*h*4)}}
const s={width:3,height:1}, arrays={};
""" + code + """
const layer=(science,valid=[1,1,1])=>({meta:{unit:'MJy/sr',layers:{valid:{}}},science,pressValid:valid});
for(const b of ['F062','F106','F129','F158','F184','F213'])arrays[b]=layer([.7,1,2]);
arrays.F158.pressValid[1]=0;
const plan=pressBandPlan(arrays);
if(JSON.stringify(plan)!==JSON.stringify(['F213','F106','F062','F158']))throw Error('Galactic center plan incorrect');
const im=pressRender().data;
if(!im.slice(0,3).some(Boolean)||im[4]!==0||im[5]!==0||im[6]!==0||!im.slice(8,11).some(Boolean))throw Error('Substituted validity was ignored');
if(JSON.stringify(Array.from(im.slice(0,3)))!==JSON.stringify(pressPixel(.7,.7,.7,.7*.97).map(byte)))throw Error('F158 luminance correction missing');
delete arrays.F158;pressCache=null;
if(pressBandPlan(arrays)[3]!=='F129')throw Error('Nearest fallback incorrect');
for(const b of Object.keys(arrays))if(b!=='F213')delete arrays[b];
pressCache=null;
const mono=pressRender().data;
if(mono[0]!==mono[1]||mono[1]!==mono[2]||mono[0]===0)throw Error('Single band is not grayscale');
arrays.F213.meta.unit='counts';
if(pressBandPlan(arrays)!==null)throw Error('Unknown calibration accepted');
"""
        subprocess.run([ENGINE,"-e",js],check=True,capture_output=True,text=True)

    def test_lmc_profile_exposure_fallback_and_validity(self):
        html = (ROOT / "viewer/index.html").read_text()
        code = html[html.index("const PRESS_BANDS="):html.index("function updatePressNote()")]
        js = """
const clamp=(x,l,h)=>Math.min(h,Math.max(l,x)),byte=x=>Math.round(clamp(x,0,1)*255);
class ImageData{constructor(w,h){this.data=new Uint8ClampedArray(w*h*4)}}
const s={width:2,height:1}, arrays={};
""" + code + """
const profile=pressRenderProfile('lmc_press');
const layer=(v,mask=[1,1])=>({meta:{unit:'MJy/sr',layers:{valid:{}}},science:[v,v],pressValid:mask});
for(const [i,b] of profile.bands.slice(0,-1).entries())arrays[b]=layer(i*.2+.55);
arrays.F129=layer(99);
const plan=pressBandPlan(arrays,profile);
if(plan.at(-1)!=='F184'||plan.includes('F129'))throw Error('Unexpected LMC band plan');
const base=pressRender(false,0,null,profile).data;
const brighter=pressRender(false,1,null,profile).data;
if(!(brighter[0]>base[0]))throw Error('Exposure compensation did not brighten the image');
delete arrays.F184;
pressCache=null;
arrays.F158.pressValid[1]=0;
if(pressBandPlan(arrays,profile).at(-1)!=='F158')throw Error('LMC luminance fallback failed');
const substitute=pressRender(false,0,null,profile).data;
if(!substitute.slice(0,3).some(Boolean)||substitute.slice(4,7).some(Boolean))throw Error('LMC fallback validity ignored');
const orion=pressRender().data;
if(JSON.stringify(Array.from(orion))===JSON.stringify(Array.from(substitute)))throw Error('Profile cache collision');
"""
        subprocess.run([ENGINE, "-e", js], check=True, capture_output=True, text=True)

    def test_display_enhancements(self):
        html = (ROOT / "viewer/index.html").read_text()
        code = html[html.index("const PRESS_BANDS="):html.index("function updatePressNote()")]
        js = """
const clamp=(x,l,h)=>Math.min(h,Math.max(l,x)),byte=x=>Math.round(clamp(x,0,1)*255);
class ImageData{constructor(w,h){this.data=new Uint8ClampedArray(w*h*4)}}
""" + code + """
const w=128,h=128,n=w*h,v=new Uint8Array(n).fill(1),src=Float32Array.from({length:n},(_,i)=>Math.floor(i/w)<64?1:1.5);
const fixed=pressSeams(src,v,w,h);
if(src[0]!==1||src[n-1]!==1.5||Math.abs(fixed[0]-fixed[n-1])>1e-5)throw Error('Seam fix mutated data or left a step');
for(const sigma of [1,3,12,40]){
  const blur=pressGaussian(new Float32Array(35).fill(.75),7,5,sigma);
  if(blur.some(x=>Math.abs(x-.75)>1e-5))throw Error('Constant field changed');
}
const im=new ImageData(32,32),mask=new Uint8Array(1024).fill(1);
for(let i=0;i<1024;i++){im.data.set([230,220,210,255],4*i)}
for(let y=13;y<19;y++)for(let x=13;x<19;x++){const i=y*32+x;mask[i]=0;im.data.set([0,0,0,255],i*4)}
mask[0]=0;im.data.set([0,0,0,255],0);
const marked=pressFillHoles(im,mask,32,32);
if(!marked[15*32+15]||im.data[4*(15*32+15)]!==230||mask[15*32+15]!==0||marked[0]||im.data[0]!==0)throw Error('Invalid repair or edge fill');
"""
        subprocess.run([ENGINE,"-e",js],check=True,capture_output=True,text=True)

    def test_default_panel_plan(self):
        html = (ROOT / "viewer/index.html").read_text()
        mapping = html[html.index("function wavelengthMapping("):html.index("function setRecipe(")]
        plan = html[html.index("function panelPlan("):html.index("let images=[],renderCanvases=")]
        js = mapping + plan + """
const chosen=panelPlan('orion',false,false,'F213','F158',false);
if(!chosen.showOrion||chosen.showWavelength||chosen.third!=='F213')throw Error('Wrong Orion second panel');
if(panelPlan('orion',true,false,'F213','F158',true).showOrion||panelPlan('orion',false,true,'F213','F158',true).showOrion)throw Error('Blink/capture must retain grayscale');
const p=panelPlan('wavelength',false,false,'F213','F158',false);
if(!p.showWavelength||p.third!=='F213'||p.phase!=='F213')throw Error('Wrong default panel plan');
const blink=panelPlan('wavelength',true,false,'F213','F158',true);
const capture=panelPlan('wavelength',false,true,'F213','F158',true);
if(blink.showWavelength||capture.showWavelength||blink.phase!=='F158'||capture.phase!=='F158')throw Error('Comparison capture must remain grayscale');
const old=panelPlan('comparison',false,false,'F213','F158',false);
if(old.showWavelength||old.third!=='F158')throw Error('Legacy comparison layout broken');
const m=wavelengthMapping({F213:1,F062:1,F146:1,F158:1,F106:1});
if(JSON.stringify(m.F062)!=='[0,0,1,1]'||JSON.stringify(m.F213)!=='[1,0,0,1]'||Math.abs(m.F146[0]-(Math.log(146/62)/Math.log(213/62)-.5))>1e-12)throw Error('Wrong wavelength weights');
"""
        subprocess.run([ENGINE,"-e",js],check=True,capture_output=True,text=True)

if __name__ == "__main__":
    unittest.main()
