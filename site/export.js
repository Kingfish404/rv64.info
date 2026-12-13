// A small, uncompressed XLSX writer. Nothing is loaded from a CDN.
function workbook(rows){
	const xml=s=>String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;');
	const column=n=>n<=26?String.fromCharCode(64+n):column(Math.floor((n-1)/26))+column((n-1)%26+1);
	const open='http://schemas.openxmlformats.org/';
	const sheet=open+'spreadsheetml/2006/main',rel=open+'officeDocument/2006/relationships';
	const kind='application/vnd.openxmlformats-officedocument.spreadsheetml.';
	const link=(type,target)=>'<Relationships xmlns="'+open+'package/2006/relationships"><Relationship Id="rId1" Type="'+rel+'/'+type+'" Target="'+target+'"/></Relationships>';
	const files={
		'[Content_Types].xml':'<Types xmlns="'+open+'package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="'+kind+'sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="'+kind+'worksheet+xml"/></Types>',
		'_rels/.rels':link('officeDocument','xl/workbook.xml'),
		'xl/workbook.xml':'<workbook xmlns="'+sheet+'" xmlns:r="'+rel+'"><sheets><sheet name="RV64" sheetId="1" r:id="rId1"/></sheets></workbook>',
		'xl/_rels/workbook.xml.rels':link('worksheet','worksheets/sheet1.xml'),
		'xl/worksheets/sheet1.xml':'<worksheet xmlns="'+sheet+'"><sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" state="frozen"/></sheetView></sheetViews><cols>'+
			rows[0].map((s,i)=>'<col min="'+(i+1)+'" max="'+(i+1)+'" width="'+(i===0?10:Math.max(19,s.length+8))+'" customWidth="1"/>').join('')+'</cols><sheetData>'+
			rows.map((r,i)=>'<row r="'+(i+1)+'">'+r.map((v,j)=>{
				if(v==null||v==='')return '';
				const tag='<c r="'+column(j+1)+(i+1)+'"';
				return typeof v==='number'?tag+'><v>'+v+'</v></c>':tag+' t="inlineStr"><is><t>'+xml(v)+'</t></is></c>';
			}).join('')+'</row>').join('')+'</sheetData><autoFilter ref="A1:'+column(rows[0].length)+rows.length+'"/></worksheet>'
	};
	const encoder=new TextEncoder(),local=[],central=[];
	const crcTable=Uint32Array.from({length:256},(_,v)=>{
		for(let k=0;k<8;k++)v=(v&1?0xedb88320:0)^(v>>>1);
		return v;
	});
	const u16=n=>[n&255,n>>>8&255],u32=n=>[...u16(n),...u16(n>>>16)];
	let offset=0,total=0;
	for(const [file,entry] of Object.entries(files)){
		const name=encoder.encode(file),data=encoder.encode(entry);
		let crc=0xffffffff;
		for(const b of data)crc=crcTable[(crc^b)&255]^(crc>>>8);
		const header=[20,0,0,0,0,0,0,0,33,0,...u32(~crc),...u32(data.length),...u32(data.length),...u16(name.length),0,0];
		const desc=new Uint8Array([80,75,3,4,...header,...name]);
		const record=new Uint8Array([80,75,1,2,20,0,...header,...Array(10).fill(0),...u32(offset),...name]);
		local.push(desc,data);central.push(record);
		total+=record.length;offset+=desc.length+data.length;
	}
	const end=new Uint8Array([80,75,5,6,0,0,0,0,...u16(central.length),...u16(central.length),...u32(total),...u32(offset),0,0]);
	return new Blob([...local,...central,end],{type:kind+'sheet'});
}
function bindExports(values,address,before,after){
	const byId=id=>document.getElementById(id);
	let timer;
	function report(text){
		clearTimeout(timer);byId('notice').textContent=text;
		timer=setTimeout(()=>byId('notice').textContent='',3500);
	}
	function download(blob,type){
		const anchor=document.createElement('a');
		anchor.href=URL.createObjectURL(blob);
		anchor.download='rv64-instructions.'+type;
		anchor.click();
		setTimeout(()=>URL.revokeObjectURL(anchor.href),15000);
	}
	async function copy(text,note){
		try{await navigator.clipboard.writeText(text)}
		catch{
			const area=document.createElement('textarea');
			byId('notice').replaceChildren(area);area.value=text;area.select();
			if(!document.execCommand('copy')){clearTimeout(timer);return}
		}
		report(note);
	}
	byId('copy').onclick=()=>{
		const v=values();
		copy(v.map(r=>r.join('\t')).join('\n'),'Copied '+(v.length-1)+' rows.');
	};
	byId('url').onclick=()=>copy(address(),'Copied the table URL.');
	byId('csv').onclick=()=>{
		const csv=values().map(r=>r.map(x=>x==null?'':'"'+String(x).replaceAll('"','""')+'"').join(',')).join('\r\n');
		download(new Blob(['\ufeff',csv,'\r\n'],{type:'text/csv;charset=utf-8'}),'csv');
	};
	byId('excel').onclick=()=>download(workbook(values()),'xlsx');
	byId('print').onclick=()=>window.print();
	window.addEventListener('beforeprint',()=>{if(!document.querySelector('dialog[open]'))before()});
	window.addEventListener('afterprint',()=>{if(!document.querySelector('dialog[open]'))after()});
}
