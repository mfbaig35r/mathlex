# An authority's statement

ADR 0015: an authority publishes a statement of what it warrants before it
issues a trust root that is not a rehearsal, and every root it issues cites the
statement by address (`authority.statement`). Every verdict then names the
authority and the statement it rests on, so a reader knows whose word they are
taking. The schema is `schemas/authority-statement.v1.json`; the kernel checks
nothing about a statement's content, and a host decides whether it recognises
the authority by reading it.

**It warrants process, never law**: that a named person in a named role made a
record, and that a package was approved by people the roster allowed; never
that anyone was right.

## What a firm writes, field by field

| Field | What it says |
|---|---|
| `authority` | `kind` (`ledger` for a firm's own instance), `id` as its roots name it, and `name`, who runs it as a reader should see it |
| `version`, `issued_at` | a new version for any change; roots cite the version they were issued under |
| `identity.provider`, `identity.how` | the identity provider people sign in through, and what that proves about a person |
| `roles.approvers` | how an approver is enrolled: two people acting together (ADR 0015 §5, answer 2), each an approver already, or a steward |
| `roles.signers` | how a signer is enrolled: one administrator, the act scoped to one claim |
| `roles.withdrawal` | how any role is withdrawn: two people, and the withdrawal itself a record |
| `roster` | how a record enters a root's roster, and through which channels (the API, the confirm view, imported library approvals) |
| `disputes` | what the authority does when a record is disputed |
| `evidence.kept`, `evidence.retention` | per record: the identity provider's assertion, the time, the channel, the address of what was signed; kept as long as any verdict that relied on it, plus the firm's retention for the matter |
| `liability.for`, `liability.not_for` | the integrity of its rosters and audit log; never the content of any document or package |
| `does_not_warrant` | in plain words, everything above it does not promise |

The development statement a Mathlex instance runs under before a firm
configures it is `platform/tests/fixtures/authority-statement/development.json`:
a `rehearsal` authority that warrants nothing, so every root it issues is a
rehearsal and can never make a real final (M4, D-A).
