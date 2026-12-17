# Measurement method

[Homepage](../index.html) · [Instruction table](../table.html) · [RVV](../table.html?scope=v&architectures=x60,x100,c908,c920) · [Compare](../index.html#compare) · [Cores](../index.html#cpu) · [Caches](../cache.html) · [Overview](overview.md) · [Sample quality](quality.md)

## Reading a result

For `vadd.vv` with e32, m1, VL=4 and tu,mu, the latency loop repeats `vadd.vv v1,v1,v24`. Each result becomes an input to the next step. The throughput loop reads v16 and v24 and rotates its destination registers.

| Core | Latency (cycles/step) | Throughput (cycles/instruction) | Instructions/cycle | Elements/cycle |
| --- | ---: | ---: | ---: | ---: |
| X100 | 3.00 | 1.00 | 1.00 | 4.00 |
| C920v2 | 3.00 | 0.50 | 2.00 | 8.00 |

Both cores take three cycles per dependent step. With independent destinations C920v2 completes twice as many additions per cycle. The table follows the [uops.info definitions](https://www.uops.info/background.html) for latency by operand path and reciprocal throughput.

Open the [table](../table.html), search for `#1220` and select an instruction name for its operands and available cores. Select a value for the samples, initialization and loop body. Search also accepts several space-separated terms such as `vadd.vv e32 m1`. The URL button copies the current filters, sort order and page. Copy, CSV, Excel, PDF and Print use every matching row. For PDF, select **Save as PDF** in the print dialog.

## Fields

| Field | Meaning |
| --- | --- |
| Lat, `lat_cycles` | Cleanest-pass median cycles per step along the dependency in `path` |
| TP, `rt_cycles` | Cleanest-pass median cycles per operation in a stream. The unit is an instruction, a pair or one iteration of the empty loop |
| `lat_ns`, `rt_ns` | Elapsed nanoseconds per step or operation from the same cleanest pass, measured independently of cycles |
| `per_cycle`, `per_ns` | Reciprocals of TP in cycles and nanoseconds. One operation per nanosecond equals one billion operations per second |
| `avl`, `vl` | Requested and returned element counts. AVL −1 requests VLMAX. A scalar test uses 0. Alternating tests report the final VL |
| P10, P90, MAD | Percentiles use inclusive linear interpolation over all accepted samples. MAD is the median absolute deviation in cycles |
| `batch_delta` | Absolute difference between Batch A and Batch B medians divided by their mean |
| `status` | `ok` marks a measured configuration. `no-v`, `SIGILL` and `value-mismatch` identify exclusions. Select a dash in the table to see the reason |
| `basis` | `advertised` and `readback` distinguish the Linux ISA list from additions verified by output checks. Exclusions use the corresponding status |

The catalog counts distinct assembly mnemonics with suffixes and aliases. Pairs and loop controls have their own units. Configurations distinguish operand paths, vector settings and data patterns.

## Core identification and coverage

The [core table](../index.html#cpu) and [core CSV](../data/cores.csv) combine the pinned processor's Linux record with the board model from the device tree. The model name comes directly from Linux on X60 and X100. On C908, C920v2, P550 and UR-CP100 the vendor and architecture IDs identify the model. The source is recorded in `model_source`. MMU is the Linux address translation mode. ISA is the exact string Linux publishes for the processor. Select an ISA to read its extensions. The maximum frequency is the policy limit or fixed device-tree clock in MHz.

A configuration counts once on a core when all its defined modes pass. The [coverage file](../data/coverage.csv) includes every core and configuration. The table filter **Common to selected cores** keeps rows measured on every selected core. At VLMAX the same configuration can use different element counts. Select 128 bits or a fixed AVL to compare the same amount of data.

We tested the optional Z extensions beyond the common Zba and Zbb set even when Linux omitted them. For each loop, the output probe (`scripts/evidence.py`) executes its first operation on three input pairs. It checks the destination bytes for the throughput form and, where defined, the dependency form. The X100 reference uses matching VL values for both 128-bit and 256-bit cores. The probe stores the active result, including just the first element for reductions. An extension missing from the Linux list contributes a measured row only when every checked form matches.

- C908 and C920v2 both added 3 Zbc, 29 Zfh and 138 Zvfh configurations. C920v2 also added 4 Zicond and 10 Zfa configurations.
- P550 and UR-CP100 have no V support. An illegal instruction generates `SIGILL`. An output mismatch takes precedence if another form of the same configuration also traps.
- On X60, eight Zvbb cases returned different bytes in the throughput form and trapped in the dependency form. They cover `vcpop.v` at e16, e32 and e64, `vclz.v` and `vctz.v` at e32 and e64, and `vbrev.v` at e64.

The SQLite `readbacks` table holds actual and reference outputs, VL, test mode and the verdict. The timing probe checks the core identifiers against the per-configuration verdicts before measurement.

## Timing

1. GCC 14.2 and GNU as 2.42 build a static RV64GC executable with one function per loop. Each function selects its extensions through `.option arch`. Compressed encodings are enabled for the dedicated compressed tests. QEMU checks loop execution and returned VL at 128 and 256 bits.
2. Each board runs one pinned worker. Separate boards can run in parallel. Each worker records its CPU, ISA, `marchid`, `mimpid` and frequency policy. Both batches used the [performance governor](https://docs.kernel.org/admin-guide/pm/cpufreq.html#performance) on CPUFreq-managed boards and the fixed clock (`fixed`) on Milk-V Titan (UR-CP100). The clock ceilings were 1.60 GHz on X60, 2.40 GHz on X100, 1.896 GHz on C908 and C920v2, 1.80 GHz on P550 and 2.00 GHz (fixed) on UR-CP100. HWCAP and `vlenb` identify vector support and register width.
3. Each of two batches starts a fresh process. A 150 ms warm-up precedes 101 empty calls. The lowest cycle and time readings provide the two timing baselines. Each batch runs two seeded loop orders. Each loop warms up and scales to about 320,000 cycles per sample. Each pass targets 11 accepted samples, for 44 across both batches.
4. A pinned per-thread `perf_event_open` hardware counter measures cycles with `exclude_kernel` and `exclude_hv` where supported (`perf-user`). On fixed-frequency cores without userspace PMU mode filtering or `rdcycle` (UR-CP100), cycles are derived from `CLOCK_MONOTONIC_RAW` and the device-tree `clock-frequency` (`clock-fixed`). `CLOCK_MONOTONIC_RAW` measures elapsed time on all cores. The worker records and retries samples with a context switch, invalid readings or a counter that ran for part of the interval. Analysis excludes samples below 50,000 calibrated cycles.
5. Each normalized reading equals `(counter difference − batch baseline) / (iterations × operations per iteration)`. This includes the amortized initialization, return and loop branch. Most loops use 64-byte alignment and 96 operations per iteration. The [quality report](quality.md) compares 96 and 192 operations. Each configuration reports the median of its cleanest pass across the four passes (requiring at least five accepted samples when available) to suppress transient scheduling or store-buffer stalls, while P10, P90 and batch medians preserve the full pooled distribution. The batch gap is the absolute difference between batch medians divided by their mean.

## Vector configuration

- The [RISC-V vector specification](https://docs.riscv.org/reference/isa/unpriv/v-st-ext) defines `VLMAX = VLEN × LMUL / SEW`. Fixed-width tests request 64 or 128 bits. Full-length tests cover mf2, m1, m2, m4 and m8, starting at m1 for e64. Whole-register instructions operate on the physical register width.
- `tu` and `mu` preserve the tail and masked-off elements. `ta` and `ma` permit agnostic values. A repeating `0x55` mask activates even elements. `mask-all` activates every element and `mask-none` disables all of them. The assembly shows the mask operand.
- For vector settings, `same` repeats the configuration with rd=x0. The `rd` variant writes VL back to a register. Its latency loop uses that result as the next AVL. `alt-e8` alternates with e8 and VL=16. `alt-vl` alternates with half the length.
- A pair counts both instructions as one operation. The 1, 2, 4 and 8 chain experiments count every addition individually. For selected unmasked single-field operations the table calculates elements per cycle as VL divided by TP. A multiply-add counts once per element.

## Operands and memory

Throughput loops typically rotate up to eight integer or floating-point destinations or twelve vector destinations. At m8 the loop has two destination groups. Read-modify-write operations, mask and tail preservation, and shared vector state can introduce dependencies. The detail pages show one register rotation period, its repeat count and the setup code. Instruction encodings come from two matching builds of the loop bodies.

The input values and preparation sequences are in `scripts/kernels.py`. Ordinary vectors use broadcast inputs. Scalar division tests include repeated operands, four rotating dividends and quotient feedback into the next divisor. Long arithmetic chains can converge to a special value. Permutations use sequential indices by default and descending indices for `reverse`.

Loads and stores use a warm page-aligned private buffer. Typical scalar loops rotate eight addresses at 64-byte spacing. Vector loops rotate eight bases at 256-byte spacing. Strides span two elements and indexed operations use sequential byte offsets. A self-referential pointer provides the `ld` dependency. Store loops measure a stream. AMOs run without contention and LR/SC counts each attempted pair. Branch direction is fixed. Indirect jumps count AUIPC and JALR as a pair.

## Cache measurements

The [Caches page](../cache.html) follows the [uops.info cache presentation](https://www.uops.info/cache.html) with a working set curve and per-core cache hierarchy. Geometry and sharing come from Linux cache attributes on the measured core. All reported lines are 64 bytes. The [Markdown tables](caches.md) include the random curves and the address spacing experiment.

The cache probe (`scripts/cache.c`) uses a private 32 MiB allocation with one pointer per line. A ring links every line in the working set in either sequential or seeded random order. Each of two processes measures 61 sizes from 1 KiB through 32 MiB in ascending and descending order, using a different permutation per direction. Each footprint gets at least two warm-up laps and 8,192 more loads. A sample then performs 128 groups of 64 dependent `ld` instructions. The next address always comes from the previous load.

The probe takes 101 empty measurements after a 100 ms warm-up. It subtracts the minimum counter and elapsed-time costs and divides by 8,192. It retries interrupted or partially counted measurements. Each pass collects at least 15 accepted samples and enough samples to cover every line. The graph shows the pooled median. The table includes P10–P90 and the two allocation medians. Variation at large sizes can include address translation, page placement and other memory traffic.

The hierarchy links L1D to an 8 KiB working set. L2 and L3 link to footprints twice the size of the preceding data or unified cache. Each latency describes the complete pointer chain at that footprint. The spacing experiment compares rings of 1–16 lines spaced by the reported L1D way size (sets × line bytes) with rings spaced one line farther apart. In the CSV, `working_bytes` counts the lines touched and `stride` gives the address spacing in bytes.

## Data files

- [SQLite](../data/instructions.sqlite) holds `cases`, `runs`, `samples` and `metrics`. The `normalized` view exposes each calibrated sample. An `accepted` value of 1 includes the reading, 0 records a rejected probe and 2 records a short sample. Each `runs` row records the calibration, hardware metadata and file hash.
- [CSV](../data/results.csv) exports the `results` view to seven decimal places. It contains one row per configuration and processor.
- [XML](../data/instructions.xml) groups configurations by category. Operand indices start at 1 in the first throughput operation. Each `architecture` has a status and measurements for the available modes, `lat` and `tp`.
- [Core records](../data/raw/cores/) preserve the Linux fields behind `cores`. The `coverage` table records the reason for each result and the `availability` view adds the mnemonic and extension.
- [Cache geometry](../data/cache-levels.csv) and [latency](../data/cache-latency.csv) export `cache_levels` and `cache_curve`. The `cache_runs` and `cache_samples` tables contain calibration, metadata and individual samples.
- [Raw samples](../data/raw/) use compressed TSV. M identifies metadata, S an exclusion, R an instruction sample, V a value check, C a cache level and P a pointer chain sample.

This query compares four-element vector addition and fused multiply-add.

```sh
sqlite3 -header -column docs/data/instructions.sqlite "
	SELECT cpu, mnemonic, vl, round(lat_cycles,3) AS Lat, round(rt_cycles,3) AS TP,
		round(per_cycle,3) AS ipc, round(rt_ns,3) AS ns
	FROM results
	WHERE status='ok' AND mnemonic IN ('vadd.vv','vfmacc.vv')
		AND sew=32 AND lmul='m1' AND avl=4 AND policy='tu,mu' AND variant=''
	ORDER BY mnemonic, rt_cycles"
```

## Reproduction

From the `rv64.info` repository root, use Python 3.10 or newer to regenerate the database, GitHub Pages site (`docs/`) and Markdown tables from the recorded samples.

```sh
python3 -B scripts/results.py
python3 -B scripts/report.py
python3 -B scripts/verify.py
```

To capture new samples, work in a copy of the directory. The runner uses a RISC-V cross-compiler, static libc, QEMU with vector support, SSH, taskset and access to the hardware cycle counter. `scripts/run.py` defines the core selections. Supply board aliases through the environment variables below. Running without targets performs the local build and QEMU checks.

`--performance` applies to the frequency policy shared by the selected core and its cluster. The runner checks the governor before and after each measurement batch, then restores the prior governor and any userspace frequency request. Changing the policy requires write access to its CPUFreq settings, directly or through noninteractive sudo. To repeat only selected cores, add an option such as `--core x100 --core c908`.

```sh
set -- k1="$K1" k3="$K3" eswin="$P550" a210="$A210" titan="$TITAN"
python3 -B scripts/coreinfo.py "$@" || exit 1
python3 -B scripts/run.py --task values "$@" || exit 1
for batch in a b; do
	python3 -B scripts/run.py --performance --out "docs/data/raw/$batch" "$@" || exit 1
	python3 -B scripts/run.py --task cache --performance --out "docs/data/raw/cache-$batch" "$@" || exit 1
done
python3 -B scripts/results.py
python3 -B scripts/report.py
python3 -B scripts/verify.py
```

After changing the loop generator, use `python3 -B scripts/encode_loops.py` to rebuild the displayed assembly. To inspect a full function, run `sh scripts/build.sh build` and find `k<ID>_tp` or `k<ID>_lat` in `build/kernels.S`.
