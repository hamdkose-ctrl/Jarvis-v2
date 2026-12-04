// Screen-space layout only; does not change the model or FBX.
function dimensions(scale,area){
  const fit=Math.min(scale,area.width/300,area.height/390);
  return {width:Math.round(300*fit),height:Math.round(390*fit)};
}
function clamp(bounds,area){
  const width=Math.min(bounds.width,area.width),height=Math.min(bounds.height,area.height);
  return {width,height,x:Math.round(Math.max(area.x,Math.min(area.x+area.width-width,bounds.x))),y:Math.round(Math.max(area.y,Math.min(area.y+area.height-height,bounds.y)))};
}
function resizeNormal(b,scale,area){
  const d=dimensions(scale,area);
  return clamp({x:b.x+(b.width-d.width)/2,y:b.y+b.height-d.height,...d},area);
}
function danceBounds(b,area){
  const width=Math.min(area.width,Math.round(b.width*2.6)),height=Math.min(area.height,Math.round(b.height*1.8));
  return clamp({x:b.x+(b.width-width)/2,y:b.y+(b.height-height)/2,width,height},area);
}
function compactDimensions(area){return {width:Math.min(1040,area.width),height:Math.min(690,area.height)};}
function workspaceDimensions(area){return {width:Math.min(1280,area.width),height:Math.min(840,area.height)};}
module.exports={workspaceDimensions,compactDimensions,dimensions,clamp,resizeNormal,danceBounds};
