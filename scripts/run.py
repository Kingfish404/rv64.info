"""Run one pinned thread per board. The two clusters on one board run sequentially."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import gzip
from hashlib import sha256
import os
from pathlib import Path
import re
import subprocess
import tempfile

import kernels

SCRIPTS = Path(__file__).resolve().parent
ROOT = SCRIPTS.parent
DATA = ROOT / "docs/data"

BOARDS = {
	"k1": [("x60", 6, "0x8000000058000001")],
	"k3": [("x100", 6, "0x8000000058000002")],
	"eswin": [("p550", 3, "0x8000000000000008")],
	"a210": [("c908", 2, "0x8000000009140d00"), ("c920", 6, "0x80000000090c0d00")],
	"titan": [("cp100", 7, "0x8000000000413031")],
}
REMOTE = r"""
set -eu
umask 077
ulimit -c 0
work=$(mktemp -d /tmp/rv64-insn.XXXXXXXX)
old_governor=
write_policy() {
	if test -w "$freq/$1"; then
		printf '%s\n' "$2" > "$freq/$1"
	else
		printf '%s\n' "$2" | sudo -n tee "$freq/$1" >/dev/null
	fi
}
cleanup() {
	code=$?
	trap - EXIT
	trap '' HUP INT TERM
	if test -n "$old_governor" && test "$(cat "$freq/scaling_governor")" = performance; then
		write_policy scaling_governor "$old_governor"
		if test "$old_governor" = userspace; then
			write_policy scaling_setspeed "$old_speed"
			test "$(cat "$freq/scaling_setspeed")" = "$old_speed"
		fi
		test "$(cat "$freq/scaling_governor")" = "$old_governor"
	fi
	rm -f "$work/bench"
	rmdir "$work"
	exit "$code"
}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM
cat > "$work/bench"
chmod 700 "$work/bench"
cpu=CPU_NUMBER
freq=/sys/devices/system/cpu/cpu$cpu/cpufreq
if test PERFORMANCE_FLAG = yes && test -d "$freq"; then
	freq=$(readlink -f "$freq")
	current=$(cat "$freq/scaling_governor")
	if test "$current" != performance; then
		grep -qw performance "$freq/scaling_available_governors"
		if test "$current" = userspace; then
			old_speed=$(cat "$freq/scaling_setspeed")
			test "$old_speed" -gt 0
		fi
		old_governor=$current
		write_policy scaling_governor performance
	fi
	test "$(cat "$freq/scaling_governor")" = performance
fi
printf 'M\tkernel\t%s\n' "$(uname -r | cut -d- -f1)"
printf 'M\tallowed\t%s\n' "$(awk '/Cpus_allowed_list/ { print $2 }' /proc/self/status)"
printf 'M\tload1\t%s\n' "$(cut -d' ' -f1 /proc/loadavg)"
if test -d "$freq"; then
	for field in scaling_cur_freq scaling_max_freq scaling_governor; do
		if test -f "$freq/$field"; then
			printf 'M\t%s\t%s\n' "$field" "$(cat "$freq/$field")"
		fi
	done
else
	printf 'M\tscaling_governor\tfixed\n'
	if test -r /proc/device-tree/cpus/cpu@0/clock-frequency; then
		hz=$(od -An -tu1 /proc/device-tree/cpus/cpu@0/clock-frequency | awk '{print (($1*256+$2)*256+$3)*256+$4}')
		khz=$((hz / 1000))
		printf 'M\tscaling_cur_freq\t%s\nM\tscaling_max_freq\t%s\n' "$khz" "$khz"
	fi
fi
if test TASK_NAME != timing; then
	awk -v n="$cpu" '$1=="processor" {active=($3==n)} active && ($1=="marchid" || $1=="mimpid" || $1=="isa") {printf "M\t%s\t%s\n",$1,$3}' /proc/cpuinfo
fi
if test TASK_NAME = cache; then
	for d in /sys/devices/system/cpu/cpu$cpu/cache/index*; do
		printf 'C'
		for key in level type size coherency_line_size number_of_sets ways_of_associativity shared_cpu_list; do
			printf '\t%s' "$(cat "$d/$key")"
		done
		printf '\n'
	done
fi
taskset -c "$cpu" "$work/bench" CORE_NAME
if test PERFORMANCE_FLAG = yes && test -d "$freq"; then
	test "$(cat "$freq/scaling_governor")" = performance
fi
"""


def signature():
	return sha256(kernels.manifest()).hexdigest()


def expected_vl(shape, bits):
	if not shape.sew:
		return 0
	scale = 0.5 if shape.lmul == "mf2" else int(shape.lmul[1:])
	vlmax = int(bits * scale // shape.sew)
	assert shape.avl <= vlmax
	return shape.avl if shape.avl > 0 else vlmax


def smoke(binary):
	for bits in (128, 256):
		data = subprocess.check_output(
			["qemu-riscv64", "-cpu", f"max,vlen={bits}", binary, "check"], text=True)
		got = set()
		for line in data.splitlines():
			if line.startswith(("Q\t", "S\t")):
				kind, cid, mode, vl = line.split("\t")
				c = kernels.cases[int(cid)]
				if kind == "Q":
					assert int(vl) == expected_vl(c.shape, bits), (c, mode, vl)
				else:
					assert c.ext.startswith("z"), (c, mode, vl)
				got.add((int(cid), mode))
		assert data.endswith("END\n") and len(got) == sum(1+bool(c.lat) for c in kernels.cases)
		print(f"VLEN={bits}: {len(got)} loops checked, {data.count('SIGILL')} optional skips", flush=True)


def collect(board, host, binary, out, provenance, performance, cores, task):
	for label, cpu, arch in BOARDS[board]:
		if cores and label not in cores:
			continue
		print("Starting", label, flush=True)
		script = REMOTE.replace("CPU_NUMBER", str(cpu)).replace("PERFORMANCE_FLAG", "yes" if performance else "no")
		script = script.replace("CORE_NAME", label).replace("TASK_NAME", task)
		proc = subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=12",
			"-o", "ControlMaster=no", "-o", "ControlPath=none", "-C", "--", host,
			script], input=binary, stdout=subprocess.PIPE, timeout=360)
		data = proc.stdout
		if proc.returncode or not data.endswith(b"END\n"):
			raise RuntimeError(f"{label} failed ({proc.returncode}): {data[-200:]!r}")
		meta = dict(line.split("\t")[1:] for line in data.decode().splitlines() if line.startswith("M\t"))
		assert meta["marchid"] == arch and int(meta["cpu"]) == cpu, meta
		if task == "timing":
			assert "base_cycles" in meta and (int(meta["vlenb"]) > 0) == (label not in ("p550", "cp100"))
		if performance:
			assert meta["scaling_governor"] in ("performance", "fixed")
		print(label, task, meta.get("scaling_governor"), meta.get("scaling_cur_freq"), "kHz", meta.get("counter",""),
			len(data.splitlines()), "records", data.count(b"SIGILL"), "SIGILL", flush=True)
		tmp = out / f"{label}.part"
		tmp.write_bytes(gzip.compress(provenance + data, mtime=0))
		tmp.replace(out / f"{label}.tsv.gz")


def main():
	parser = argparse.ArgumentParser()
	parser.add_argument("--out", type=Path)
	parser.add_argument("--task", choices=("timing","values","cache"), default="timing")
	parser.add_argument("--performance", action="store_true", help="Use performance during capture and restore the prior policy on exit")
	parser.add_argument("--core", action="append", help="Measure only this core key. Repeat for multiple cores.")
	parser.add_argument("targets", nargs="*", help="board=ssh-alias")
	args = parser.parse_args()
	if args.out is None:
		args.out = DATA / "raw" / ("a" if args.task == "timing" else args.task)
	hosts = dict(arg.split("=", 1) for arg in args.targets)
	assert all(key in BOARDS and re.fullmatch(r"[\w@][\w@.-]*", host) for key, host in hosts.items())
	if args.core and not set(args.core) <= {label for key in hosts for label, _, _ in BOARDS[key]}:
		parser.error("Each selected core must belong to a target board")
	with tempfile.TemporaryDirectory() as work:
		subprocess.run(["sh", str(SCRIPTS / "build.sh"), work, args.task], check=True)
		path = Path(work) / "bench"
		if args.task == "timing":
			smoke(path)
		if not hosts:
			return
		binary = path.read_bytes()
		cc = subprocess.check_output([os.getenv("RV64_CC", "riscv64-linux-gnu-gcc-14"), "-dumpfullversion"], text=True).strip()
		source = "probe.c" if args.task=="timing" else args.task+".c"
		metadata = {"manifest": signature(), "gcc": cc, "binary": sha256(binary).hexdigest(),
			"probe": sha256((SCRIPTS / source).read_bytes()).hexdigest(), "generator": sha256((SCRIPTS / "kernels.py").read_bytes()).hexdigest()}
		if args.task=="timing":
			metadata["eligibility"]=sha256((Path(work)/"eligibility.h").read_bytes()).hexdigest()
		provenance = "".join(f"M\t{k}\t{v}\n" for k,v in metadata.items()).encode()
		args.out.mkdir(parents=True, exist_ok=True)
		with ThreadPoolExecutor(max_workers=len(hosts)) as pool:
			pending = [pool.submit(collect, key, host, binary, args.out, provenance, args.performance, args.core, args.task) for key,host in hosts.items()]
			for task in pending:
				task.result()


if __name__ == "__main__":
	main()
