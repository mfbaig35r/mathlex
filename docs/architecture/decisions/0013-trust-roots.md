# 0013. Trust roots: whom the kernel believes

Status: Accepted (2026-12-09, Fahad Baig)

## Context

The kernel is a pure function over a bundle, and bundles are built by untrusted
code. A sign-off is canonical JSON naming a person and a role, so anything that
can write a bundle can write a sign-off. The standard library has no asymmetric
cryptography, so the kernel cannot verify a signature either. ADR 0008 left
identity to the ledger but did not say what a verdict means when the ledger did
not build the bundle, which weakens "re-checkable offline by the kernel alone"
(EV-2) more than the requirements admit.

Separately, ADR 0011 placed the policy for who may approve a library package
inside the package. A package could name its own approvers, and nothing above
`core` said who approves `core`.

## Decision

- Every bundle carries exactly one **trust root** record, `trust_root.json`,
  hashed like every other record. It names:
  - the **record roster**: the hashes of the sign-offs, assumptions,
    attestations and revocations the bundle may rely on;
  - the **approver roster**: which named people, in which roles, may approve
    library packages, per package namespace (`core`, `us.*`,
    `firm.<name>.*`);
  - the **authority** that vouches for both rosters (a ledger instance, or a
    producer with its own authenticated decision log, such as the first
    producer in M2),
    its id, and when it issued the root.
- The kernel **believes the trust root**. It is the one record the kernel
  accepts without checking where it came from, and every verdict and every
  certificate reports it as a named assumption (`trust_root: sha256:…`), as
  source currency is reported. A reviewer reading a certificate can see which
  authority and which roster it rests on.
- A sign-off, assumption, attestation or revocation that is **not on the record
  roster is ignored**: the kernel reports it as unrostered, and the claims that
  cited it stay Open.
- **Package approval** is checked against the approver roster in the trust
  root, never against a policy in the package being approved. A package may
  restrict its own approvers further; it cannot widen them.
- **Authenticity** (that `reviewer@example.com` really did sign) is the
  authority's job: OIDC identity, an append-only hash-chained log, and signed
  rosters where a deployment wants them. A verdict is **authoritative** only
  when its trust root was issued by an authority the deployment trusts.
- A trust root with authority `rehearsal` is valid as a computation and marks
  the verdict and every document status **rehearsal**. This is the marking
  decision D2 already uses for packages approved before the lawyers are named.
  `mathlex-check` with no authority (local use, Claude Code, CI on the corpus)
  runs with a rehearsal root, and corpus expected verdicts are rehearsal
  verdicts. A rehearsal verdict can never make a real final.

## Alternatives rejected

- **Signatures checked in the kernel.** Ed25519 is not in the standard library,
  and a vetted dependency would end the stdlib-only rule for the most sensitive
  code. Two kernels could also disagree on cryptographic edge cases. Rosters
  put the same guarantee in the authority, where the identity provider already
  is.
- **Trusting any well-formed record.** That was the status quo. It makes
  offline re-checking weaker than the requirements claim.

## Consequences

- EV-2 now reads: a certificate is re-checkable offline from the bundle, and
  its guarantee is relative to the trust root it names (EV-5).
- The ledger (M4) issues trust roots. The first producer issues them for its
  own bundles in M2. The producer SDK writes a rehearsal root when there is no
  authority.
- The bundle schema gains `trust_root`; the verdict schema gains `trust_root`
  and a `rehearsal` flag on every document status.
- ADR 0008 and ADR 0011 are amended to point here.
