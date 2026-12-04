import assert from 'node:assert/strict';import {project,roster,initializeHistory,visualId,manager,validTime,acceptanceSummary} from './office/state.mjs';
const m=[{id:'research',name:'Research',tools:['research']},{id:'production',name:'Production',tools:['writer'],enabled:false}];const j=(state,step,who='research')=>({kind:'goal',id:'abc',state,steps:[{id:'a',specialist:{id:who},state:step,tool:'research'}]});
assert.equal(roster(m).length,3);assert.equal(project([j('running','running')],m).states.get(visualId('research')).state,'calisiyor');assert.equal(project([j('interrupted','running')],m).states.get(visualId('research')).state,'bosta');assert.equal(project([j('done','done')],m).mapped[0].durum,'bitti');assert.equal(project([j('approval','approval')],m).states.get(visualId('research')).label,'Onay bekliyor');assert.equal(project([j('running','running','removed')],m).states.get(manager).state,'bosta');assert.equal(project([j('running','queued')],m).mapped[0].adimlar[0].id,'a');
let scene={gorulen:new Set(),gecmis(js){for(const j of js)for(const [i,s] of j.adimlar.entries())this.gorulen.add(`${j.id}-${s.id??i}`)}};initializeHistory(scene,project([j('queued','queued')],m).mapped);assert.equal(scene.gorulen.size,0);initializeHistory(scene,project([j('done','done')],m).mapped);assert(scene.gorulen.has('goal:abc-a'));assert(validTime('09:00'));assert(!validTime('24:00'));
const acceptance=acceptanceSummary([{kind:'goal',id:'a',state:'done',request:'rapor',secret:'no',steps:[{id:'s',state:'done',artifacts:['rapor.md']}]},{kind:'goal',id:'b',state:'approval',request:'gönder'},{kind:'goal',id:'c',state:'running',request:'çalış',steps:[{state:'running'}]},{kind:'goal',id:'d',state:'failed',request:'bozuk',steps:[{artifacts:[]}]}],{ollama_up:true,local_model:'qwen2.5:3b'});
assert.deepEqual(acceptance.counts,{total:4,active:1,pending:1,done:1,failed:1});assert.equal(acceptance.llm.up,true);assert.equal(acceptance.llm.model,'qwen2.5:3b');assert.equal(acceptance.pending[0].id,'goal:b');assert.deepEqual(acceptance.recent.map(j=>j.id),['goal:a','goal:d']);assert.equal(acceptance.recent[0].artifacts,1);assert(!JSON.stringify(acceptance).includes('secret'));
console.log('PASS: real-state projection, no stale-running animation, approval and unknown owner, stable step keys, queued replay fence, hours validation, acceptance summary');
const planned=project([{kind:'goal',id:'p',state:'planning',preferred_specialist:'research',steps:[]}],m);assert.equal(planned.states.get(manager).state,'planlaniyor');assert.equal(planned.states.get(visualId('research')).label,'Sırada');assert.notEqual(planned.states.get(visualId('research')).state,'calisiyor');console.log('PASS: selected specialist waiting during real planning');

const {balancedOfficeLayout}=await import('./office/layout.mjs');
const config={corridor:1.4,edge:1.1,loungeWidth:4.4,archiveWidth:3.6,bed:{ara:2.6,odaEn:2.3,odaBoy:2.6,koridor:1.2,hol:1.4}};
for(const count of [0,1,2,3,4,5,8]){
 const rooms=[{yonetim:true,g0:4.4,d0:4.1,id:'management'},...Array.from({length:count},(_,i)=>({id:'dept-'+i,g0:4+i%3*3,d0:4.1+i%2*3.1}))];
 const plan=balancedOfficeLayout(rooms,count+1,config),cells=plan.satirlar.flat();
 const managerCell=cells.find(r=>r.yonetim);assert(Math.abs(managerCell.x+managerCell.g/2-plan.G/2)<1e-9,'Management is off centre');
 for(const row of plan.satirlar){assert(row.every(c=>Math.abs(c.g-row[0].g)<1e-9),'Unequal room widths');for(const c of row){assert(c.g>=c.g0-1e-9&&c.d>=c.d0-1e-9);assert(c.x>=config.edge&&c.z>=config.edge);assert(c.x+c.g<=plan.G-config.edge+1e-9&&c.z+c.d<=plan.D-config.edge+1e-9);}}
 for(let i=0;i<cells.length;i++)for(let j=i+1;j<cells.length;j++){const a=cells[i],b=cells[j];assert(a.x+a.g<=b.x||b.x+b.g<=a.x||a.z+a.d<=b.z||b.z+b.d<=a.z,'Room overlap');}
 assert.equal(plan.yD,plan.D);assert.equal(plan.TD,plan.D);assert.equal(plan.yd.sutun,count?2:1);assert(Math.abs(plan.yd.sira*plan.yd.odaEn+config.bed.hol-plan.D)<1e-9);
 assert.deepEqual(cells.filter(c=>c.id).map(c=>c.id).sort(),rooms.map(c=>c.id).sort());
}
console.log('PASS: balanced office grids centre management, preserve rooms, avoid overlaps and align both building fronts');
