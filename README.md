# opencode-pr-review

> Deep, context-aware automated PR reviews — integrating [OpenCode](https://github.com/sst/opencode) into [PR-Agent](https://github.com/The-PR-Agent/pr-agent) via the [opencode-ai Python SDK](https://github.com/anomalyco/opencode-sdk-python), with full Bitbucket support and transparent routing through the [Luthien](https://luthien.ai) proxy.

## TL;DR

PR-Agent is the right base. It already ships Bitbucket Cloud + Bitbucket Server support, a mature diff pipeline, and a clean `BaseAiHandler` interface.

This repo adds **OpenCode as a drop-in AI backend** — replacing the default single-shot LLM call with multi-turn, repo-aware reasoning — and routes every review call through the `opencode-luthien` plugin for observability and policy enforcement via Luthien.

```
Bitbucket/GitHub webhook
  → PR-Agent webhook server
  → OpenCodeAIHandler (this repo)
  → opencode-ai SDK → OpenCode server
  → opencode-luthien plugin → Luthien proxy
  → LLM provider
  → review posted back to PR
```

## Why Not Extend the Standalone pr-review-agent?

See [`docs/analysis.md`](docs/analysis.md) for the full breakdown. Short answer:

- 0 stars, inaccessible repo, no diff processing, no webhook server, no Bitbucket support
- Extending it means rebuilding everything PR-Agent already ships, worse
- PR-Agent's `BaseAiHandler` is the exact integration point you need

## Contents

```
docs/
  analysis.md            Strategic analysis: PR-Agent vs pr-review-agent
  architecture.md        Full integration architecture (3 layers)
  opencode-sdk.md        opencode-ai SDK reference notes
pr_agent/
  algo/ai_handlers/
    opencode_ai_handler.py   Drop-in BaseAiHandler using AsyncOpencode SDK
  tools/
    pr_deep_review.py        /deepreview tool — repo-aware deep review
examples/
  configuration.toml     Full PR-Agent config with OpenCode section
  wire_handler.py        How to register OpenCodeAIHandler in PR-Agent
```

## Quick Start

### 1. Install the SDK

```bash
pip install opencode-ai
```

### 2. Ensure OpenCode Server is Running

```bash
# OpenCode server must be running with opencode-luthien plugin loaded
# in ~/.config/opencode/opencode.json:
# { "plugins": ["opencode-luthien"] }
opencode serve --port 4096
```

### 3. Configure PR-Agent

```toml
# .pr_agent.toml or pr_agent/settings/configuration.toml
[config]
ai_handler = "opencode"

[opencode]
base_url = "http://localhost:4096"
model_id = "anthropic/claude-sonnet-4-5"
timeout = 300
```

### 4. Drop in the Handler

Copy `pr_agent/algo/ai_handlers/opencode_ai_handler.py` into your PR-Agent installation and patch the handler factory (see `examples/wire_handler.py`).

### 5. Configure Bitbucket

PR-Agent's `BitbucketProvider` works out of the box — nothing special required:

```toml
[config]
git_provider = "bitbucket"

[bitbucket]
bearer_token = "<your-token>"
```

Point your Bitbucket webhook at `http://<your-server>/webhook`.

## Deployment Layers

| Layer | What | Time |
|---|---|---|
| **1** | Point LiteLLM `api_base` at Luthien proxy | 1 day |
| **2** | `OpenCodeAIHandler` for all `/review`, `/improve` calls | 3–5 days |
| **3** | `PRDeepReview` tool with full repo clone access | 1–2 weeks |

See [`docs/architecture.md`](docs/architecture.md) for full details.

## License

MIT
