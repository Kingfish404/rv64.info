# RISC-V instruction latency and throughput

**[Homepage](../index.html)** · [Table](../table.html) · [RVV](../table.html?scope=v&architectures=x60,x100,c908,c920) · [Compare](../index.html#compare) · [Cores](../index.html#cpu) · [Caches](../cache.html) · [Cache data](caches.md) · [XML](../data/instructions.xml) · [SQLite](../data/instructions.sqlite) · [CSV](../data/results.csv) · [Sample quality](quality.md) · [Method](method.md) · [GitHub](https://github.com/Kingfish404/rv64.info)

Compare six cores on five boards. Use **Common to selected cores** to show only the configurations they share.

## Coverage

The catalog contains **635 instruction mnemonics**, including **389 vector mnemonics**. The 2,224 configurations cover operand paths, masks, VL, LMUL, pairs and control loops. Across all cores there are 9,133 measured configurations, including 7,550 vector results and 5,517 dependency chains, based on 644,476 accepted samples.

| Board | Core | VLEN (bits) | Freq (MHz) | Governor | Configurations | Cycles/ns | Scalar | Vector | With latency |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| K1 | X60 | 256 | 1600 | performance | 2144 | 1.59 | 274 | 1870 | 1299 |
| K3 | X100 | 256 | 2400 | performance | 2224 | 2.40 | 284 | 1940 | 1365 |
| A210 | C908 | 128 | 1896 | performance | 2140 | 1.89 | 270 | 1870 | 1295 |
| A210 | C920v2 | 128 | 1896 | performance | 2154 | 1.90 | 284 | 1870 | 1299 |
| EIC7700 | P550 | — | 1800 | performance | 230 | 1.79 | 230 | 0 | 124 |
| Titan | UR-CP100 | — | 2000 | fixed | 241 | 2.00 | 241 | 0 | 135 |

**Freq (MHz)** is the Linux CPUFreq ceiling or fixed device-tree clock. **Governor** identifies the Linux frequency scaling policy during measurement. **Configurations** counts distinct cases with valid results on that core. Each case counts once across latency and throughput tests.

### Measured cores

| Core | Model name | MMU | ISA prefix | mvendorid | marchid | mimpid | Freq (MHz) |
| --- | --- | --- | --- | --- | --- | --- | ---: |
| X60 | Spacemit(R) X60 | sv39 | `rv64imafdcv` | 0x710 | 0x8000000058000001 | 0x1000000049772200 | 1600 |
| X100 | Spacemit(R) X100 | sv39 | `rv64imafdcvh` | 0x710 | 0x8000000058000002 | 0x33d8a600 | 2400 |
| C908 | XuanTie C908 \* | sv39 | `rv64imafdcv` | 0x5b7 | 0x8000000009140d00 | 0x100d000 | 1896 |
| C920v2 | XuanTie C920v2 \* | sv39 | `rv64imafdcv` | 0x5b7 | 0x80000000090c0d00 | 0x20c4000 | 1896 |
| P550 | SiFive P550 \* | sv48 | `rv64imafdch` | 0x489 | 0x8000000000000008 | 0x6220425 | 1800 |
| UR-CP100 | UltraRISC UR-CP100 \* | sv48 | `rv64imafdch` | 0x70a | 0x8000000000413031 | 0x5510000 | 2000 |

An asterisk marks names identified by vendor and architecture ID. Expand the ISA strings in the [core table](../index.html#cpu) or download [cores.csv](../data/cores.csv) for the full extension lists, board models and frequency limits.

A210 cores are identified by [marchid](https://cgit.freebsd.org/src/commit/?id=c0ca5378047b429d4db72de6470e555bf936ad03). The K3 measurements use the X100 cluster. P550 and UR-CP100 contribute scalar results. Cycles/ns is the median ratio of throughput cycles to elapsed nanoseconds across configurations.

### Availability by core

| Core \ Status | Advertised | Verified additions | No V | Illegal instruction | Output mismatch |
| --- | ---: | ---: | ---: | ---: | ---: |
| X60 | 2144 | 0 | 0 | 72 | 8 |
| X100 | 2224 | 0 | 0 | 0 | 0 |
| C908 | 1970 | 170 | 0 | 84 | 0 |
| C920v2 | 1970 | 184 | 0 | 70 | 0 |
| P550 | 230 | 0 | 1940 | 54 | 0 |
| UR-CP100 | 241 | 0 | 1940 | 43 | 0 |

The measured total combines advertised configurations and those verified by comparing output bytes. P550 and UR-CP100 have scalar coverage. The [coverage CSV](../data/coverage.csv) gives the outcome of each configuration. See the [method](method.md) for the input checks.

**Complete tables** · [Scalar and system instructions](tables/scalar.md) · [RVV · e8 · 128 bits](tables/e8.md) · [RVV · e16 · 128 bits](tables/e16.md) · [RVV · e32 · 128 bits](tables/e32.md) · [RVV · e64 · 128 bits](tables/e64.md) · [Vector configuration, masking and independent chains](tables/config.md) · [64 bits and VLMAX](tables/length.md) · [Extensions and controls](tables/extra.md)

## Fixed-width operations

Each cell shows **Lat / TP** in cycles. Lat measures one dependent step. TP measures one operation in a continuous stream. Lower values are faster. The reciprocal of TP is operations per cycle. A dot marks a throughput-only test and a dash marks an unavailable measurement.

### RVV · e32, m1, VL=4, tu,mu

The first two rows compare unmasked `vadd.vv` with the same instruction on even elements.

| Instruction \ Core | X60 (Lat/TP cy) | X100 (Lat/TP cy) | C908 (Lat/TP cy) | C920v2 (Lat/TP cy) |
| --- | ---: | ---: | ---: | ---: |
| `vadd.vv` | 4.16 / 1.03 | 3.00 / 1.00 | 4.00 / 2.00 | 3.00 / 0.50 |
| `vadd.vv` · mask 0x55 | 4.18 / 2.05 | 3.00 / 1.00 | 4.00 / 2.00 | 3.00 / 0.50 |
| `vmul.vv` | 5.21 / 1.04 | 4.00 / 1.00 | 5.00 / 2.00 | 4.00 / 0.50 |
| `vmacc.vv` | 5.21 / 1.01 | 4.00 / 1.00 | 5.00 / 2.00 | 6.00 / 0.50 |
| `vfadd.vv` | 4.13 / 1.03 | 3.00 / 1.00 | 4.00 / 2.00 | 3.00 / 0.50 |
| `vfmacc.vv` | 5.21 / 1.00 | 4.00 / 1.00 | 5.00 / 2.00 | 3.00 / 0.50 |
| `vdiv.vv` | 31.25 / 31.63 | 28.01 / 29.01 | 38.02 / 40.02 | 16.50 / 15.00 |
| `vfdiv.vv` | 26.10 / 26.19 | 24.01 / 24.01 | 38.03 / 38.02 | 14.00 / 12.00 |
| `vfsqrt.v` | 26.06 / 26.13 | 24.01 / 24.01 | 38.02 / 38.02 | 14.00 / 12.00 |
| `vmseq.vv` | · / 2.09 | · / 2.00 | · / 2.00 | · / 0.50 |
| `vredsum.vs` | 7.23 / 2.08 | 5.00 / 1.00 | 5.00 / 2.00 | 4.00 / 1.00 |
| `vfredusum.vs` | 12.43 / 6.77 | 12.00 / 6.50 | 9.01 / 7.00 | 12.00 / 1.90 |
| `vfredosum.vs` | 24.92 / 11.45 | 24.00 / 11.00 | 12.01 / 10.01 | 16.00 / 3.00 |
| `vrgather.vv` | · / 4.16 | · / 2.00 | · / 4.00 | · / 0.50 |
| `vslideup.vi` | · / 2.08 | · / 2.00 | · / 2.00 | · / 0.50 |
| `vcompress.vm` | · / 3.07 | · / 3.00 | · / 3.00 | · / 0.50 |
| `vle32.v` | · / 2.09 | · / 1.00 | · / 2.00 | · / 1.00 |
| `vse32.v` | · / 2.42 | · / 2.00 | · / 2.34 | · / 1.00 |
| `vlseg2e32.v` | · / 12.35 | · / 4.90 | · / 12.01 | · / 2.00 |
| `vsseg2e32.v` | · / 6.23 | · / 8.00 | · / 6.01 | · / 6.00 |

### Timing and throughput of vadd.vv

| Core | Lat (ns) | TP (ns) | Instructions/cycle | Elements/cycle | Billion elements/s |
| --- | ---: | ---: | ---: | ---: | ---: |
| X60 | 2.616 | 0.646 | 0.971 | 3.89 | 6.19 |
| X100 | 1.251 | 0.417 | 1.000 | 4.00 | 9.59 |
| C908 | 2.112 | 1.056 | 0.500 | 2.00 | 3.79 |
| C920v2 | 1.583 | 0.264 | 1.999 | 8.00 | 15.15 |

### Vector settings and independent chains

| Instruction \ Core | X60 (Lat/TP cy) | X100 (Lat/TP cy) | C908 (Lat/TP cy) | C920v2 (Lat/TP cy) |
| --- | ---: | ---: | ---: | ---: |
| `vsetivli` · same | · / 3.11 | · / 2.00 | · / 3.02 | · / 2.00 |
| `vsetivli` · VL 2↔4 | · / 3.14 | · / 2.00 | · / 3.02 | · / 2.00 |
| `vsetivli` · e8↔e32 | · / 3.14 | · / 2.00 | · / 3.02 | · / 2.00 |
| `vsetvli` | · / 3.13 | · / 2.00 | · / 3.02 | · / 2.00 |
| `vsetvl` | · / 4.17 | · / 12.02 | · / 4.02 | · / 12.03 |
| `vsetivli+vadd.vv` · per pair | · / 3.15 | · / 2.00 | · / 3.02 | · / 2.00 |
| `vsetivli+vadd.vv` · e8↔e32 per pair | · / 3.14 | · / 2.00 | · / 3.02 | · / 2.00 |
| `vle32.v+vadd.vv` · per pair | · / 4.18 | · / 2.00 | · / 4.00 | · / 1.00 |
| `vadd.vv` · 1 chain | · / 4.17 | · / 3.00 | · / 4.00 | · / 3.00 |
| `vadd.vv` · 2 chains | · / 2.08 | · / 1.50 | · / 2.00 | · / 1.50 |
| `vadd.vv` · 4 chains | · / 1.01 | · / 1.00 | · / 2.00 | · / 0.77 |
| `vadd.vv` · 8 chains | · / 1.04 | · / 1.00 | · / 2.00 | · / 0.50 |

Configuration instructions share vector state. Pair rows report the measured cost of the full sequence. Each chain test executes 96 additions per iteration and reports cycles per addition.

### Scalar instructions and atomics

| Instruction \ Core | X60 (Lat/TP cy) | X100 (Lat/TP cy) | C908 (Lat/TP cy) | C920v2 (Lat/TP cy) | P550 (Lat/TP cy) | UR-CP100 (Lat/TP cy) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `add`  | 1.05 / 0.52 | 1.02 / 0.34 | 1.00 / 0.52 | 1.00 / 0.51 | 1.00 / 0.34 | 1.00 / 0.34 |
| `sh2add`  | 2.05 / 0.53 | 1.02 / 0.34 | 2.00 / 0.52 | 2.00 / 0.51 | 1.00 / 0.34 | 2.00 / 1.00 |
| `andn`  | 1.05 / 0.54 | 1.02 / 0.34 | 1.00 / 0.52 | 1.00 / 0.51 | 1.00 / 0.34 | 1.00 / 0.34 |
| `czero.eqz`  | 1.04 / 0.54 | 1.02 / 0.34 | — | 1.00 / 0.51 | — | — |
| `mul`  | 5.21 / 3.13 | 3.00 / 1.00 | 5.00 / 3.00 | 4.00 / 1.00 | 3.00 / 1.00 | 4.00 / 3.00 |
| `div`  | 4.16 / 3.11 | 4.00 / 3.00 | 4.00 / 3.00 | 6.00 / 5.00 | 21.00 / 27.00 | 13.49 / 15.99 |
| `div` 4-inputs | · / 16.28 | · / 13.75 | · / 15.76 | · / 14.75 | · / 22.75 | · / 14.24 |
| `ld`  | 2.08 / 1.03 | 3.00 / 1.00 | 2.00 / 1.00 | 3.00 / 1.00 | 3.00 / 1.00 | 4.00 / 1.00 |
| `sd`  | · / 1.03 | · / 1.00 | · / 1.00 | · / 1.00 | · / 1.00 | · / 1.50 |
| `fadd.s`  | 4.16 / 0.53 | 3.00 / 0.50 | 4.00 / 1.00 | 3.00 / 0.50 | 4.00 / 0.50 | 2.00 / 0.50 |
| `fmadd.s`  | 5.23 / 1.03 | 3.00 / 0.50 | 5.00 / 1.00 | 3.00 / 0.50 | 4.00 / 0.50 | 2.00 / 0.50 |
| `fmadd.s` rs1 | 5.20 / 1.05 | 5.00 / 0.50 | 5.00 / 1.00 | 4.00 / 0.50 | 4.00 / 0.50 | 4.00 / 0.50 |
| `fdiv.s`  | 16.25 / 15.56 | 11.00 / 10.00 | 13.01 / 12.00 | 14.00 / 12.00 | 19.00 / 19.00 | 8.00 / 3.00 |
| `beq` taken | · / 2.34 | · / 2.02 | · / 2.02 | · / 2.02 | · / 3.03 | · / 2.74 |
| `beq` fallthrough | · / 1.33 | · / 1.01 | · / 1.27 | · / 1.02 | · / 1.01 | · / 1.01 |
| `amoadd.d` 8-lines | · / 4.43 | · / 5.01 | · / 10.00 | · / 44.06 | · / 9.00 | · / 13.00 |
| `amoadd.d.aqrl` 8-lines | · / 14.56 | · / 31.00 | · / 14.01 | · / 58.01 | · / 10.00 | · / 12.99 |
| `fence` rw,rw | · / 3.11 | · / 12.00 | · / 2.00 | · / 6.00 | · / 1.00 | · / 7.00 |
| `fence.i`  | · / 208.03 | · / 306.74 | · / 681.54 | · / 1469.11 | · / 31.50 | · / 641.67 |

The default `div` stream repeats one input pair. `4-inputs` rotates four dividends of different magnitudes. The dependency chain feeds each quotient into the next divisor.

## Elements per cycle at VLMAX

All rows use e32, ta,ma and VL=VLMAX. Each cell shows **actual VL / elements per cycle**. Higher rates are faster. A multiply-add counts once per element.

| Instruction | LMUL | X60 (VL / el/cy) | X100 (VL / el/cy) | C908 (VL / el/cy) | C920v2 (VL / el/cy) |
| --- | --- | ---: | ---: | ---: | ---: |
| `vadd.vv` | mf2 | 4 / 3.86 | 4 / 4.00 | 2 / 2.00 | 2 / 4.00 |
| `vadd.vv` | m1 | 8 / 7.66 | 8 / 8.00 | 4 / 2.00 | 4 / 8.00 |
| `vadd.vv` | m2 | 16 / 7.68 | 16 / 8.00 | 8 / 2.00 | 8 / 8.00 |
| `vadd.vv` | m4 | 32 / 7.67 | 32 / 8.00 | 16 / 2.00 | 16 / 8.00 |
| `vadd.vv` | m8 | 64 / 7.69 | 64 / 8.00 | 32 / 2.00 | 32 / 8.00 |
| `vfmacc.vv` | mf2 | 4 / 3.84 | 4 / 4.00 | 2 / 2.00 | 2 / 4.00 |
| `vfmacc.vv` | m1 | 8 / 7.89 | 8 / 8.00 | 4 / 2.00 | 4 / 8.00 |
| `vfmacc.vv` | m2 | 16 / 7.65 | 16 / 8.00 | 8 / 2.00 | 8 / 8.00 |
| `vfmacc.vv` | m4 | 32 / 7.81 | 32 / 8.00 | 16 / 2.00 | 16 / 8.00 |
| `vfmacc.vv` | m8 | 64 / 7.70 | 64 / 8.00 | 32 / 2.00 | 32 / 8.00 |
| `vrgather.vv` | mf2 | 4 / 3.85 | 4 / 4.00 | 2 / 2.00 | 2 / 4.00 |
| `vrgather.vv` | m1 | 8 / 1.91 | 8 / 4.00 | 4 / 1.00 | 4 / 8.00 |
| `vrgather.vv` | m2 | 16 / 0.96 | 16 / 2.00 | 8 / 0.50 | 8 / 3.41 |
| `vrgather.vv` | m4 | 32 / 0.48 | 32 / 1.00 | 16 / 0.25 | 16 / 2.00 |
| `vrgather.vv` | m8 | 64 / 0.24 | 64 / 0.50 | 32 / 0.12 | 32 / 1.00 |
| `vle32.v` | mf2 | 4 / 3.83 | 4 / 4.00 | 2 / 2.00 | 2 / 2.00 |
| `vle32.v` | m1 | 8 / 3.83 | 8 / 8.00 | 4 / 2.00 | 4 / 4.00 |
| `vle32.v` | m2 | 16 / 3.83 | 16 / 7.11 | 8 / 2.00 | 8 / 4.00 |
| `vle32.v` | m4 | 32 / 3.82 | 32 / 5.33 | 16 / 2.00 | 16 / 4.00 |
| `vle32.v` | m8 | 64 / 3.86 | 64 / 5.33 | 32 / 2.00 | 32 / 4.00 |

## Highlights

- With four 32-bit elements, **C920v2** sustains about two `vadd.vv` instructions per cycle, **X100** one and **C908** half. At m1 and VLMAX, X100 processes eight elements per instruction and C920v2 processes four. Both reach about eight elements per cycle.
- Repeating **`vsetvl`** costs about 12 cycles on X100 and C920v2. Repeating `vsetivli` costs about two. Issuing `vsetivli` before every `vadd.vv` raises the cost per addition from one to two cycles on X100 and from half a cycle to two on C920v2.
- An alternating mask roughly doubles the cycles per `vadd.vv` on **X60**. On X100, increasing LMUL from m1 to m8 at VLMAX raises the cost of e32 `vrgather.vv` with sequential indices from 2 to 128 cycles. The same change takes `vadd.vv` from 1 to 8 cycles.
- **Independent chains** improve throughput on C920v2 from about three cycles per e32 `vadd.vv` with one chain to half a cycle with eight chains. X100 reaches its sustained rate with four chains.
- For a random chain within **8 KiB**, the median dependent load takes about two cycles on X60 and C908, three on X100, C920v2 and P550, and four on **UR-CP100**. At 4–16 MiB, UR-CP100's 4 MiB L3 and 16 MiB L4 keep random load latency far below the other cores (for example 78 ns at 8 MiB versus 143 ns on X100 and 179 ns on P550). The [cache curves](../cache.html) show how these latencies change with working set size.
- On scalar floating point, **UR-CP100** achieves 2-cycle `fadd.s` and `fmadd.s` accumulate latency and pipelined 3-cycle `fdiv.s` throughput (8-cycle latency), leading all six cores on scalar FP latency and division throughput.
