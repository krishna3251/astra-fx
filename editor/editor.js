'use strict'
const $=id=>document.getElementById(id)
const video=document.querySelector('video')
const labels={zoom:'Zoom',x:'Position X',y:'Position Y',roll:'Rotation',shake:'Shake',glow:'Glow',speed:'Playback speed'}
const colors=['#bfa4ff','#73d9ef','#89d9a1','#ffb685','#ff8ba5','#f6de8b','#77e6d4']
let doc=structuredClone(demo),name='Ramp',track='zoom',index=1,frame=20,velocity=false
let animationId,drag=null,playing=false,start=0,undo=[],redo=[],dirty=false,mediaURL=null
const keys=()=>doc.tracks[track]
const fmt=v=>Number(v.toFixed(5))
const rounded=v=>Number(v.toFixed(7))
const say=msg=>$('notice').textContent=msg
const snapshot=()=>({doc:structuredClone(doc),track,index,frame})
function historyPoint(){
  pause()
  undo.push(snapshot())
  if(undo.length>70)undo.shift()
  redo=[]
  dirty=true
  say('Unsaved changes')
}
function restore(from,to){
  if(!from.length)return
  pause()
  to.push(snapshot())
  ;({doc,track,index,frame}=from.pop())
  dirty=true
  say('Unsaved changes')
  refresh()
}
$('undo').onclick=()=>restore(undo,redo)
$('redo').onclick=()=>restore(redo,undo)
for(const [n,label] of Object.entries(labels)){
  const el=document.createElement('button')
  el.innerHTML=label+'<span class="read" id="read-'+n+'"></span>'
  el.dataset.name=n
  el.onclick=()=>{
    track=n
    index=frame===doc.frames-1?keys().length-1:segment(keys(),frame)
    velocity=false
    refresh()
  }
  $('channels').append(el)
}
$('interpolation').onchange=e=>{
  historyPoint()
  if(!['0.4','0.6'].includes(doc.version))Object.assign(doc,{version:'0.4',object_shutter:0,cuts:[]})
  doc.interpolation=e.target.value
  if(doc.interpolation==='nearest')doc.object_shutter=0
  refresh()
}
$('objectShutter').onchange=e=>{
  const angle=e.target.valueAsNumber
  if(doc.interpolation==='motion'&&Number.isFinite(angle)&&angle>=0&&angle<=360){
    historyPoint()
    doc.object_shutter=angle
  }
  refresh()
}
let sourceAt, webm=false, lastExport=null
const fxExamples={
  grade:{exposure:.3,contrast:1.05},
  displacement:{phase:{from:0,to:1}},
  energy_stroke:{path:[[.1,.6],[.5,.3],[.9,.6]],progress:{from:0,to:1}}
}
for(const type of Object.keys(effectBounds)){
  const option=document.createElement('option')
  option.value=type
  option.textContent=type.replaceAll('_',' ')
  $('fxType').append(option)
}
$('editFx').onclick=()=>{
  pause()
  $('fxError').textContent=''
  $('fxJson').value=JSON.stringify(doc.effects||[],null,2)
  $('fxDialog').showModal()
}
$('cancelFx').onclick=()=>$('fxDialog').close()
function editStack(append){
  try{
    const effects=JSON.parse($('fxJson').value)
    if(!Array.isArray(effects))throw Error('Expected an effects array')
    if(append){
      const type=$('fxType').value
      effects.push({type,params:fxExamples[type]||{}})
    }
    const next=validate({interpolation:'nearest',object_shutter:0,cuts:[],...doc,version:'0.6',effects})
    $('fxError').textContent=''
    if(append){
      $('fxJson').value=JSON.stringify(effects,null,2)
      $('fxJson').scrollTop=$('fxJson').scrollHeight
      return
    }
    historyPoint()
    doc=next
    $('fxDialog').close()
    refresh()
  }catch(err){$('fxError').textContent=err.message}
}
$('appendFx').onclick=()=>editStack(true)
$('applyFx').onclick=()=>editStack(false)
function refresh(){
  $('fxStatus').textContent=(doc.effects||[]).length+' in stack · Python preview and render only'
  $('interpolation').value=doc.interpolation||'nearest'
  $('objectShutter').value=doc.object_shutter||0
  $('objectShutter').disabled=doc.interpolation!=='motion'
  sourceAt=timeMap(doc.tracks.speed)
  const required=sourceAt(doc.frames-1)/doc.fps
  const short=mediaURL && video.duration<=required
  $('extent').textContent=short?'Clip too short':'Last sample '+required.toFixed(3)+'s'
  $('extent').classList.toggle('short',Boolean(short))

  $('title').textContent=name
  $('meta').textContent=doc.width+' × '+doc.height+'  ·  '+doc.fps+' fps  ·  '+(doc.frames/doc.fps).toFixed(2)+' s'
  $('seek').max=doc.frames-1
  $('viewport').style.setProperty('--ratio',doc.width/doc.height)
  $('undo').disabled=!undo.length
  $('redo').disabled=!redo.length
  const ks=keys(),k=ks[index],last=index===ks.length-1
  document.documentElement.style.setProperty('--accent',colors[Object.keys(labels).indexOf(track)])
  for(const el of $('channels').children)el.classList.toggle('active',el.dataset.name===track)
  $('channel').textContent=labels[track]
  $('keyName').textContent='Key '+(index+1)+' of '+ks.length
  $('frame').value=k.f
  $('frame').disabled=$('remove').disabled=!index||last
  $('frame').min=ks[index-1]?.f+1||0
  $('frame').max=last?k.f:ks[index+1].f-1
  $('value').value=k.v
  ;[$('value').min,$('value').max]=bounds[track]
  $('mode').value=k.mode
  $('mode').disabled=last
  $('link').disabled=!index||last||k.mode==='hold'||ks[index-1]?.mode==='hold'
  $('link').textContent=k.linked?'Unlink':'Link handles'
  $('link').classList.toggle('active',Boolean(k.linked))
  $('velocity').classList.toggle('active',velocity)
  $('curve').classList.toggle('active',!velocity)
  $('help').textContent=track==='speed'&&!velocity?
    '1× is real time. Set a 0× Hold segment to freeze. Source time follows the area under this curve.':velocity?'Signed velocity in units per second. Switch to Value to edit keys. Hold jumps have no finite velocity.':
    'Drag diamonds to move keys. Drag round handles to shape the next segment. Click the grid to scrub. Space plays.'
  draw()
  seek(frame)
}
function pause(){
  if(playing){
    cancelAnimationFrame(animationId)
    playing=false
    // Clear the playback drift tolerance once the playhead stops.
    syncVideo(frame)
  }
  video.pause()
  $('play').textContent='▶'
}
function play(){
  if(playing)return pause()
  if(frame===doc.frames-1)seek(0)
  start=performance.now()-1000*frame/doc.fps
  playing=true
  $('play').textContent='Ⅱ'
  // The project clock drives video time. Seek for stops, use playback rate for smooth runs.
  syncVideo(frame)
  animationId=requestAnimationFrame(tick)
}
function tick(now){
  if(!playing)return
  const t=(now-start)*doc.fps/1000
  if(t>=doc.frames){
    pause()
    seek(doc.frames-1)
    return
  }
  seek(Math.floor(t))
  animationId=requestAnimationFrame(tick)
}
function syncVideo(f){
  if(!mediaURL||!video.readyState)return
  const seconds=sourceAt(f)/doc.fps
  const rate=sample(doc.tracks.speed,f)[0]
  if(!playing||rate<.25||rate>4){
    video.pause()
    // A redundant seek can restart decoding on every refresh of a freeze.
    // WebM commonly stores timestamps on a millisecond grid. Seeking to
    // 179/30 just before the 5.967 s timestamp displays frame 178 in Chrome.
    const target=webm?Math.round(seconds*1000)/1000:seconds
    if(Math.abs(video.currentTime-target)>1e-6)video.currentTime=target
    return
  }
  if(Math.abs(video.currentTime-seconds)>.045)video.currentTime=seconds
  video.playbackRate=rate
  if(video.paused&&seconds<video.duration)video.play().catch(()=>{})
}
function seek(f){
  frame=clamp(Math.round(f),0,doc.frames-1)
  $('seek').value=frame
  $('clock').textContent='F '+String(frame).padStart(3,'0')+' / '+(doc.frames-1)
  syncVideo(frame)
  $('timemap').textContent='Source '+(sourceAt(frame)/doc.fps).toFixed(3)+'s · '+sample(doc.tracks.speed,frame)[0].toFixed(2)+'×'
  const val={}
  for(const n in labels){
    const [v,speed]=sample(doc.tracks[n],frame)
    val[n]=v
    $('read-'+n).textContent=n==='speed'?v.toFixed(3)+'×':fmt(v)
    if(track===n)$('speed').textContent=fmt(speed*doc.fps)+' /s'
  }
  const t=frame/doc.fps, m=Math.min(doc.width,doc.height)*val.shake
  const x=val.x+m*(.68*Math.sin(43*t)+.32*Math.sin(79*t))/doc.width
  const y=val.y+m*(.62*Math.cos(31*t)+.38*Math.sin(61*t))/doc.height
  $('plane').style.transform='translate('+x*100+'%,'+y*100+'%) rotate('+val.roll+'deg) scale('+val.zoom+')'
  $('plane').style.filter='brightness('+(1+.16*val.glow)+')'
  $('add').disabled=keys().some(k=>k.f===frame)
  if($('cursor'))$('cursor').setAttribute('transform','translate('+axis.x(frame)+' 0)')
}
$('play').onclick=play
$('seek').oninput=e=>{pause();seek(+e.target.value)}
$('curve').onclick=()=>{velocity=false;refresh()}
$('velocity').onclick=()=>{velocity=true;refresh()}
function setMode(k,m,i){
  if(m==='bezier')k.cp=handles(keys(),i)
  else{
    delete k.cp
    delete k.linked
    if(keys()[i+1])delete keys()[i+1].linked
  }
  k.mode=m
}
$('mode').onchange=e=>{historyPoint();setMode(keys()[index],e.target.value,index);refresh()}
$('link').onclick=()=>{
  if($('link').disabled)return
  historyPoint()
  const ks=keys(), k=ks[index]
  if(k.linked)delete k.linked
  else{
    for(const i of [index-1,index])setMode(ks[i],'bezier',i)
    k.linked=true
    align(ks,index,linkedSlopes(ks,index)[1],bounds[track])
  }
  velocity=false
  refresh()
}
$('ramp').onchange=e=>{
  const choice=e.target.value
  if(!choice)return
  e.target.value=''
  const end=doc.frames-1
  if(end<4&&choice!=='reset')return say('Use at least five frames')
  historyPoint()
  track='speed'
  velocity=false
  const a=Math.max(1,Math.round(end/4))
  // Symmetric easing gives unit average speed for both alternating ramps.
  const points={
    reset:[[0,1],[end,1]],
    dip:[[0,1],[a,.4],[end-a,1.6],[end,1]],
    rush:[[0,1],[a,1.6],[end-a,.4],[end,1]],
    freeze:[[0,1],[a,0],[end-a,0],[end,1]]
  }[choice]
  doc.tracks.speed=points.map(([f,v])=>({f,v,mode:'sine'}))
  index=choice==='reset'?0:1
  frame=keys()[index].f
  refresh()
}
function addKey(){
  if($('add').disabled)return
  const next=structuredClone(keys())
  let selected
  try{selected=splitKey(next,frame,bounds[track])}
  catch(error){alert(error.message);return}
  historyPoint()
  doc.tracks[track]=next
  index=selected
  velocity=false
  refresh()
}
$('add').onclick=addKey
$('remove').onclick=()=>{
  if($('remove').disabled)return
  historyPoint()
  delete keys()[index-1].linked
  delete keys()[index+1].linked
  keys().splice(index,1)
  index--
  refresh()
}
function move(f,v){
  const ks=keys(),k=ks[index]
  const slopes=[]
  for(const i of [index-1,index,index+1]){
    if(ks[i]?.linked)slopes.push([i,linkedSlopes(ks,i)[1]])
  }
  if(index&&index<ks.length-1)k.f=clamp(Math.round(f),ks[index-1].f+1,ks[index+1].f-1)
  k.v=clamp(rounded(v),...bounds[track])
  for(const [i,s] of slopes)align(ks,i,s,bounds[track])
  frame=k.f
  refresh()
}
for(const field of ['frame','value'])$(field).onchange=e=>{
  const num=e.target.valueAsNumber
  if(!Number.isFinite(num))return refresh()
  historyPoint()
  move(+$('frame').value,+$('value').value)
}
const plot=$('plot')
let axis
function draw(){
  const w=plot.clientWidth,h=plot.clientHeight,L=64,R=w-22,T=22,B=h-32,ks=keys(),end=doc.frames-1
  const vals=ks.flatMap(k=>k.cp?[k.v,k.cp[1],k.cp[3]]:[k.v])
  const count=Math.max(200,Math.round(R-L))
  const speeds=velocity?Array.from({length:count+1},(_,i)=>sample(ks,i*end/count)[1]*doc.fps):[]
  let min=Infinity,max=-Infinity
  for(const v of velocity?[0,...speeds]:vals){min=Math.min(min,v);max=Math.max(max,v)}
  const span=Math.max(max-min,(bounds[track][1]-bounds[track][0])*.015)
  let lo=min-span*.16,hi=max+span*.16
  if(drag?.range)[lo,hi]=drag.range
  const x=f=>L+f/end*(R-L),y=v=>B-(v-lo)/(hi-lo)*(B-T)
  axis={x,lo,hi,frame:p=>(p-L)*end/(R-L),value:p=>lo+(B-p)*(hi-lo)/(B-T)}
  let svg='<defs><linearGradient id="wash" x2="0" y2="1"><stop stop-color="var(--accent)" stop-opacity=".22"/><stop offset="1" stop-color="var(--accent)" stop-opacity=".01"/></linearGradient></defs>'
  const line=(a,b,c,d,color='#30313b')=>'<line x1="'+a+'" y1="'+b+'" x2="'+c+'" y2="'+d+'" stroke="'+color+'"/>'
  for(let j=0;j<=4;j++){
    const v=lo+(hi-lo)*j/4,Y=y(v)
    svg+=line(L,Y,R,Y)+'<text text-anchor="end" x="'+(L-10)+'" y="'+(Y+4)+'">'+Number(v.toPrecision(4))+'</text>'
  }
  const divisions=Math.min(end,Math.max(2,Math.floor((R-L)/76)))
  for(let j=0;j<=divisions;j++){
    const f=Math.round(j*end/divisions),X=x(f)
    svg+=line(X,T,X,B)+'<text x="'+X+'" y="'+(B+19)+'" text-anchor="middle">'+f+'f</text>'
  }
  let path=''
  if(velocity){
    svg+=line(L,y(0),R,y(0),'#7e7e90')
    path=speeds.map((v,i)=>(i?'L':'M')+x(i*end/count)+' '+y(v)).join('')
  }else{
    path='M'+L+' '+y(ks[0].v)
    for(let i=0;i<ks.length-1;i++){
      const a=ks[i],b=ks[i+1],dt=b.f-a.f,c=handles(ks,i)
      path+=a.mode==='hold'?'H'+x(b.f)+'V'+y(b.v):
        'C'+[x(a.f+dt*c[0]),y(c[1]),x(a.f+dt*c[2]),y(c[3]),x(b.f),y(b.v)].join(' ')
    }
  }
  svg+='<path d="'+path+'L'+R+' '+B+'H'+L+'Z" fill="url(#wash)"/><path d="'+path+'" stroke="var(--accent)" stroke-width="2.5" fill="none"/>'
  svg+='<g id="cursor" transform="translate('+x(frame)+' 0)" pointer-events="none">'+line(0,T,0,B,'#ff9877')+'<path fill="#ff9877" d="M-5 9h10v8l-5 6-5-6Z"/></g>'
  if(!velocity){
    if(index>0&&ks[index-1].mode!=='hold'){
      const a=ks[index-1],b=ks[index],c=handles(ks,index-1)
      const X=x(a.f+(b.f-a.f)*c[2]),Y=y(c[3])
      svg+=line(x(b.f),y(b.v),X,Y,'#a2d9ed')+'<circle data-cp="in" cx="'+X+'" cy="'+Y+'" r="6" stroke="#a2d9ed" stroke-width="2" fill="#242335"/>'
    }
    if(index<ks.length-1&&ks[index].mode!=='hold'){
      const a=ks[index],b=ks[index+1],c=handles(ks,index)
      for(const j of [0,2]){
        const k=j?b:a,X=x(a.f+(b.f-a.f)*c[j]),Y=y(c[j+1])
        svg+=line(x(k.f),y(k.v),X,Y,'#e3def7')+'<circle data-cp="'+j+'" cx="'+X+'" cy="'+Y+'" r="6" stroke="#f5f1ff" stroke-width="2" fill="#242335"/>'
      }
    }
    ks.forEach((k,i)=>{
      svg+='<rect data-key="'+i+'" transform="translate('+x(k.f)+' '+y(k.v)+') rotate(45)" x="-5" y="-5" width="10" height="10" rx="1.5" stroke="#111118" stroke-width="1.5" fill="'+(i===index?'white':'var(--accent)')+'"/>'
    })
  }
  plot.innerHTML=svg
}
plot.onpointerdown=e=>{
  if(e.button!==0||drag)return
  pause()
  const {key,cp}=e.target.dataset
  plot.setPointerCapture(e.pointerId)
  drag={id:e.pointerId,range:[axis.lo,axis.hi],px:e.clientX,py:e.clientY,key,cp}
  if(key!==undefined){
    index=+key
    frame=keys()[index].f
    refresh()
  }else if(cp===undefined)seek(axis.frame(e.clientX-plot.getBoundingClientRect().left))
}
plot.onpointermove=e=>{
  if(!drag||drag.id!==e.pointerId)return
  const box=plot.getBoundingClientRect(), f=axis.frame(e.clientX-box.left),v=axis.value(e.clientY-box.top)
  if(drag.key===undefined&&drag.cp===undefined)return seek(f)
  if(!drag.moved){
    if(Math.hypot(e.clientX-drag.px,e.clientY-drag.py)<2)return
    historyPoint()
    drag.moved=true
  }
  if(drag.key!==undefined)return move(f,v)
  const i=drag.cp==='in'?index-1:index, j=drag.cp==='in'?2:+drag.cp
  const a=keys()[i],b=keys()[i+1]
  if(a.mode!=='bezier')setMode(a,'bezier',i)
  a.cp[j]=clamp(rounded((f-a.f)/(b.f-a.f)),j?a.cp[0]:.01,j ? .99 : a.cp[2])
  a.cp[j+1]=clamp(rounded(v),...bounds[track])
  const joint=j?i+1:i
  if(keys()[joint].linked)align(keys(),joint,linkedSlopes(keys(),joint)[j?0:1],bounds[track])
  refresh()
}
plot.onlostpointercapture=()=>{drag=null;draw()}
new ResizeObserver(draw).observe(plot)
$('open').onclick=()=>$('project').click()
$('project').onchange=async e=>{
  const file=e.target.files[0]
  if(!file)return
  e.target.value=''
  return openProject(file)
}
$('reopen').onclick=()=>lastExport && openProject(lastExport)
async function openProject(file){
  try{
    const next=validate(JSON.parse(await file.text()))
    if(dirty&&!confirm('Discard unsaved edits and open a new project?'))return
    pause()
    doc=next
    name=file.name.replace(/\.json$/i,'')
    undo=[];redo=[];dirty=false;velocity=false;track='zoom';index=frame=0
    say('Project loaded')
    refresh()
  }catch(err){alert(err.message)}
}
$('save').onclick=()=>{
  pause()
  validate(doc)
  const link=document.createElement('a')
  const blob=new Blob([JSON.stringify(doc,null,2)+'\n'],{type:'application/json'})
  link.href=URL.createObjectURL(blob)
  link.download=name.toLowerCase().replace(/-edit$/,'')+'-edit.json'
  // Keep exactly the bytes sent to the download, only for this tab's lifetime.
  lastExport={name:link.download,text:()=>blob.text()}
  $('reopen').hidden=false
  link.click()
  setTimeout(()=>URL.revokeObjectURL(link.href),5000)
  dirty=false
  say('JSON exported')
}
$('clip').onclick=()=>$('media').click()
$('media').onchange=e=>{
  const file=e.target.files[0]
  if(!file)return
  pause()
  if(mediaURL)URL.revokeObjectURL(mediaURL)
  webm=file.type==='video/webm'||/\.webm$/i.test(file.name)
  mediaURL=URL.createObjectURL(file)
  video.onloadedmetadata=()=>{
    video.hidden=false
    $('art').hidden=true
    $('clip').textContent='Change clip'
    say('Local clip · muted')
    refresh()
  }
  video.onerror=()=>{
    video.hidden=true
    $('art').hidden=false
    URL.revokeObjectURL(mediaURL)
    mediaURL=null
    alert('This video cannot play in this browser.')
  }
  video.src=mediaURL
  e.target.value=''
}
document.addEventListener('keydown',e=>{
  if($('fxDialog').open)return
  if(drag||['INPUT','SELECT'].includes(e.target.tagName))return
  if(e.code==='Space'){e.preventDefault();play()}
  if(e.code==='ArrowRight'||e.code==='ArrowLeft'){e.preventDefault();pause();seek(frame+(e.code==='ArrowRight'?1:-1))}
  if((e.metaKey||e.ctrlKey)&&e.code==='KeyZ'){e.preventDefault();$(e.shiftKey?'redo':'undo').click()}
})
window.onbeforeunload=e=>{if(dirty){e.preventDefault();e.returnValue=true}}
refresh()
