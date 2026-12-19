const $=id=>document.getElementById(id);
const db=JSON.parse($('dataset').textContent);
const {groups,processors,focus}=db, params=new URLSearchParams(location.search);
const esc=s=>String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const fmt=(v,n=3)=>v==null?'—':v.toFixed(n);
const kinds={
	lat:['Latency','Lat (cy)','Cycles per dependent step',r=>r.cy],
	tp:['Throughput','TP (cy)','Cycles per operation',r=>r.cy],
	rate:['Ops/cycle','Op/c','Operations per cycle',r=>1/r.cy],
	latns:['Latency (ns)','Lat (ns)','Nanoseconds per dependent step',r=>r.ns],
	tpns:['Throughput (ns)','TP (ns)','Nanoseconds per operation',r=>r.ns],
	speed:['Gop/s','Gop/s','Billion operations per second',r=>1/r.ns],
	lanes:['Elements/cycle','El/c','Elements per cycle for unmasked elementwise instructions',r=>r.vl/r.cy],
	p90:['TP P90','P90 (cy)','90th percentile of cycles per operation',r=>r.hi],
	drift:['TP batch gap','Δ (%)','Absolute difference between batch medians as a percentage of their mean',r=>r.delta*100],
	vl:['VL','VL (el)','Returned vector length after the last configuration',r=>r.vl||null]
};
const lanes=c=>!c.variant&&c.sew&&/^(vadd\.vv|vsub\.vv|vmul\.vv|vmacc\.vv|vdiv\.vv|vf(add|div|mul|macc)\.vv|vfsqrt\.v|vrgather\.vv|v[ls]e(8|16|32|64)\.v)$/.test(c.mnemonic);
const extKey=c=>c.ext==='s'?'f':c.ext.startsWith('zvk')?'zvk':c.ext;
const labels={gc:'Base',m:'M',a:'A',c:'C',f:'F',d:'D',zba:'Zba',zbb:'Zbb',zbc:'Zbc',zbs:'Zbs',zicond:'Zicond',zfa:'Zfa',zfh:'Zfh',v:'V',zvfh:'Zvfh',zvbb:'Zvbb',zvbc:'Zvbc',zvk:'Zvk*'};
const cpuIds=processors.map(p=>p.cpu),groupOrder=Object.keys(groups);
const defaults={properties:['lat','tp'],architectures:cpuIds,extensions:Object.keys(labels)};
const fields=['scope','family','sew','lmul','vl','policy','mask','availability','size'];
const reason={'SIGILL':'Illegal instruction','value-mismatch':'Output mismatch','no-v':'No vector support'};
const verified=(c,cpu)=>db.checked[cpu].includes(c.id);
const flags=['hide'];
const selected=id=>[...$(id).querySelectorAll('input:checked')].map(el=>el.value);
const isGlobal=id=>['architectures','extensions'].includes(id);
function checks(id,items){
	const stored=params.has(id)?params.get(id).split(','):defaults[id];
	$(id).innerHTML=items.map(([value,name,title])=>'<label title="'+esc(title||name)+'"><input type="checkbox" name="'+id+'" value="'+value+'"'+(stored.includes(value)?' checked':'')+'>'+esc(name)+'</label>').join('');
	if(isGlobal(id))$(id).insertAdjacentHTML('beforeend','<button class="link" data-toggle="'+id+'">Select all / none</button>');
}
checks('properties',Object.entries(kinds).map(([key,[name,,tip]])=>[key,name,tip]));
checks('architectures',processors.map(p=>[p.cpu,p.board+' · '+p.name,p.vlen?'VLEN='+p.vlen:'Scalar']));
checks('extensions',Object.entries(labels));
for(const g of groupOrder)$('family').add(new Option(groups[g],g));
for(const field of fields)if(params.has(field)&&[...$(field).options].some(o=>o.value===params.get(field)))$(field).value=params.get(field);
for(const field of flags)$(field).checked=params.get(field)==='1';
$('search').value=params.get('search')||params.get('q')||'';
const cases=new Map(db.rows.map(c=>[c.id,c]));
const records=new Map();
const lookup=(c,cpu,mode)=>records.get([c.id,cpu,mode].join('/'));
const variants={'mask55':'mask 0x55','mask-none':'mask 0x00','mask-all':'mask 0xff','1-chains':'1 chain','2-chains':'2 chains','4-chains':'4 chains','8-chains':'8 chains','same':'same','unroll192':'192×'};
const specs=c=>[c.sew?'e'+c.sew+' '+c.lmul:'',c.avl<0?'VLMAX':c.avl?'VL='+c.avl:'',c.policy,variants[c.variant]||c.variant,c.unit==='pair'?'pair':''].filter(Boolean).join(' · ');
function label(c){
	const text=specs(c);
	return c.mnemonic+(text?' ('+text+')':'');
}
const catalog=db.rows;
for(const c of catalog){
	c.label=label(c);
	c.search=[c.label,c.family,groups[c.family],c.ext,labels[extKey(c)],c.variant,c.path,c.tp_asm,c.lat_asm,'#'+c.id].join(' ').toLowerCase();
	c.data.forEach((d,i)=>{
		if(!Array.isArray(d))return;
		for(const j of [0,1]){
			if(d[j]==null)continue;
			const mode=j?'tp':'lat',key=[c.id,processors[i].cpu,mode].join('/'),batch=db.batches[key];
			records.set(key,{cy:d[j],ns:d[j+2],n:d[j+10],lo:d[4+2*j],hi:d[5+2*j],
				nlo:d[13+2*j],nhi:d[14+2*j],batch,delta:d[8+j],vl:d[12]});
		}
	});
}
const isLat=metric=>metric==='lat'||metric==='latns';
function number(c,col){
	if(col.key==='lanes'&&!lanes(c))return null;
	const r=lookup(c,col.cpu,col.mode);
	if(!r||col.key==='drift'&&r.delta==null)return null;
	return kinds[col.key][3](r);
}
let sort=params.get('order')||'group',asc=params.get('desc')!=='1';
let page=Math.max(0,parseInt(params.get('page')||'1',10)-1)||0,columns=[],list=[],limit=100;
const rank=c=>c.sew===32?0:c.sew;
const cmp=(a,b)=>a.localeCompare(b,'en',{numeric:true});
function grouped(a,b){
	return groupOrder.indexOf(a.family)-groupOrder.indexOf(b.family)||rank(a)-rank(b)||
		(a.avl*a.sew===128?0:1)-(b.avl*b.sew===128?0:1)||a.id-b.id;
}
function match(c,filters){
	const {scope,family,sew,lmul,policy,vl,mask,words,ext,cores,availability}=filters;
	if(availability==='common'&&!cores.every(i=>Array.isArray(c.data[i])))return false;
	if(availability==='advertised'&&!cores.some(i=>Array.isArray(c.data[i])&&!verified(c,cpuIds[i])))return false;
	if(availability==='readback'&&!cores.some(i=>verified(c,cpuIds[i])))return false;
	if(reason[availability]&&!cores.some(i=>c.data[i]===availability))return false;
	if(!ext.includes(extKey(c)))return false;
	if(scope==='focus'&&!focus.includes(c.id))return false;
	if(scope==='v'&&!c.sew||scope==='scalar'&&c.sew)return false;
	if(scope==='config'&&!['v-config','v-policy','v-streams'].includes(c.family))return false;
	if(scope==='wide'&&c.avl!==-1||['64','128'].includes(scope)&&c.avl*c.sew!==Number(scope))return false;
	if(sew&&c.sew!==Number(sew)||lmul&&c.lmul!==lmul||vl&&c.avl!==Number(vl)||policy&&c.policy!==policy||family&&c.family!==family)return false;
	if(mask==='off'&&c.tp_asm.includes('v0.t')||mask==='on'&&!c.tp_asm.includes('v0.t')||mask.startsWith('mask')&&c.variant!==mask)return false;
	if(!words.every(w=>w.startsWith('#')?w==='#'+c.id:c.search.includes(w)))return false;
	if($('hide').checked&&!columns.some(col=>number(c,col)!=null))return false;
	return true;
}
function th(key,label,title='',attr='',sub=''){
	const direction=sort===key?(asc?'ascending':'descending'):'none';
	const style=sort===key?(asc?'sorting_asc':'sorting_desc'):'sorting';
	return '<th class="'+(key==='name'?'first ':'')+style+'" '+attr+' data-sort="'+key+'" aria-sort="'+direction+'"><button title="'+esc(title)+'">'+esc(label)+'</button>'+(sub?'<span class="axis-hint">'+esc(sub)+'</span>':'')+'</th>';
}
function update(){
	const cpuSet=selected('architectures'),props=selected('properties');
	columns=[];
	let top='',mid='',last='';
	for(const p of processors.filter(p=>cpuSet.includes(p.cpu))){
		const hw=p.board+' · '+(p.max_mhz/1000).toFixed(2)+' GHz · '+(p.vlen?'VLEN '+p.vlen:'Scalar');
		top+='<th scope="colgroup" colspan="'+props.length+'" title="'+hw+'">'+p.name+'</th>';
		mid+='<th scope="colgroup" colspan="'+props.length+'" class="sub">'+hw+'</th>';
		for(const key of props){
			const id=p.cpu+'.'+key;
			columns.push({id,key,cpu:p.cpu,mode:isLat(key)?'lat':'tp',title:p.name+' / '+kinds[key][1]});
		}
	}
	const by=columns.find(col=>col.id===sort);
	if(!['group','name'].includes(sort)&&!by){sort='group';asc=true}
	for(const col of columns)last+=th(col.id,kinds[col.key][1],kinds[col.key][2],'scope="col"');
	$('head').innerHTML=columns.length?'<tr>'+th('name','Instruction','Sort by instruction. Click three times to restore categories.','rowspan="3" scope="col"','Rows: config · Cols: core / metric')+top+'</tr><tr>'+mid+'</tr><tr>'+last+'</tr>':'';
	const filters={...Object.fromEntries(fields.map(k=>[k,$(k).value])),ext:selected('extensions'),
		cores:cpuSet.map(cpu=>cpuIds.indexOf(cpu)),words:$('search').value.toLowerCase().trim().split(/\s+/)};
	list=columns.length?catalog.filter(c=>match(c,filters)):[];
	if(by)list.sort((a,b)=>{
		const x=number(a,by),y=number(b,by);
		if(x==null||y==null)return Number(x==null)-Number(y==null);
		return (asc?1:-1)*(x-y)||grouped(a,b);
	});
	else if(sort==='name')list.sort((a,b)=>(asc?1:-1)*cmp(a.label,b.label));
	else if(filters.scope==='focus')list.sort((a,b)=>focus.indexOf(a.id)-focus.indexOf(b.id));
	else list.sort(grouped);
	limit=Number($('size').value)===-1?Math.max(1,list.length):Number($('size').value);
	paint();
}
function cell(c,col){
	const v=number(c,col),cls=(isLat(col.key)?'dt-body-right ':'dt-body-center ')+(sort===col.id?'sorting_1':'');
	const r=lookup(c,col.cpu,col.mode);
	if(v==null){
		const why=c.data[cpuIds.indexOf(col.cpu)];
		if(typeof why==='string')return '<td class="'+cls+'"><a class="missing" title="'+esc(reason[why])+'" aria-label="'+esc(col.title+' · '+reason[why])+'" href="#'+c.id+'">—</a></td>';
		return '<td class="'+cls+'" title="No measurement"></td>';
	}
	const destination=[c.id,col.cpu,col.mode].join('/');
	const hint=[col.title,fmt(v,col.key==='vl'?0:6),r.vl&&col.key!=='vl'?'VL '+r.vl:''].filter(Boolean).join(' · ');
	return '<td class="'+cls+'"><a title="'+esc(hint)+'" href="#'+destination+'">'+fmt(v,col.key==='vl'?0:col.key==='lat'?1:col.key.endsWith('ns')?3:2)+'</a></td>';
}
function renderRows(items,cols=columns,target=$('body')){
	const out=[];
	let group='';
	for(const [idx,c] of items.entries()){
		if(sort==='group'&&$('scope').value!=='focus'&&group!==c.family){
			group=c.family;
			out.push('<tr class="group"><td colspan="'+(cols.length+1)+'"><span>'+groups[group]+'</span></td></tr>');
		}
		out.push('<tr data-id="'+c.id+'" class="'+(idx%2?'even':'odd')+'"><td class="first '+(['name','group'].includes(sort)?'sorting_1':'')+'"><a href="#'+c.id+'" title="'+esc('#'+c.id+'  '+c.tp_asm)+'">'+esc(c.label)+'</a></td>'+cols.map(col=>cell(c,col)).join('')+'</tr>');
	}
	const empty=columns.length?'No matching instructions found.':'Choose a metric and a core.';
	target.innerHTML=out.join('')||'<tr><td class="empty" colspan="'+(cols.length+1)+'">'+empty+'</td></tr>';
}
function printAll(){
	if(columns.length<=12||!list.length){renderRows(list);return}
	// Split wide comparisons between processors, keeping each metric set intact.
	const metrics=selected('properties').length;
	const width=metrics*Math.floor(12/metrics);
	$('sheets')?.remove();
	const root=document.createElement('div');
	root.id='sheets';
	for(let i=0;i<columns.length;i+=width){
		const part=columns.slice(i,i+width),frame=document.createElement('div');
		frame.className='frame';
		const groups=part.filter((_,j)=>j%metrics===0).map(col=>{
			const name=processors.find(p=>p.cpu===col.cpu).name;
			return '<th colspan="'+metrics+'">'+name+'</th>';
		});
		frame.innerHTML='<table class="display cell-border dataTable"><thead><tr><th rowspan="2">Instruction</th>'+groups.join('')+'</tr><tr>'+
			part.map(c=>'<th>'+kinds[c.key][1]+'</th>').join('')+'</tr></thead><tbody></tbody></table>';
		renderRows(list,part,frame.querySelector('tbody'));
		root.appendChild(frame);
	}
	$('frame').after(root);
}
function paint(){
	const pages=Math.max(1,Math.ceil(list.length/limit));
	page=Math.min(page,pages-1);
	const start=page*limit,stop=Math.min(list.length,start+limit);
	renderRows(list.slice(start,stop));
	$('count').textContent='Showing '+(list.length?start+1:0)+' to '+stop+' of '+list.length.toLocaleString('en')+' entries';
	const btn=(n,txt,disable=false)=>'<button class="paginate_button'+(disable?' disabled':n===page&&typeof txt==='number'?' current':'')+'" data-page="'+n+'"'+(disable?' disabled':'')+(n===page&&typeof txt==='number'?' aria-current="page"':'')+'>'+txt+'</button>';
	let controls=btn(0,'First',page===0)+btn(page-1,'Previous',page===0);
	for(let i=0;i<pages;i++){
		if(pages<=7||i===0||i===pages-1||Math.abs(i-page)<2||page<3&&i<5||page>pages-4&&i>pages-6)controls+=btn(i,i+1);
		else if(i===page-2||i===page+2||page<2&&i===5||page>pages-3&&i===pages-6)controls+='<span>…</span>';
	}
	$('pages').innerHTML=controls+btn(page+1,'Next',page===pages-1)+btn(pages-1,'Last',page===pages-1);
	$('frame').scrollTop=0;
	resize();
}
function resize(){document.documentElement.style.setProperty('--head',$('frame').offsetTop+'px')}
function tableURL(detail=''){
	const u=new URL(location.href);
	u.search='';u.hash=detail;
	for(const key of Object.keys(defaults)){
		const v=selected(key).join(',');
		if(v!==defaults[key].join(','))u.searchParams.set(key,v);
	}
	for(const f of fields)if($(f).value&&!(f==='size'&&$(f).value==='100'))u.searchParams.set(f,$(f).value);
	for(const f of flags)if($(f).checked)u.searchParams.set(f,'1');
	if($('search').value)u.searchParams.set('search',$('search').value);
	if(sort!=='group')u.searchParams.set('order',sort);
	if(!asc)u.searchParams.set('desc','1');
	if(page)u.searchParams.set('page',page+1);
	return u;
}
$('head').onclick=e=>{
	const el=e.target.closest('[data-sort]');
	if(!el)return;
	const next=el.dataset.sort;
	if(sort!==next){sort=next;asc=true}
	else if(asc)asc=false;
	else {sort='group';asc=true}
	page=0;update();
};
$('pages').onclick=e=>{if(e.target.dataset.page!=null){page=Number(e.target.dataset.page);paint()}};
for(const el of document.querySelectorAll('main input, main select'))el.addEventListener('input',()=>{
	if(el===$('availability')&&reason[el.value]){
		$('hide').checked=false;
	}
	page=0;
	update();
});
for(const btn of document.querySelectorAll('[data-toggle]'))btn.onclick=()=>{
	const box=$(btn.dataset.toggle),state=box.querySelector('input:not(:checked)')!=null;
	for(const el of box.querySelectorAll('input'))el.checked=state;
	page=0;update();
};
$('reset').onclick=()=>{
	for(const [key,values] of Object.entries(defaults))for(const el of $(key).querySelectorAll('input'))el.checked=values.includes(el.value);
	for(const field of fields)$(field).value=field==='size'?'100':'';
	for(const field of flags)$(field).checked=false;
	$('search').value='';$('notice').textContent='';page=0;sort='group';asc=true;update();
};
window.addEventListener('resize',resize);
$('pdf').onclick=()=>window.print();
function exportRows(){
	return [['ID','Instruction','Extension','Category','SEW','LMUL','AVL','Policy','Variant','Unit','Dependency',...columns.map(col=>col.title)],
		...list.map(c=>[c.id,c.mnemonic,c.ext,groups[c.family],c.sew||'',c.lmul,c.avl===-1?'VLMAX':c.avl||'',c.policy,c.variant,c.unit,c.path,
			...columns.map(col=>number(c,col))])];
}
bindExports(exportRows,()=>tableURL().href,printAll,()=>{$('sheets')?.remove();paint()});
update();
