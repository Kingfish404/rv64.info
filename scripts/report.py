"""One database feeds the complete Markdown comparisons and the offline viewer."""
from collections import defaultdict
from pathlib import Path
import sqlite3
from statistics import median

from results import CPUS
import cachedata

GROUPS = {
	"int": "Integer and bit manipulation", "fp": "Scalar floating point", "compressed": "Compressed instructions",
	"branch": "Branches and jumps", "memory": "Hot loads and stores", "atomic": "Uncontended atomics",
	"order": "Fences and CSRs", "v-int": "Vector integer", "v-fixed": "Vector fixed point",
	"v-fp": "Vector floating point", "v-mac": "Integer multiply-add", "v-permute": "Moves and permutations", "v-mask": "Masks, compares and carry",
	"v-width": "Widening and narrowing", "v-memory": "Vector memory", "v-reduce": "Reductions", "v-crypto": "Vector cryptography",
	"v-bit": "Vector bit manipulation", "v-transfer": "Register transfers", "v-config": "Vector configuration",
	"v-streams": "Independent chains", "v-policy": "Tail and mask policies", "control": "Control loops",
}
PAGES = {
	"scalar": "Scalar and system instructions",
	**{f"e{w}": f"RVV · e{w} · 128 bits" for w in (8,16,32,64)},
	"config": "Vector configuration, masking and independent chains",
	"length": "64 bits and VLMAX",
	"extra": "Extensions and controls",
}
SCRIPTS = Path(__file__).resolve().parent
ROOT = SCRIPTS.parent
DOCS = ROOT / "docs"
DATA = DOCS / "data"
REPORTS = DOCS / "reports"
SITE = ROOT / "site"
ORDER = list(CPUS)
db = sqlite3.connect(f"file:{DATA / 'instructions.sqlite'}?mode=ro", uri=True)
db.row_factory = sqlite3.Row
VCPUS = [r[0] for r in db.execute("SELECT cpu FROM cores WHERE vlen>0 ORDER BY rowid")]
specs = [dict(c) for c in db.execute("SELECT * FROM cases ORDER BY id")]
results = {(r["id"],r["cpu"]):dict(r) for r in db.execute("SELECT * FROM results")}
index = {(c["mnemonic"],c["sew"],c["lmul"],c["avl"],c["policy"],c["variant"]):c["id"] for c in specs}


def case(name, w=32, variant="", m="m1", avl=None, policy="tu,mu"):
	if not w:
		return index[name,0,"",0,"",variant]
	return index[name,w,m,128//w if avl is None else avl,policy,variant]


def page(c):
	if c["family"] in ("v-crypto","control"):
		return "extra"
	if c["family"] in ("v-config","v-policy","v-streams"):
		return "config"
	if not c["sew"]:
		return "scalar"
	return f'e{c["sew"]}' if c["avl"]*c["sew"]==128 else "length"


def link(key, prefix="docs/reports/"):
	return f"[{PAGES[key]}]({prefix}tables/{key}.md)"


def table(columns, rows, labels=1):
	return "\n".join(["| " + " | ".join(map(str,row)) + " |"
		for row in [columns, ["---"]*labels+["---:"]*(len(columns)-labels), *rows]])


def num(v):
	return f"{v:.2f}" if v is not None else "·"


def cell(r):
	if r["status"] != "ok":
		return "—"
	return num(r["lat_cycles"]) + " / " + num(r["rt_cycles"])


def summary(jobs, cpus=VCPUS):
	return table(["Instruction \\ Core",*[f"{CPUS[k]} (Lat/TP cy)" for k in cpus]],
		[[label,*[cell(results[cid,k]) for k in cpus]] for label,cid in jobs])


def detail():
	(REPORTS / "tables").mkdir(parents=True, exist_ok=True)
	by_page = defaultdict(lambda: defaultdict(list))
	for c in specs:
		by_page[page(c)][c["family"]].append(c)
	for key, title in PAGES.items():
		cpus = ORDER if key in ("scalar", "extra") else VCPUS
		top = [f"# {title}", "[Overview](../overview.md) · [Table](../../table.html) · [Method](../method.md)",
			"Each cell shows **Lat / TP** in cycles per dependent step and cycles per operation. · marks a throughput-only test and — an unavailable configuration. A pair counts as one operation. The chain tests count individual additions. ID matches `cases.id` in SQLite."]
		if key == "length":
			top.append("The maximum length depends on VLEN. X60 and X100 have 256-bit registers. C908 and C920v2 have 128-bit registers. Use the returned VL to calculate elements per cycle.")
		if key.startswith("e") and key != "extra":
			top.append(f"These tests use m1, VL={128//int(key[1:])} and tu,mu. Whole-register moves, loads and stores operate on the physical VLEN.")
		if key == "config":
			top.append("`same` repeats a setting. `rd` writes VL back to a register. `alt-e8` alternates with e8 at VL=16 and `alt-vl` alternates with half the length. `mask55` enables even elements. `mask-all` and `mask-none` enable all and zero elements respectively.")
		for family, group in by_page[key].items():
			top.append("## " + GROUPS[family])
			matrix = []
			for c in sorted(group,key=lambda c:(c["mnemonic"],c["sew"],c["lmul"],c["avl"],c["policy"],c["variant"])):
				s = ""
				if c["sew"] and key in ("length","config","extra"):
					vl = c["avl"] if c["avl"]>0 else "max"
					s = f'e{c["sew"]} {c["lmul"]} VL={vl} {c["policy"]} '
				matrix.append([c["id"],f'`{c["mnemonic"]}`',c["ext"],s+c["variant"],c["path"] or "·",
					*[cell(results[c["id"],k]) for k in cpus]])
			top.append(table(["ID","Instruction","Extension","Settings","Dependency",*[f"{CPUS[k]} (Lat/TP cy)" for k in cpus]],matrix,5))
		(REPORTS / "tables" / f"{key}.md").write_text("\n\n".join(top)+"\n")


def quality():
	rows = []
	for k in ORDER:
		d = list(db.execute("SELECT * FROM metrics WHERE cpu=? AND status='ok'",(k,)))
		rows.append([CPUS[k],len(d),sum(r["n"] for r in d),sum(r["rejected"] for r in d),sum(r["batch_delta"] > .05 for r in d)])
	issues = []
	for r in db.execute("""SELECT * FROM metrics JOIN cases ON case_id=id
		WHERE status='ok' AND batch_delta > 0.05 ORDER BY batch_delta DESC"""):
		issues.append([CPUS[r["cpu"]],r["id"],f'`{r["mnemonic"]}`',r["mode"],r["n"],num(r["p10"]),
			num(r["cycles"]),num(r["p90"]),f'{r["batch_delta"]:.1%}'])
	parts = ["# Sample quality", "[Overview](overview.md) · [Table](../table.html) · [Method](method.md)",
		"Each loop targets 44 accepted samples across two independent batches of two passes each. Published timings report the median of the cleanest pass (requiring at least five accepted samples when available) to suppress transient scheduling or store-buffer stalls, while P10, P90 and batch medians preserve the full pooled distribution.",
		table(["Core","Loops","Accepted","Excluded","Batch gap > 5%"],rows)]
	parts.extend(["## Unroll factors of 96 and 192",
		"Each cell compares cycles per operation at 96 / 192 operations per iteration. Both include the amortized loop branch."])
	rows = []
	for c in specs:
		if c["variant"]!="unroll192":
			continue
		cid = case(c["mnemonic"],c["sew"])
		rows.append([c["mnemonic"],*[" / ".join(num(results[i,k]["rt_cycles"]) for i in (cid,c["id"])) for k in ORDER]])
	parts.extend([table(["Instruction \\ Core",*[f"{name} (96/192 cy)" for name in CPUS.values()]],rows), "## Batch gaps above 5%",
		"Percentiles are in cycles per instruction or pair. Published reports the cleanest-pass median; the `metrics` table contains every timing distribution.",
		table(["Core","ID","Instruction","Mode","Accepted","P10 (cy)","Published (cy)","P90 (cy)","Batch gap"],issues,4)])
	(REPORTS / "quality.md").write_text("\n\n".join(parts)+"\n")


def render_overview(web_prefix, data_prefix, report_prefix):
	parts = ["# RISC-V instruction latency and throughput",
		f"**[Homepage]({web_prefix}index.html)** · [Table]({web_prefix}table.html) · [RVV]({web_prefix}table.html?scope=v&architectures=x60,x100,c908,c920) · [Compare]({web_prefix}index.html#compare) · [Cores]({web_prefix}index.html#cpu) · [Caches]({web_prefix}cache.html) · [Cache data]({report_prefix}caches.md) · [XML]({data_prefix}instructions.xml) · [SQLite]({data_prefix}instructions.sqlite) · [CSV]({data_prefix}results.csv) · [Sample quality]({report_prefix}quality.md) · [Method]({report_prefix}method.md) · [GitHub](https://github.com/Kingfish404/rv64.info)",
		"Compare six cores on five boards. Use **Common to selected cores** to show only the configurations they share.",
		"## Coverage"]
	q = db.execute("""SELECT count(*),sum(sew>0),count(lat_cycles) FROM results WHERE status='ok'""").fetchone()
	n = db.execute("SELECT sum(n) FROM metrics").fetchone()[0]
	names, vnames = db.execute("""SELECT count(distinct mnemonic),count(distinct CASE WHEN sew>0 THEN mnemonic END)
		FROM cases WHERE unit='inst'""").fetchone()
	parts.append(f"The catalog contains **{names} instruction mnemonics**, including **{vnames} vector mnemonics**. The {len(specs):,} configurations cover operand paths, masks, VL, LMUL, pairs and control loops. "
		f"Across all cores there are {q[0]:,} measured configurations, including {q[1]:,} vector results and {q[2]:,} dependency chains, based on {n:,} accepted samples.")
	rows = []
	for k in ORDER:
		info = db.execute("SELECT * FROM cores WHERE cpu=?",(k,)).fetchone()
		rr = [r for (_,cpu),r in results.items() if cpu==k and r["status"]=="ok"]
		freq = median(r["rt_cycles"]/r["rt_ns"] for r in rr)
		vec = sum(int(r["sew"]>0) for r in rr)
		rows.append([info["board"],CPUS[k],info["vlen"] or "—",info["max_mhz"],info["governor"],info["configurations"],
			f"{freq:.2f}",len(rr)-vec,vec,sum(r["lat_cycles"] is not None for r in rr)])
	parts.append(table(["Board","Core","VLEN (bits)","Freq (MHz)","Governor","Configurations","Cycles/ns","Scalar","Vector","With latency"],rows,2))
	parts.append("**Freq (MHz)** is the Linux CPUFreq ceiling or fixed device-tree clock. **Governor** identifies the Linux frequency scaling policy during measurement. **Configurations** counts distinct cases with valid results on that core. Each case counts once across latency and throughput tests.")
	parts.append("### Measured cores")
	rows=[]
	for info in db.execute("SELECT * FROM cores ORDER BY rowid"):
		model=info["model_name"]+(" \\*" if info["model_source"]!="Linux" else "")
		rows.append([CPUS[info["cpu"]],model,info["mmu"],"`"+info["isa"].split("_")[0]+"`",info["mvendorid"],info["marchid"],info["mimpid"],info["max_mhz"]])
	parts.append(table(["Core","Model name","MMU","ISA prefix","mvendorid","marchid","mimpid","Freq (MHz)"],rows,7))
	parts.append(f"An asterisk marks names identified by vendor and architecture ID. Expand the ISA strings in the [core table]({web_prefix}index.html#cpu) or download [cores.csv]({data_prefix}cores.csv) for the full extension lists, board models and frequency limits.")
	parts.append("A210 cores are identified by [marchid](https://cgit.freebsd.org/src/commit/?id=c0ca5378047b429d4db72de6470e555bf936ad03). The K3 measurements use the X100 cluster. P550 and UR-CP100 contribute scalar results. Cycles/ns is the median ratio of throughput cycles to elapsed nanoseconds across configurations.")
	parts.append("### Availability by core")
	rows = []
	for k in ORDER:
		counts=dict(db.execute("SELECT basis,count(*) FROM coverage WHERE cpu=? GROUP BY basis",(k,)))
		rows.append([CPUS[k],*[counts.get(s,0) for s in ("advertised","readback","no-v","SIGILL","value-mismatch")]])
	parts.append(table(["Core \\ Status","Advertised","Verified additions","No V","Illegal instruction","Output mismatch"],rows))
	parts.append(f"The measured total combines advertised configurations and those verified by comparing output bytes. P550 and UR-CP100 have scalar coverage. The [coverage CSV]({data_prefix}coverage.csv) gives the outcome of each configuration. See the [method]({report_prefix}method.md) for the input checks.")
	parts.append("**Complete tables** · " + " · ".join(link(key, report_prefix) for key in PAGES))
	parts.extend(["## Fixed-width operations",
		"Each cell shows **Lat / TP** in cycles. Lat measures one dependent step. TP measures one operation in a continuous stream. Lower values are faster. The reciprocal of TP is operations per cycle. A dot marks a throughput-only test and a dash marks an unavailable measurement.",
		"### RVV · e32, m1, VL=4, tu,mu",
		"The first two rows compare unmasked `vadd.vv` with the same instruction on even elements."])
	jobs = [(f"`{op}`",case(op)) for op in (
		"vadd.vv vmul.vv vmacc.vv vfadd.vv vfmacc.vv vdiv.vv vfdiv.vv vfsqrt.v vmseq.vv vredsum.vs "
		"vfredusum.vs vfredosum.vs vrgather.vv vslideup.vi vcompress.vm vle32.v vse32.v vlseg2e32.v vsseg2e32.v").split()]
	jobs.insert(1,("`vadd.vv` · mask 0x55",case("vadd.vv",variant="mask55")))
	parts.append(summary(jobs))
	parts.append("### Timing and throughput of vadd.vv")
	rows = []
	for k in VCPUS:
		r = results[case("vadd.vv"),k]
		rows.append([CPUS[k],f'{r["lat_ns"]:.3f}',f'{r["rt_ns"]:.3f}',
			f'{r["per_cycle"]:.3f}',f'{4*r["per_cycle"]:.2f}',f'{4*r["per_ns"]:.2f}'])
	parts.append(table(["Core","Lat (ns)","TP (ns)","Instructions/cycle","Elements/cycle","Billion elements/s"],rows))
	parts.append("### Vector settings and independent chains")
	config = [("`"+op+"`"+note,case(op,variant=var)) for op,var,note in (
		("vsetivli","same"," · same"),("vsetivli","alt-vl"," · VL 2↔4"),("vsetivli","alt-e8"," · e8↔e32"),
		("vsetvli","same",""),("vsetvl","same",""),("vsetivli+vadd.vv","same"," · per pair"),
		("vsetivli+vadd.vv","alt-e8"," · e8↔e32 per pair"),("vle32.v+vadd.vv",""," · per pair"))]
	config.extend((f"`vadd.vv` · {i} chain"+("s" if i>1 else ""),case("vadd.vv",variant=f"{i}-chains")) for i in (1,2,4,8))
	parts += [summary(config),"Configuration instructions share vector state. Pair rows report the measured cost of the full sequence. Each chain test executes 96 additions per iteration and reports cycles per addition."]
	parts.append("### Scalar instructions and atomics")
	ops = [("add",""),("sh2add",""),("andn",""),("czero.eqz",""),("mul",""),("div",""),("div","4-inputs"),
		("ld",""),("sd",""),("fadd.s",""),("fmadd.s",""),("fmadd.s","rs1"),("fdiv.s",""),
		("beq","taken"),("beq","fallthrough"),("amoadd.d","8-lines"),("amoadd.d.aqrl","8-lines"),("fence","rw,rw"),("fence.i","")]
	parts.append(summary([(f"`{op}` {v}",case(op,0,v)) for op,v in ops],ORDER))
	parts.append("The default `div` stream repeats one input pair. `4-inputs` rotates four dividends of different magnitudes. The dependency chain feeds each quotient into the next divisor.")
	parts += ["## Elements per cycle at VLMAX",
		"All rows use e32, ta,ma and VL=VLMAX. Each cell shows **actual VL / elements per cycle**. Higher rates are faster. A multiply-add counts once per element."]
	rows = []
	for op in ("vadd.vv","vfmacc.vv","vrgather.vv","vle32.v"):
		for lm in ("mf2","m1","m2","m4","m8"):
			cid = case(op,m=lm,avl=-1,policy="ta,ma")
			row = [f"`{op}`",lm]
			for k in VCPUS:
				r = results[cid,k]
				row.append(f'{r["vl"]} / {r["vl"]*r["per_cycle"]:.2f}')
			rows.append(row)
	parts.append(table(["Instruction","LMUL",*[f"{CPUS[k]} (VL / el/cy)" for k in VCPUS]],rows,2))
	if {r[0] for r in db.execute("SELECT sha256 FROM runs UNION SELECT sha256 FROM cache_runs")} == set((SCRIPTS / "baseline.sha256").read_text().split()):
		highlights = (SITE / "findings.md").read_text().strip().replace("](../", f"]({web_prefix}")
		parts.extend(["## Highlights", highlights])
	return "\n\n".join(parts) + "\n"


def overview():
	(REPORTS / "overview.md").write_text(render_overview("../", "../data/", ""))


def caches():
	data=cachedata.payload(db,CPUS)
	parts=["# Caches","[Interactive curves](../cache.html) · [Geometry](../data/cache-levels.csv) · [Latency](../data/cache-latency.csv) · [Method](method.md) · [Overview](overview.md)",
		"Each point measures dependent loads in a private buffer. The median pools accepted samples from two independent allocations. Each allocation uses two passes. L1D and L1I are the data and instruction caches. Linux reports cache geometry per core.",
		"## Random access by working set",
		"Each cell shows **cycles / ns per load**. Larger footprints include address translation and memory traffic."]
	def size(n):
		if n>=1048576:
			return f"{n/1048576:g} MiB"
		return f"{n/1024:g} KiB"
	rows=[]
	for i,r in enumerate(data["x60"]["random"]):
		row=[size(r[0]*64)]
		for k in ORDER:
			a=data[k]["random"][i]
			row.append(f"{a[1]:.2f} / {a[4]:.3f}")
		rows.append(row)
	parts.append(table(["Working set \\ Core",*[f"{name} (cy / ns)" for name in CPUS.values()]],rows))
	for k,p in data.items():
		parts.append("## "+CPUS[k])
		rows=[]
		for level in p["levels"]:
			rows.append(["L"+str(level["level"])+" "+level["kind"],size(level["size_bytes"]),level["line_bytes"],
				level["sets"],level["ways"],size(level["sets"]*level["line_bytes"]),level["shared_threads"]])
		parts.append(table(["Level","Size","Line (B)","Sets","Ways","Way size","Threads"],rows))
		parts.append("Median cycles per load in rings with one cache way of address spacing, and with one additional cache line of spacing.")
		parts.append(table(["Ring lines","Way size (cy/load)","+1 line (cy/load)"],[[a[0],num(a[1]),num(b[1])] for a,b in zip(p["way"],p["offset"],strict=True)]))
	(REPORTS / "caches.md").write_text("\n\n".join(parts)+"\n")


def dashboard():
	focus = [case(op) for op in ("vadd.vv","vmul.vv","vmacc.vv","vfadd.vv","vfmacc.vv","vdiv.vv",
		"vfdiv.vv","vrgather.vv","vredsum.vs","vfredusum.vs","vfredosum.vs","vle32.v","vse32.v")]
	focus[1:1] = [case("vadd.vv",variant="mask55")]
	focus += [case(op,variant="same") for op in ("vsetivli","vsetvli","vsetvl","vsetivli+vadd.vv")]
	focus = [case(op,0) for op in ("add","mul","ld","fadd.s","fmadd.s")] + focus
	import website
	website.render(db,specs,GROUPS,results,focus)


if __name__ == "__main__":
	detail()
	quality()
	caches()
	overview()
	dashboard()
