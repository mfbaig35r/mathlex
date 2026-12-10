# 0015. The authority: who stands behind a trust root

Status: Accepted (2026-12-10, Fahad Baig). Drafted at the M1 exit from Fahad's
thesis for Mathlex; the five questions in §5 were answered on 2026-12-10 and the
answers are recorded there. D11 in the roadmap points here.

## Context

ADR 0013 made the trust root the one record the kernel believes: a roster of
records, a roster of approvers, and the **authority** that vouches for both.
The kernel names that authority in every verdict and checks nothing about it.
Today the only authority that exists is `rehearsal`, and a rehearsal verdict
can never make a real final. M4 planned a ledger that issues roots, and left
unsaid what the ledger's issuer warrants.

The thesis for Mathlex (charter §4) is that it becomes a trust primitive other
platforms embed, and that a verdict is worth the same whichever platform
produced the document. A deterministic kernel and portable certificates make
that *possible*; they do not make it *true*. What a platform, a client or a
court can rely on is not the kernel's arithmetic but the claim behind the
trust root: that these records were made by these people in these roles, that
these approvers may approve these packages, and that someone stands behind
that claim. That is an institution, with enrolment, revocation and liability,
and no code can supply it. It is the critical path of the thesis, and it has
to be designed before M4 builds machinery that verdicts will cite forever.

## Decision

- **An authority is a named party that issues trust roots and publishes a
  statement of what it warrants.** The statement is a document, versioned and
  hashed, that a root cites by hash (`authority.statement`). It says how the
  authority identifies people, how roles are granted and withdrawn, how
  records enter the roster, what it does when a record is disputed, how long
  it keeps evidence, and what it does not warrant. A root whose authority has
  no published statement is a rehearsal root in all but name, and hosts should
  treat it so.
- **Three kinds of authority**, as ADR 0013 already names, each with the same
  obligations:
  - a **ledger instance** run by a firm for its own matters (M4), which
    authenticates people through the firm's identity provider;
  - a **producer** with its own authenticated decision log (the first producer
    in M2), warranting only the records its own users made inside it;
  - **rehearsal**, which warrants nothing and says so.
  A fourth kind, a **shared authority** run for more than one firm, is the
  institution the thesis points at. It is not built in M4; this ADR names it
  so that nothing in M4 forecloses it. When it exists it is a **separate
  entity from the project**, as the Lean FRO is separate from Mathlib, so the
  project's warranty (§5, answer 5) never silently extends to operating one.
- **Enrolment is the authority's act, never the host's.** A person becomes an
  approver or a signer because the authority's identity provider says who they
  are and the authority's administrator grants the role. An MCP host, a model
  or a producer can propose a sign-off; only an enrolled person, through a
  channel the authority controls, can make one (ADR 0014, MCP-8). The approver
  roster in a root is the authority's enrolment at the time of issue.
- **Roots are issued per bundle and are immutable.** A root names the moment
  it was issued; re-checking issues a new root. Revocation is a record on a
  later roster, never an edit. A verdict therefore says "as of this root",
  which is the only honest tense for a trust statement.
- **Verdicts are portable because they name their authority.** A host that
  receives a verdict decides which authorities it recognises, as a browser
  decides which certificate authorities it trusts. Recognition is a host's
  policy, published in its matter settings, not a kernel judgement. Two firms
  that recognise each other's authorities can exchange verdicts; a firm that
  recognises none but its own still has a working system.
- **The authority warrants process, not law.** It warrants that a named
  person in a named role made a record, and that a package was approved by
  people the roster allowed. It does not warrant that the person was right.
  The library's trust is social (ADR 0011): approvers are accountable for
  their approvals in the way a signing partner is accountable for a signature,
  and the authority's job is to make that accountability traceable.
- **Liability is stated, not implied.** The statement says what the authority
  is liable for (the integrity of its rosters and log) and what it is not (the
  content of any document or package). Mathlex the project warrants the
  specification and the reference kernel's conformance to it, and nothing
  about any authority's operation, including one Mathlex might run.

## Alternatives considered

- **The kernel verifies signatures.** Rejected again (ADR 0013): the standard
  library has no asymmetric cryptography, and a kernel that validated
  certificates would import a public-key infrastructure and its revocation
  machinery into the trusted base. The authority holds the keys; the kernel
  holds the hash.
- **One global authority from the start.** Rejected: no firm will enrol its
  lawyers in an institution that does not yet exist, and a single authority
  is a single point of failure for every verdict. Per-firm authorities first;
  a shared one when there is something to share.
- **No authority, only producers.** Rejected: it makes every verdict a
  statement by the system that produced the document, which is exactly the
  self-certification the thesis exists to replace.

## Consequences

- M4's ledger is the first real authority and must publish a statement before
  it issues a non-rehearsal root. The statement's fields become a schema
  (`authority-statement.v1.json`) under ADR 0012.
- The trust-root schema gains `authority.statement` (a hash), optional until
  M4 and required for every authority kind but `rehearsal` after it.
- `explain` and every review view show the authority's name and statement
  beside a verdict, so a reader knows whose word they are taking.
- The first producer's authority (M2) is scoped to its own users' records and
  says so in its statement; its roots cannot approve shared library packages.
- D1 (publishing) and this ADR interact: the specification of what an
  authority warrants is part of the standard and is published with it; the
  operation of any particular authority is not.

## Questions for Fahad, and his answers (2026-12-10)

Each answer is the recommendation he was given, accepted as put, with the
pushback he heard recorded beside it.

1. **Who runs the first non-rehearsal authority?** The firm that runs the
   first producer, in M4, on its own ledger instance behind its own identity
   provider: its people, its enrolments, its liability. Mathlex operates no
   authority before it has a statement, an entity to stand behind it and a
   second customer. Until M4 the producer's own `producer` root carries M2 and
   M3. *Pushback recorded:* the first real trust root is issued by an
   institution Mathlex does not control, which is the thesis working, and
   Mathlex has no authority of its own until a shared one is justified.
2. **Who may enrol?** Two people acting together for approver enrolment and
   for withdrawing any role, since an approver can put a package into force
   for every document of a type; one administrator for signer enrolment,
   since a signer's act is scoped to one claim and leaves its own record.
   Every enrolment and withdrawal is itself a record on the authority's
   roster, so the kernel can audit enrolment as it audits anything else.
   *Pushback recorded:* two-person enrolment slows a small firm on day one.
3. **What evidence is kept, and for how long?** Per record: the identity
   provider's assertion for the person, the time, the channel the record came
   through, and the content address of what was signed. Not the document
   bytes, which travel in the bundle and belong to the matter. Kept for as
   long as any verdict that relied on the record is kept, plus the firm's
   retention period for the matter; until the dependency graph exists (M4),
   that means indefinitely.
4. **Is a shared authority a goal?** Named as the destination, not built, and
   not before two firms run their own and want to recognise each other's
   verdicts. M4 builds the recognition mechanism (a host chooses which
   authorities it trusts, as a browser does with certificate authorities), so
   a shared authority later needs no kernel or schema change. It is a separate
   entity from the project. *Pushback recorded:* the thesis's institutional
   trust lives here and stays untested until then.
5. **What does the project warrant, and under what licence?** Two things and
   nothing else: that the specification is complete enough for an independent
   implementation, proven by the second kernel (M8), and that the reference
   kernel conforms to it, proven by `conformance/`. Nothing about any
   document, any package's legal content, or any authority's operation,
   including one the project might one day run. Licence at D1: Apache-2.0 for
   the specification, schemas, conformance suite and reference kernel, with a
   trademark notice that keeps the name for conforming implementations; the
   platform and library governance stay proprietary. *Pushback recorded:*
   Apache-2.0 lets a platform embed the kernel and never contribute back,
   which is the thesis.

## What Lean's precedents say

Lean has no authority: a proof is self-certifying and `#print axioms` lists
what it rests on, so trust is in the checker. Mathlex cannot copy that for a
person's act, which is why this ADR exists. Lean's "small trusted kernel" claim
rests on independent checkers over exported proofs and Mathlib's CI running
one, which is M8 and `conformance/` (answer 5). Mathlib's maintainers enrol
maintainers by agreement, and the history is immutable, which is answers 2 and
3. The Lean FRO, a nonprofit steward set up after the language and library had
users, is the precedent for answer 4 and for keeping the shared authority a
separate entity. Everything in Mathlex that depends on a person has no Lean
equivalent, and this ADR keeps saying so.
