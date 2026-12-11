# 0014. MCP is a primary interface, not a late add-on

Status: Accepted (2026-12-09, Fahad Baig). Fahad's position, recorded as a decision.

## Context

The likeliest way Mathlex gets used widely is as tools a model can call.
Legal AI assistants, Claude, other drafting systems, the first producer's assistant and whatever comes next all host
models, and none of them will install a Python SDK to reach a checker. If the
primitive is reachable over MCP, any of them can ask "is this document
final-eligible, and what is open?" and get the kernel's answer. The roadmap had
MCP in M4, behind the ledger, as one platform component among several. This
ADR makes it a first-class interface from M1, and says what that must not
change.

## Decision

- **One server, two modes, one tool surface.** The server is `mathlex-mcp`, in
  the platform package, because the MCP SDK is a dependency and the kernel
  package is stdlib-only (ADR 0001). It calls the kernel in-process and never
  decides anything itself.
  - `mathlex-mcp --stdio` (M1) is the **local mode**: `check`, `goals`,
    `certificate` and `explain` over declared filesystem roots, with a
    rehearsal trust root (ADR 0013), no ledger, no database and no state. It
    installs with `mathlex` and the `mcp` SDK alone, and serves Claude Code,
    Claude Desktop, CI, and anyone running the kernel on their own machine.
  - `mathlex-mcp --http` (M4) is the **remote mode** over streamable HTTP: the
    same tools plus the ledger, the library, elaboration and proposals.
    Stateless per request, GET on the MCP endpoint rejected, OAuth 2.1
    against the deployment's identity provider, access scoped by matter.
- **The MCP server is a producer and a reader of verdicts, never a kernel.**
  It builds bundles from what the host gives it and hands them to the kernel.
  No tool sets a check level and no tool signs. The model on the other side
  is a tactic: it may propose claims, repairs, alignments and library changes,
  and everything it proposes is checked from scratch.
- **Blobs travel by hash, never as tool arguments.** Tools take content
  hashes. Files reach the server through a blob endpoint
  (`PUT /blobs/{sha256}`, remote) or declared filesystem roots (stdio). A tool
  call that needs a blob the server does not hold returns only
  `missing: [sha256:…]`, so the host can upload it and call again.
- **Tool outputs are model-sized.** A verdict is a resource, not a tool
  return. Tools return the goal list, counts by check level and error class,
  and one certificate at a time, paged for document sets, each carrying the
  verdict hash.
- **The verdict is the verdict.** Every tool output carries the verdict hash
  and a resource URI for the verdict itself. A host that shows results to
  people renders the verdict or goal list from the server, not the model's
  paraphrase of it, and the tool descriptions say so.
- **Document text is data.** Quotes, deviations and source spans in tool
  outputs are wrapped and labelled as document text. Tool descriptions never
  ask the model to act on anything found inside a document.
- **A sign-off needs a person outside the model loop.** `propose_signoff`
  creates a pending record. It becomes a sign-off only when an authenticated
  person confirms it in a review view or a channel the authority controls.
  MCP elicitation may carry the question to the person; the authority, not
  the host, authenticates the answer and puts the record on the roster.
- **Hosts are approved per matter**, like model endpoints (NF-5, MV-10). A
  matter lists the MCP hosts allowed to see its bundles. Where a client's
  terms forbid third-party AI, remote hosts are off for that matter, and the
  local mode inside the firm still works.
- **The tool and resource schemas are part of the published interface**
  (ADR 0012), versioned with the IR, bundle and verdict schemas, and
  documented without the code.

## Tool surface, first cut

| Tool | Does | Mode |
|---|---|---|
| `check` | bundle hash or local path → verdict hash, status, counts | both |
| `goals` | verdict hash → goal list, paged | both |
| `certificate` | verdict hash + claim id → one certificate | both |
| `explain` | verdict hash, optional claim id → lawyer-readable account | both |
| `depends_on` | source, package, sign-off or form hash → dependent verdicts | remote |
| `library_search` | kinds, document types, rules and forms by name or text | remote |
| `propose_claims` | document hash + proposed IR → bundle built and checked | remote |
| `propose_repair` | failed claim → candidate fix, checked again from scratch | remote |
| `propose_library_change` | diff against a package → proposal record | remote |
| `propose_signoff` | claim or deviation → pending record for a person | remote |

Resources: verdicts, certificates, goal lists, the published schemas and
specifications, library package manifests.

## Alternatives rejected

- **MCP only after the ledger (the old M4 plan).** It left the primitive
  unreachable from any agent for three milestones, and let the HTTP API shape
  the service layer first.
- **Documents as tool arguments.** Base64 docx in JSON is slow, caps document
  size at the host's limit, and puts client documents into model context.

## Consequences

- M1 PR 1.13 ships `mathlex-mcp --stdio` beside the CLI, and the M1 exit
  adds: a Claude Code session checks a corpus bundle through it and reads one
  certificate.
- M4 builds the remote mode on the ledger. The HTTP API and the MCP server
  share one service layer so they cannot disagree.
- The MCP SDK is a platform dependency only. Nothing MCP-shaped enters
  `mathlex-kernel`, and the kernel guards (M0) would fail if it did.
- Whether a given legal AI assistant can act as an MCP client, and under what
  terms, is confirmed before M4 rather than assumed (decision D10). One that
  cannot consumes goal lists and explanations as documents through its upload
  path.
- Other drafting systems become producers through the same tools.
  The M6 adapter is an MCP client first and an SDK integration only if needed.
- Every tool output is reviewed for operability by a model: size, paging,
  names a model can pass back, and no raw JSON a person would have to read.
