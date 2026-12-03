// Visual geometry only. Member identities, work state and routes remain owned by the scene.
export function balancedOfficeLayout(rooms,residents,{corridor,edge,loungeWidth,archiveWidth,bed}){
 const management=rooms.find(r=>r.yonetim),departments=rooms.filter(r=>!r.yonetim);
 const sideWidth=Math.max(loungeWidth,archiveWidth,management.g0);
 const top=[{dinlenme:true,g0:sideWidth,d0:management.d0},management,{arsiv:true,g0:sideWidth,d0:management.d0}];
 const columns=departments.length>4?3:2,rows=[top];
 for(let i=0;i<departments.length;i+=columns)rows.push(departments.slice(i,i+columns));
 const width=Math.max(...rows.map(row=>Math.max(...row.map(r=>r.g0))*row.length+corridor*(row.length-1)));
 const depths=rows.map(row=>Math.max(...row.map(r=>r.d0)));
 const bedColumns=residents>1?2:residents?1:0,bedRows=bedColumns?Math.ceil(residents/bedColumns):0;
 const naturalBedDepth=bedRows?bedRows*bed.odaEn+bed.hol:0;
 const depth=Math.max(depths.reduce((a,b)=>a+b,0)+corridor*(rows.length-1)+2*edge,naturalBedDepth);
 const extra=(depth-(depths.reduce((a,b)=>a+b,0)+corridor*(rows.length-1)+2*edge))/rows.length;
 let z=edge;
 rows.forEach((row,i)=>{
  depths[i]+=extra;
  const cellWidth=(width-corridor*(row.length-1))/row.length;
  row.forEach((room,j)=>Object.assign(room,{g:cellWidth,d:depths[i],x:edge+j*(cellWidth+corridor),z}));
  z+=depths[i]+corridor;
 });
 const officeWidth=width+2*edge;
 const bedWidth=bedColumns?bedColumns*bed.odaBoy+bed.koridor:0;
 return {satirlar:rows,derinlik:depths,icG:width,G:officeWidth,D:depth,
  yd:{sutun:bedColumns,sira:bedRows,odaEn:bedRows?(depth-bed.hol)/bedRows:bed.odaEn},
  yG:bedWidth,yD:bedRows?depth:0,TG:officeWidth+(bedWidth?bed.ara+bedWidth:0),TD:depth};
}
