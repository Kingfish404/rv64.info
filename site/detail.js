const panel=$('detail');
const quantity=c=>({inst:'instruction',pair:'pair',loop:'loop'}[c.unit]);
function section(c,p){
	const link=mode=>[c.id,p.cpu,mode].join('/');
	const l=lookup(c,p.cpu,'lat'),t=lookup(c,p.cpu,'tp');
	return '<hr><h2 id="arch-'+p.cpu+'">'+p.name+'</h2><ul>'+
		(t.vl?'<li>Vector length (VL) '+t.vl+'</li>':'')+
		(l?'<li><a href="#'+link('lat')+'">Latency</a> ('+esc(c.path)+') &ensp; '+fmt(l.cy)+' cycles, '+fmt(l.ns)+' ns</li>':'')+
		'<li><a href="#'+link('tp')+'">Throughput</a> &ensp; '+fmt(t.cy)+' cycles/'+quantity(c)+', '+fmt(t.ns)+' ns/'+quantity(c)+', '+fmt(1/t.cy)+' ops/cycle</li></ul>';
}
function instruction(c){
	const available=processors.filter(p=>lookup(c,p.cpu,'tp'));
	const missing=processors.flatMap((p,i)=>typeof c.data[i]==='string'?['<li>'+p.name+' · '+reason[c.data[i]]+'</li>']:[]);
	const checked=processors.filter(p=>verified(c,p.cpu)).map(p=>p.name);
	const pair=(k,v)=>'<tr><td>'+k+'</td><td>'+v+'</td></tr>';
	const extension=labels[c.ext]||c.ext.toUpperCase();
	const others=catalog.filter(x=>x.id!==c.id&&x.mnemonic===c.mnemonic);
	const kinds={integer:'integer register',float:'floating-point register',vector:'vector register',mask:'mask',vtype:'vector type',immediate:'immediate',address:'address',fence:'memory access set',label:'target label'};
	const args=db.operands[c.id].map(([name,index,value,kind])=>'<li><code>'+esc(name)+'</code> operand '+index+' &ensp; '+kinds[kind]+' &ensp; <code>'+esc(value)+'</code></li>').join('');
	return '<div class="jump"><a href="index.html#method">Background</a></div><h1 id="title">'+esc(c.label)+'</h1><hr><table class="meta"><thead><tr><th>Property</th><th>Value</th></tr></thead><tbody>'+
		pair('Configuration','#'+c.id)+pair('Category',groups[c.family])+pair('ISA extension',c.ext==='s'?'F':extension)+
		(c.sew?pair('Vector settings',esc(specs(c)))+pair('Requested width',c.avl<0?'VLMAX':c.sew*c.avl+' bits'+(c.variant.startsWith('alt-')?' (alternating)':'')):'')+
		pair('Unit',quantity(c))+pair('Throughput loop','<code>'+esc(c.tp_asm||'Empty loop')+'</code>')+
		(c.path?pair('Dependency',esc(c.path)):'')+'</tbody></table>'+
		'<h2>Operands</h2><ul>'+(args||'<li>No explicit operands</li>')+
		(c.lat_asm?'<li>Dependency chain &ensp; <code>'+esc(c.lat_asm)+'</code> &ensp; '+esc(c.path)+'</li>':'')+
		(c.variant.startsWith('mask')?'<li>Mask &ensp; '+esc(variants[c.variant].split(' ')[1])+'</li>':'')+'</ul>'+
		(others.length?'<details><summary>Other configurations of '+esc(c.mnemonic)+' ('+others.length+')</summary><ul>'+others.map(x=>'<li><a href="#'+x.id+'">#'+x.id+' &ensp; '+esc(x.label)+'</a></li>').join('')+'</ul></details>':'')+
		'<hr><h2>Available performance data</h2>'+(available.length?'<ul>'+available.map(p=>'<li><a href="#'+c.id+'/'+p.cpu+'">'+p.name+' · '+p.board+'</a></li>').join('')+'</ul>':'<p>No measurements for this extension.</p>')+
		(checked.length?'<p>Verified by output checks on '+checked.join(', ')+'. <a href="index.html#cpu">Coverage</a></p>':'')+
		(missing.length?'<h3>Unavailable measurements</h3><ul>'+missing.join('')+'</ul>':'')+
		available.map(p=>section(c,p)).join('');
}
function displayCode(c,mode){
	const [count,body]=db.code[c.id+mode];
	const init=db.init[db.setup[c.id][mode==='tp'?0:1]];
	let pc=0;
	const lines=body.map(line=>{
		const addr=pc.toString(16).padStart(4,'0');
		pc+=line.split(' ')[0].length/2;
		return addr+'    '+line;
	});
	return '<li>Loop body &ensp; '+count+' repetitions per iteration'+
		'<pre>'+esc(lines.join('\n')||'Empty loop')+'</pre></li>'+
		'<li><details><summary>Register initialization and vector settings</summary><pre>'+esc(init)+'</pre></details></li>'+
		'<li>Entry point &ensp; <code>k'+c.id+'_'+mode+'</code> &ensp; <a href="reports/method.md">Measurement method</a></li>';
}
function measurement(c,p,mode,r){
	const lat=mode==='lat',title=lat?'Latency':'Throughput';
	const data=(name,cy,ns,n)=>'<tr><td>'+name+'</td><td>'+fmt(cy,5)+'</td><td>'+fmt(ns,5)+'</td><td>'+(n??'')+'</td></tr>';
	const [a,b,rejected]=r.batch;
	const delta=r.delta==null?'—':fmt(100*r.delta,2)+'%';
	const values=lat?'Dependency chain &ensp; '+esc(c.path):'Continuous stream &ensp; '+fmt(1/r.cy,5)+' ops/cycle, '+fmt(1/r.ns,5)+' Gop/s';
	const unit=lat?'step':quantity(c);
	return '<div class="jump"><a href="#'+c.id+'">Instruction overview</a></div><h1 id="title">'+esc(c.label)+' – '+title+'</h1><hr>'+
		'<h2>'+p.name+'</h2><ul><li>'+p.board+', logical CPU '+p.core+(p.vlen?', VLEN='+p.vlen+' bits':'')+(r.vl?', VL='+r.vl:'')+'</li>'+
		(verified(c,p.cpu)?'<li><a href="index.html#cpu">Verified by output checks</a> on three input pairs</li>':'')+
		'<li>'+values+'</li><li>'+c.unroll+' '+quantity(c)+(c.unroll===1?'':'s')+' per iteration, '+r.n+' accepted samples, '+rejected+' excluded</li></ul><hr>'+
		'<h2>'+title+' &ensp; '+fmt(r.cy,5)+' cycles/'+unit+' &ensp; '+fmt(r.ns,5)+' ns/'+unit+'</h2>'+
		'<div class="indent"><h3>Results</h3><div class="scroll"><table class="result"><thead><tr><th>Statistic</th><th>Cycles/'+unit+'</th><th>ns/'+unit+'</th><th>Samples</th></tr></thead><tbody>'+
		data('P10',r.lo,r.nlo)+data('Best pass median',r.cy,r.ns,r.n)+data('P90',r.hi,r.nhi)+
		data('Batch A median',a[1],a[2],a[0])+data('Batch B median',b[1],b[2],b[0])+'</tbody></table></div>'+
		'<p>Batch gap in cycles &ensp; '+delta+' &ensp; <a href="reports/quality.md">Sample quality</a></p>'+
		'<h3>Experiment</h3><ul><li>Instruction &ensp; <code>'+esc((lat?c.lat_asm:c.tp_asm)||'Empty loop')+'</code></li>'+displayCode(c,mode)+
		'<li>Raw samples &ensp; <a href="data/raw/a/'+p.cpu+'.tsv.gz" download>Batch A</a> &ensp; <a href="data/raw/b/'+p.cpu+'.tsv.gz" download>Batch B</a> &ensp; <a href="data/instructions.sqlite" download>SQLite</a></li></ul></div>';
}
function route(){
	const [id,cpu,mode]=location.hash.slice(1).split('/');
	const c=/^\d+$/.test(id)?cases.get(Number(id)):null;
	const p=processors.find(p=>p.cpu===cpu);
	if(!c){
		document.title='rv64.info · Instruction table';
		document.body.classList.remove('standalone');
		if(panel.open)panel.close();
		return;
	}
	const r=p&&['lat','tp'].includes(mode)?lookup(c,p.cpu,mode):null;
	const single=params.get('detail')==='1';
	document.body.classList.toggle('standalone',single);
	$('detailBody').innerHTML=(single?'<p><a href="'+esc(tableURL().href)+'">Back to table</a></p>':'')+(r?measurement(c,p,mode,r):instruction(c));
	document.title=$('title').textContent+' · rv64.info';
	const address=tableURL(location.hash);
	address.searchParams.set('detail','1');
	$('full').href=address.href;
	if(!panel.open)panel.showModal();
	$('detailBody').scrollTop=0;
	if(p&&!r)$('arch-'+cpu)?.scrollIntoView({block:'start'});
}
function hideDetails(){
	if(document.body.classList.contains('standalone')){location.href=tableURL().href;return}
	history.replaceState(null,'',location.href.split('#')[0]);route();
}
$('cboxClose').onclick=hideDetails;
panel.oncancel=e=>{e.preventDefault();hideDetails()};
panel.onclick=e=>{if(e.target===panel)hideDetails()};
window.addEventListener('hashchange',route);
route();
