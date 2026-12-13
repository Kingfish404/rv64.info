"""Regenerate compact disassembly for the local detail pages with GNU binutils."""
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import tempfile

import kernels
from run import signature

SCRIPTS=Path(__file__).resolve().parent
ROOT=SCRIPTS.parent


def shape():
	return {"manifest":signature(),"generator":sha256((SCRIPTS/"kernels.py").read_bytes()).hexdigest()}


def loops(elf):
	text=subprocess.check_output(["riscv64-linux-gnu-objdump","-d","-M","no-aliases",elf],text=True)
	result={}
	for n,mode,block in re.findall(r"^[a-f0-9]+ <k(\d+)_(tp|lat)>:\n((?:.+\n)+)",text,re.M):
		stop,start=re.search(r"([0-9a-f]+):\s+fff50513\s+addi\s+a0,a0,-1\n\s+\w+:\s+\w+\s+bne\s+a0,zero,(\w+)",block).groups()
		lo,hi=int(start,16),int(stop,16)
		words=[]
		for a,w,op in re.findall(r"^\s*([a-f0-9]+):[ \t]+([0-9a-f]{4,8})[ \t]+(.+)$",block,re.M):
			if lo<=int(a,16)<hi:
				assert len(w) in (4,8)
				# Branch targets relative to the loop, without link-time text addresses.
				op=re.sub(r"([0-9a-f]+) <k\d+_\w+\+0x\w+>",lambda m:f"loop+{int(m[1],16)-lo:#x}",op)
				words.append(w+"  "+op.replace("\t"," "))
		assert sum(len(line.split()[0])//2 for line in words)==hi-lo,(n,mode)
		# Preserve one complete register-rotation period and its repeat count.
		width=next((i for i in range(1,len(words)+1) if len(words)%i==0 and words==words[:i]*(len(words)//i)),1)
		result[n+mode]=[len(words)//width,words[:width]]
	assert set(result)=={str(i)+mode for i,c in enumerate(kernels.cases) for mode in (["tp","lat"] if c.lat else ["tp"])}
	return result


def compile_loops():
	with tempfile.TemporaryDirectory() as tmp:
		subprocess.run(["sh",str(SCRIPTS/"build.sh"),tmp],check=True)
		return loops(Path(tmp)/"bench")


if __name__=="__main__":
	data=compile_loops()
	assert data==compile_loops()
	(ROOT/"site/loops.json").write_text(json.dumps(dict(shape(),loops=data),separators=(",",":"))+"\n")
	print("Verified",len(data),"reconstructed instruction sequences across two builds.")

