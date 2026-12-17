"""Rebuild SQLite and CSV from the two original batches. No host access required."""
from collections import Counter, defaultdict
import csv
import gzip
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from statistics import median, quantiles

import kernels
import cachedata
import coreinfo
import evidence
from run import BOARDS, expected_vl, signature

SCRIPTS = Path(__file__).resolve().parent
ROOT = SCRIPTS.parent
DATA = ROOT / "docs/data"
CPUS = {"x60": "X60", "x100": "X100", "c908": "C908", "c920": "C920v2", "p550": "P550", "cp100": "UR-CP100"}
TARGETS = {name: (core, arch) for cluster in BOARDS.values() for name, core, arch in cluster}
BASELINE_PROBE = "e38f0dd51bfda1df29a0dd350237b601b5518b92d426ef914fa3ee4256ba6559"
BASELINE_CORES = ("x60", "x100", "c908", "c920", "p550")
SCHEMA = """
PRAGMA foreign_keys=ON;
CREATE TABLE runs (
	run_id INTEGER PRIMARY KEY, cpu TEXT, batch TEXT, logical_cpu INTEGER, vlen INTEGER,
	marchid TEXT, counter TEXT, base_cycles INTEGER, base_ns INTEGER, load1 REAL,
	metadata TEXT, sha256 TEXT, UNIQUE(cpu,batch)
);
CREATE TABLE cases (
	id INTEGER PRIMARY KEY, family TEXT, mnemonic TEXT, ext TEXT, variant TEXT,
	sew INTEGER, lmul TEXT, avl INTEGER, policy TEXT, path TEXT, unit TEXT, unroll INTEGER,
	init TEXT, tp_asm TEXT, lat_asm TEXT
);
CREATE TABLE samples (
	run_id INTEGER REFERENCES runs, case_id INTEGER REFERENCES cases, mode TEXT,
	pass INTEGER, vl INTEGER, loops INTEGER, cycles INTEGER, ns INTEGER, accepted INTEGER
);
CREATE TABLE metrics (
	cpu TEXT, case_id INTEGER REFERENCES cases, mode TEXT, status TEXT, vl INTEGER,
	cycles REAL, ns REAL, p10 REAL, p90 REAL, mad REAL, batch_delta REAL, n INTEGER,
	rejected INTEGER, flags TEXT, ns_p10 REAL, ns_p90 REAL, PRIMARY KEY(cpu,case_id,mode)
) WITHOUT ROWID;
CREATE VIEW results AS
	SELECT t.cpu,c.id,c.family,c.mnemonic,c.ext,c.variant,c.sew,c.lmul,c.avl,c.policy,t.vl,
		c.unit,c.path,t.status,l.cycles AS lat_cycles,t.cycles AS rt_cycles,1.0/t.cycles AS per_cycle,
		l.ns AS lat_ns,t.ns AS rt_ns,1.0/t.ns AS per_ns,
		l.n AS lat_n,t.n AS rt_n,l.flags AS lat_flags,t.flags AS rt_flags,
		l.p10 AS lat_p10,l.p90 AS lat_p90,t.p10 AS rt_p10,t.p90 AS rt_p90,
		l.batch_delta AS lat_delta,t.batch_delta AS rt_delta,
		l.ns_p10 AS lat_ns_p10,l.ns_p90 AS lat_ns_p90,t.ns_p10 AS rt_ns_p10,t.ns_p90 AS rt_ns_p90
	FROM metrics t JOIN cases c ON t.case_id=c.id
	LEFT JOIN metrics l ON t.cpu=l.cpu AND t.case_id=l.case_id AND l.mode='lat'
	WHERE t.mode='tp';
CREATE VIEW normalized AS
	SELECT r.cpu,r.batch,s.case_id,s.mode,s.pass,s.vl,s.loops,s.accepted,
		(s.cycles-r.base_cycles)*1.0/(s.loops*c.unroll) AS cycles_per_unit,
		(s.ns-r.base_ns)*1.0/(s.loops*c.unroll) AS ns_per_unit
	FROM samples s JOIN cases c ON c.id=s.case_id JOIN runs r USING(run_id);
CREATE TABLE readbacks (
	cpu TEXT, case_id INTEGER REFERENCES cases, mode TEXT, vl INTEGER, actual TEXT, expected TEXT, status TEXT,
	PRIMARY KEY(cpu,case_id,mode,vl)
);
CREATE TABLE coverage (
	cpu TEXT, case_id INTEGER REFERENCES cases, basis TEXT, PRIMARY KEY(cpu,case_id)
);
CREATE VIEW availability AS
	SELECT results.cpu,id,mnemonic,ext,family,sew,unit,status,basis FROM results
	JOIN coverage ON results.cpu=coverage.cpu AND id=case_id;
"""


def example(c, arg):
	if not arg:
		return ""
	return " → ".join(kernels.expand(c, arg, i) for i in range(arg.count("|")+1))


def units(c):
	if c.unit.startswith("block"):
		return "inst", c.unroll * int(c.unit[5:])
	return c.unit, c.unroll


def catalog(db):
	for i, c in enumerate(kernels.cases):
		s = c.shape
		db.execute("INSERT INTO cases VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (
			i, c.family, c.name, c.ext, c.variant, s.sew, s.lmul, s.avl, s.policy, c.path, *units(c),
			c.init, example(c, c.tp), example(c, c.lat)))


def parse(db, cpu, batch, catalog_hash, samples, rejected):
	path = DATA / "raw" / batch / (cpu + ".tsv.gz")
	meta, skip, seen = {}, {}, Counter()
	rows = []
	with gzip.open(path, "rt") as f:
		for line in f:
			tag, *fields = line.rstrip("\n").split("\t")
			if tag == "M":
				key, value = fields
				meta[key] = value
			elif tag == "S":
				cid, mode, reason = fields
				skip[int(cid), mode] = reason
			elif tag == "R":
				cid, mode, *rest = fields
				key = (int(cid), mode)
				p, vl, n, cycles, ns, ok = map(int, rest)
				assert n > 0 and ok in (0,1) and p in (0,1)
				c = kernels.cases[key[0]]
				assert vl == expected_vl(c.shape, 8*int(meta["vlenb"])), (cpu, key, vl)
				dc = cycles - int(meta["base_cycles"])
				dt = ns - int(meta["base_ns"])
				# 2 = usable by the probe, but too short for the final estimator.
				accepted = 2 if ok and dc < 50000 else ok
				if accepted == 1:
					assert dt > 0
					count = n * units(c)[1]
					samples[key].append((batch, p, dc/count, dt/count, vl))
				else:
					rejected[key] += 1
				rows.append((*key, p, vl, n, cycles, ns, accepted))
				seen[key, p] += ok
			elif tag != "END":
				raise ValueError(line)
		assert tag == "END" and meta["manifest"] == catalog_hash
	assert (int(meta["cpu"]), meta["marchid"]) == TARGETS[cpu]
	assert meta["generator"] == sha256((SCRIPTS / "kernels.py").read_bytes()).hexdigest()
	assert meta["probe"] in {sha256((SCRIPTS / "probe.c").read_bytes()).hexdigest(), BASELINE_PROBE}
	assert int(meta["passes"]) == 2 and int(meta["samples"]) == 11
	for i,c in enumerate(kernels.cases):
		for mode in (["tp","lat"] if c.lat else ["tp"]):
			for p in range(2):
				assert seen[(i,mode),p] == (0 if (i,mode) in skip else 11), (path, i, mode, p)
	rowid = db.execute("INSERT INTO runs VALUES (NULL,?,?,?,?,?,?,?,?,?,?,?)", (
		cpu, batch, meta["cpu"], 8*int(meta["vlenb"]), meta["marchid"], meta["counter"],
		meta["base_cycles"], meta["base_ns"], meta["load1"], json.dumps(meta, sort_keys=True),
		sha256(path.read_bytes()).hexdigest())).lastrowid
	db.executemany("INSERT INTO samples VALUES (?,?,?,?,?,?,?,?,?)", ((rowid,*r) for r in rows))
	return skip


def best_pass(vec):
	passes = defaultdict(list)
	for batch, p, cy, ns, _ in vec:
		passes[batch, p].append((cy, ns))
	full = [items for items in passes.values() if len(items) >= 5] or list(passes.values())
	chosen = min(full, key=lambda items: (median(x[0] for x in items), median(x[1] for x in items)))
	return median(x[0] for x in chosen), median(x[1] for x in chosen)


def summarize(db, cpu, catalog_hash):
	samples, rejected = defaultdict(list), Counter()
	a, b = (parse(db,cpu,batch,catalog_hash,samples,rejected) for batch in ("a","b"))
	runs = [json.loads(row[0]) for row in db.execute("SELECT metadata FROM runs WHERE cpu=?", (cpu,))]
	for key in ("mimpid", "scaling_governor", "scaling_max_freq"):
		if runs[0][key] != runs[1][key]:
			raise ValueError(f"Different {key} values across batches for {cpu}")
	assert a == b and not (set(a) & samples.keys())
	for (cid,mode), status in a.items():
		db.execute("INSERT INTO metrics(cpu,case_id,mode,status,n,flags) VALUES(?,?,?,?,0,'')", (cpu,cid,mode,status))
	for (cid, mode), vec in samples.items():
		vals = [x[2] for x in vec]
		cy, ns = best_pass(vec)
		assert cy > 0 and ns > 0
		vl, = {x[4] for x in vec}
		p10, *_, p90 = quantiles(vals, n=10, method="inclusive")
		ns_q = quantiles([x[3] for x in vec], n=10, method="inclusive")
		mad = median(abs(v - cy) for v in vals)
		left, right = (median(x[2] for x in vec if x[0] == batch) for batch in ("a", "b"))
		delta = abs(left-right)/((left+right)/2)
		db.execute("INSERT INTO metrics VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
			(cpu,cid,mode,"ok",vl,cy,ns,p10,p90,mad,delta,len(vals),rejected[cid,mode],"",ns_q[0],ns_q[-1]))
	assert len(samples)+len(a) == sum(1+bool(c.lat) for c in kernels.cases)
	print(cpu, len(samples), "measured loops,", len(a), "skipped,", sum(rejected.values()), "excluded samples")


def coverage(db):
	digests={
		sha256(evidence.eligibility().encode()).hexdigest(),
		sha256(evidence.eligibility(BASELINE_CORES).encode()).hexdigest(),
	}
	for cpu,meta,values,outcome in evidence.evidence():
		db.executemany("INSERT INTO readbacks VALUES(?,?,?,?,?,?,?)", values)
		for (data,) in db.execute("SELECT metadata FROM runs WHERE cpu=?",(cpu,)):
			record=json.loads(data)
			assert record["eligibility"] in digests,(cpu,record["eligibility"])
			assert all(meta[k]==record[k] for k in ("cpu","isa","marchid","mimpid","vlenb"))
		states=dict(db.execute("SELECT id,status FROM results WHERE cpu=?",(cpu,)))
		for i,c in enumerate(kernels.cases):
			expected="no-v" if c.shape.sew and meta["vlenb"]=="0" else outcome.get(i,"ok")
			assert states[i]==expected,(cpu,i,states[i],expected)
			basis=expected
			if expected=="ok":
				unlisted=c.ext.startswith("z") and c.ext not in meta["isa"].split("_")
				assert not unlisted or outcome[i]=="ok"
				basis="readback" if unlisted else "advertised"
			db.execute("INSERT INTO coverage VALUES(?,?,?)",(cpu,i,basis))


def create():
	tmp = DATA / "instructions.tmp"
	if tmp.exists():
		raise FileExistsError("Previous incomplete instructions.tmp exists")
	db = sqlite3.connect(tmp)
	try:
		db.executescript(SCHEMA+cachedata.SCHEMA)
		catalog(db)
		h = signature()
		for cpu in CPUS:
			summarize(db, cpu, h)
		coverage(db)
		coreinfo.install(db,CPUS)
		cachedata.install(db,CPUS)
		db.execute("CREATE INDEX sample_key ON samples(case_id,run_id,mode)")
		assert db.execute("SELECT count(*) FROM results").fetchone()[0] == len(kernels.cases)*len(CPUS)
		assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
		db.commit()
		cachedata.export(db,"cache-levels","SELECT * FROM cache_levels ORDER BY cpu,level,kind")
		cachedata.export(db,"cache-latency","SELECT * FROM cache_curve ORDER BY cpu,pattern,nodes")
		cachedata.export(db,"coverage","SELECT * FROM availability ORDER BY cpu,id")
		cachedata.export(db,"cores","SELECT * FROM cores ORDER BY rowid")
		with (DATA / "results.csv").open("w", newline="") as f:
			writer = csv.writer(f)
			rows = db.execute("SELECT * FROM results ORDER BY id,cpu")
			writer.writerow([x[0] for x in rows.description])
			for row in rows:
				writer.writerow([round(v,7) if isinstance(v,float) else v for v in row])
	except BaseException:
		db.close()
		tmp.unlink(missing_ok=True)
		raise
	db.close()
	tmp.replace(DATA / "instructions.sqlite")


if __name__ == "__main__":
	create()
