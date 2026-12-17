const visPanel=$('compare'),vis=data.visuals;
const visMeta=data.cpus.map((p,idx)=>{
	const [color,dash]=curves[p.cpu];
	return {...p,idx,color:'var(--rv-'+color+')',dash};
});
const visV=visMeta.filter(p=>p.vlen);
let catScope='scalar';
$('vis-series').innerHTML=visMeta.map(p=>'<label><input type="checkbox" checked id="vshow-'+p.cpu+'"><svg aria-hidden="true" width="24" height="10"><rect x="0" y="1" width="24" height="8" rx="1" fill="'+p.color+'"'+(p.color==='var(--rv-gold)'?' stroke="var(--rv-navy)" stroke-width="1"':'')+'/></svg>'+p.name+'</label>').join('');
for(const p of visMeta)$('heat-base').add(new Option(p.name,p.cpu));
for(const op of Object.keys(vis.lmul))$('lmul-op').add(new Option(op,op));
const visShown=(vecOnly=false)=>visMeta.filter(p=>(!vecOnly||p.vlen)&&$('vshow-'+p.cpu).checked);
const geomean=xs=>xs.length?Math.exp(xs.reduce((s,v)=>s+Math.log(v),0)/xs.length):null;
function visLine(p,points){
	const edge=p.color==='var(--rv-gold)'?'<path d="M'+points+'" fill="none" stroke="var(--rv-navy)" stroke-width="4" stroke-opacity=".76" stroke-linejoin="round"/>':'';
	return edge+'<polyline fill="none" stroke="'+p.color+'" stroke-width="2.3" stroke-dasharray="'+p.dash+'" stroke-linejoin="round" points="'+points+'"/>';
}
function drawCategories(){
	const svg=$('cat-plot'),m=Number($('cat-metric').value),isLat=m>=3,higher=m===0,order=$('cat-order').value;
	const active=visShown(catScope==='vector');
	const width=Math.max(300,svg.clientWidth||860);
	if(!active.length){
		svg.setAttribute('height',64);
		svg.setAttribute('viewBox','0 0 '+width+' 64');
		svg.innerHTML='<text x="'+(width/2)+'" y="36" text-anchor="middle" fill="var(--rv-muted)" font-size="13">Select at least one RVV core above to display vector categories.</text>';
		$('cat-note').textContent='No RVV cores currently selected.';
		return;
	}
	const rows=vis.families[catScope].filter(f=>!isLat||f.lat_n>0).map((f,orig)=>{
		const ranked=active.map(p=>({p,val:f.data[p.idx]?.[m]})).filter(x=>x.val!=null);
		ranked.sort((a,b)=>(higher?b.val-a.val:a.val-b.val)||a.p.idx-b.p.idx);
		const vals=ranked.map(x=>x.val);
		const best=vals[0]??0,gap=vals.length>1?Math.max(...vals)/Math.min(...vals):1;
		return {f,orig,ranked,best,gap};
	}).filter(r=>r.ranked.length);
	if(order==='best')rows.sort((a,b)=>(higher?b.best-a.best:a.best-b.best)||a.orig-b.orig);
	else if(order==='gap')rows.sort((a,b)=>b.gap-a.gap||a.orig-b.orig);
	const left=width<580?152:218,right=width-94,top=22,barH=13,barGap=3,groupGap=14;
	const groupH=Math.max(1,active.length)*(barH+barGap)+groupGap;
	const height=top+rows.length*groupH+38;
	svg.setAttribute('height',height);
	svg.setAttribute('viewBox','0 0 '+width+' '+height);
	const allVals=rows.flatMap(r=>r.ranked.map(x=>x.val));
	const maxVal=Math.max(0.01,...allVals);
	const xAt=v=>left+(right-left)*(v/maxVal);
	const out=[];
	const catAxis=['Throughput (ops/cycle) — higher is faster','Throughput (cycles/op) — lower is faster','Throughput (ns/op) — lower is faster','Latency (cycles) — lower is faster','Latency (ns) — lower is faster'][m];
	out.push('<text x="'+(left-10)+'" y="13" text-anchor="end" fill="var(--rv-muted)" font-size="11" font-weight="600">Category (configs)</text>');
	for(let t=0;t<=4;t++){
		const v=maxVal*t/4,x=xAt(v);
		out.push('<line x1="'+x+'" y1="'+top+'" x2="'+x+'" y2="'+(height-34)+'" stroke="var(--rv-border)"/>');
		out.push('<text x="'+x+'" y="'+(height-20)+'" text-anchor="middle" fill="var(--rv-muted)" font-size="11">'+(v>=10?v.toFixed(0):v>=1?v.toFixed(1):v.toFixed(2))+'</text>');
	}
	out.push('<text x="'+((left+right)/2)+'" y="'+(height-4)+'" text-anchor="middle" fill="var(--rv-blue)" font-size="11" font-weight="600">'+escapeHtml(catAxis)+'</text>');
	const baseLink=catScope==='scalar'?'table.html?scope=scalar&amp;extensions=gc,m,a,c,f,d&amp;availability=common&amp;family=':'table.html?scope=128&amp;architectures=x60,x100,c908,c920&amp;availability=common&amp;family=';
	rows.forEach(({f,ranked},gi)=>{
		const y0=top+gi*groupH;
		const mid=y0+(ranked.length*(barH+barGap)-barGap)/2+4;
		const count=isLat?f.lat_n:f.tp_n;
		out.push('<a href="'+baseLink+f.id+'"><text x="'+(left-10)+'" y="'+mid+'" text-anchor="end" font-size="12">'+escapeHtml(f.name)+' ('+count+')</text></a>');
		ranked.forEach(({p,val},bi)=>{
			const y=y0+bi*(barH+barGap),w=Math.max(1.5,xAt(val)-left);
			const stroke=p.color==='var(--rv-gold)'?' stroke="var(--rv-navy)" stroke-width="1"':'';
			out.push('<rect x="'+left+'" y="'+y+'" width="'+w+'" height="'+barH+'" rx="2" fill="'+p.color+'"'+stroke+'><title>'+escapeHtml(f.name+' · '+p.name+': '+val.toFixed(3))+'</title></rect>');
			out.push('<text x="'+(left+w+5)+'" y="'+(y+barH-2)+'" fill="var(--rv-navy)" font-size="10.5">'+val.toFixed(2)+' '+escapeHtml(p.name)+'</text>');
		});
	});
	svg.innerHTML=out.join('');
	const totalOps=rows.reduce((s,r)=>s+(isLat?r.f.lat_n:r.f.tp_n),0);
	$('cat-note').textContent=(catScope==='scalar'?'Shared RV64GC single-instruction families':'Shared 128-bit RVV single-instruction families')+' · '+totalOps+' configurations across '+rows.length+' categories · Bars inside each category are sorted fastest first ('+(higher?'higher is faster':'lower is faster')+'). Click any category name to inspect its rows in the table.';
}
function heatBg(ratio){
	if(Math.abs(ratio-1)<0.04)return 'background:#f4f7fb;color:var(--rv-navy)';
	if(ratio>1){
		const a=Math.min(.42,.08+Math.log2(ratio)*.16);
		return 'background:rgba(10,107,124,'+a.toFixed(2)+');color:var(--rv-navy);font-weight:600';
	}
	const a=Math.min(.42,.08+Math.log2(1/ratio)*.16);
	return 'background:rgba(203,0,123,'+a.toFixed(2)+');color:var(--rv-navy)';
}
function drawHeatmap(){
	const baseCpu=$('heat-base').value,m=$('heat-metric').value,subset=$('heat-set').value,rowOrder=$('heat-order').value;
	const baseIdx=data.cpus.findIndex(c=>c.cpu===baseCpu);
	const isLat=m==='lat'||m==='ns',higher=m==='rate'||m==='speed';
	const fieldIdx={rate:0,speed:1,lat:2,ns:3}[m];
	const unitLabel={rate:'ops/c',speed:'Gop/s',lat:'cycles',ns:'ns'}[m];
	const active=visShown(false);
	const rows=vis.heatmap.filter(r=>(subset==='all'||r.kind===subset)&&(!isLat||r.data.some(d=>d&&d[fieldIdx]!=null))).map((r,orig)=>{
		const vals=active.map(p=>r.data[p.idx]?.[fieldIdx]).filter(v=>v!=null);
		const gap=vals.length>1?Math.max(...vals)/Math.min(...vals):1;
		const baseVal=r.data[baseIdx]?.[fieldIdx];
		const ratios=baseVal==null?[]:active.filter(p=>p.cpu!==baseCpu).map(p=>{
			const v=r.data[p.idx]?.[fieldIdx];
			return v==null?null:higher?v/baseVal:baseVal/v;
		}).filter(v=>v!=null);
		const topSpeedup=ratios.length?Math.max(...ratios):1;
		return {r,orig,gap,topSpeedup};
	});
	if(rowOrder==='gap')rows.sort((a,b)=>b.gap-a.gap||a.orig-b.orig);
	else if(rowOrder==='top')rows.sort((a,b)=>b.topSpeedup-a.topSpeedup||a.orig-b.orig);
	const colStats=active.map(p=>{
		if(p.cpu===baseCpu)return {p,isBase:true,gm:1};
		const ratios=rows.map(({r})=>{
			const bv=r.data[baseIdx]?.[fieldIdx],v=r.data[p.idx]?.[fieldIdx];
			if(bv==null||v==null)return null;
			return higher?v/bv:bv/v;
		}).filter(v=>v!=null);
		return {p,isBase:false,gm:geomean(ratios)};
	});
	colStats.sort((a,b)=>(a.isBase?-1:b.isBase?1:(b.gm??-1)-(a.gm??-1))||a.p.idx-b.p.idx);
	const head='<thead><tr><th>Instruction \\ Core<small>Row: op · Col: vs baseline ('+unitLabel+')</small></th>'+colStats.map(c=>'<th>'+c.p.name+'<small>'+(c.isBase?'baseline ('+unitLabel+')':c.gm!=null?'geomean '+c.gm.toFixed(2)+'×':'—')+'</small></th>').join('')+'</tr></thead>';
	const body=rows.map(({r})=>{
		const baseVal=r.data[baseIdx]?.[fieldIdx];
		const cells=colStats.map(({p})=>{
			const d=r.data[p.idx],v=d?.[fieldIdx];
			if(v==null)return '<td class="na">—</td>';
			const link='table.html#'+r.id+'/'+p.cpu+'/'+(isLat?'lat':'tp');
			const tip=p.name+': '+v.toFixed(2)+' '+unitLabel;
			if(p.cpu===baseCpu||baseVal==null)return '<td class="base" title="'+escapeHtml(tip)+'"><a href="'+link+'">'+v.toFixed(2)+'</a></td>';
			const ratio=higher?v/baseVal:baseVal/v;
			return '<td style="'+heatBg(ratio)+'" title="'+escapeHtml(tip+' · '+ratio.toFixed(2)+'× vs '+data.cpus[baseIdx].name)+'"><a href="'+link+'">'+ratio.toFixed(2)+'×</a></td>';
		}).join('');
		return '<tr><td>'+escapeHtml(r.label)+'<small>'+escapeHtml(r.note)+'</small></td>'+cells+'</tr>';
	}).join('');
	$('heat-table').innerHTML=head+'<tbody>'+body+'</tbody>';
	$('heat-note').textContent='Speedup relative to '+data.cpus[baseIdx].name+' ('+unitLabel+'). Core columns are sorted by geometric mean speedup; teal (>1.00×) is faster and magenta (<1.00×) is slower. Hover any cell for raw values or click to open loop details.'+(!data.cpus[baseIdx].vlen&&subset!=='scalar'?' Raw values are shown for RVV rows where '+data.cpus[baseIdx].name+' has no vector unit.':'');
}
function drawCurvePlot(svgId,xs,seriesList,yLabel,xLabel,lowerBetter){
	const svg=$(svgId),width=Math.max(280,svg.clientWidth||430),height=svg.clientHeight||258;
	const left=46,right=width-20,top=18,bottom=height-40;
	svg.setAttribute('viewBox','0 0 '+width+' '+height);
	if(!seriesList.length){
		svg.innerHTML='<text x="'+(width/2)+'" y="'+(height/2)+'" text-anchor="middle" fill="var(--rv-muted)" font-size="12.5">Select at least one RVV core above.</text>';
		return;
	}
	const vals=seriesList.flatMap(s=>s.points.map(pt=>pt.y)).filter(v=>v!=null);
	const maxY=Math.max(1,...vals)*1.12;
	const xAt=i=>left+(right-left)*(xs.length>1?i/(xs.length-1):0.5);
	const yAt=v=>bottom-(bottom-top)*(v/maxY);
	const out=[];
	for(let t=0;t<=4;t++){
		const v=maxY*t/4,y=yAt(v);
		out.push('<line x1="'+left+'" y1="'+y+'" x2="'+right+'" y2="'+y+'" stroke="var(--rv-border)"/>');
		out.push('<text x="'+(left-7)+'" y="'+(y+4)+'" text-anchor="end" fill="var(--rv-blue)" font-size="11">'+(v>=10?v.toFixed(0):v.toFixed(1))+'</text>');
	}
	xs.forEach((lbl,i)=>{
		const x=xAt(i);
		out.push('<line x1="'+x+'" y1="'+top+'" x2="'+x+'" y2="'+bottom+'" stroke="var(--rv-track)"/>');
		out.push('<text x="'+x+'" y="'+(bottom+16)+'" text-anchor="middle" fill="var(--rv-blue)" font-size="11">'+escapeHtml(lbl)+'</text>');
	});
	out.push('<text x="'+left+'" y="12" fill="var(--rv-muted)" font-size="10.5" font-weight="600">'+escapeHtml(yLabel)+(lowerBetter?' (lower is faster)':' (higher is faster)')+'</text>');
	out.push('<text x="'+((left+right)/2)+'" y="'+(height-5)+'" text-anchor="middle" fill="var(--rv-muted)" font-size="10.5" font-weight="600">'+escapeHtml(xLabel)+'</text>');
	for(const s of seriesList){
		const pts=s.points.map((pt,i)=>xAt(i)+','+yAt(pt.y)).join(' ');
		out.push(visLine(s.p,pts));
		s.points.forEach((pt,i)=>{
			out.push('<a href="table.html#'+pt.id+'/'+s.p.cpu+'/tp"><circle cx="'+xAt(i)+'" cy="'+yAt(pt.y)+'" r="4.5" fill="'+s.p.color+'" stroke="white" stroke-width="1.5"><title>'+escapeHtml(s.p.name+' · '+xs[i]+': '+pt.y.toFixed(2)+(pt.vl?' (VL='+pt.vl+')':''))+'</title></circle></a>');
		});
	}
	svg.innerHTML=out.join('');
}
function rankText(prefix,seriesList,lowerBetter){
	if(!seriesList.length)return '';
	const ranked=seriesList.map(s=>({name:s.p.name,y:s.points.at(-1).y}))
		.sort((a,b)=>(lowerBetter?a.y-b.y:b.y-a.y));
	return prefix+ranked.map((r,i)=>(i+1)+'. '+r.name+' '+r.y.toFixed(2)).join(' · ');
}
function drawScaling(){
	const active=visShown(true);
	const op=$('lmul-op').value,u=Number($('lmul-unit').value),lmuls=['mf2','m1','m2','m4','m8'];
	const lmulData=vis.lmul[op];
	const lmulSeries=active.map(p=>{
		const ci=visV.findIndex(v=>v.cpu===p.cpu);
		return {p,points:lmulData.map(row=>({id:row.id,y:row.v[ci][u],vl:row.v[ci][0]}))};
	});
	drawCurvePlot('lmul-plot',lmuls,lmulSeries,u===1?'Elements/cycle':'Billion elements/s','Vector register group multiplier (LMUL at VLMAX)',false);
	$('lmul-rank').textContent=rankText('m8 ranked: ',lmulSeries,false);
	const cu=Number($('chain-unit').value),chains=['1 chain','2 chains','4 chains','8 chains'];
	const chainSeries=active.map(p=>{
		const ci=visV.findIndex(v=>v.cpu===p.cpu);
		return {p,points:vis.chains.map(row=>({id:row.id,y:row.v[ci][cu]}))};
	});
	drawCurvePlot('chain-plot',chains,chainSeries,['Instructions/cycle','Billion inst/s','Cycles/add'][cu],'Parallel independent dependency chains',cu===2);
	$('chain-rank').textContent=rankText('8 chains ranked: ',chainSeries,cu===2);
}
function drawVisuals(){
	if(visPanel.hidden)return;
	drawCategories();
	drawHeatmap();
	drawScaling();
}
$('cat-scope').onclick=e=>{
	const b=e.target.closest('button');
	if(!b)return;
	catScope=b.dataset.scope;
	for(const btn of $('cat-scope').children)btn.setAttribute('aria-pressed',String(btn===b));
	drawCategories();
};
$('vis-series').onchange=e=>{
	if(!visShown(false).length)e.target.checked=true;
	drawVisuals();
};
$('cat-metric').onchange=$('cat-order').onchange=drawCategories;
$('heat-base').onchange=$('heat-metric').onchange=$('heat-set').onchange=$('heat-order').onchange=drawHeatmap;
$('lmul-op').onchange=$('lmul-unit').onchange=$('chain-unit').onchange=drawScaling;
window.addEventListener('resize',drawVisuals);
