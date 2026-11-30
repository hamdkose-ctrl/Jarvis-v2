'use strict';
// Test the actual polling and mutation functions, not a replacement implementation.
const assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs');
const source=fs.readFileSync(__dirname+'/office/office.js','utf8');
const f=source.slice(source.indexOf('function editingInput()'),source.indexOf('function closeEdit()'));
let queued=[],calls=0,applied=[],notes=[],resolvers=[],controls=0,hidden=false,focus=false;
const ctx=vm.createContext({document:{get hidden(){return hidden},get activeElement(){return {closest:()=>focus}}},closed:false,editing:null,live:true,data:{owner:'alice',jobs:[]},busy:false,timer:null,connectionEpoch:0,clearTimeout:t=>{if(t)t.cancelled=true},setTimeout:(fn,delay)=>{const t={fn,delay};queued.push(t);return t},updateControls:()=>controls++,rpc:()=>{calls++;return new Promise(r=>resolvers.push(r))},applySnapshot:s=>applied.push(s),disconnect:s=>notes.push(s),note:s=>notes.push(s),closeEdit:()=>{},$:()=>({value:'draft'})});
vm.runInContext(f,ctx);
(async()=>{
assert.equal(ctx.pollDelay(),6500);ctx.data.jobs=[{state:'working'}];assert.equal(ctx.pollDelay(),2500);ctx.data.jobs=[];
focus=true;await ctx.refresh();assert.equal(calls,0);assert.equal(queued.at(-1).delay,6500);
focus=false;hidden=true;await ctx.refresh();assert.equal(calls,0);assert.equal(ctx.timer,null);
hidden=false;focus=true;let pending=ctx.refresh(true);assert.equal(calls,1);resolvers.shift()({owner:'alice'});await pending;assert.equal(applied.length,1);
focus=false;pending=ctx.refresh();ctx.connectionEpoch++;resolvers.shift()({owner:'old'});await pending;assert.equal(applied.length,1,'late response after disconnect must not restore data');
pending=ctx.refresh();ctx.closed=true;resolvers.shift()({owner:'old'});await pending;assert.equal(applied.length,1);assert.equal(ctx.timer,null);
console.log('PASS: idle/active polling, hidden and editing pauses, manual refresh, stale connection and close fences');
})().catch(e=>{console.error(e);process.exitCode=1});
