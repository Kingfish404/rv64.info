"""Load Linux cache topology and calibrated dependent-load samples."""
from collections import defaultdict
from hashlib import sha256
import csv
import gzip
import json
from pathlib import Path
from statistics import median, quantiles

SCRIPTS=Path(__file__).resolve().parent
DATA=SCRIPTS.parent/"docs/data"
BASELINE_CACHE="3ce215252fc78576c51b26725536ad379a3a6803a75a2a303f56b23c502d1f7d"

SCHEMA = """
CREATE TABLE cache_runs(
	cpu TEXT, batch TEXT, metadata TEXT, sha256 TEXT, PRIMARY KEY(cpu,batch)
);
CREATE TABLE cache_levels(
	cpu TEXT, level INTEGER, kind TEXT, size_bytes INTEGER,
	line_bytes INTEGER, sets INTEGER, ways INTEGER, shared_threads INTEGER, shared_cpu_list TEXT,
	PRIMARY KEY(cpu,level,kind)
);
CREATE TABLE cache_samples(
	cpu TEXT, batch TEXT, pass INTEGER, pattern TEXT, nodes INTEGER, stride INTEGER,
	loads INTEGER, cycles INTEGER, ns INTEGER, accepted INTEGER, FOREIGN KEY(cpu,batch) REFERENCES cache_runs(cpu,batch)
);
CREATE TABLE cache_curve(
	cpu TEXT, pattern TEXT, nodes INTEGER, stride INTEGER, working_bytes INTEGER,
	cycles REAL, p10 REAL, p90 REAL, ns REAL, ns_p10 REAL, ns_p90 REAL, batch_a REAL, batch_b REAL,
	n INTEGER, excluded INTEGER, PRIMARY KEY(cpu,pattern,nodes)
);
"""


def members(spec):
	for item in spec.split(","):
		n,_,m=item.partition("-")
		yield from range(int(n),int(m or n)+1)


def parse(cpu,batch):
	path=DATA/("raw/cache-"+batch)/(cpu+".tsv.gz")
	blob=path.read_bytes()
	lines=gzip.decompress(blob).decode().splitlines()
	assert lines[-1]=="END"
	meta=dict(line.split("\t")[1:] for line in lines if line.startswith("M\t"))
	assert meta["probe"] in {sha256((SCRIPTS/"cache.c").read_bytes()).hexdigest(), BASELINE_CACHE}
	levels=[]
	samples=[]
	for line in lines:
		row=line.split("\t")
		if row[0]=="C":
			_,level,kind,size,line_size,sets,ways,shared=row
			size=int(size[:-1])*{"K":1024,"M":1024*1024}[size[-1]]
			assert size == int(sets)*int(line_size)*int(ways) and int(line_size)==64
			cores=set(members(shared))
			assert int(meta["cpu"]) in cores
			levels.append((cpu,int(level),kind,size,int(line_size),int(sets),int(ways),len(cores),shared))
		elif row[0]=="P":
			samples.append((cpu,batch,int(row[1]),row[2],*map(int,row[3:])))
	assert any(r[1:3]==(1,"Data") for r in levels)
	return (cpu,batch,json.dumps(meta,sort_keys=True),sha256(blob).hexdigest()),levels,samples


def curve(metadata,samples):
	groups=defaultdict(list)
	excluded=defaultdict(int)
	for cpu,batch,p,kind,n,stride,loads,cycles,ns,accepted in samples:
		meta=metadata[batch]
		assert p in (0,1) and loads==8192 and accepted in (0,1)
		key=cpu,kind,n,stride
		if accepted:
			cy=(cycles-int(meta["base_cycles"]))/loads
			t=(ns-int(meta["base_ns"]))/loads
			assert cy>0 and t>0
			groups[key].append((cy,t,batch,p))
		else:
			excluded[key]+=1
	assert len(groups)==154
	for key,data in sorted(groups.items()):
		cpu,kind,n,stride=key
		cy,ns,batches,passes=zip(*data)
		for b in ("a","b"):
			for p in (0,1):
				assert sum(1 for r in data if r[2:]==(b,p))==max(15,(n+8191)//8192)
		a,b=(median(c for c,t,idx,_ in data if idx==b) for b in ("a","b"))
		record=[*key,n*64]
		for values in (cy,ns):
			q=quantiles(values,n=10,method="inclusive")
			record.extend([median(values),q[0],q[-1]])
		yield (*record,a,b,len(data),excluded[key])


def install(db,cpus):
	for cpu in cpus:
		metadata={}
		samples=[]
		levels=None
		for batch in ("a","b"):
			run,geometry,records=parse(cpu,batch)
			meta=json.loads(run[2])
			info=json.loads(db.execute("SELECT metadata FROM runs WHERE cpu=? AND batch=?",(cpu,batch)).fetchone()[0])
			for key in ("marchid","mimpid","cpu","scaling_governor","scaling_max_freq","counter"):
				assert meta[key]==info[key],(cpu,key)
			db.execute("INSERT INTO cache_runs VALUES(?,?,?,?)",run)
			assert levels is None or levels==geometry
			levels=geometry
			metadata[batch]=meta
			samples.extend(records)
		db.executemany("INSERT INTO cache_levels VALUES(?,?,?,?,?,?,?,?,?)",levels)
		db.executemany("INSERT INTO cache_samples VALUES(?,?,?,?,?,?,?,?,?,?)",samples)
		db.executemany("INSERT INTO cache_curve VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",curve(metadata,samples))


def export(db,name,sql):
	rows=db.execute(sql)
	with (DATA/(name+".csv")).open("w",newline="") as f:
		writer=csv.writer(f)
		writer.writerow([c[0] for c in rows.description])
		for row in rows:
			writer.writerow([round(v,7) if isinstance(v,float) else v for v in row])


def payload(db,cpus):
	data={}
	for cpu in cpus:
		levels=[dict(r) for r in db.execute("SELECT level,kind,size_bytes,line_bytes,sets,ways,shared_threads FROM cache_levels WHERE cpu=? ORDER BY level,kind",(cpu,))]
		patterns=defaultdict(list)
		for row in db.execute("SELECT * FROM cache_curve WHERE cpu=? ORDER BY pattern,nodes",(cpu,)):
			patterns[row["pattern"]].append([round(row[k],5) for k in ("nodes","cycles","p10","p90","ns","ns_p10","ns_p90","n","excluded","batch_a","batch_b")])
		data[cpu]=dict(levels=levels,**patterns)
	return data
