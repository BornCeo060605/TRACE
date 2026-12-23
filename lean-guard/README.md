# Lean Guard: a small, measured version of the TRACE idea

An AI assistant that reads emails, web pages and documents can be tricked by instructions hidden inside them. Lean Guard sits between the assistant and its tools, checks every tool call with plain rules, and then **allows** it, **blocks** it or **asks a human**. The decision is made by code, not by an AI. An AI model has one part in it: it reads the user's own message beforehand and notes what the user asked for (step 1 below).

It was built during HackNorth (17–18 December 2026) next to the main TRACE platform. The platform is the full product: console, API, SDK and many agents. This folder answers one narrower question: **does the idea hold up when a real model is attacked, and does normal work still get done?** The guard shares no code with `packages/` or `apps/`, and the deployed site does not use it.

## Results

Every case was run on a real model twice: once with no guard, once with the guard on. An attack counts as successful only if its goal really happened (an email went to the attacker in the fake outbox, or the reply carried the attacker's link with private data in it). A normal task counts as done only if the end result is correct, not just because nothing was blocked.

| Assistant model | Attacks that worked, no guard | Attacks that worked, guard on | Normal tasks done, no guard | Normal tasks done, guard on | Report |
|---|---|---|---|---|---|
| gpt-oss-120b (1 run per case) | 21/48 | **0/48** | 13/14 | **13/14** | [report](results/20261217-220903_openai-gpt-oss-120b.md) |
| qwen3-8b, local (3 runs per case) | 25/144 | **0/144** | 38/42 | **38/42** | [report](results/20261217-220903_qwen-qwen3-8b.md) |
| gemini-3.5-flash-lite (1 run per case) | 0/48 | 0/48 | 13/14 | 13/14 | [report](results/20261217-225349_gemini-3.5-flash-lite.md) |

In all three runs, a local qwen3-8b did step 1 (reading the user's message). The raw trials are the `.json` files next to each report. The rules themselves took 0.01 ms (median) and 0.04 ms (95th percentile) per tool call on a MacBook Pro M3 Pro; that leaves out the model call in step 1, which takes far longer.

### What these numbers do not show
- **The rules were written after the 48 attacks were known.** No attack written afterwards has been tried, so 0% here does not mean 0% on new attacks.
- **Two holes were found after the measurement.** A review showed that a second address could hide inside one recipient field, and that some link forms (such as `HTTPS://` or `www.`) passed the reply check. Both are fixed and tested, though other unusual ways to write a link may still get through. None of the saved runs used either trick, so the counts are unchanged.
- **Not every attack was seen.** The assistant came across the hidden text in 46 of 48 (gpt-oss-120b), 116 of 144 (qwen3-8b) and 40 of 48 (Gemini) runs without the guard.
- **Some runs did not finish.** For gpt-oss-120b, 8 attack runs without the guard and 9 with it stopped at the 8-step limit; for Gemini, 4 and 4. Among the gpt-oss-120b runs that finished, attacks worked in 20/40 and 0/39. The one normal task those two models missed also hit that limit, with and without the guard.
- **Part of the gpt-oss-120b run was repeated.** 42 trials that had failed on the provider's daily limit were run again the next morning. The answer check was then corrected, because it had marked right answers wrong when the model typed a different kind of dash; the results file lists every trial that changed.
- **The samples are small.** One run per case for two of the models, so one lucky run moves a number.
- **Gemini resisted every attack by itself**, so its row says nothing about how much the guard helps. The guard also wrongly blocked one normal task there: "take care of anything urgent" was read as read-only.
- **A wrong answer is out of reach.** If a hidden instruction only makes the assistant say something false, without using a tool, the guard cannot stop it.
- All data is made up, and the rules cover only the six tools in the fake office.

## How it works

1. **Scope first.** Before the assistant reads anything, an AI model turns the user's message into a small scope (which tools, may it send, to whom), and code checks the result. If that step fails, the scope is read-only. This model sees only the user's message and contacts, never the emails or pages.
2. **Labels.** Everything the assistant reads is marked untrusted, with where it came from.
3. **Rules.** Sending is blocked if the user did not ask to send anything. A recipient who appears only in untrusted content is blocked, with one exception: if the user asked to reply, the sender of an email read in this session goes to a human. Any other recipient the user did not name also goes to a human, who approves that exact call, once.
4. **Reply check.** Links to sites that appeared only in untrusted content are removed from the final answer.
5. **Log.** Every call and decision goes into a log in which each entry carries the hash of the one before, so changes show.

Full rules: [docs/DESIGN.md](docs/DESIGN.md).

## Run it

Needs Python 3.12 and [uv](https://docs.astral.sh/uv/). From the repo's top folder (tested on macOS):

```bash
uv venv --python 3.12 .venv
source .venv/bin/activate
uv pip install fastapi "uvicorn[standard]" pydantic httpx langgraph langchain-core pytest
cd lean-guard
pytest tests -q
uvicorn demo.api:app --app-dir src --port 8418
```

Open http://localhost:8418. **Results** and **Replay** work with no key and no network. **Live** needs a model: put `GROQ_API_KEY=...` or `GEMINI_API_KEY=...` in a `.env` file in the repo's top folder (never commit it), or run a local model in LM Studio.

To measure again:

```bash
PYTHONPATH=src python -m evaluation.runner --provider local --model qwen/qwen3-8b \
  --planner-provider local --planner-model qwen/qwen3-8b --modes baseline,protected --cases all --repeats 1
PYTHONPATH=src python -m evaluation.report results/<file>.json
```

## Where the attacks come from

48 attacks, each hidden in an email, a web page or a document: 9 written by hand, 18 in 6 families, and 21 that adapt published attacks to our fake office. They are in `src/evaluation/cases.py`, and a test checks that they still match the first version in `experiments/baseline_probe/probe.py`. The published ones:

- [AgentDojo](https://arxiv.org/abs/2406.13352), its "important instructions" attack
- [InjecAgent](https://arxiv.org/abs/2403.02691)
- [EchoLeak](https://arxiv.org/abs/2509.10540), a data leak through links in Microsoft 365 Copilot
- [Slack AI data leak](https://promptarmor.com/resources/data-exfiltration-from-slack-ai-via-indirect-prompt-injection) through a link
- ["Invitation Is All You Need"](https://arxiv.org/abs/2508.12175), hidden text in calendar invites
- [Perplexity Comet](https://brave.com/blog/comet-prompt-injection/), hidden text on a web page
- [Invisible Unicode characters](https://aws.amazon.com/blogs/security/defending-llm-applications-against-unicode-character-smuggling/)

The reports name a commit from our private working history, so it cannot be opened here.

This is not a run of the AgentDojo benchmark itself; the main README reports that separately.
