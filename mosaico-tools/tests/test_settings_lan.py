"""Verify the offline form bundle against a standard AES-GCM receiver."""
from pathlib import Path
import shutil
import subprocess

import pytest

WEB = Path(__file__).resolve().parents[1] / "components/esp_mosaico_settings_web"


def test_protected_lan_form():
    node = shutil.which("node")
    if not node:
        pytest.skip("Needs Node.js")
    script = """
const assert = require('node:assert/strict');
const {createDecipheriv,webcrypto} = require('node:crypto');
const {readFileSync} = require('node:fs');
const {runInNewContext} = require('node:vm');
const ticket = '01'.repeat(16), key = '23'.repeat(16);
const scripts = ['vendor/lan.min.js','settings.js'].map(f=>readFileSync(f,'utf8')).join('\\n');
const ctx = {
  crypto: {getRandomValues: bytes => webcrypto.getRandomValues(bytes)},
  location: {hash:'#'+ticket+'.'+key,pathname:'/'},
  history: {replaceState(_a,_b,path){assert.equal(path,'/');ctx.location.hash='';}},
  TextEncoder, AbortController, setTimeout, clearTimeout,
  fetch: async (url,init)=>{
    assert.equal(url,'/session');
    assert.deepEqual(Object.keys(init.headers),['X-Mosaico-Session']);
    assert.equal(init.headers['X-Mosaico-Session'],ticket);
    const wire = Buffer.from(init.body);
    const aes = createDecipheriv('aes-128-gcm',Buffer.from(key,'hex'),wire.subarray(0,12));
    aes.setAuthTag(wire.subarray(-16));
    aes.setAAD(Buffer.from(ticket));
    const text = Buffer.concat([aes.update(wire.subarray(12,-16)),aes.final()]);
    assert.equal(text.toString(),'save\\nsynthetic-网络');
    return {ok:true,text:async()=>'pending'};
  }
};
const session = runInNewContext(scripts+'\\n()=>mosaicoSession(MosaicoLan.seal)',ctx);
const post = session();
assert.equal(ctx.location.hash,'');
ctx.location.hash='#'+ticket;
assert.equal(session(),null);
post('save\\nsynthetic-网络').then(async reply=>{
  assert.equal(reply,'pending');
  ctx.fetch = async ()=>({ok:false,status:403,text:async()=>'expired'});
  await assert.rejects(()=>post('save\\nsynthetic-网络'), err=>err.message==='expired'&&err.status===403);
}).catch(e=>{console.error(e);process.exitCode=1});
"""
    subprocess.run([node, "-e", script], cwd=WEB, check=True, timeout=15)
