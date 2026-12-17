# Extensions and controls

[Overview](../overview.md) · [Table](../../table.html) · [Method](../method.md)

Each cell shows **Lat / TP** in cycles per dependent step and cycles per operation. · marks a throughput-only test and — an unavailable configuration. A pair counts as one operation. The chain tests count individual additions. ID matches `cases.id` in SQLite.

## Control loops

| ID | Instruction | Extension | Settings | Dependency | X60 (Lat/TP cy) | X100 (Lat/TP cy) | C908 (Lat/TP cy) | C920v2 (Lat/TP cy) | P550 (Lat/TP cy) | UR-CP100 (Lat/TP cy) |
| --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 2216 | `add` | gc | unroll192 | rs1→rd | 1.04 / 0.53 | 1.01 / 0.34 | 1.00 / 0.51 | 1.00 / 0.50 | 1.00 / 0.34 | 1.00 / 0.34 |
| 2219 | `fadd.s` | s | unroll192 | rs1→rd | 4.08 / 0.53 | 3.00 / 0.50 | 4.00 / 1.00 | 3.00 / 0.50 | 4.00 / 0.50 | 2.00 / 0.50 |
| 2218 | `ld` | gc | unroll192 | addr→rd | 2.08 / 1.01 | 3.00 / 1.00 | 2.00 / 1.00 | 3.00 / 1.00 | 3.00 / 1.00 | 4.00 / 1.00 |
| 279 | `loop` | gc |  | · | · / 1.34 | · / 1.00 | · / 1.29 | · / 1.00 | · / 1.00 | · / 1.00 |
| 2217 | `mul` | m | unroll192 | rs1→rd | 5.23 / 3.12 | 3.00 / 1.00 | 5.00 / 3.00 | 4.00 / 1.00 | 3.00 / 1.00 | 4.00 / 3.00 |
| 278 | `nop` | gc |  | · | · / 1.03 | · / 0.34 | · / 1.00 | · / 0.51 | · / 0.34 | · / 0.34 |
| 2220 | `vadd.vv` | v | e32 m1 VL=4 tu,mu unroll192 | vs2→vd | 4.17 / 1.03 | 3.00 / 1.00 | 4.00 / 2.00 | 3.00 / 0.50 | — | — |
| 2223 | `vfmacc.vv` | v | e32 m1 VL=4 tu,mu unroll192 | vd→vd | 5.15 / 1.05 | 4.00 / 1.00 | 5.00 / 2.00 | 3.00 / 0.50 | — | — |
| 2222 | `vle32.v` | v | e32 m1 VL=4 tu,mu unroll192 | · | · / 2.09 | · / 1.00 | · / 2.00 | · / 1.00 | — | — |
| 2221 | `vrgather.vv` | v | e32 m1 VL=4 tu,mu unroll192 | · | · / 4.16 | · / 2.00 | · / 4.00 | · / 0.50 | — | — |

## Vector cryptography

| ID | Instruction | Extension | Settings | Dependency | X60 (Lat/TP cy) | X100 (Lat/TP cy) | C908 (Lat/TP cy) | C920v2 (Lat/TP cy) | P550 (Lat/TP cy) | UR-CP100 (Lat/TP cy) |
| --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 2207 | `vaesdf.vv` | zvkned | e32 m1 VL=4 ta,ma  | vd→vd | — | 2.00 / 2.00 | — | — | — | — |
| 2208 | `vaesdm.vv` | zvkned | e32 m1 VL=4 ta,ma  | vd→vd | — | 2.00 / 2.00 | — | — | — | — |
| 2205 | `vaesef.vv` | zvkned | e32 m1 VL=4 ta,ma  | vd→vd | — | 2.00 / 2.00 | — | — | — | — |
| 2206 | `vaesem.vv` | zvkned | e32 m1 VL=4 ta,ma  | vd→vd | — | 2.00 / 2.00 | — | — | — | — |
| 2209 | `vaesz.vs` | zvkned | e32 m1 VL=4 ta,ma  | vd→vd | — | 2.00 / 2.00 | — | — | — | — |
| 2211 | `vgmul.vv` | zvkg | e32 m1 VL=4 ta,ma  | vd→vd | — | 3.00 / 2.00 | — | — | — | — |
| 2213 | `vsha2ch.vv` | zvknha | e32 m1 VL=4 ta,ma  | vd→vd | — | 3.00 / 2.00 | — | — | — | — |
| 2214 | `vsha2cl.vv` | zvknha | e32 m1 VL=4 ta,ma  | vd→vd | — | 3.00 / 2.00 | — | — | — | — |
| 2212 | `vsha2ms.vv` | zvknha | e32 m1 VL=4 ta,ma  | vd→vd | — | 3.00 / 2.00 | — | — | — | — |
| 2215 | `vsm3me.vv` | zvksh | e32 m2 VL=8 ta,ma  | · | — | · / 2.00 | — | — | — | — |
| 2210 | `vsm4r.vv` | zvksed | e32 m1 VL=4 ta,ma  | vd→vd | — | 4.00 / 2.00 | — | — | — | — |
