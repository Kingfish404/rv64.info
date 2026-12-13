"""Consistency checks for captured samples, derived statistics and every rendered row."""
from collections import Counter, defaultdict
import csv
import gzip
import hashlib
import kernels
import json
from math import isclose
from pathlib import Path
import re
from statistics import geometric_mean, median, quantiles
import xml.etree.ElementTree as ET

import cachedata
import evidence
import report as r
from results import CPUS
from run import expected_vl

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
DATA = DOCS / "data"
REPORTS = DOCS / "reports"
db = r.db
assert db.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
assert db.execute('PRAGMA foreign_key_check').fetchone() is None
assert set(r.results) == {(i,k) for i in range(len(r.specs)) for k in CPUS}
assert db.execute("SELECT count(*) FROM runs").fetchone()[0] == 2*len(CPUS)
vlens = {}
for row in db.execute("SELECT * FROM runs"):
	blob = (DATA / "raw" / row["batch"] / (row["cpu"]+".tsv.gz")).read_bytes()
	assert hashlib.sha256(blob).hexdigest() == row["sha256"]
	vlens[row["cpu"]] = row["vlen"]
	query = db.execute("SELECT case_id,mode,pass,vl,loops,cycles,ns,accepted FROM samples WHERE run_id=? ORDER BY rowid", (row["run_id"],))
	records = (line.split("\t")[1:] for line in gzip.decompress(blob).decode().splitlines() if line.startswith("R\t"))
	for a, b in zip(records, query, strict=True):
		assert a[:-1] == [str(x) for x in b[:-1]]
		status = 2 if int(a[-1]) and int(a[-3])-row["base_cycles"] < 50000 else int(a[-1])
		assert status == b[-1]

measured = 0
for k in CPUS:
	grouped = defaultdict(list)
	for row in db.execute("SELECT case_id,mode,batch,pass,vl,cycles_per_unit,ns_per_unit FROM normalized WHERE cpu=? AND accepted=1", (k,)):
		grouped[row[0],row[1]].append(tuple(row[2:]))
	for (cid,mode), samples in grouped.items():
		res = r.results[cid,k]
		assert res["status"] == "ok"
		batches,passes,vl,cycles,ns = zip(*samples)
		expected = expected_vl(kernels.cases[cid].shape, vlens[k])
		assert set(vl) == {expected} and res["vl"] == expected
		prefix = "rt" if mode=="tp" else "lat"
		assert res[prefix+"_n"] == len(samples) and res[prefix+"_flags"] == ""
		by_pass = defaultdict(list)
		for b,p,cy,dt in zip(batches,passes,cycles,ns,strict=True):
			by_pass[b,p].append((cy,dt))
		full = [items for items in by_pass.values() if len(items) >= 5] or list(by_pass.values())
		chosen = min(full, key=lambda items: (median(x[0] for x in items), median(x[1] for x in items)))
		assert isclose(median(x[0] for x in chosen), res[prefix+"_cycles"])
		assert isclose(median(x[1] for x in chosen), res[prefix+"_ns"])
		for seq, p in ((cycles,prefix),(ns,prefix+"_ns")):
			assert min(seq) > 0
			q = quantiles(seq,n=10,method="inclusive")
			assert isclose(q[0],res[p+"_p10"]) and isclose(q[-1],res[p+"_p90"])
		measured += len(samples)
	for c in r.specs:
		cid = c["id"]
		res = r.results[cid,k]
		if res["status"] == "ok":
			assert (cid,"tp") in grouped and bool(c["path"]) == ((cid,"lat") in grouped)
			assert isclose(res["per_cycle"]*res["rt_cycles"],1)
			assert isclose(res["per_ns"]*res["rt_ns"],1)
		else:
			assert res["status"] in ("no-v","SIGILL","value-mismatch") and res["lat_cycles"] is None and res["rt_cycles"] is None

with (DATA / "results.csv").open() as f:
	seen = set()
	for row in csv.DictReader(f):
		key = int(row["id"]),row["cpu"]
		assert key not in seen
		seen.add(key)
		for field,val in r.results[key].items():
			if isinstance(val,float):
				assert isclose(float(row[field]),val,abs_tol=5.1e-8)
			else:
				assert row[field] == ("" if val is None else str(val))
	assert seen == set(r.results)

for name,stmt in (
	("cores","SELECT * FROM cores ORDER BY rowid"),
	("coverage","SELECT * FROM availability ORDER BY cpu,id"),
	("cache-levels","SELECT * FROM cache_levels ORDER BY cpu,level,kind"),
	("cache-latency","SELECT * FROM cache_curve ORDER BY cpu,pattern,nodes"),
):
	with (DATA / (name+".csv")).open() as f:
		reader=csv.reader(f)
		cursor=db.execute(stmt)
		assert next(reader)==[x[0] for x in cursor.description]
		for exported,expected in zip(reader,cursor,strict=True):
			assert exported==[str(round(x,7)) if isinstance(x,float) else str(x) for x in expected]

basis={(k,i):s for k,i,s in db.execute("SELECT * FROM coverage")}
assert len(basis)==len(r.results)
for k,meta,values,outcomes in evidence.evidence():
	stored=db.execute("SELECT * FROM readbacks WHERE cpu=? ORDER BY case_id,mode,vl",(k,))
	assert values==[tuple(row) for row in stored]
	for i,c in enumerate(kernels.cases):
		status="no-v" if c.shape.sew and not vlens[k] else outcomes.get(i,"ok")
		assert status==r.results[i,k]["status"]
		if status=="ok":
			unlisted=c.ext.startswith("z") and c.ext not in meta["isa"].split("_")
			assert not unlisted or outcomes[i]=="ok"
			status="readback" if unlisted else "advertised"
		assert basis[k,i]==status

assert db.execute("SELECT count(*) FROM cache_runs").fetchone()[0]==len(CPUS)*2
cache_good=cache_rejected=0
for k in CPUS:
	samples=defaultdict(list)
	rejected=Counter()
	for b in ("a","b"):
		run,levels,records=cachedata.parse(k,b)
		meta=json.loads(run[2])
		assert tuple(db.execute("SELECT * FROM cache_runs WHERE cpu=? AND batch=?",(k,b)).fetchone())==run
		assert [tuple(t) for t in db.execute("SELECT * FROM cache_levels WHERE cpu=? ORDER BY rowid",(k,))]==levels
		got=db.execute("SELECT * FROM cache_samples WHERE cpu=? AND batch=? ORDER BY rowid",(k,b))
		for rec,stored in zip(records,got,strict=True):
			assert rec==tuple(stored)
			_,_,p,kind,n,stride,loads,cycles,ns,ok=rec
			assert loads==8192
			if not ok:
				rejected[kind,n]+=1
				cache_rejected+=1
				continue
			cache_good+=1
			samples[kind,n].append(((cycles-int(meta["base_cycles"]))/loads,(ns-int(meta["base_ns"]))/loads,b,p))
	assert Counter(kind for kind,_ in samples)=={"sequential":61,"random":61,"way":16,"offset":16}
	spacing=next(l[4]*l[5] for l in levels if l[1:3]==(1,"Data"))
	for point in db.execute("SELECT * FROM cache_curve WHERE cpu=?",(k,)):
		key=point["pattern"],point["nodes"]
		s=samples.pop(key)
		assert point["working_bytes"]==key[1]*64
		assert point["stride"]=={"way":spacing,"offset":spacing+64}.get(key[0],64)
		assert len(s)==point["n"] and rejected[key]==point["excluded"]
		for j,unit,prefix in ((0,"cycles",""),(1,"ns","ns_")):
			series=[v[j] for v in s]
			q=quantiles(series,n=10,method="inclusive")
			assert median(series)==point[unit] and q[0]==point[prefix+"p10"] and q[-1]==point[prefix+"p90"]
		for batch in ("a","b"):
			assert median(v[0] for v in s if v[2]==batch)==point["batch_"+batch]
			for p in (0,1):
				assert sum(v[2:]==(batch,p) for v in s)==max(15,(key[1]+8191)//8192)
	assert not samples
print(f"Verified {cache_good:,} cache samples and {cache_rejected:,} exclusions")
html = (DOCS / "table.html").read_text()
payload = json.loads(html.split('<script id="dataset" type="application/json">',1)[1].split("</script>",1)[0])
assert payload["labels"] == list(CPUS.values())
assert set(payload)=={"checked","rows","focus","groups","labels","processors","batches","init","setup","code","operands"}
home = json.JSONDecoder().raw_decode((DOCS / "index.html").read_text().split("const data=",1)[1])[0]
assert home["caches"]==cachedata.payload(db,CPUS)
assert home["shared"]["all"]==db.execute("SELECT count(*) FROM (SELECT id FROM results GROUP BY id HAVING min(status='ok'))").fetchone()[0]
assert home["shared"]["vector"]==db.execute("""SELECT count(*) FROM (SELECT id FROM results JOIN cores USING(cpu)
	WHERE sew>0 AND vlen>0 GROUP BY id HAVING min(status='ok'))""").fetchone()[0]
for k in CPUS:
	counts=Counter(reason for (cpu,i),reason in basis.items() if cpu==k)
	assert home["availability"][k]==counts
	assert payload["checked"][k]==sorted(i for (cpu,i),s in basis.items() if cpu==k and s=="readback")
assert home["configurations"]==len(r.specs) and home["samples"]==measured
assert home["cpus"]==payload["processors"] and home["metrics"]==len(payload["batches"])
assert home["rows"]==[payload["rows"][i] for i in payload["focus"]]
rvgc_ids=[s["id"] for s in r.specs if s["sew"]==0 and s["ext"] in ("gc","m","a","s","d","c")
	and s["family"]!="control" and s["unit"]=="inst" and all(r.results[s["id"],cpu]["status"]=="ok" for cpu in CPUS)]
rvgc_lat_ids=[i for i in rvgc_ids if r.specs[i]["path"]]
assert home["rvgc"]["tp_count"]==len(rvgc_ids) and home["rvgc"]["lat_count"]==len(rvgc_lat_ids)
for entry,cpu in zip(home["rvgc"]["cores"],CPUS,strict=True):
	assert entry["cpu"]==cpu
	assert isclose(entry["rate"],geometric_mean(1.0/r.results[i,cpu]["rt_cycles"] for i in rvgc_ids),abs_tol=5.1e-7)
	assert isclose(entry["tp"],geometric_mean(r.results[i,cpu]["rt_cycles"] for i in rvgc_ids),abs_tol=5.1e-7)
	assert isclose(entry["tp_ns"],geometric_mean(r.results[i,cpu]["rt_ns"] for i in rvgc_ids),abs_tol=5.1e-7)
	assert isclose(entry["lat"],geometric_mean(r.results[i,cpu]["lat_cycles"] for i in rvgc_lat_ids),abs_tol=5.1e-7)
	assert isclose(entry["ns"],geometric_mean(r.results[i,cpu]["lat_ns"] for i in rvgc_lat_ids),abs_tol=5.1e-7)
assert set(home["visuals"])=={"families","heatmap","lmul","chains"}
assert sum(f["tp_n"] for f in home["visuals"]["families"]["scalar"])==len(rvgc_ids)
assert len(home["visuals"]["chains"])==4 and len(home["visuals"]["lmul"])==4
assert home["total"]==sum(entry["status"]=="ok" for entry in r.results.values())
assert len(payload["batches"])==db.execute("SELECT count(*) FROM metrics WHERE status='ok'").fetchone()[0]
assert len(payload["code"])==sum(1+bool(c.lat) for c in kernels.cases)
for rec in db.execute("SELECT * FROM metrics WHERE status='ok'"):
	key=f'{rec["case_id"]}/{rec["cpu"]}/{rec["mode"]}'
	a,b,rejected=payload["batches"][key]
	assert rejected==rec["rejected"] and a[0]+b[0]==rec["n"]
	assert (str(rec["case_id"])+rec["mode"]) in payload["code"]
tree=ET.parse(DATA / "instructions.xml")
assert [node.get("cpu") for node in tree.findall("processor")]==list(CPUS)
for processor, node in zip(home["cpus"],tree.findall("processor"),strict=True):
	cpu=processor["cpu"]
	raw=json.loads((DATA / "raw/cores" / (cpu+".json")).read_text())
	for attr in ("mvendorid","marchid","mimpid","mmu","isa"):
		assert processor[attr]==raw[attr]
	assert processor["board_model"]==raw["board model"]
	assert processor["uarch"]==raw.get("uarch","")
	assert (processor["model_source"]=="Linux")==("model name" in raw)
	if "model name" in raw:
		assert processor["model_name"]==raw["model name"]
	else:
		assert processor["model_name"].endswith(processor["name"])
	for field,val in dict(db.execute("SELECT * FROM cores WHERE cpu=?",(cpu,)).fetchone()).items():
		assert processor["count" if field=="configurations" else field]==val
	assert node.attrib=={key:str(value) for key,value in processor.items()}
	assert processor["count"]==sum(row["status"]=="ok" for (i,k),row in r.results.items() if k==cpu)
	for run in db.execute("SELECT * FROM runs WHERE cpu=?",(cpu,)):
		meta=json.loads(run["metadata"])
		assert processor["governor"]==meta["scaling_governor"]
		assert processor["mimpid"]==meta["mimpid"] and processor["marchid"]==meta["marchid"]
measurements={(m["case_id"],m["cpu"],m["mode"]):m for m in db.execute("SELECT * FROM metrics WHERE status='ok'")}
definitions=set()
for insn in tree.iter("instruction"):
	i=int(insn.get("id"))
	assert i not in definitions and insn.get("mnemonic")==r.specs[i]["mnemonic"]
	definitions.add(i)
	assert [[op.get("op"),int(op.get("index")),op.get("value"),op.get("kind")] for op in insn.findall("operand")]==payload["operands"][i]
	for ex in insn.findall("assembly"):
		assert ex.text==r.specs[i][ex.get("mode")+"_asm"]
	assert [n.get("cpu") for n in insn.findall("architecture")]==list(CPUS)
	for arch in insn.findall("architecture"):
		k=arch.get("cpu")
		assert arch.get("status")==r.results[i,k]["status"]
		assert arch.get("basis")==basis[k,i]
		for m in arch.findall("measurement"):
			row=measurements.pop((i,k,m.get("mode")))
			for attr in ("cycles","ns","p10","p90","ns_p10","ns_p90","mad","batch_delta","n","rejected"):
				assert float(m.get(attr))==row[attr]
			assert m.get("flags","")==row["flags"]
			if m.get("mode")=="tp":
				assert float(m.get("per_cycle"))==r.results[i,k]["per_cycle"]
				assert float(m.get("per_ns"))==r.results[i,k]["per_ns"]
assert not measurements and definitions==set(range(len(r.specs)))
assert (DOCS / ".nojekyll").is_file()
assert (DOCS / "index.html").read_bytes()==(DOCS / "cache.html").read_bytes()
assert (DOCS / "CREDITS.txt").read_bytes()==(ROOT / "site/vendor/CREDITS").read_bytes()
assert not [p for p in (ROOT / "site/vendor").iterdir() if p.suffix in (".ttf",".woff",".woff2",".png",".gif",".eot",".otf")]
for page in ("index.html","cache.html","table.html"):
	file=DOCS/page
	content=file.read_text()
	assert '<html lang="en">' in content and not re.search(r'[\u3400-\u9fff]',content) and "†" not in content
	assert not re.search(r'data:(?:font/|image/(?:png|gif))',content),page
	assert not re.search(r'url\(["\x27]?(?:https?://|\.\.?/|images/|fonts/)',content)
	assert not re.search(r'<(?:script|link|img)\b[^>]*\b(?:src|href)="https?://',content)
	for href in re.findall(r'<a href="([^"]+)"',content.split("<script",1)[0]):
		if not href.startswith(("#","https://")):
			target=(file.parent/href.split("#")[0].split("?")[0]).resolve()
			assert target.is_relative_to(DOCS.resolve()) and target.is_file(),(page,href)
print(f'Verified {len(payload["batches"]):,} XML measurements and all configuration IDs')
assert len(payload["rows"]) == len(r.specs)
for cid, c in enumerate(payload["rows"]):
	series = c.pop("data")
	assert c == r.specs[cid]
	for k, values in zip(CPUS,series,strict=True):
		rec = r.results[cid,k]
		if rec["status"]!="ok":
			assert values == rec["status"]
			continue
		for v,key in zip(values,["lat_cycles","rt_cycles","lat_ns","rt_ns","lat_p10","lat_p90","rt_p10","rt_p90",
				"lat_delta","rt_delta","lat_n","rt_n","vl",
				"lat_ns_p10","lat_ns_p90","rt_ns_p10","rt_ns_p90"],strict=True):
			assert v==rec[key] or isclose(v,rec[key],abs_tol=5.1e-7)

ids = Counter()
for path in (REPORTS / "tables").glob("*.md"):
	for line in path.read_text().splitlines():
		if not re.match(r"^\| \d+ \|",line):
			continue
		items = [s.strip() for s in line.split("|")[1:-1]]
		cid = int(items[0])
		ids[cid] += 1
		assert items[1] == "`"+r.specs[cid]["mnemonic"]+"`"
		cpus = r.ORDER if path.stem in ("scalar","extra") else r.VCPUS
		assert items[5:] == [r.cell(r.results[cid,k]) for k in cpus]
assert ids == Counter(range(len(r.specs)))
assert (ROOT / "README.md").read_text().isascii(), "README.md must stay pure ASCII"
for path in [ROOT / "README.md", *DOCS.rglob("*.md")]:
	text=path.read_text()
	assert not re.search(r'[\u3400-\u9fff]',text) and "†" not in text,path
	for href in re.findall(r"\]\(([^)]+)\)",text):
		if not href.startswith(("https://","#")):
			target=(path.parent/href.split("#")[0].split("?")[0]).resolve()
			assert target.exists(), (path,href)
			if path.resolve().is_relative_to(DOCS.resolve()):
				assert target.is_relative_to(DOCS.resolve()), (path,href)
print(f"Verified {measured:,} accepted samples, {len(r.results):,} result cells and {len(ids):,} catalog rows")
