// Simulate the ExtendScript host API. No After Effects or vendor binaries run here.
const fs = require('node:fs')
const vm = require('node:vm')
const assert = require('node:assert/strict')
const code = fs.readFileSync(process.argv[2], 'utf8')
const job = JSON.parse(fs.readFileSync(process.argv[3], 'utf8'))
function simulate(missing=false, busy=false) {
  const loaded = [], controls = []
  function File(path) {
    this.parent={fsName:'/scratch'}
    this.exists=false
    this.open=()=>true
    this.writeln=line=>loaded.push(line)
    this.close=()=>{}
  }
  const source = {width:job.width,height:job.height,duration:job.frames/job.fps,mainSource:{}}
  const effect = {matchName:job.effect,property:key=>({setValue:v=>controls.push([key,v])})}
  const group = {addProperty:name=>{assert.equal(name,job.effect);return effect}}
  const control = {layers:{add:v=>assert.equal(v,source)},
    duplicate:()=>({layer:n=>({property:key=>group})})}
  let saved = false
  const project = {file:null,numItems:busy?1:0,importFile:()=>source,
    items:{addComp:()=>control},save:()=>{saved=true}}
  const app = {project,version:'fake-host',effects:missing?[]:[{matchName:job.effect,version:'fake-effect'}]}
  vm.runInNewContext(code,{$:{fileName:'build.jsx'},File,ImportOptions:function(){},app})
  assert.ok(saved && effect.enabled)
  assert.equal(source.mainSource.conformFrameRate,job.fps)
  assert.deepEqual(loaded,[job.id,job.effect,'fake-effect','fake-host'])
  assert.deepEqual(controls,job.parameters.map(p=>[p.property,p.value]))
}
assert.throws(()=>simulate(true),/Effect missing/)
assert.throws(()=>simulate(false,true),/empty unsaved project/)
simulate()
console.log('Simulated ExtendScript load, controls and missing-effect checks passed')
