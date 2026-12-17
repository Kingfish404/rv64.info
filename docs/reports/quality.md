# Sample quality

[Overview](overview.md) · [Table](../table.html) · [Method](method.md)

Each loop targets 44 accepted samples across two independent batches of two passes each. Published timings report the median of the cleanest pass (requiring at least five accepted samples when available) to suppress transient scheduling or store-buffer stalls, while P10, P90 and batch medians preserve the full pooled distribution.

| Core | Loops | Accepted | Excluded | Batch gap > 5% |
| --- | ---: | ---: | ---: | ---: |
| X60 | 3443 | 151463 | 3087 | 1 |
| X100 | 3589 | 157916 | 1321 | 25 |
| C908 | 3435 | 151045 | 105 | 4 |
| C920v2 | 3453 | 151932 | 13 | 0 |
| P550 | 354 | 15576 | 309 | 5 |
| UR-CP100 | 376 | 16544 | 8 | 0 |

## Unroll factors of 96 and 192

Each cell compares cycles per operation at 96 / 192 operations per iteration. Both include the amortized loop branch.

| Instruction \ Core | X60 (96/192 cy) | X100 (96/192 cy) | C908 (96/192 cy) | C920v2 (96/192 cy) | P550 (96/192 cy) | UR-CP100 (96/192 cy) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| add | 0.52 / 0.53 | 0.34 / 0.34 | 0.52 / 0.51 | 0.51 / 0.50 | 0.34 / 0.34 | 0.34 / 0.34 |
| mul | 3.13 / 3.12 | 1.00 / 1.00 | 3.00 / 3.00 | 1.00 / 1.00 | 1.00 / 1.00 | 3.00 / 3.00 |
| ld | 1.03 / 1.01 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 |
| fadd.s | 0.53 / 0.53 | 0.50 / 0.50 | 1.00 / 1.00 | 0.50 / 0.50 | 0.50 / 0.50 | 0.50 / 0.50 |
| vadd.vv | 1.03 / 1.03 | 1.00 / 1.00 | 2.00 / 2.00 | 0.50 / 0.50 | · / · | · / · |
| vrgather.vv | 4.16 / 4.16 | 2.00 / 2.00 | 4.00 / 4.00 | 0.50 / 0.50 | · / · | · / · |
| vle32.v | 2.09 / 2.09 | 1.00 / 1.00 | 2.00 / 2.00 | 1.00 / 1.00 | · / · | · / · |
| vfmacc.vv | 1.00 / 1.05 | 1.00 / 1.00 | 2.00 / 2.00 | 0.50 / 0.50 | · / · | · / · |

## Batch gaps above 5%

Percentiles are in cycles per instruction or pair. Published reports the cleanest-pass median; the `metrics` table contains every timing distribution.

| Core | ID | Instruction | Mode | Accepted | P10 (cy) | Published (cy) | P90 (cy) | Batch gap |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| C908 | 1933 | `vsseg3e64.v` | tp | 41 | 10.01 | 10.01 | 63.14 | 143.0% |
| X100 | 1396 | `vsseg4e32.v` | tp | 44 | 16.00 | 16.00 | 103.97 | 124.1% |
| X100 | 1937 | `vsseg8e64.v` | tp | 44 | 32.01 | 32.01 | 190.44 | 80.0% |
| X100 | 465 | `vs2r.v` | tp | 44 | 5.85 | 5.88 | 23.77 | 74.4% |
| X100 | 1078 | `vse16.v` | tp | 44 | 10.38 | 10.38 | 23.81 | 51.4% |
| X100 | 467 | `vs4r.v` | tp | 44 | 11.68 | 11.68 | 26.09 | 50.7% |
| X100 | 1398 | `vsseg8e32.v` | tp | 44 | 68.38 | 68.38 | 141.51 | 37.9% |
| X100 | 451 | `vlseg4e8.v` | tp | 44 | 8.80 | 8.80 | 13.28 | 32.9% |
| X100 | 858 | `vlseg4e16.v` | tp | 44 | 8.80 | 8.80 | 13.00 | 32.5% |
| X100 | 1395 | `vlseg4e32.v` | tp | 44 | 8.80 | 8.80 | 13.00 | 30.6% |
| X100 | 1160 | `vse16.v` | tp | 44 | 2.00 | 2.00 | 4.00 | 28.6% |
| C908 | 450 | `vsseg3e8.v` | tp | 34 | 12.01 | 12.01 | 51.62 | 24.2% |
| X100 | 2107 | `vse64.v` | tp | 44 | 20.75 | 20.75 | 30.62 | 22.6% |
| X100 | 861 | `vsseg8e16.v` | tp | 44 | 132.46 | 134.17 | 189.50 | 22.6% |
| C908 | 1937 | `vsseg8e64.v` | tp | 44 | 16.01 | 16.01 | 19.76 | 20.8% |
| C908 | 452 | `vsseg4e8.v` | tp | 44 | 12.01 | 12.01 | 19.75 | 20.7% |
| X100 | 1595 | `vse32.v` | tp | 44 | 4.25 | 4.25 | 6.47 | 19.5% |
| X100 | 2063 | `vse64.v` | tp | 44 | 4.00 | 4.00 | 6.47 | 17.9% |
| P550 | 126 | `bltu` | tp | 44 | 1.09 | 1.09 | 1.43 | 13.3% |
| X100 | 859 | `vsseg4e16.v` | tp | 44 | 16.00 | 16.00 | 66.03 | 13.3% |
| P550 | 120 | `bne` | tp | 44 | 1.09 | 1.09 | 1.36 | 12.9% |
| X100 | 1100 | `vse16.v` | tp | 44 | 21.26 | 21.26 | 26.57 | 10.3% |
| P550 | 128 | `bgeu` | tp | 44 | 1.01 | 1.06 | 1.26 | 10.2% |
| X100 | 1932 | `vlseg3e64.v` | tp | 44 | 6.92 | 8.29 | 9.17 | 10.1% |
| X100 | 856 | `vlseg3e16.v` | tp | 44 | 7.58 | 7.70 | 8.75 | 9.8% |
| X100 | 1639 | `vse32.v` | tp | 44 | 22.13 | 22.13 | 25.86 | 9.4% |
| P550 | 118 | `beq` | tp | 44 | 1.01 | 1.01 | 1.18 | 7.9% |
| X100 | 599 | `vse8.v` | tp | 44 | 25.99 | 26.02 | 28.26 | 7.5% |
| P550 | 124 | `bge` | tp | 44 | 1.01 | 1.01 | 1.84 | 7.0% |
| X100 | 584 | `vse8.v` | tp | 44 | 10.50 | 10.50 | 25.54 | 6.7% |
| X100 | 1754 | `vle32.v+vse32.v` | tp | 44 | 3.27 | 3.27 | 3.60 | 6.4% |
| X100 | 569 | `vse8.v` | tp | 44 | 4.56 | 4.56 | 6.47 | 6.2% |
| X100 | 1056 | `vse16.v` | tp | 44 | 4.00 | 4.00 | 5.13 | 6.1% |
| X100 | 449 | `vlseg3e8.v` | tp | 44 | 7.54 | 7.64 | 8.75 | 5.7% |
| X60 | 638 | `vadd.vv` | tp | 44 | 1.00 | 1.00 | 1.08 | 5.2% |
