"""Read back optional instructions and match active output bytes against the X100."""
from pathlib import Path
import gzip
from collections import defaultdict
from hashlib import sha256
import sys

import kernels
import run

SCRIPTS=Path(__file__).resolve().parent
DATA=SCRIPTS.parent/"docs/data"

SKIP={"gc","a","m","c","s","d","v","zba","zbb"}
# Include oppositely signed inputs, integer bit patterns, and a zero condition.
INPUTS={
	"int":[(0x536371d1536371d1,0x3a701df1ba1909c1),(0x0811024202809000,0),(0xdc9251a4775c3df0,0x17)],
	"fp16":[(0x3e00,0x3800),(0xb900,0x4100),(0x4300,0xb800)],
	"fp32":[(0x3fc00000,0x3f000000),(0xbf200000,0x40200000),(0x40600000,0xbf000000)],
	"fp64":[(0x3ff8000000000000,0x3fe0000000000000),(0xbfe4000000000000,0x4004000000000000),(0x400c000000000000,0xbfe0000000000000)],
}


def checks():
	for i,c in enumerate(kernels.cases):
		if c.ext in SKIP:
			continue
		for mode in (("tp","lat") if c.lat else ("tp",)):
			yield i,mode,c


def output(c,dest):
	if dest.startswith("f"):
		return ["fsd "+dest+",0(a1)"],8,0
	if not dest.startswith("v"):
		return ["sd "+dest+",0(a1)"],8,0
	width=c.shape.sew
	if c.name.startswith("vmf"):
		return ["vsm.v "+dest+",(a1)"],0,1
	if c.name.startswith(("vfw","vwsll")):
		width*=2
	store=f"vse{width}.v {dest},(a1)"
	if c.family=="v-reduce" or c.name=="vfmv.s.f":
		return [f"vsetivli zero,1,e{width},m1,ta,ma",store],width//8,0
	return [store],0,width


def generate(out):
	asm=[".text",".option arch,+v,+zbc,+zbs,+zicond,+zfh,+zfa,+zvfh,+zvbb,+zvbc,+zvkned,+zvknhb,+zvksed,+zvksh,+zvkg",".option norvc"]
	header,items=[],[]
	for i,mode,c in checks():
		fn=f"test_{i}_{mode}"
		header.append(f"extern operation {fn};")
		lines=kernels.kernel(c,mode=="lat")
		start=lines.index("1:")+1
		op=lines[start]
		setup=lines[2:start-2]
		if c.shape.avl<0:
			assert setup[-1]==c.shape.setup()
			setup[-1]="ld a6,16(a0);vsetvli a6,a6,"+c.shape.vtype
		read,fixed,bits=output(c,op.split()[1].split(",")[0])
		asm.extend([f".global {fn}",fn+":","\tld a2,0(a0)","\tld a3,8(a0)"])
		asm.extend("\t"+line for line in [*setup,op,*read,"ret"])
		lengths=[run.expected_vl(c.shape,n) for n in (128,256)]
		counts=[fixed or (vl*bits+7)//8 for vl in lengths]
		assert max(counts)<=256
		items.append(f'\t{{{fn}, {i}, "{mode}", {list(INPUTS).index(c.init)}, {lengths}, {counts}}},'.replace("[","{").replace("]","}"))
	header.append("static const unsigned long inputs[][3][2] = {")
	for pairs in INPUTS.values():
		header.append("\t{"+",".join(f"{{{x:#x}UL,{y:#x}UL}}" for x,y in pairs)+"},")
	header.extend(["};","static const struct check checks[] = {",*items,"};"])
	asm.append('.section .note.GNU-stack,"",@progbits')
	(out/"values.S").write_text("\n".join(asm)+"\n")
	(out/"values.h").write_text("\n".join(header)+"\n")


def read_checks(label, cpu, arch):
	path=DATA/"raw/values"/(label+".tsv.gz")
	lines=gzip.decompress(path.read_bytes()).decode().splitlines()
	meta=dict(line.split("\t")[1:] for line in lines if line.startswith("M\t"))
	assert lines[-1]=="END" and meta["marchid"]==arch and meta["cpu"]==str(cpu)
	assert meta["manifest"]==run.signature() and meta["probe"]==sha256((SCRIPTS/"values.c").read_bytes()).hexdigest()
	assert meta["generator"]==sha256((SCRIPTS/"kernels.py").read_bytes()).hexdigest()
	vlen=int(meta["vlenb"])*8
	data={}
	for line in lines:
		if line.startswith("V\t"):
			_,k,mode,vl,value=line.split("\t")
			key=int(k),mode,int(vl)
			assert key not in data
			data[key]=value
	lengths=(128,256) if label=="x100" else (vlen,)
	assert set(data)=={(i,m,run.expected_vl(c.shape,n)) for i,m,c in checks() for n in lengths if n or not c.shape.sew}
	for (i,mode,vl),value in data.items():
		c=kernels.cases[i]
		if value=="SIGILL":
			continue
		dest=kernels.expand(c,c.lat if mode=="lat" else c.tp,0).split()[1].split(",")[0]
		_,fixed,bits=output(c,dest)
		assert len(bytes.fromhex(value))==3*(fixed or (vl*bits+7)//8)
	return meta,data


def evidence(cores=None):
	raw={k:read_checks(k,cpu,arch) for board in run.BOARDS.values() for k,cpu,arch in board
		if cores is None or k in cores}
	refmeta,ref=raw["x100"]
	assert "SIGILL" not in ref.values()
	for k,(meta,data) in raw.items():
		for key in ("manifest","probe","generator"):
			assert meta[key]==refmeta[key],(k,key)
		flags=defaultdict(set)
		values=[]
		for (i,m,vl),actual in sorted(data.items()):
			expected=ref[i,m,vl]
			reason="SIGILL" if actual=="SIGILL" else "ok" if actual==expected else "value-mismatch"
			flags[i].add(reason)
			values.append((k,i,m,vl,actual,expected,reason))
		outcome={}
		for i,states in flags.items():
			outcome[i]="value-mismatch" if "value-mismatch" in states else "SIGILL" if "SIGILL" in states else "ok"
		yield k,meta,values,outcome


def eligibility(cores=None):
	rows=[]
	count=len(kernels.cases)
	for k,meta,_,outcome in evidence(cores):
		path=DATA/"raw/values"/(k+".tsv.gz")
		rows.append(f'/* {sha256(path.read_bytes()).hexdigest()} */')
		flags={"ok":1,"SIGILL":2,"value-mismatch":3}
		values=",".join(f"[{i}]={flags[state]}" for i,state in outcome.items())
		rows.append(f'{{"{k}",{meta["marchid"]}UL,{meta["mimpid"]}UL,{{{values}}}}},')
	return "\n".join([f"static const struct eligibility {{ const char *tag; unsigned long arch,impl; unsigned char verdict[{count}]; }} permits[] = {{",*rows,"};",""])


if __name__=="__main__":
	out=Path(sys.argv[2])
	if sys.argv[1]=="values":
		generate(out)
	else:
		(out/"eligibility.h").write_text(eligibility())
