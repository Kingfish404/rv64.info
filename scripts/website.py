"""Publish local, self-contained RV64 tables and a versioned XML data set."""
from collections import defaultdict
import json
from pathlib import Path
import re
import styles
from statistics import geometric_mean, median
import xml.etree.ElementTree as ET

import encode_loops
import cachedata
import kernels
from results import CPUS

ROOT=Path(__file__).resolve().parent.parent
SITE=ROOT/"site"
DOCS=ROOT/"docs"
DATA=DOCS/"data"
FIELDS=("lat_cycles","rt_cycles","lat_ns","rt_ns","lat_p10","lat_p90","rt_p10","rt_p90",
	"lat_delta","rt_delta","lat_n","rt_n","vl","lat_ns_p10","lat_ns_p90","rt_ns_p10","rt_ns_p90")


def compact(v):
	return round(v,7) if isinstance(v,float) else v


def script(value):
	return json.dumps(value,separators=(",",":"),ensure_ascii=False).replace("<","\\u003c")


def cpus(db):
	rows=[]
	for cpu,name in CPUS.items():
		run=db.execute("SELECT * FROM runs WHERE cpu=? AND batch='a'",(cpu,)).fetchone()
		fields=dict(db.execute("SELECT * FROM cores WHERE cpu=?",(cpu,)).fetchone())
		fields["count"]=fields.pop("configurations")
		rows.append(dict(name=name,core=run["logical_cpu"],counter=run["counter"],**fields))
	return rows


def histories(db):
	# Keep batch medians separate from the median of the pooled sample set.
	batches=defaultdict(list)
	for cpu,idx,mode,batch,cy,ns in db.execute("""SELECT cpu,case_id,mode,batch,cycles_per_unit,ns_per_unit
			FROM normalized WHERE accepted=1"""):
		batches[cpu,idx,mode,batch].append((cy,ns))
	out={}
	for cpu,idx,mode,n,rejected in db.execute("SELECT cpu,case_id,mode,n,rejected FROM metrics WHERE status='ok'"):
		rec=[]
		for batch in ("a","b"):
			values=batches.pop((cpu,idx,mode,batch),[])
			rec.append([len(values),*[compact(median(x)) for x in zip(*values)]] if values else [0,None,None])
		assert sum(b[0] for b in rec)==n
		out[f"{idx}/{cpu}/{mode}"]=[*rec,rejected]
	assert not batches
	return out


def operands(asm):
	"""Classify the explicit operands in the first unit of the displayed loop."""
	kinds=[
		(r"v0\.t","mask"),(r"v\d+","vector"),(r"f[at]\d+","float"),
		(r"[ta]\d+|zero","integer"),(r"\d*\(\w+\)","address"),
		(r"e\d+,m\w+,t[au],m[au]","vtype"),(r"\d+f","label"),
		(r"r|w|rw|iorw","fence"),(r"-?\d+(\.\d+)?","immediate"),
	]
	for op in asm.split(" → ")[0].split(";"):
		name,sep,args=op.partition(" ")
		if not sep:
			continue
		for i,value in enumerate(args.split(",",2 if name in ("vsetivli","vsetvli") else -1),1):
			kind=next(kind for pattern,kind in kinds if re.fullmatch(pattern,value))
			yield [name,i,value,kind]


def assembly(specs):
	reconstructed=json.loads((SITE/"loops.json").read_text())
	assert all(reconstructed[k]==v for k,v in encode_loops.shape().items()),"Regenerate the disassembly with encode_loops.py"
	initializations={}
	by_id=[]
	for c,spec in zip(kernels.cases,specs,strict=True):
		assert c.name==spec["mnemonic"]
		ids=[]
		for latency in ([False,True] if c.lat else [False]):
			lines=kernels.kernel(c,latency)
			prep="\n".join(lines[:lines.index(".balign 64")])
			ids.append(initializations.setdefault(prep,len(initializations)))
		by_id.append(ids)
	return dict(init=list(initializations),setup=by_id,code=reconstructed["loops"],
		operands=[list(operands(s["tp_asm"])) for s in specs])


def xml(db,specs,groups,processors,results):
	root=ET.Element("rv64-profile",version="1",source="Measurements",statistic="best-pass-median",time="ns",latency="cycles/step",throughput="cycles/unit")
	for cpu in processors:
		ET.SubElement(root,"processor",{k:str(v) for k,v in cpu.items()})
	metrics={(r["case_id"],r["cpu"],r["mode"]):r for r in db.execute("SELECT * FROM metrics WHERE status='ok'")}
	families={}
	basis={(cpu,cid):reason for cpu,cid,reason in db.execute("SELECT * FROM coverage")}
	for s in specs:
		f=s["family"]
		if f not in families:
			families[f]=ET.SubElement(root,"category",id=f,name=groups[f])
		insn=ET.SubElement(families[f],"instruction",{k:str(v) for k,v in s.items() if k not in ("tp_asm","lat_asm") and v!=""})
		for name,i,value,kind in operands(s["tp_asm"]):
			ET.SubElement(insn,"operand",op=name,index=str(i),kind=kind,value=value)
		for mode in ("lat","tp"):
			if s[mode+"_asm"]:
				ET.SubElement(insn,"assembly",mode=mode).text=s[mode+"_asm"]
		for cpu in CPUS:
			entry=results[s["id"],cpu]
			arch=ET.SubElement(insn,"architecture",cpu=cpu,status=entry["status"],basis=basis[cpu,s["id"]])
			if entry["status"]!="ok":
				continue
			if s["sew"]:
				arch.set("vl",str(entry["vl"]))
			for mode in ("lat","tp"):
				r=metrics.get((s["id"],cpu,mode))
				if r is None:
					continue
				node=ET.SubElement(arch,"measurement",mode=mode)
				for k in ("cycles","ns","p10","p90","ns_p10","ns_p90","mad","batch_delta","n","rejected"):
					if r[k] is not None and r[k]!="":
						node.set(k,str(r[k]))
				if mode=="tp":
					node.set("per_cycle",str(entry["per_cycle"]))
					node.set("per_ns",str(entry["per_ns"]))
	ET.indent(root,space="\t")
	ET.ElementTree(root).write(DATA/"instructions.xml",encoding="utf-8",xml_declaration=True)


RVGC_EXTS=("gc","m","a","s","d","c")


def rvgc_summary(specs,results):
	shared=[s for s in specs if s["sew"]==0 and s["ext"] in RVGC_EXTS and s["family"]!="control" and s["unit"]=="inst"
		and all(results[s["id"],cpu]["status"]=="ok" for cpu in CPUS)]
	with_lat=[s for s in shared if s["path"]]
	cores=[]
	for cpu in CPUS:
		cores.append(dict(
			cpu=cpu,
			rate=compact(geometric_mean(1.0/results[s["id"],cpu]["rt_cycles"] for s in shared)),
			tp=compact(geometric_mean(results[s["id"],cpu]["rt_cycles"] for s in shared)),
			tp_ns=compact(geometric_mean(results[s["id"],cpu]["rt_ns"] for s in shared)),
			lat=compact(geometric_mean(results[s["id"],cpu]["lat_cycles"] for s in with_lat)),
			ns=compact(geometric_mean(results[s["id"],cpu]["lat_ns"] for s in with_lat)),
		))
	return dict(tp_count=len(shared),lat_count=len(with_lat),cores=cores)


def visuals_payload(specs,groups,results,vcores):
	by_key={(s["mnemonic"],s["sew"],s["lmul"],s["avl"],s["policy"],s["variant"]):s["id"] for s in specs}

	def case_id(name,sew=32,variant="",lmul="m1",avl=None,policy="tu,mu"):
		if not sew:
			return by_key[name,0,"",0,"",variant]
		return by_key[name,sew,lmul,128//sew if avl is None else avl,policy,variant]

	def family_rows(selected,target_cpus):
		grouped=defaultdict(list)
		for s in selected:
			grouped[s["family"]].append(s)
		out=[]
		for fam,label in groups.items():
			items=grouped.get(fam)
			if not items:
				continue
			lat_items=[s for s in items if s["path"]]
			per_cpu=[]
			for cpu in CPUS:
				if cpu not in target_cpus:
					per_cpu.append(None)
					continue
				per_cpu.append([
					compact(geometric_mean(1.0/results[s["id"],cpu]["rt_cycles"] for s in items)),
					compact(geometric_mean(results[s["id"],cpu]["rt_cycles"] for s in items)),
					compact(geometric_mean(results[s["id"],cpu]["rt_ns"] for s in items)),
					compact(geometric_mean(results[s["id"],cpu]["lat_cycles"] for s in lat_items)) if lat_items else None,
					compact(geometric_mean(results[s["id"],cpu]["lat_ns"] for s in lat_items)) if lat_items else None,
				])
			out.append(dict(id=fam,name=label,tp_n=len(items),lat_n=len(lat_items),data=per_cpu))
		return out

	scalar_shared=[s for s in specs if s["sew"]==0 and s["ext"] in RVGC_EXTS and s["family"]!="control" and s["unit"]=="inst"
		and all(results[s["id"],cpu]["status"]=="ok" for cpu in CPUS)]
	vector_shared=[s for s in specs if s["sew"]>0 and s["avl"]*s["sew"]==128 and s["family"]!="control" and s["unit"]=="inst"
		and all(results[s["id"],cpu]["status"]=="ok" for cpu in vcores)]
	families=dict(scalar=family_rows(scalar_shared,set(CPUS)),vector=family_rows(vector_shared,set(vcores)))

	heat_specs=[
		("add",0,"","scalar","RV64I"),("mul",0,"","scalar","RV64M"),("div",0,"4-inputs","scalar","RV64M · 4 inputs"),
		("ld",0,"","scalar","RV64I · hot L1"),("sd",0,"","scalar","RV64I · hot L1"),
		("fadd.s",0,"","scalar","RV64F"),("fmadd.s",0,"","scalar","RV64F"),("fdiv.s",0,"","scalar","RV64F"),
		("amoadd.d",0,"8-lines","scalar","RV64A · uncontended"),("fence",0,"rw,rw","scalar","RV64I · rw,rw"),
		("vadd.vv",32,"","vector","RVV · e32 m1 VL=4"),("vadd.vv",32,"mask55","vector","RVV · e32 m1 mask 0x55"),
		("vmul.vv",32,"","vector","RVV · e32 m1 VL=4"),("vmacc.vv",32,"","vector","RVV · e32 m1 VL=4"),
		("vfadd.vv",32,"","vector","RVV · e32 m1 VL=4"),("vfmacc.vv",32,"","vector","RVV · e32 m1 VL=4"),
		("vfdiv.vv",32,"","vector","RVV · e32 m1 VL=4"),("vrgather.vv",32,"","vector","RVV · e32 m1 VL=4"),
		("vredsum.vs",32,"","vector","RVV · e32 m1 VL=4"),("vle32.v",32,"","vector","RVV · e32 m1 VL=4"),
		("vse32.v",32,"","vector","RVV · e32 m1 VL=4"),("vsetvl",32,"same","vector","RVV · config register"),
	]
	heatmap=[]
	for op,sew,var,kind,note in heat_specs:
		cid=case_id(op,sew,var)
		label=op+(" · "+var if var in ("mask55","4-inputs") else "")
		per_cpu=[]
		for cpu in CPUS:
			r=results[cid,cpu]
			if r["status"]!="ok":
				per_cpu.append(None)
			else:
				per_cpu.append([
					compact(r["per_cycle"]),compact(r["per_ns"]),
					compact(r["lat_cycles"]),compact(r["lat_ns"]),
					compact(r["rt_cycles"]),compact(r["rt_ns"]),
				])
		heatmap.append(dict(id=cid,label=label,note=note,kind=kind,data=per_cpu))

	lmul={}
	for op in ("vadd.vv","vfmacc.vv","vrgather.vv","vle32.v"):
		rows=[]
		for lm in ("mf2","m1","m2","m4","m8"):
			cid=case_id(op,lmul=lm,avl=-1,policy="ta,ma")
			vals=[]
			for cpu in vcores:
				r=results[cid,cpu]
				vals.append([r["vl"],compact(r["vl"]*r["per_cycle"]),compact(r["vl"]*r["per_ns"]),compact(r["rt_cycles"])])
			rows.append(dict(id=cid,lmul=lm,v=vals))
		lmul[op]=rows

	chains=[]
	for count in (1,2,4,8):
		cid=case_id("vadd.vv",variant=f"{count}-chains")
		vals=[]
		for cpu in vcores:
			r=results[cid,cpu]
			vals.append([compact(r["per_cycle"]),compact(r["per_ns"]),compact(r["rt_cycles"])])
		chains.append(dict(id=cid,chains=count,v=vals))

	return dict(families=families,heatmap=heatmap,lmul=lmul,chains=chains)


def render(db,specs,groups,results,focus):
	rows=[]
	for s in specs:
		data=[]
		for cpu in CPUS:
			r=results[s["id"],cpu]
			data.append([compact(r[k]) for k in FIELDS] if r["status"]=="ok" else r["status"])
		rows.append(dict(s,data=data))
	processors=cpus(db)
	checked={k:[i for i, in db.execute("SELECT case_id FROM coverage WHERE cpu=? AND basis='readback' ORDER BY case_id",(k,))] for k in CPUS}
	availability={k:dict(db.execute("SELECT basis,count(*) FROM coverage WHERE cpu=? GROUP BY basis",(k,))) for k in CPUS}
	xml(db,specs,groups,processors,results)
	payload=dict(rows=rows,focus=focus,groups=groups,labels=list(CPUS.values()),processors=processors,checked=checked,
		batches=histories(db),**assembly(specs))
	template=(SITE/"table.html.in").read_text()
	template=template.replace("__STYLE__",styles.bundle()+"\n"+(SITE/"matrix.css").read_text())
	for token,name in (("EXPORT","export.js"),("TABLE","table.js"),("DETAIL","detail.js")):
		template=template.replace("__"+token+"__",(SITE/name).read_text().strip())
	(DOCS/"table.html").write_text(template.replace("__DATA__",script(payload)))
	(DOCS/"CREDITS.txt").write_text((SITE/"vendor/CREDITS").read_text())
	stats=db.execute("SELECT sum(n),count(*) FROM metrics WHERE status='ok'").fetchone()
	vcores=[p["cpu"] for p in processors if p["vlen"]]
	shared=dict(all=sum(all(results[s["id"],cpu]["status"]=="ok" for cpu in CPUS) for s in specs),
		vector=sum(all(results[s["id"],cpu]["status"]=="ok" for cpu in vcores) for s in specs if s["sew"]))
	home=dict(cpus=processors,rows=[rows[i] for i in focus],rvgc=rvgc_summary(specs,results),
		visuals=visuals_payload(specs,groups,results,vcores),
		configurations=len(rows),samples=stats[0],metrics=stats[1],
		availability=availability,caches=cachedata.payload(db,CPUS),shared=shared,
		names=len({s["mnemonic"] for s in specs if s["unit"]=="inst"}),
		total=sum(r["count"] for r in processors))
	page=(SITE/"home.html.in").read_text().replace("__STYLE__",styles.bundle(home=True)).replace("__HOME__",script(home))
	for key,file in (
		("CACHE_STYLE","cache.css"),("CACHE_BODY","cache.html.in"),("CACHE_JS","cache.js"),
		("VIS_STYLE","visuals.css"),("VIS_BODY","visuals.html.in"),("VIS_JS","visuals.js"),
	):
		page=page.replace("__"+key+"__",(SITE/file).read_text().strip())
	for filename in ("index.html","cache.html"):
		(DOCS/filename).write_text(page)
	print(f"Published {len(rows):,} configurations and {stats[1]:,} measurements.")
