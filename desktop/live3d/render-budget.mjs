// Limit expensive draws, not the engine or its voice events. Monotonic render time.
export function frameBudget(){
 let last=null;
 return (now,hz,visible=true)=>{
  if(!visible){last=null;return null;}
  if(last===null||now<last){last=now;return 0;}
  const elapsed=now-last;
  if(elapsed<1000/hz-1)return null;
  last=now;
  return Math.min(.1,elapsed/1000);
 };
}
export function mascotHz(mode,state,motion,transition){
 return mode==='connected'&&state==='idle'&&motion==='idle'&&!transition?20:30;
}
