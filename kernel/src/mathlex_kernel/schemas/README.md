# Embedded schemas

Byte-for-byte copies of `schemas/*.json` at the repository root, so the kernel
validates bundles against the published schemas with no third-party code
(`kernel/spec/json-schema-subset.md`). A guard fails if any copy differs.

To update after changing a published schema:

```
cp schemas/*.json kernel/src/mathlex_kernel/schemas/
```
