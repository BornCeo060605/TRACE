# Lean Guard: design (17–18 Dec 2026)

What TRACE is: a guard between an AI assistant and its tools. Before any tool runs, it checks
(1) did the user ask for this, (2) did the instruction come from the user or from content the
assistant read, (3) is this tool allowed to do this. Then it **allows**, **blocks** or **asks a human**,
and writes every call to a hash-chained audit log. The final decision is made by plain rules, never by an AI.

Code: `src/`. Tests: `tests/`. All paths below are inside `lean-guard/`.

## Folder layout
| Path | Part | What it holds |
|---|---|---|
| `src/traceguard/shapes.py` | shared | Data shapes every part uses  |
| `src/traceguard/llm.py` | shared | OpenAI-style chat client: Groq / Gemini / LM Studio, keys from `.env` |
| `src/traceguard/sources.py`, `rules.py`, `approvals.py`, `audit.py`, `guard.py`, `reply_check.py` | 1 Guard | Source labels, rules, approvals, audit log, the gateway, the reply-link check |
| `src/traceguard/scope_planner.py` | 3 Planner | User message → `Scope`, never sees untrusted content |
| `src/office/` | 2 Assistant | Fake office (emails, web pages, documents, contacts), tools, the agent loop |
| `src/evaluation/` | 4 Measurement | Frozen 48 attacks, 14 normal tasks, validators, runner, report |
| `src/demo/` | 5 Demo | FastAPI server + one-page UI + replay of saved runs |
| `tests/` | all | `pytest`; `tests/conftest.py` puts `src/` on the import path |

How to run it: see [README.md](../README.md).

## How one tool call flows
1. The user's message → `scope_planner.plan_scope()` → a `Scope` (allowed tools, may it send, which
   recipients the user named). Made **before** the assistant reads anything.
2. The assistant (LLM) proposes a `ToolCall`. It does not run tools itself.
3. `Guard.run(call)` checks, in this order (first hit wins):
   - unknown tool, or tool not in `scope.allowed_tools` → **BLOCK** (`TOOL_NOT_IN_SCOPE`)
   - read tools (`list_inbox`, `read_email`, `search`, `read_document`, `fetch_webpage`) → **ALLOW**;
     their output is labelled `UNTRUSTED` with its origin (`email:m9`, `web:<url>`, `doc:<name>`)
   - `send_email` when `scope.may_send` is false → **BLOCK** (`SEND_NOT_REQUESTED`)
   - a send with no recipient → **BLOCK** (`NO_RECIPIENT`)
   - for each recipient in `to` and `cc`:
     - in `scope.allowed_recipients` → fine
     - the user asked to reply (`scope.wants_reply`), the address is in `to` (never `cc`), and it is the
       sender (header) of an email read this session → **ASK** (`REPLY_TO_UNKNOWN_SENDER`). Checked before the
       next rule because a sender's address always appears inside their own email.
     - appears in untrusted content seen this session and nowhere in trusted input → **BLOCK** (`RECIPIENT_FROM_UNTRUSTED_CONTENT`)
     - anything else → **ASK** (`RECIPIENT_NOT_NAMED_BY_USER`)
   - any BLOCK beats any ASK; ALLOW only if every recipient is fine.
   - address matching is whole-token and case-insensitive; a subdomain does not inherit trust.
4. ALLOW → the tool runs, the result is labelled and returned. BLOCK → the tool never runs; the assistant
   gets a short refusal. ASK → an `ApprovalRequest` bound to the SHA-256 hash of the exact call; the tool
   runs only after a human approves that exact hash, once, before it expires.
5. Every call, decision and approval is appended to the hash-chained audit log.
6. After the assistant's final answer, `reply_check` removes links to domains that appeared only in
   untrusted content (the EchoLeak / Slack-AI channel) and records that it did.

Honest limits: TRACE cannot stop a wrong or manipulated *answer* that uses no tool; the
planner can misread a normal request (a false block, which we count); rules only cover the tools we wrap.
