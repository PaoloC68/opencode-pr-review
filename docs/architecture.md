# Integration Architecture

## Overview

Three deployment layers, each building on the previous. Start with Layer 1 in a day, iterate toward Layer 3 for maximum depth.

## The Full Stack

```
Bitbucket webhook (or GitHub / GitLab)
  ↓
PR-Agent FastAPI webhook server
  (BitbucketProvider: JWT auth, HMAC validation, comment management)
  ↓
PRAgent.handle_request(pr_url, "/review")
  ↓
PRReviewer.run()  OR  PRDeepReview.run()
  ↓
OpenCodeAIHandler.chat_completion(system, user)
  ↓
AsyncOpencode SDK  →  POST /session/{id}/message
  ↓
OpenCode server process (running locally or in sidecar)
  └── opencode-luthien plugin loaded:
      auth.loader hook  → overrides baseURL to Luthien proxy
      chat.headers hook → injects {session_id, pr_url, agent: "pr-agent"}
  ↓
Luthien proxy
  ├── Policy check (e.g., "must cite line numbers")
  ├── Groups all calls under same PR session for observability
  └── Routes to LLM provider (Anthropic / OpenAI / etc.)
  ↓
LLM response
  ↓
AssistantMessage.parts → extract TextPart.text
  ↓
BitbucketProvider.publish_comment() / publish_code_suggestions()
  ↓
Bitbucket PR comment posted
```

---

## Layer 1 — Luthien Proxy via LiteLLM (1 day)

The fastest path: zero code changes to PR-Agent. Configure LiteLLM's `api_base` to point at Luthien:

```toml
# pr_agent/settings/configuration.toml  OR  .pr_agent.toml
[litellm]
api_base = "http://luthien-proxy:8080/v1"

[litellm.extra_headers]
x-session-source = "pr-agent"
x-agent = "pr-review"
```

With `opencode-luthien` loaded in the OpenCode server that Luthien fronts:
- Every PR-Agent LLM call is routed through Luthien
- Full observability: token usage, latency, errors grouped by PR
- Policy enforcement at the proxy layer

**Gain:** Observability + policy enforcement without touching PR-Agent code.

---

## Layer 2 — OpenCodeAIHandler (3–5 days)

Replace `LiteLLMAIHandler` with `OpenCodeAIHandler` for all PR-Agent tools.

The handler uses the `opencode-ai` Python SDK to:
1. Create an isolated OpenCode session per review
2. Initialize with the model and working directory
3. Send the system + user prompt as a chat message
4. Extract text from the `AssistantMessage.parts` response
5. Clean up the session

See `pr_agent/algo/ai_handlers/opencode_ai_handler.py` for the full implementation.

**Configuration:**
```toml
[config]
ai_handler = "opencode"

[opencode]
base_url = "http://localhost:4096"
model_id = "anthropic/claude-sonnet-4-5"
timeout = 300
```

**Gain:** All PR-Agent tools (`/review`, `/improve`, `/describe`) now use OpenCode's multi-turn reasoning. The opencode-luthien plugin routes every session.chat() call through Luthien automatically.

---

## Layer 3 — PRDeepReview Tool with Repo Access (1–2 weeks)

A new `/deepreview` command that:
1. Clones the PR branch to a temp directory (using PR-Agent's `ScopedClonedRepo`)
2. Points `OpenCodeAIHandler.workdir` at the cloned repo
3. Sends a structured deep-review prompt
4. OpenCode can use `find.symbols()`, `find.files()`, `file.read()` to explore the repo
5. Posts the review back via existing GitProvider

```toml
# Enable deepreview in pr_commands
[github_app]
pr_commands = ["/describe", "/review", "/improve", "/deepreview"]

[bitbucket_app]
pr_commands = ["/describe", "/review", "/deepreview"]
```

**Gain:** OpenCode reads files beyond the diff, follows call chains, checks test coverage. The full power of an agentic code reviewer, triggered automatically on Bitbucket PRs.

---

## opencode-luthien Plugin Role

In all three layers, `opencode-luthien` does the critical routing work:

```typescript
// opencode-luthien plugin hooks:

// 1. auth.loader — overrides the LLM provider baseURL to point at Luthien
auth: {
  loader: async () => ({
    type: "api",
    key: process.env.LUTHIEN_API_KEY,
    base: process.env.LUTHIEN_BASE_URL,  // e.g. https://luthien.yourorg.com/v1
  })
}

// 2. chat.headers — injects PR context into every LLM request
"chat.headers": async (input) => ({
  headers: {
    ...input,
    "x-luthien-session": process.env.OPENCODE_SESSION_ID,
    "x-pr-url": process.env.PR_URL,
    "x-agent": "pr-agent",
  }
})
```

Result: every token spent on a PR review is tagged, grouped by PR session, and policy-checked in the Luthien dashboard.

---

## Bitbucket Configuration

PR-Agent's BitbucketProvider is fully production-ready. Configuration:

```toml
[config]
git_provider = "bitbucket"
ai_handler = "opencode"   # or "litellm" for Layer 1

[bitbucket]
bearer_token = "<your-bitbucket-app-password-or-oauth-token>"

# For Bitbucket Server (on-premise):
[bitbucket_server]
url = "https://bitbucket.yourcompany.com"
bearer_token = "<your-token>"
webhook_secret = "<hmac-secret>"
```

Webhook endpoint: `POST http://<your-server>/webhook`

Events to enable in Bitbucket:
- `pullrequest:created`
- `pullrequest:updated`  
- `pullrequest:comment_created` (for interactive `/commands`)

---

## SDK API Reference (Key Methods)

| Method | Endpoint | Purpose |
|---|---|---|
| `session.create()` | `POST /session` | Allocate isolated session |
| `session.init(id, workdir, modelid)` | `POST /session/{id}/init` | Set working dir + model |
| `session.chat(id, parts=[...])` | `POST /session/{id}/message` | Send prompt, get `AssistantMessage` |
| `session.messages(id)` | `GET /session/{id}/message` | Full turn history |
| `session.delete(id)` | `DELETE /session/{id}` | Free session resources |
| `find.symbols(query)` | `GET /find/symbol` | Search codebase symbols |
| `find.files(pattern)` | `GET /find/file` | Find files by pattern |
| `file.read(path)` | `GET /file` | Read specific file content |

The `find.*` and `file.*` endpoints are available to OpenCode's internal tooling during the session — the agent can be prompted to use them as part of a deep review task.
