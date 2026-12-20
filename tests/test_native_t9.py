"""Offline parity of the bundled SIMD and scalar convolution kernels."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
JSC = Path("/System/Library/Frameworks/JavaScriptCore.framework/Versions/A/Helpers/jsc")
ENGINE = shutil.which("node") or (str(JSC) if JSC.exists() else None)


@unittest.skipUnless(ENGINE, "JavaScript engine unavailable")
class NativeT9Test(unittest.TestCase):
    def test_embedded_engine_and_simd(self):
        html = (ROOT / "viewer/index.html").read_text()
        source = (ROOT / "viewer/lmc-native.js").read_text()
        self.assertIn(source, html)
        check = """
const engine=nativeT9Engine();
const inputs=Float32Array.from({length:12*9*16},(_,i)=>Math.sin(i));
const weights=Float32Array.from({length:32*16*9},(_,i)=>Math.cos(i)*.1);
const bias=new Float32Array(32);
const scalar=engine.convJS(inputs,12,9,16,32,3,weights,bias,true);
const simd=engine.conv(inputs,12,9,16,32,3,weights,bias,true);
let max=0;for(let i=0;i<scalar.length;i++)max=Math.max(max,Math.abs(scalar[i]-simd[i]));
if(max>1e-5)throw Error('SIMD mismatch '+max);
const data=new Float32Array([1,2,3,4]),valid=new Uint8Array([1,1,1,1]);
const field=engine.field([{band:62,science:data,valid},{band:213,science:data,valid}],2,2);
if(field.data.length!==8||field.data.some(p=>p.length!==4))throw Error('Missing filter adaptation failed');
"""
        with tempfile.TemporaryDirectory() as folder:
            script = Path(folder) / "test.js"
            script.write_text(source + check)
            subprocess.run([ENGINE, str(script)], check=True, capture_output=True, text=True)
