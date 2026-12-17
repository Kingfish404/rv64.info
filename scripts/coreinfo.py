"""Collect Linux processor records and match them to both timing batches."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
import subprocess
import sys

from run import BOARDS

DATA = Path(__file__).resolve().parent.parent / "docs/data"

NAMES = {"k1":"K1", "k3":"K3", "a210":"A210", "eswin":"EIC7700", "titan":"Titan"}
MODELS = {
	("0x5b7","0x8000000009140d00"):"XuanTie C908",
	("0x5b7","0x80000000090c0d00"):"XuanTie C920v2",
	("0x489","0x8000000000000008"):"SiFive P550",
	("0x70a","0x8000000000413031"):"UltraRISC UR-CP100",
}
FIELDS = {"processor","model name","mmu","isa","mvendorid","marchid","mimpid","uarch","hart isa"}
REMOTE = r"""
set -eu
awk -F: '$1 ~ /^processor[[:space:]]*$/ { keep=($2+0==N) }
	keep && $1 ~ /^(processor|model name|mmu|isa|mvendorid|marchid|mimpid|uarch|hart isa)[[:space:]]*$/ { print }' N=LOGICAL /proc/cpuinfo
if test -r /proc/device-tree/model; then
	printf 'board model: '
	tr '\000' '\n' < /proc/device-tree/model
	printf '\n'
fi
"""


def capture(target):
	board,host=target.split("=",1)
	assert re.fullmatch(r"[\w@][\w@.-]*",host)
	for key,cpu,arch in BOARDS[board]:
		script=REMOTE.replace("LOGICAL",str(cpu))
		out=subprocess.check_output(["ssh","-o","BatchMode=yes","-o","ConnectTimeout=12","--",host,script],text=True,timeout=45)
		props={}
		for line in out.splitlines():
			if not line.strip():
				continue
			k,v=map(str.strip,line.split(":",1))
			assert k in FIELDS|{"board model"} and k not in props
			props[k]=v
		assert props["marchid"]==arch and props["processor"]==str(cpu)
		print(key,props.get("model name",""),props["mmu"],props["mvendorid"],props.get("board model",""))
		tmp=DATA/"raw/cores"/(key+".part")
		tmp.write_text(json.dumps(props,sort_keys=True,indent="\t")+"\n")
		tmp.replace(tmp.with_suffix(".json"))


def install(db,cpus):
	db.execute("""CREATE TABLE cores (
		cpu TEXT PRIMARY KEY, board TEXT, model_name TEXT, model_source TEXT, board_model TEXT,
		mmu TEXT, isa TEXT, mvendorid TEXT, marchid TEXT, mimpid TEXT, uarch TEXT, kernel TEXT,
		max_mhz INTEGER, vlen INTEGER, governor TEXT, configurations INTEGER
	)""")
	targets={cpu:(board,n,arch) for board,cluster in BOARDS.items() for cpu,n,arch in cluster}
	for cpu in cpus:
		board,n,arch=targets[cpu]
		attrs=json.loads((DATA/"raw/cores"/(cpu+".json")).read_text())
		assert int(attrs["processor"])==n and attrs["marchid"]==arch
		assert attrs.get("hart isa",attrs["isa"])==attrs["isa"]
		runs=db.execute("SELECT metadata FROM runs WHERE cpu=? ORDER BY batch",(cpu,)).fetchall()
		a,b=[json.loads(r[0]) for r in runs]
		for key in ("mvendorid","marchid","mimpid","isa","model name","uarch"):
			assert a.get(key)==attrs.get(key)==b.get(key),(cpu,key)
		for key in ("cpu","kernel","vlenb","scaling_governor","scaling_max_freq"):
			assert a[key]==b[key]
		direct="model name" in attrs
		model=attrs["model name"] if direct else MODELS[attrs["mvendorid"],arch]
		count=db.execute("SELECT count(*) FROM results WHERE cpu=? AND status='ok'",(cpu,)).fetchone()[0]
		db.execute("INSERT INTO cores VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",(
			cpu,NAMES[board],model,"Linux" if direct else "mvendorid + marchid",attrs.get("board model",""),
			attrs["mmu"],attrs["isa"],a["mvendorid"],arch,a["mimpid"],attrs.get("uarch",""),a["kernel"],
			int(a["scaling_max_freq"])//1000,int(a["vlenb"])*8,a["scaling_governor"],count))


if __name__=="__main__":
	(DATA/"raw/cores").mkdir(parents=True,exist_ok=True)
	with ThreadPoolExecutor(max_workers=len(BOARDS)) as pool:
		list(pool.map(capture,sys.argv[1:]))
