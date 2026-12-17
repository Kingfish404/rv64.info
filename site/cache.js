const cachePanel=$('cache');
const curves={
	x60:['blue','none'],x100:['gold','none'],c908:['teal','9 3'],c920:['magenta','3 2'],p550:['purple','10 3 2 3'],cp100:['green','6 3']
};
const series=data.cpus.map(p=>{
	const [color,dash]=curves[p.cpu];
	return {...p,info:data.caches[p.cpu],color:'var(--rv-'+color+')',dash};
});
function trace(p,points){
	const edge=p.color==='var(--rv-gold)'?'<path d="M'+points+'" fill="none" stroke="var(--rv-navy)" stroke-width="4" stroke-opacity=".76" stroke-linejoin="round"/>':'';
	return edge+'<polyline fill="none" stroke="'+p.color+'" stroke-width="2.3" stroke-dasharray="'+p.dash+'" stroke-linejoin="round" points="'+points+'"/>';
}
const sizeText=bytes=>bytes>=1048576?bytes/1048576+' MiB':bytes>=1024?bytes/1024+' KiB':bytes+' B';
const bySize=series[0].info.random.map(row=>row[0]*64);
const foot=$('footprint'),slider=$('cache-slider'),chart=$('latency-plot');
bySize.forEach((size,i)=>foot.add(new Option(sizeText(size),i)));
slider.max=bySize.length-1;
foot.value=slider.value;
let selectedCore=series[0],lines=[],xAt,yAt;
const shown=()=>series.filter(p=>$('show-'+p.cpu).checked);
const curve=p=>p.info[$('pattern').value];
const cacheButton=(id,name)=>'<button type="button" data-core="'+id+'">'+name+'</button>';
const sizeButton=bytes=>'<button type="button" data-index="'+bySize.indexOf(bytes)+'">'+sizeText(bytes)+'</button>';
$('series').innerHTML=series.map(p=>'<label><input type="checkbox" checked id="show-'+p.cpu+'"><svg aria-hidden="true" width="28" height="8">'+trace(p,'0,4 28,4')+'</svg>'+p.name+'</label>').join('');
$('level-tabs').innerHTML=series.map(p=>cacheButton(p.cpu,p.name)).join('');
function selectFootprint(i){
	const index=Math.max(0,Math.min(bySize.length-1,i));
	foot.value=slider.value=String(index);
	slider.setAttribute('aria-valuetext',sizeText(bySize[index]));
	const unit=$('lat-unit').value,n=unit==='cycles'?1:4;
	$('cache-range').textContent='P10–P90 ('+unit+')';
	$('current-size').setAttribute('x1',xAt(index));
	$('current-size').setAttribute('x2',xAt(index));
	$('current-dots').innerHTML=lines.map(p=>'<circle cx="'+xAt(index)+'" cy="'+yAt(curve(p)[index][n])+'" fill="'+p.color+'" stroke="white" stroke-width="1.5" r="5"/>').join('');
	$('latency-rows').innerHTML=lines.map(p=>{
		const v=curve(p)[index];
		return '<tr><td>'+cacheButton(p.cpu,p.name)+'</td><td>'+sizeText(bySize[index])+'</td><td>'+v[1].toFixed(2)+'</td><td>'+v[4].toFixed(3)+'</td><td>'+v[n+1].toFixed(2)+'–'+v[n+2].toFixed(2)+'</td><td>'+v[9].toFixed(2)+' / '+v[10].toFixed(2)+'</td><td>'+number(v[7])+'</td></tr>';
	}).join('');
}
function drawCache(){
	if(cachePanel.hidden)return;
	lines=shown();
	const width=chart.clientWidth,height=chart.clientHeight;
	const unit=$('lat-unit').value,n=unit==='cycles'?1:4;
	const left=51,right=width-31,top=24,bottom=height-40;
	const values=lines.flatMap(p=>curve(p).map(r=>r[n]));
	const log=Math.log2,low=Math.floor(log(Math.min(1,...values))),high=Math.ceil(log(Math.max(...values)*1.12));
	xAt=i=>left+(right-left)*log(bySize[i]/bySize[0])/log(bySize.at(-1)/bySize[0]);
	yAt=v=>bottom-(bottom-top)*(log(v)-low)/(high-low);
	const out=[];
	const label=(x,y,anchor,v)=>'<text x="'+x+'" y="'+y+'" text-anchor="'+anchor+'" fill="var(--rv-blue)" font-size="11">'+v+'</text>';
	const line=(x1,y1,x2,y2)=>'<line x1="'+x1+'" y1="'+y1+'" x2="'+x2+'" y2="'+y2+'" stroke="var(--rv-border)"/>';
	out.push('<text x="'+left+'" y="13" text-anchor="start" fill="var(--rv-muted)" font-size="11" font-weight="600">'+(unit==='cycles'?'Latency (cycles / load, log2)':'Latency (ns / load, log2)')+'</text>');
	for(let e=low;e<=high;e+=high-low>=10?2:1){
		const v=2**e,y=yAt(v);
		out.push(line(left,y,right,y),label(left-8,y+4,'end',number(v)));
	}
	for(let i=0;i<bySize.length;i+=(width<525?20:12)){
		const x=xAt(i);
		out.push(line(x,top,x,bottom),label(x,bottom+16,'middle',sizeText(bySize[i])));
	}
	out.push('<text x="'+((left+right)/2)+'" y="'+(height-6)+'" text-anchor="middle" fill="var(--rv-muted)" font-size="11" font-weight="600">Working set size (bytes, log2)</text>');
	for(const p of lines){
		const points=curve(p).map((r,i)=>xAt(i)+','+yAt(r[n])).join(' ');
		out.push(trace(p,points));
	}
	out.push('<line id="current-size" y1="'+top+'" y2="'+bottom+'" stroke="var(--rv-blue)" stroke-dasharray="4,4"/><g id="current-dots"/>');
	chart.innerHTML=out.join('');
	selectFootprint(Number(foot.value));
}
function hierarchy(p){
	selectedCore=p;
	const c=p.info;
	for(const btn of $('level-tabs').children)btn.setAttribute('aria-pressed',String(btn.dataset.core===p.cpu));
	let prior=0;
	$('hierarchy').innerHTML=c.levels.map(level=>{
		const instruction=level.kind==='Instruction';
		const title='L'+level.level+(level.level===1?instruction?'I':'D':'');
		const share=level.shared_threads===1?'Private':level.shared_threads+' threads';
		const size=level.level===1?8192:prior*2;
		if(!instruction)prior=level.size_bytes;
		const value=c.random[bySize.indexOf(size)][1];
		const cells=[title,sizeText(level.size_bytes),level.ways,number(level.sets),sizeText(level.line_bytes),sizeText(level.line_bytes*level.sets),share,instruction?'—':sizeButton(size),instruction?'—':value.toFixed(2)];
		return '<tr>'+cells.map(x=>'<td>'+x+'</td>').join('')+'</tr>';
	}).join('');
	const d=c.levels.find(r=>r.kind==='Data'),space=d.line_bytes*d.sets;
	$('stride-note').textContent=p.name+' · The first ring spaces addresses by '+sizeText(space)+', the reported L1 data cache way size. The second adds one '+d.line_bytes+'-byte line to the stride.';
	const stride=(title,key)=>'<tr><td>'+title+'</td>'+c[key].map(r=>'<td>'+r[1].toFixed(1)+'</td>').join('')+'</tr>';
	$('stride-results').innerHTML='<thead><tr><th rowspan="2">Stride \\ Ring lines</th><th colspan="'+c.way.length+'" class="group-col">Ring size (64-byte lines) · median cycles/load</th></tr><tr>'+c.way.map(r=>'<th>'+r[0]+'</th>').join('')+'</tr></thead><tbody>'+stride('Way size','way')+stride('+1 line','offset')+'</tbody>';
	$('full-curve').innerHTML=c.random.map((r,i)=>{
		const s=c.sequential[i];
		return '<tr><td>'+sizeButton(bySize[i])+'</td><td>'+r[1].toFixed(2)+'</td><td>'+s[1].toFixed(2)+'</td><td>'+r[4].toFixed(3)+'</td><td>'+s[4].toFixed(3)+'</td></tr>';
	}).join('');
}
cachePanel.addEventListener('click',e=>{
	const b=e.target.closest('button');
	if(!b)return;
	if(b.dataset.core){
		hierarchy(series.find(p=>p.cpu===b.dataset.core));
		if(!b.closest('#level-tabs'))$('level-tabs').scrollIntoView({block:'center'});
	}else if(b.dataset.index){
		$('pattern').value='random';
		$('show-'+selectedCore.cpu).checked=true;
		foot.value=b.dataset.index;
		drawCache();
		chart.scrollIntoView({block:'center'});
	}
});
$('series').onchange=e=>{if(!shown().length)e.target.checked=true;drawCache()};
$('pattern').onchange=$('lat-unit').onchange=drawCache;
foot.onchange=slider.oninput=e=>selectFootprint(Number(e.target.value));
function point(e){
	const x=e.clientX-chart.getBoundingClientRect().left;
	const i=bySize.reduce((best,_,j)=>Math.abs(xAt(j)-x)<Math.abs(xAt(best)-x)?j:best,0);
	selectFootprint(i);
}
chart.onpointerdown=point;
chart.onpointermove=e=>{if(e.buttons===1)point(e)};
window.addEventListener('resize',drawCache);
hierarchy(selectedCore);
