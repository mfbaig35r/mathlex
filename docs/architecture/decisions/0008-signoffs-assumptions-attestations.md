# 0008. Sign-offs, assumptions and attestations

Status: Accepted (2026-12-09, Fahad Baig)

## Decision

- All three are **immutable records** with canonical JSON and a hash
  (architecture §9). The ledger stores them, and bundles carry copies.
- A **sign-off** covers something exact: a claim and value, a form deviation,
  an open item accepted for a final, or a library package manifest. It binds
  the hashes it was given (sources, library version, document or IR as
  relevant).
- **Validity is computed.** A sign-off is in force while every bound hash is
  the one in the bundle, and while it has not been revoked. Revoking is its own
  record. Nothing is ever edited.
- An **assumption** is a named input the kernel accepts. The first one is
  **source currency** (HR-8): "for document set X, these source hashes are the
  current versions", with `valid_until`. Lapsed or missing, it caps every
  dependent claim at Assumed and makes the document Draft.
- An **attestation** is a model's answer with a verbatim quote and the cited
  span. The kernel confirms the quote exactly, and attestations never rise
  above Attested (MV-6).
- **Who may sign what** is library and deployment policy (roles by matter).
  The kernel checks only that the record names a signer and role,
  and that the policy in the library package allows that role for that
  coverage. For package approvals the roster comes from the trust root, not
  the package (ADR 0013).
- **Which records count** is decided by the bundle's **trust root**
  (ADR 0013). A record that is not on its roster is reported and ignored. The
  kernel checks structure and binding; the authority that issued the trust
  root is responsible for authenticity, and every certificate names it.

## Consequences

- The first producer's decision answers become sign-off records, and its
  approvals become sign-offs on the document hash. Its adapter writes both
  into the bundle.
- A check level and a sign-off are separate: a claim can be Matched and
  signed off.
- An **Open item accepted for a final** (HR-4) becomes **Assumed**, with the
  accepting sign-off as its evidence. "Final-eligible means nothing is Open"
  stays true, and the acceptance shows in the document's assumption list
  rather than disappearing.
