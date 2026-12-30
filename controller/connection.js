'use strict';
const JeepLink = (() => {
  const get = (store,key) => {try{return store.getItem(key)||'';}catch{return '';}};
  const put = (store,key,val) => {try{if(val)store.setItem(key,val);else store.removeItem(key);}catch{}};
  function address(input) {
    const url = new URL(input.includes('://')?input:'https://'+input);
    const ip=url.hostname.split('.').map(Number);
    if(url.protocol!=='https:' || url.username || url.password || url.search || url.hash ||
       url.pathname!=='/' || (url.port && url.port!=='8443') || ip.length!==4 ||
       !ip.every(n=>Number.isInteger(n)&&n>=0&&n<=255) ||
       !(ip[0]===10 || (ip[0]===172&&ip[1]>=16&&ip[1]<=31) || (ip[0]===192&&ip[1]===168)))
      throw Error('Enter the Pi’s private Wi-Fi address shown on the Trail Map.');
    url.port='8443';return url.origin;
  }
  let url=get(localStorage,'jc.bridge.address'),token=get(sessionStorage,'jc.bridge.token'),epoch=0;
  try{url=address(url);}catch{url='';token='';}
  async function post(base,path,data,bearer) {
    const headers={'Content-Type':'application/json'};
    if(bearer)headers.Authorization='Bearer '+bearer;
    let response;
    try {
      response=await fetch(base+'/ipad/'+path,{method:'POST',headers,body:JSON.stringify(data),
        cache:'no-store',credentials:'omit',redirect:'error',signal:AbortSignal.timeout(3500)});
    }catch{throw Error('Pi unreachable. Check Wi-Fi, local-network permission and trust for the Pi certificate.');}
    const result=await response.json();
    if(!response.ok){const err=Error(result.error||'Pi request failed');err.status=response.status;throw err;}
    return result;
  }
  function forget(){epoch++;token='';put(sessionStorage,'jc.bridge.token','');}
  async function call(path,data={}) {
    if(!token)throw Error('Pair the iPad in Settings.');
    const generation=epoch;
    try {
      const result=await post(url,path,data,token);
      if(generation!==epoch)throw Error('Pairing changed.');
      return result;
    }catch(e){if(e.status===401 && generation===epoch)forget();throw e;}
  }
  async function pair(input,code) {
    const next=address(input.trim());
    if(!/^\d{8}$/.test(code))throw Error('Enter the eight-digit code shown on the Pi.');
    if(token && url!==next)throw Error('Disconnect the current Pi before pairing a different one.');
    const result=await post(next,'pair',{code},'');
    if(typeof result.token!=='string'||result.token.length<32)throw Error('Unexpected pairing response.');
    epoch++;url=next;token=result.token;
    put(localStorage,'jc.bridge.address',url);put(sessionStorage,'jc.bridge.token',token);
  }
  async function disconnect(){try{if(token)return await call('disconnect');}finally{forget();}}
  return {call,pair,disconnect,get url(){return url;},get paired(){return !!token;}};
})();
