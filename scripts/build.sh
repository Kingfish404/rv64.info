#!/bin/sh
set -eu
dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
out=${1:?provide a build directory}
cc=${RV64_CC:-riscv64-linux-gnu-gcc-14}
mkdir -p "$out"
case ${2:-timing} in
	timing)
		python3 -B "$dir/kernels.py" "$out"
		python3 -B "$dir/evidence.py" eligibility "$out"
		set -- "$dir/probe.c" "$out/kernels.S"
		;;
	values)
		python3 -B "$dir/evidence.py" values "$out"
		set -- "$dir/values.c" "$out/values.S"
		;;
	cache) set -- "$dir/cache.c" ;;
	*) exit 2 ;;
esac
"$cc" -march=rv64gc -mabi=lp64d -static -std=c23 -O2 -fno-common \
	-Wall -Wextra -Werror -Wpedantic -Wconversion -Wsign-conversion -Wshadow \
	-Wstrict-prototypes -Wmissing-prototypes -Wmissing-declarations -Wold-style-definition \
	-Wredundant-decls -Wnested-externs -Wundef -Wvla -Wimplicit-fallthrough -Wformat=2 \
	-Wformat-security -Wlogical-op -Wduplicated-cond -Wduplicated-branches \
	-I"$out" "$@" -o "$out/bench"
