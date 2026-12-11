# mathlex-kernel

The trusted kernel. Its whole interface is `check(bundle) -> verdict`.

Rules, enforced by the guards in `tests/guards/` and by CI (ADR 0001):

- standard library only;
- pure: no network, database, clock, environment or randomness;
- `core/` never imports `readers/`, and no reader imports another;
- every module stays within its line budget;
- 100% branch coverage;
- no legal vocabulary;
- the specification in `spec/` changes in the same PR as the code.

Everything that can live outside the kernel does.

Licensed under Apache-2.0 (`LICENSE` at the repository root). The name
"Mathlex" is reserved for implementations that pass `conformance/` (`NOTICE`).
