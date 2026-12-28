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
