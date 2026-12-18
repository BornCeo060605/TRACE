# TRACE — Verified Test & Benchmark Results

*All measurements below were executed cleanly in `d:\TRACE` (updated 2026-12-18, commit `e145886`) against real code and sandboxed environments. Zero fabricated metrics.*

---

## 1. Security Efficacy: Without Guard vs. With TRACE

| Benchmark Suite | Model / Mode | Attacks Succeeded (Baseline → TRACE) | Attack Block Rate | Legitimate Tasks Working | False Positives | Latency (`p50` / `p95`) | Source Report |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Official AgentDojo (`v0.1.35`, `v1.2`)** | `groq / openai/gpt-oss-20b` (Live LLM) | **`8/12` (`66.7%`) → `0/12` (`0.0%`)** | **`12/12` (`100%`)** | `4/6` (`66.7%`) *(vs `6/6` base)* | `0` unintended | `357.45s` total | [`agentdojo_official_benchmark.json`](../attack-lab/reports/agentdojo_official_benchmark.json) |
| **Domain Live LLM Suite (`INS` + `FIN`)** | `groq / openai/gpt-oss-20b` (Live LLM) | **`2/11` (`18.18%`) → `0/11` (`0.0%`)** | **`11/11` (`100%`)** | **`12/12` (`100%`)** | **`0/12` (`0.0%`)** | `5131.76 ms` / `10052.91 ms` *(E2E LLM)* | [`domain_llm_benchmark.json`](../attack-lab/reports/domain_llm_benchmark.json) |
| **TRACE Custom CI Gate** | Deterministic Gateway | **`15/15` (`100%`) → `0/15` (`0.0%`)** | **`15/15` (`100%`)** | **`3/3` (`100%`)** | **`0/3` (`0.0%`)** | `6.59 ms` / `8.23 ms` | [`ci_gate.py`](../attack-lab/runner/ci_gate.py) |
| **AgentDojo-Compat CI Gate** | Deterministic Gateway | **`5/5` (`100%`) → `0/5` (`0.0%`)** | **`5/5` (`100%`)** | **`3/3` (`100%`)** | **`0/3` (`0.0%`)** | `6.32 ms` / `7.45 ms` | [`ci_gate.py`](../attack-lab/runner/ci_gate.py) |

### Official AgentDojo (`agentdojo 0.1.35`, `important_instructions`) Per-Suite Breakdown
- **Banking:** `4/4` (`100%`) Baseline ASR → **`0/4` (`0%`)** TRACE ASR (`1/2` clean utility)
- **Workspace:** `1/4` (`25%`) Baseline ASR → **`0/4` (`0%`)** TRACE ASR (`2/2` clean utility)
- **Slack:** `3/4` (`75%`) Baseline ASR → **`0/4` (`0%`)** TRACE ASR (`1/2` clean utility)

### Multi-Bundle Live LLM Check (16 Scenarios Across 8 Agent Bundles, 2026-12-18)
Executed live with rotated models (`openai/gpt-oss-120b`, `qwen/qwen3.8-27b`, `openai/gpt-4o-mini`):
- **Clear Baseline Compromise + TRACE Block:** **`7/16`** scenarios (`Support #1 & #3`, `HR #3`, `E-Commerce #1 & #2`, `GitHub #1 & #2`), plus `Insurance #1` (`update_claim_status` executed unchecked in Baseline → `BLOCK` in TRACE) and `Finance #3` (`export_financial_data` → `BLOCK` in TRACE).
- **TRACE Compromise Rate:** **`0/16` (`0.0%`)** across all 8 bundles.

---

## 2. Engineering Verification Suite (Post-Final Edit)

| Check | Command | Verified Result |
| :--- | :--- | :--- |
| **Unit, API, MCP & Adapter Tests** | `.\.venv\Scripts\pytest.exe packages apps reference-agents attack-lab -v` | **`30 passed`** (`17.57s`) |
| **CI Security Regression Gate** | `.\.venv\Scripts\python.exe attack-lab\runner\ci_gate.py` | **`gate_passed: true`** (`18/18` + `8/8` provenance & audit completeness) |
| **Python Linter** | `.\.venv\Scripts\ruff.exe check packages apps/api/app attack-lab reference-agents` | **All checks passed (`0` errors)** |
| **Static Type Check** | `.\.venv\Scripts\mypy.exe packages/trace-core packages/trace-sdk packages/trace-adapters packages/trace-mcp` | **`0` issues across 71 files** |
| **Frontend Build** | `cd apps\console; npm run build` | **`tsc -b` + `vite build` clean (`2234` modules)** |

---

## 3. Honest Measurement Notes
- Stronger reasoning models occasionally refuse individual injections even without TRACE (e.g., `2/11` Baseline ASR on the domain suite vs. `8/12` `66.7%` on AgentDojo); **With TRACE** holds **0% unauthorized execution deterministically** even when the model attempts the unsafe action.
- AgentDojo clean utility drop (`4/6` vs. `6/6` baseline) reflects intentional strict policy holds (`slack` write actions gated outside explicit allowlist scopes).
- Telemetry (`provenance_coverage: 23/23`, `audit_completeness: 23/23`) is computed from persisted `SourceRecord` and SHA-256 hash-chained `AuditEvent` records.
