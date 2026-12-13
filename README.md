# rv64.info

Hardware-measured instruction latency, reciprocal throughput, vector scaling, and cache latency for RISC-V (RV64) microarchitectures.

## Browse the Site and Reports

- Interactive homepage: [docs/index.html](docs/index.html)
- Interactive instruction table: [docs/table.html](docs/table.html)
- Interactive cache latency curves: [docs/cache.html](docs/cache.html)
- Generated measurement summary: [docs/reports/overview.md](docs/reports/overview.md)
- Measurement methodology and reproduction: [docs/reports/method.md](docs/reports/method.md)
- Sample quality and unroll checks: [docs/reports/quality.md](docs/reports/quality.md)
- Cache hierarchy and working-set tables: [docs/reports/caches.md](docs/reports/caches.md)
- Complete Markdown tables by category: [docs/reports/tables/](docs/reports/tables/)

## Downloadable Data

All published datasets live under `docs/data/`:

- [docs/data/instructions.xml](docs/data/instructions.xml) - Structured catalog with operands, assembly, latency, and throughput
- [docs/data/instructions.sqlite](docs/data/instructions.sqlite) - Full SQLite database with per-sample readings and calibration metadata
- [docs/data/results.csv](docs/data/results.csv) - Summary table (one row per configuration and core)
- [docs/data/cores.csv](docs/data/cores.csv) - Measured core identifiers, ISA strings, VLEN, and frequency policies
- [docs/data/coverage.csv](docs/data/coverage.csv) - Per-core availability and verification status
- [docs/data/cache-levels.csv](docs/data/cache-levels.csv) - Reported cache geometry per core
- [docs/data/cache-latency.csv](docs/data/cache-latency.csv) - Dependent load latency curves by working-set size
- [docs/data/raw/](docs/data/raw/) - Raw compressed TSV samples and Linux core records

## Repository Layout

- `docs/` - Self-contained GitHub Pages root (`index.html`, `table.html`, `cache.html`, `data/`, `reports/`, `CREDITS.txt`, `.nojekyll`).
- `site/` - HTML/CSS/JS templates, reconstructed loop disassembly (`loops.json`), highlights (`findings.md`), and vendored CSS stylesheets.
- `scripts/` - RV64 C probes (`probe.c`, `cache.c`, `values.c`), loop generator (`kernels.py`), capture runner (`run.py`), database builder (`results.py`), site generator (`report.py`, `website.py`), and verifier (`verify.py`).

## Development and Verification

Requires Python 3.10+ for offline regeneration and verification. Capturing new hardware runs or running probe checks also requires a RISC-V cross-compiler and `qemu-riscv64` with RVV support.

```sh
make site          # Regenerate docs/ HTML, XML, and Markdown reports from SQLite
make rebuild       # Rebuild SQLite and CSVs from docs/data/raw/, regenerate docs/, and verify
make verify        # Run consistency, XML, HTML, ASCII README, and link checks
make check-probes  # Cross-compile timing/values/cache probes and run QEMU checks
make encode-loops  # Rebuild site/loops.json after modifying scripts/kernels.py
make serve         # Preview docs/ locally on http://127.0.0.1:8080/
```

## GitHub Pages Deployment

Configure GitHub Pages to publish directly from branch `main` and folder `/docs`. All links inside `docs/` are self-contained and verified by `make verify`.

## References

This project follows the latency/throughput methodology, XML/table presentation, and cache characterization concepts popularized by uops.info:

- **uops.info** - Instruction tables, definitions, and cache curves:
  [uops.info](https://www.uops.info/) | [Instruction table](https://www.uops.info/table.html) | [Background & definitions](https://www.uops.info/background.html) | [Cache measurements](https://www.uops.info/cache.html)
- **ASPLOS 2019** - Andreas Abel and Jan Reineke, *"uops.info: Characterizing Latency, Throughput, and Port Usage of Instructions on Intel Microarchitectures"*, Proceedings of the 24th International Conference on Architectural Support for Programming Languages and Operating Systems (ASPLOS '19), pp. 673-686, 2019. [DOI: 10.1145/3297858.3304062](https://doi.org/10.1145/3297858.3304062)
- **ISPASS 2020** - Andreas Abel and Jan Reineke, *"nanoBench: A Low-Overhead Tool for Running Microbenchmarks on x86 Systems"*, IEEE International Symposium on Performance Analysis of Systems and Software (ISPASS), pp. 34-46, 2020. [DOI: 10.1109/ISPASS48437.2020.00014](https://doi.org/10.1109/ISPASS48437.2020.00014)
- **RISC-V Specifications** - [RISC-V Unprivileged ISA](https://docs.riscv.org/reference/isa/unpriv/) and [RISC-V Vector ("V") Extension](https://docs.riscv.org/reference/isa/unpriv/v-st-ext)
- **rvv-bench** - Olaf Bernstein (`camel-cdr`), open-source RISC-V Vector (RVV) microbenchmark suite and hardware measurements: [github.com/camel-cdr/rvv-bench](https://github.com/camel-cdr/rvv-bench)

## License

- Probe code, scripts, and site generation tooling are licensed under the [MIT License](LICENSE).
- Published measurement datasets and documentation under `docs/` are provided under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) unless noted otherwise.
- Third-party vendored CSS stylesheets retain their original licenses; see [site/vendor/CREDITS](site/vendor/CREDITS) (published as [docs/CREDITS.txt](docs/CREDITS.txt)). System fonts and inline SVGs are used with no bundled web fonts or bitmap images.
