# 0019. Kernel versions: what bumps one, and the tag that goes with it

Status: Accepted (2026-12-28, Fahad Baig), as recommended in M6's IR generality
review (R-4).

## Context

Every verdict names the kernel that made it: `kernel.version`, from
`mathlex_kernel.__version__`. That version said 0.2.0 from M2 until 0.3.0, through
behaviour changes that changed what a verdict says: the goal list (#96 in the
platform's history), text layers and tracked changes (M5), the html reader (M6),
ADR 0017's scope and ADR 0018's `core.min` and `core.max`. Two verdicts both saying
0.2.0 could come from kernels that disagree, and nothing in the verdict said so. The
publication's first tag, `v0.2.0`, was the only tag, so a follower (the platform, the
library, a producer's adapter) pinned the standard by commit.

## Decision

1. **The kernel's version bumps** in the PR that changes what any verdict can say:
   the prelude (an operation, a type, a rendering), a check (a finding, its code or
   class, a level, a cap, the goal list), a reader (what text a document gives), or
   a schema the kernel validates. The **minor** number bumps while the version is
   below 1.0.0; at and after 1.0.0, a change that makes some committed verdict
   different bumps the minor, and one that makes an existing bundle no longer load
   bumps the major.
2. **A fix that changes no verdict does not bump it**: typing, refactoring, tests,
   documentation, vectors added for behaviour that already existed.
3. **Every committed verdict is rewritten in the same PR**, so every verdict in the
   repository names the kernel that would make it. The PR says the only difference
   besides `kernel.version` (or that there is none).
4. **A tag `v<version>` is cut on the merge commit**, and followers pin the tag.
   Between bumps they may pin a commit.

## Consequences

- 0.3.0 is the first bump under this ADR: it covers ADR 0017 and ADR 0018 and every
  earlier unversioned change. Its PR rewrites the 120 committed verdicts, and each
  differs from before only in `kernel.version`.
- The platform follows `v0.3.0` (`follow.py sync --ref v0.3.0`), and the library
  and the second producer's adapter pin it; their committed verdicts are rewritten
  when they repin.
- A second kernel (M8) reports its own name and version. How the conformance
  runner treats the `kernel` object when two kernels' verdicts are compared is
  settled in M8, where it first matters.
