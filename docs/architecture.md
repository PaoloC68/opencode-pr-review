# Integration Architecture

## Overview

Two deployment layers, each building on the previous. Start with Layer 1 in days, iterate toward Layer 2 for maximum depth.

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
OpenCode server process
  ↓
LLM provider (Anthropic / OpenAI / etc.)
  ↓
AssistantMessage.parts → extract TextPart.text
  ↓
BitbucketProvider.publish_comment() / publish_code_suggestions()
  ↓
Bitbucket PR comment posted
```

---

## Layer 1 — OpenCodeAIHandler (3–5 days)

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

**What you gain:** All PR-Agent tools (`/review`, `/improve`, `/describe`) now use OpenCode's multi-turn reasoning — exploring the repo, following call chains, checking test coverage — instead of a single-shot diff-only LLM call.

---

## Layer 2 — PRDeepReview Tool with Repo Access (1–2 weeks)

A new `/deepreview` command that:
1. Clones the PR branch to a temp directory (using PR-Agent's `ScopedClonedRepo`)
2. Points `OpenCodeAIHandler.workdir` at the cloned repo
3. Sends a structured deep-review prompt
4. OpenCode can use its file exploration tools to read files beyond the diff
5. Posts the review back via existing GitProvider

```toml
# Enable deepreview in pr_commands
[github_app]
pr_commands = ["/describe", "/review", "/improve", "/deepreview"]

[bitbucket_app]
pr_commands = ["/describe", "/review", "/deepreview"]
```

**What you gain:** OpenCode reads files beyond the diff, follows function calls, checks test coverage. The full power of an agentic code reviewer, triggered automatically on Bitbucket PRs.

---

## Bitbucket Configuration

PR-Agent's `BitbucketProvider` is fully production-ready. Configuration:

```toml
[config]
git_provider = "bitbucket"
ai_handler = "opencode"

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

The `find.*` and `file.*` endpoints are available to OpenCode during a session — OpenCode can be prompted to use them as part of a deep review task.
