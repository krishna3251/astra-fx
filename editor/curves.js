// Pure curve functions. test_motion.py checks parity with the Python evaluator.
const bounds = {zoom:[1,3],x:[-.25,.25],y:[-.25,.25],roll:[-25,25],shake:[0,.05],glow:[0,3],speed:[0,8]}
const presets = {
  "sine": [
    0.37,
    0,
    0.63,
    1
  ],
  "accelerate": [
    0.55,
    0,
    0.9,
    0.35
  ],
  "decelerate": [
    0.1,
    0.65,
    0.45,
    1
  ],
  "expo": [
    0.48,
    0,
    0.52,
    1
  ],
  "snap": [
    0.12,
    0.82,
    0.24,
    1
  ],
  "anticipate": [
    0.65,
    0,
    0.85,
    0.2
  ]
}
const modes = ['auto','ease','linear','hold','bezier',...Object.keys(presets)]
const clamp = (v,a,b) => Math.min(b,Math.max(a,v))
// Bounds mirror fxspec.CONTROLS. Effects execute in the Python renderer.
const effectBounds={
  directional_blur:{"length":[0,0.25],"angle":[-360,360]},
  bloom:{"threshold":[0,1],"knee":[0,0.5],"radius":[0.001,0.25],"strength":[0,8]},
  rgb_split:{"distance":[-0.15,0.15],"angle":[-360,360]},
  lens:{"strength":[-0.32,0.7]},
  displacement:{"distance":[-0.35,0.35],"waves":[0.25,32],"phase":[-100,100]},
  chromatic_aberration:{"strength":[-0.15,0.15]},
  energy_stroke:{"width":[0.0005,0.05],"halo":[0.001,0.2],"intensity":[0,5],"progress":[0,1],"tail":[0.001,1]},
  impact_flash:{"strength":[0,1],"decay":[0.005,2]},
  camera_shake:{"amplitude":[0,0.15],"frequency":[0.1,60],"rotation":[0,25],"decay":[0,40]},
  grade:{"exposure":[-4,4],"contrast":[0,3],"saturation":[0,3],"temperature":[-1,1],"tint":[-1,1]}
}
function validateEffects(stack,frames,check,num){
  const object=v=>v!==null&&typeof v==='object'&&!Array.isArray(v)
  const only=(v,allowed)=>object(v)&&Object.keys(v).every(k=>allowed.includes(k))
  check(Array.isArray(stack)&&stack.length<=128,'Expected up to 128 effects')
  stack.forEach((item,i)=>{
    const bad='Invalid effect '+(i+1)
    check(only(item,['type','start','end','mix','enabled','params'])&&
      typeof item.type==='string'&&Object.hasOwn(effectBounds,item.type),bad+' type or field')
    const {type,start=0,end=frames,enabled=true,mix=1,params={}}=item
    check(Number.isInteger(start)&&Number.isInteger(end)&&start>=0&&start<end&&end<=frames,bad+' range')
    check(typeof enabled==='boolean',bad+' enabled')
    const scalar=(v,lo,hi)=>num(v,lo,hi)||(end-start>=2&&only(v,['from','to','ease'])&&
      num(v.from,lo,hi)&&num(v.to,lo,hi)&&
      (!('ease' in v)||(modes.includes(v.ease)&&v.ease!=='bezier')))
    check(scalar(mix,0,1),bad+' mix')
    const limits=effectBounds[type]
    const extra={energy_stroke:['path','color'],impact_flash:['color'],camera_shake:['seed']}
    check(only(params,[...Object.keys(limits),...(extra[type]||[])]),bad+' params')
    for(const [key,range] of Object.entries(limits)){
      if(key in params)check(scalar(params[key],...range),bad+' '+key)
    }
    const {color,path,seed}=params
    if('color' in params)check(Array.isArray(color)&&color.length===3&&
      color.every(c=>Number.isInteger(c)&&num(c,0,255)),bad+' color')
    if('seed' in params)check(Number.isInteger(seed)&&num(seed,0,4294967295),bad+' seed')
    if(type==='energy_stroke')check(Array.isArray(path)&&num(path.length,2,256)&&
      path.every((pt,j)=>Array.isArray(pt)&&pt.length===2&&pt.every(v=>num(v,0,1))&&
        (!j||pt.some((v,k)=>v!==path[j-1][k]))),bad+' path')
  })
}
function validate(p){
  const check=(ok,msg)=>{if(!ok) throw Error(msg)}
  const num=(v,a,b)=>Number.isFinite(v)&&v>=a&&v<=b
  const exact=(o,s)=>Object.keys(o).sort().join()==s.split(' ').sort().join()
  if(p.version==='0.2' && !('speed' in p.tracks)){
    p={...p,version:'0.3',tracks:{...p.tracks,speed:[0,p.frames-1].map(f=>({f,v:1,mode:'linear'}))}}
  }
  const fx=p.version==='0.6'
  const motion=p.version==='0.4'||fx
  check((p.version==='0.3'||motion)&&exact(p,'version width height frames fps samples threshold shutter tracks'+
    (motion?' interpolation object_shutter cuts':'')+(fx?' effects':'')),'Open a 0.2–0.4 or 0.6 shot. Convert 0.1 with the upgrade command.')
  if(fx)validateEffects(p.effects,p.frames,check,num)
  if(motion){
    check(['motion','nearest'].includes(p.interpolation),'Invalid interpolation')
    check(num(p.object_shutter,0,360)&&(p.interpolation==='motion'||!p.object_shutter),'Invalid object shutter')
    check(Array.isArray(p.cuts)&&p.cuts.every((v,i)=>Number.isSafeInteger(v)&&v>(i?p.cuts[i-1]:0)),
      'Expected increasing positive source cut indices')
  }
  for(const [k,a,b] of [['frames',2,36000],['width',64,3840],['height',64,3840],['fps',1,120],['samples',1,16]])
    check(Number.isInteger(p[k])&&num(p[k],a,b),'Invalid '+k)
  check(p.width%2===0&&p.height%2===0&&num(p.shutter,0,360)&&num(p.threshold,0,.99),'Invalid render settings')
  check(exact(p.tracks,Object.keys(bounds).join(' ')),'Expected seven tracks')
  for(const [name,keys] of Object.entries(p.tracks)){
    const valid=v=>num(v,...bounds[name])
    check(Array.isArray(keys)&&keys.length>=2&&keys[0].f===0&&keys.at(-1).f===p.frames-1,'Missing endpoints on '+name)
    keys.forEach((k,i)=>{
      const bad='Invalid '+name+' key '+i
      check(Number.isInteger(k.f)&&(!i||k.f>keys[i-1].f)&&valid(k.v)&&modes.includes(k.mode),bad)
      const link='linked' in k
      if(link)check(k.linked===true&&i>0&&i<keys.length-1&&k.mode==='bezier'&&keys[i-1].mode==='bezier',bad+' link')
      check(exact(k,(k.mode==='bezier'?'f v mode cp':'f v mode')+(link?' linked':'')),bad)
      if(k.mode==='bezier'){
        const c=k.cp
        check(i<keys.length-1&&Array.isArray(c)&&c.length===4&&num(c[0],.01,.99)&&num(c[2],c[0],.99)&&valid(c[1])&&valid(c[3]),bad+' handles')
        if(link){
          const [l,r]=linkedSlopes(keys,i)
          check(Math.abs(l-r)<=Math.max(1e-8,1e-7*Math.max(Math.abs(l),Math.abs(r))),bad+' mismatched slopes')
        }
      }
    })
  }
  return p
}
function slope(ks,i){
  if(!i||i===ks.length-1)return 0
  const a=ks[i-1], b=ks[i], c=ks[i+1], h=b.f-a.f,k=c.f-b.f,
    l=(b.v-a.v)/h,r=(c.v-b.v)/k
  return l*r<=0?0:3*(h+k)/((2*k+h)/l+(k+2*h)/r)
}
function handles(ks,i){
  const a=ks[i],b=ks[i+1],h=b.f-a.f,d=b.v-a.v
  if(a.mode==='bezier')return a.cp.slice()
  if(Object.hasOwn(presets,a.mode)){
    const [x1,y1,x2,y2]=presets[a.mode]
    return [x1,a.v+d*y1,x2,a.v+d*y2]
  }
  if(a.mode==='auto')return [1/3,a.v+slope(ks,i)*h/3,2/3,b.v-slope(ks,i+1)*h/3]
  if(a.mode==='linear')return [1/3,a.v+d/3,2/3,b.v-d/3]
  return [1/3,a.v,2/3,b.v]
}
function segment(ks,t){
  let lo=0,hi=ks.length-1
  while(hi-lo>1){
    let m=(hi+lo)>>1
    if(ks[m].f>t)hi=m
    else lo=m
  }
  return lo
}
function sample(ks,t){
  if(t<0)return [ks[0].v,0]
  if(t>=ks.at(-1).f)return [ks.at(-1).v,0]
  const i=segment(ks,t),a=ks[i],b=ks[i+1]
  if(a.mode==='hold')return [a.v,0]
  const [x1,y1,x2,y2]=handles(ks,i),h=b.f-a.f,x=(t-a.f)/h
  const u=parameter(x,x1,x2)
  const r=1-u,dx=r*r*x1+2*r*u*(x2-x1)+u*u*(1-x2),
    dy=r*r*(y1-a.v)+2*r*u*(y2-y1)+u*u*(b.v-y2)
  return [r*r*r*a.v+3*r*r*u*y1+3*r*u*u*y2+u*u*u*b.v,dy/(h*dx)]
}
function parameter(x,x1,x2){
  let u=x
  if(x!==1&&x!==0&&(x1!==1/3||x2!==2/3)){
    let lo=0,hi=1
    for(let j=0;j<40;j++){
      u=(lo+hi)/2
      const r=1-u
      if(3*r*r*u*x1+3*r*u*u*x2+u*u*u<x)lo=u
      else hi=u
    }
  }
  return u
}
function area(ks,i,t){
  const a=ks[i],b=ks[i+1],h=b.f-a.f
  if(a.mode==='hold')return (t-a.f)*a.v
  const [x1,y1,x2,y2]=handles(ks,i)
  const upper=parameter((t-a.f)/h,x1,x2)
  let total=0
  for(const [node,weight] of [[-.7745966692414834,5/9],[0,8/9],[.7745966692414834,5/9]]){
    const u=upper*(node+1)/2,r=1-u
    const dx=3*(r*r*x1+2*r*u*(x2-x1)+u*u*(1-x2))
    total+=weight*dx*(r*r*r*a.v+3*r*r*u*y1+3*r*u*u*y2+u*u*u*b.v)
  }
  return total*upper*h/2
}
function timeMap(ks){
  const prefix=[0]
  for(let i=0;i<ks.length-1;i++)prefix.push(prefix[i]+area(ks,i,ks[i+1].f))
  return t=>{
    if(t<=0)return 0
    if(t>=ks.at(-1).f)return prefix.at(-1)+(t-ks.at(-1).f)*ks.at(-1).v
    const i=segment(ks,t)
    return prefix[i]+area(ks,i,t)
  }
}
function linkedSlopes(ks,i){
  const a=ks[i-1],b=ks[i],c=ks[i+1]
  return [(b.v-a.cp[3])/((1-a.cp[2])*(b.f-a.f)),(b.cp[1]-b.v)/(b.cp[0]*(c.f-b.f))]
}
// Keep dy/dframe equal, even when segment durations and handle lengths differ.
function align(ks,i,desired,range){
  const a=ks[i-1],b=ks[i],c=ks[i+1], [lo,hi]=range
  const left=(1-a.cp[2])*(b.f-a.f),right=b.cp[0]*(c.f-b.f)
  const s=clamp(desired,Math.max((b.v-hi)/left,(lo-b.v)/right),
                        Math.min((b.v-lo)/left,(hi-b.v)/right))
  a.cp[3]=clamp(b.v-s*left,lo,hi)
  b.cp[1]=clamp(b.v+s*right,lo,hi)
}
if(typeof module!=='undefined')module.exports={sample,validate,timeMap,align,linkedSlopes,presets}

// de Casteljau subdivision in time/value space. Keep adjacent auto tangents.
function splitKey(ks,f,range){
  const i=segment(ks,f),a=ks[i],b=ks[i+1]
  if(!Number.isInteger(f)||f<=a.f||f>=b.f)throw Error('Choose an empty frame')
  const x=(f-a.f)/(b.f-a.f)
  const k={f,v:sample(ks,f)[0],mode:a.mode}
  if(a.mode!=='linear'&&a.mode!=='hold'){
    const [x1,y1,x2,y2]=handles(ks,i),u=parameter(x,x1,x2)
    const mix=(p,q)=>p.map((v,j)=>v+(q[j]-v)*u)
    const A=mix([0,a.v],[x1,y1]),B=mix([x1,y1],[x2,y2]),C=mix([x2,y2],[1,b.v])
    const D=mix(A,B),E=mix(B,C)
    const left=[A[0]/x,A[1],D[0]/x,D[1]]
    const right=[(E[0]-x)/(1-x),E[1],(C[0]-x)/(1-x),C[1]]
    for(const c of [left,right]){
      if(c[0]<.01-1e-9||c[2]>.99+1e-9)throw Error('Choose a nearby frame to preserve handle limits')
      c[0]=clamp(c[0],.01,.99)
      c[2]=clamp(c[2],c[0],.99)
      for(const j of [1,3])c[j]=clamp(c[j],...range)
    }
    Object.assign(a,{mode:'bezier',cp:left})
    Object.assign(k,{mode:'bezier',cp:right,linked:true})
  }
  for(const j of [i-1,i+1]){
    if(j>=0&&j<ks.length-1&&ks[j].mode==='auto'){
      Object.assign(ks[j],{cp:handles(ks,j),mode:'bezier'})
    }
  }
  ks.splice(i+1,0,k)
  for(const j of [i,i+1,i+2]){
    if(ks[j]?.linked)align(ks,j,linkedSlopes(ks,j)[1],range)
  }
  return i+1
}
