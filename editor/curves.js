// Pure curve functions. test_motion.py checks parity with the Python evaluator.
const bounds = {zoom:[1,3],x:[-.25,.25],y:[-.25,.25],roll:[-25,25],shake:[0,.05],glow:[0,3]}
const modes = ['auto','ease','linear','hold','bezier']
const clamp = (v,a,b) => Math.min(b,Math.max(a,v))
function validate(p){
  const check=(ok,msg)=>{if(!ok) throw Error(msg)}
  const num=(v,a,b)=>Number.isFinite(v)&&v>=a&&v<=b
  const exact=(o,s)=>Object.keys(o).sort().join()==s.split(' ').sort().join()
  check(p.version==='0.2'&&exact(p,'version width height frames fps samples threshold shutter tracks'),'Open a 0.2 project. Convert 0.1 with the upgrade command.')
  for(const [k,a,b] of [['frames',2,36000],['width',64,3840],['height',64,3840],['fps',1,120],['samples',1,16]])
    check(Number.isInteger(p[k])&&num(p[k],a,b),'Invalid '+k)
  check(p.width%2===0&&p.height%2===0&&num(p.shutter,0,360)&&num(p.threshold,0,.99),'Invalid render settings')
  check(exact(p.tracks,Object.keys(bounds).join(' ')),'Expected six tracks')
  for(const [name,keys] of Object.entries(p.tracks)){
    const valid=v=>num(v,...bounds[name])
    check(Array.isArray(keys)&&keys.length>=2&&keys[0].f===0&&keys.at(-1).f===p.frames-1,'Missing endpoints on '+name)
    keys.forEach((k,i)=>{
      const bad='Invalid '+name+' key '+i
      check(Number.isInteger(k.f)&&(!i||k.f>keys[i-1].f)&&valid(k.v)&&modes.includes(k.mode),bad)
      check(exact(k,k.mode==='bezier'?'f v mode cp':'f v mode'),bad)
      if(k.mode==='bezier'){
        const c=k.cp
        check(i<keys.length-1&&Array.isArray(c)&&c.length===4&&num(c[0],.01,.99)&&num(c[2],c[0],.99)&&valid(c[1])&&valid(c[3]),bad+' handles')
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
  let u=x
  if(a.mode==='bezier'&&x){
    let lo=0,hi=1
    for(let j=0;j<40;j++){
      u=(lo+hi)/2
      const r=1-u
      if(3*r*r*u*x1+3*r*u*u*x2+u*u*u<x)lo=u
      else hi=u
    }
  }
  const r=1-u,dx=r*r*x1+2*r*u*(x2-x1)+u*u*(1-x2),
    dy=r*r*(y1-a.v)+2*r*u*(y2-y1)+u*u*(b.v-y2)
  return [r*r*r*a.v+3*r*r*u*y1+3*r*u*u*y2+u*u*u*b.v,dy/(h*dx)]
}
if(typeof module!=='undefined')module.exports={sample,validate}
