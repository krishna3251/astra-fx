// Headless handler tests using a minimal DOM stub. Run with node test_editor.js.
const fs = require('node:fs')
const assert = require('node:assert/strict')
const vm = require('node:vm')
const path = require('node:path')
const read = f => fs.readFileSync(path.join(__dirname,'editor',f),'utf8')
const html = read('index.html')
const dom = new Map()
function element(){
  return {children:[], style:{setProperty(){}},classList:{toggle(){}},dataset:{},
    setPointerCapture(){},setAttribute(){},clientWidth:1000,clientHeight:300,
    getBoundingClientRect:()=>({left:0,top:0}),pause(){},
    append(el){this.children.push(el)},click(){if(!this.disabled)this.onclick?.()},
    set innerHTML(s){
      for(const match of s.matchAll(/id="([^"]+)"/g))dom.set(match[1],element())
      this.html=s
    }
  }
}
element().innerHTML=html
const document={documentElement:element(),querySelector:element,createElement:element,
  getElementById:id=>dom.get(id),addEventListener(){}}
const ctx=vm.createContext({document,window:{},structuredClone, ResizeObserver:class{observe(){}}})
const run=s=>vm.runInContext(s,ctx)
for(const file of ['curves.js','demo.js','editor.js'])run(read(file))
assert.match(dom.get('plot').html,/data-cp="0"/)
const plot=dom.get('plot')
for(const dataset of [{cp:'0'},{key:'2'}]){
  const before=run('JSON.stringify(doc)')
  plot.onpointerdown({button:0,pointerId:1,clientX:510,clientY:50,target:{dataset}})
  plot.onpointermove({pointerId:1,clientX:610,clientY:96})
  plot.onlostpointercapture()
  const after=run('JSON.stringify(validate(doc))')
  assert.notEqual(before,after)
  dom.get('undo').click()
  assert.equal(run('JSON.stringify(doc)'),before)
  dom.get('redo').click()
  assert.equal(run('JSON.stringify(doc)'),after)
}
dom.get('velocity').click()
assert.doesNotMatch(plot.html,/data-cp/)
dom.get('curve').click()
for(const el of dom.get('channels').children){
  el.click()
  const n=run('keys().length')
  dom.get('seek').oninput({target:{value:'33'}})
  dom.get('add').click()
  assert.equal(run('keys().length'),n+1)
  dom.get('mode').onchange({target:{value:'bezier'}})
  run('validate(doc)')
  dom.get('remove').click()
  assert.equal(run('keys().length'),n)
  run('validate(doc)')
}
for(const value of ['dip','rush','freeze','reset']){
  dom.get('ramp').onchange({target:{value}})
  run('validate(doc)')
  if(value==='freeze'){
    assert.equal(run('sourceAt(80)'),run('sourceAt(100)'))
  }else{
    assert.ok(Math.abs(run('sourceAt(179)')-179)<1e-7)
  }
}
dom.get('ramp').onchange({target:{value:'dip'}})
dom.get('link').click()
assert.equal(run('keys()[1].linked'),true)
for(const cp of ['in','0']){
  plot.onpointerdown({button:0,pointerId:1,clientX:320,clientY:130,target:{dataset:{cp}}})
  plot.onpointermove({pointerId:1,clientX:cp==='in'?210:440,clientY:150})
  plot.onlostpointercapture()
  run('validate(doc)')
  const [a,b]=run('linkedSlopes(keys(),1)')
  assert.ok(Math.abs(a-b)<1e-7)
}
run('move(50,.7); validate(doc)')
dom.get('link').click()
assert.equal(run('keys()[1].linked'),undefined)
for(const mode of run('Object.keys(presets)')){
  dom.get('mode').onchange({target:{value:mode}})
  run('validate(doc)')
}
// Placing a key without editing its value must not shift the cut or beat.
run(`
  for(const [name,ks] of Object.entries(demo.tracks)){
    for(let f=1; f<demo.frames-1; f+=7){
      if(ks.some(k=>k.f===f))continue
      const copy=structuredClone(ks)
      splitKey(copy,f,bounds[name])
      validate({...demo,tracks:{...demo.tracks,[name]:copy}})
      const before=timeMap(ks),after=timeMap(copy)
      for(let t=0;t<=179;t+=.75){
        if(Math.abs(sample(ks,t)[0]-sample(copy,t)[0])>1e-7)throw Error(name+' curve drift')
        if(name==='speed'&&Math.abs(before(t)-after(t))>1e-7)throw Error('Time drift')
      }
    }
  }
`)
console.log('Editor handler and insertion tests passed')

// Sampling changes opt in to 0.4 and are part of editor history.
dom.get('interpolation').onchange({target:{value:'motion'}})
dom.get('objectShutter').onchange({target:{valueAsNumber:180}})
assert.equal(run('validate(doc).object_shutter'),180)
dom.get('interpolation').onchange({target:{value:'nearest'}})
assert.equal(run('validate(doc).object_shutter'),0)
dom.get('undo').click()
assert.equal(run('validate(doc).object_shutter'),180)
dom.get('undo').click()
dom.get('undo').click()
assert.equal(run('validate(doc).version'),'0.3')
ctx.example=JSON.parse(fs.readFileSync(path.join(__dirname,'motion.json'),'utf8'))
run('validate(example)')
for(const change of [{cuts:[1,1]},{cuts:[0]},{object_shutter:-1},{interpolation:'blend'}]){
  ctx.change=change
  assert.throws(()=>run('validate({...example,...change})'))
}
console.log('Motion sampling controls and validation passed')

// Exercise the real handlers with controlled media and animation clocks.
async function testTransportAndExport(){
  let nextFrame, saved
  Object.assign(ctx,{
    performance:{now:()=>1000},
    requestAnimationFrame(fn){nextFrame=fn;return 9},
    cancelAnimationFrame(){nextFrame=null},
    Blob,URL:{createObjectURL(blob){saved=blob;return 'blob:test'},revokeObjectURL(){}},
    setTimeout(){},alert(message){throw Error(message)}
  })
  const media=run('video')
  let time=0, seeks=0
  Object.defineProperty(media,'currentTime',{get:()=>time,set:v=>{seeks++;time=v}})
  Object.assign(media,{readyState:4,duration:6,paused:true,
    play(){this.paused=false;return Promise.resolve()},pause(){this.paused=true}})
  run("mediaURL='blob:fixture';doc=structuredClone(demo);track='zoom';index=1;frame=0;refresh()")
  dom.get('play').click()
  nextFrame(2000)
  assert.equal(run('frame'),30)
  assert.equal(media.paused,false)
  const target=run('sourceAt(frame)/doc.fps')
  time=target+.038
  dom.get('play').click()
  assert.equal(media.paused,true)
  assert.equal(time,target,'Pausing must align video to the displayed source time')
  run('webm=true;seek(179)')
  assert.equal(time,5.967,'WebM timestamp for the final frame')
  run('seek(0)')
  assert.equal(time,0)
  run('webm=false')
  dom.get('ramp').onchange({target:{value:'freeze'}})
  dom.get('seek').oninput({target:{value:'70'}})
  dom.get('play').click()
  const before=seeks
  for(const ms of [1017,1034,1050,1067])nextFrame(ms)
  assert.equal(seeks,before,'Freeze must not queue repeated identical seeks')
  dom.get('play').click()
  dom.get('interpolation').onchange({target:{value:'motion'}})
  dom.get('objectShutter').onchange({target:{valueAsNumber:120}})
  run('doc.cuts=[9,16,24]')
  dom.get('save').click()
  const json=await saved.text()
  assert.equal(JSON.stringify(JSON.parse(json)),run('JSON.stringify(validate(doc))'))
  run('doc=structuredClone(demo)')
  await dom.get('reopen').onclick()
  assert.equal(run('JSON.stringify(validate(doc))'),JSON.stringify(JSON.parse(json)))
  run('doc=structuredClone(demo)')
  await dom.get('project').onchange({target:{files:[{name:'roundtrip.json',text:async()=>json}]}})
  assert.equal(run('JSON.stringify(validate(doc))'),JSON.stringify(JSON.parse(json)))
  assert.equal(dom.get('objectShutter').value,120)
  const shot=fs.readFileSync(path.join(__dirname,'effects-shot.json'),'utf8')
  await dom.get('project').onchange({target:{files:[{name:'effects-shot.json',text:async()=>shot}]}})
  assert.equal(run("doc.version"),'0.6')
  const dialog=dom.get('fxDialog')
  dialog.showModal=()=>dialog.open=true
  dialog.close=()=>dialog.open=false
  dom.get('editFx').click()
  const input=dom.get('fxJson')
  const original=input.value
  for(const item of [{type:'unknown'},{type:'bloom',params:{strength:9}},
                     {type:'energy_stroke',params:{path:[[0,0],[0,0]]}},{type:'lens',mix:null}]){
    input.value=JSON.stringify([item])
    dom.get('applyFx').click()
    assert.ok(dom.get('fxError').textContent&&dialog.open)
  }
  input.value=original
  const choices=dom.get('fxType')
  assert.equal(choices.children.length,10)
  for(const option of choices.children){
    choices.value=option.value
    dom.get('appendFx').click()
  }
  const stack=JSON.parse(input.value)
  assert.equal(stack.length,13)
  dom.get('applyFx').click()
  assert.equal(dialog.open,false)
  dom.get('undo').click()
  assert.equal(run('doc.effects.length'),3)
  dom.get('redo').click()
  dom.get('interpolation').onchange({target:{value:'nearest'}})
  dom.get('save').click()
  const exported=JSON.parse(await saved.text())
  assert.equal(exported.version,'0.6')
  assert.deepEqual(exported.effects,stack)
  assert.equal(exported.interpolation,'nearest')
  console.log('0.6 stack validation, history and export passed')
  console.log('Pause, freeze and JSON round-trip tests passed')
}
testTransportAndExport().catch(err=>{console.error(err);process.exitCode=1})
