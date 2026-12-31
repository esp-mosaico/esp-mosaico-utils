// SPDX-License-Identifier: Apache-2.0
// No remote dependencies. Never populate a secret input from a stored value.
function mosaicoFields(parent, fields) {
  const controls = new Map();
  const group = document.createDocumentFragment();
  for (const field of fields) {
    if (!/^[a-z][a-z0-9_]*$/.test(field.id) || controls.has(field.id) || document.getElementById(field.id))
      throw Error('Invalid field identifier');
    const el = document.createElement('input');
    el.id = field.id;
    el.type = field.sensitive ? 'password' : 'text';
    el.autocomplete = 'off';
    el.spellcheck = false;
    el.autocapitalize = 'none';
    el.setAttribute('aria-label',field.label);
    el.placeholder = field.label;
    controls.set(field.id, el);
    group.append(el);
  }
  parent.prepend(group);
  return controls;
}

function mosaicoSession(seal = null) {
const fragment=location.hash.slice(1);
history.replaceState(null,'',location.pathname);
if (seal ? !/^[a-f0-9]{32}\.[a-f0-9]{32}$/.test(fragment) : !/^[a-f0-9]{32}$/.test(fragment)) return null;
const [ticket,key] = fragment.split('.');
return async function post(body){
 if (seal) body=seal(key,ticket,body);
 const c=new AbortController(),timer=setTimeout(()=>c.abort(),4500);
 try{
  const r=await fetch('/session',{method:'POST',headers:{'X-Mosaico-Session':ticket},body,cache:'no-store',redirect:'error',signal:c.signal});
  const text=await r.text();
  if(!r.ok){const e=Error(text||String(r.status));e.status=r.status;throw e}
  return text
 }finally{clearTimeout(timer)}
}
}

// Keep service fields first for an already provisioned device. With no
// system network, bring connectivity forward without forcing enrollment.
function mosaicoSetupSections(panel, group, {direct, hasNetwork}) {
  group.open = direct && !hasNetwork;
  if (direct && !hasNetwork) panel.prepend(group);
}
