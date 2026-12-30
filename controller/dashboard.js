'use strict';
$('home-hw').onclick=()=>go('settings');
const pairButton=$('pair'), disconnectButton=$('unpair');
$('pi-url').value=JeepLink.url;
pairButton.onclick=async()=>{
  pairButton.disabled=true;
  try {
    await JeepLink.pair($('pi-url').value,$('pi-code').value.trim());
    $('pi-code').value='';relay.revision=-1;bridgeStatus='Paired';await poll();toast('iPad paired with Jeep Command');
  }catch(e){bridgeStatus=e.message;$('link-status').textContent=e.message;toast(e.message);}
  finally{pairButton.disabled=false;}
};
disconnectButton.onclick=async()=>{
  disconnectButton.disabled=true;
  try{const reply=await JeepLink.disconnect();bridgeStatus=reply?.off_confirmed?'Disconnected · ESP32 outputs off':'Disconnected · ESP32 could not confirm all off';}
  catch{bridgeStatus='Pi did not confirm disconnect. Outputs expire after the 10-second heartbeat timeout.';}
  lostRelays('Disconnected');currentObd={};clearAircraft();await poll();
};
function clearAircraft(){
  $('air-table').hidden=true;$('air-rows').replaceChildren();$('air-start').disabled=$('air-stop').disabled=true;
}
let fetchingAir=false;
async function refreshAircraft(enabled){
  if(fetchingAir||activePage!=='aircraft'||document.hidden)return;
  fetchingAir=true;
  $('air-start').disabled=$('air-stop').disabled=true;
  try{
    const s=await JeepLink.call('aircraft',typeof enabled==='boolean'?{enabled}:{});
    $('air-start').disabled=!s.available||s.running;$('air-stop').disabled=!s.running;
    $('air-state').textContent=s.error||(!s.available?'Receiver software unavailable':!s.running?'Receiver off':
      !s.fresh?'Waiting for decoder data':s.aircraft.length?s.aircraft.length+' aircraft heard':'Listening on 1090 MHz · waiting for aircraft');
    const list=$('air-rows');list.replaceChildren();
    for(const a of s.aircraft){
      const tr=document.createElement('tr');
      for(const value of [a.flight||a.id,a.altitude??'—',a.speed??'—',a.position?.map(n=>n.toFixed(3)).join(', ')||'—']){
        const td=document.createElement('td');td.textContent=value;tr.append(td);
      }list.append(tr);
    }
    $('air-table').hidden=!list.children.length;
  }catch(e){clearAircraft();$('air-state').textContent=e.message;}
  finally{fetchingAir=false;}
}
$('air-start').onclick=()=>refreshAircraft(true);$('air-stop').onclick=()=>refreshAircraft(false);
setInterval(()=>refreshAircraft(),2200);
document.addEventListener('visibilitychange',()=>{
  if(document.hidden){currentObd={};lostRelays('Dashboard paused');clearAircraft();}
  else{poll();refreshAircraft();}
});
setInterval(()=>{
  if(document.hidden)return;
  const {tilt}=TabletSensors.sample();
  $('pitch').textContent=num(tilt?.pitch_deg,0,'°');$('roll').textContent=num(tilt?.roll_deg,0,'°');
  const clip=v=>Math.max(-55,Math.min(55,v||0));
  $('pitch-car').style.transform='rotate('+(12-clip(tilt?.pitch_deg))+'deg)';
  $('roll-car').style.transform='rotate('+clip(tilt?.roll_deg)+'deg)';
},150);
if('serviceWorker' in navigator){
  navigator.serviceWorker.register('../sw.js').then(()=>navigator.serviceWorker.ready).then(async()=>{
    const cached=await caches.match(new URL('index.html',location.href));
    $('offline-state').textContent=cached?'Dashboard saved for offline use.':'Reload online once to finish saving the dashboard.';
  }).catch(()=>{$('offline-state').textContent='Offline copy unavailable. Open the dashboard online first.';});
}
