'use strict';
const TabletSensors=(()=>{
  let gps=null,tilt=null,fixAt=0,tiltAt=0,watch=null,motion=false,gravity,source='',motionAt=0;
  let gpsStatus='Tap Enable iPad GPS', tiltStatus='Tap Enable iPad tilt', rawPitch=0, rawRoll=0;
  let baseline={pitch:0,roll:0};
  try {const v=JSON.parse(localStorage.getItem('jc.mount.zero'));if(Number.isFinite(v?.pitch)&&Number.isFinite(v?.roll))baseline=v;}catch{}
  const valid=Number.isFinite;
  function enableGps() {
    if(!navigator.geolocation||!window.isSecureContext){gpsStatus='Location requires HTTPS and Location Services';return;}
    if(watch!==null)navigator.geolocation.clearWatch(watch);
    gps=null;gpsStatus='Waiting for iPad location';
    watch=navigator.geolocation.watchPosition(p=>{
      const c=p.coords;
      if(!valid(c.latitude)||!valid(c.longitude))return;
      gps={latitude:c.latitude,longitude:c.longitude};
      if(valid(c.accuracy))gps.accuracy_m=c.accuracy;
      if(valid(c.altitude))gps.elevation_ft=c.altitude*3.28084;
      if(valid(c.speed)&&c.speed>=0)gps.speed_mph=c.speed*2.23694;
      if(valid(c.heading)&&c.heading>=0&&c.speed>=1)gps.course_deg=c.heading%360;
      fixAt=Math.min(Date.now(),p.timestamp);gpsStatus='iPad GPS';
    },e=>{gps=null;gpsStatus=e.code===1?'Location denied. Allow location for this site in Safari.':'Waiting for a fresh iPad GPS fix';},
    {enableHighAccuracy:true,maximumAge:1000,timeout:20000});
  }
  function setTilt() {
    tilt={pitch_deg:rawPitch-baseline.pitch,roll_deg:((rawRoll-baseline.roll+540)%360)-180};
  }
  function apply(v,from) {
    if(!v.every(valid))return;
    const mag=Math.hypot(...v);if(mag<5||mag>15)return;
    if(source!==from)gravity=null;
    gravity=gravity?gravity.map((n,i)=>0.8*n+0.2*v[i]):v;
    const [x,y,z]=gravity;
    const angle=((screen.orientation?.angle??window.orientation??0)+360)%360;
    const [sx,sy]=angle===90?[y,-x]:angle===180?[-x,-y]:angle===270?[-y,x]:[x,y];
    rawPitch=Math.atan2(-z,Math.hypot(sx,sy))*180/Math.PI;
    rawRoll=Math.atan2(-sx,sy)*180/Math.PI;
    source=from;tiltAt=Date.now();tiltStatus='iPad tilt';setTilt();
  }
  function acceleration(e){const a=e.accelerationIncludingGravity;if(a&&[a.x,a.y,a.z].every(valid)&&Math.hypot(a.x,a.y,a.z)>=5&&Math.hypot(a.x,a.y,a.z)<=15){apply([a.x,a.y,a.z],'motion');motionAt=Date.now();}}
  function orientation(e){if(Date.now()-motionAt<1500||!valid(e.beta)||!valid(e.gamma))return;
    const b=e.beta*Math.PI/180,g=e.gamma*Math.PI/180;
    apply([-9.81*Math.cos(b)*Math.sin(g),9.81*Math.sin(b),9.81*Math.cos(b)*Math.cos(g)],'orientation');
  }
  async function enableTilt(){
    if(!window.DeviceMotionEvent&&!window.DeviceOrientationEvent){tiltStatus='Motion sensors unavailable';return;}
    tiltStatus='Waiting for iPad motion permission';
    try{
      const requests=[];
      for(const api of [window.DeviceMotionEvent,window.DeviceOrientationEvent]){
        if(typeof api?.requestPermission==='function')requests.push(api.requestPermission());
      }
      if(requests.length && !(await Promise.allSettled(requests)).some(r=>r.value==='granted'))throw Error('Motion permission denied');
      if(!motion){addEventListener('devicemotion',acceleration);addEventListener('deviceorientation',orientation);motion=true;}
      tiltStatus='Waiting for iPad motion';
    }catch(e){tiltStatus=e.message;}
  }
  function sample(){
    const now=Date.now(),gAge=(now-fixAt)/1000,tAge=(now-tiltAt)/1000;
    return {gps:gps&&gAge>=0&&gAge<30?{...gps,age:gAge}:null,tilt:tilt&&tAge>=0&&tAge<3?{...tilt,age:tAge}:null};
  }
  function zero(){if(!sample().tilt)throw Error('Enable tilt and wait for a reading first.');
    baseline={pitch:rawPitch,roll:rawRoll};try{localStorage.setItem('jc.mount.zero',JSON.stringify(baseline));}catch{}
    setTilt();
  }
  return {enableGps,enableTilt,zero,sample,get gpsStatus(){return gps&&!sample().gps?'iPad GPS fix stale':gpsStatus;},
    get tiltStatus(){return tilt&&!sample().tilt?'iPad tilt stale':tiltStatus;}};
})();
