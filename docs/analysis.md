# Strategic Analysis: PR-Agent vs Standalone pr-review-agent

## The Question

Should we add Bitbucket support to [ManuelAl3/pr-review-agent](https://github.com/ManuelAl3/pr-review-agent), or integrate OpenCode into [The-PR-Agent/pr-agent](https://github.com/The-PR-Agent/pr-agent)?

## Verdict: Integrate into PR-Agent

### The Case Against pr-review-agent

| Factor | Reality |
|---|---|
| Stars | 0 — personal experiment |
| Repo access | Private / inaccessible |
| Bitbucket support | None — would need full provider abstraction from scratch |
| Diff processing | None — no token budgeting, no compression, no file filtering |
| Webhook servers | None — no FastAPI, no event routing |
| Config system | None — no Dynaconf, no secrets management |
| Maturity | Prototype |

Adding Bitbucket to it means rebuilding most of what PR-Agent already ships, except worse.

### What PR-Agent Already Has (For Free)

- **BitbucketProvider** (Cloud) + **BitbucketServerProvider** (on-premise) with webhook servers
- Mature diff compression pipeline with token budgeting (soft/hard thresholds)
- `BaseAiHandler` abstraction — plug any AI backend without touching providers
- LiteLLM with configurable `api_base` — redirectable to any proxy (e.g. Luthien)
- Per-repo `.pr_agent.toml` config, `extra_instructions`, `best_practices.md` injection
- Self-reflection loop in `/improve` (scores suggestions 0–10, filters low quality)
- Committable inline suggestions on Bitbucket
- GitHub Actions, webhook servers, polling daemon

### PR-Agent Architecture — The Key Integration Point

```
PR-Agent Core Architecture:

  [Entrypoints]         [Orchestrator]    [Tools]           [AI Handler]      [Git Provider]
  CLI / GitHub Action → PRAgent        → PRReviewer      → BaseAiHandler   → BitbucketProvider
  Bitbucket webhook     command2class    PRCodeSuggestions  LiteLLMAIHandler   GithubProvider
  GitLab webhook        dispatch         PRDescription      ↑                  GitLabProvider
                                         PRDeepReview (new) OpenCodeAIHandler
                                                            (this repo)
```

The `BaseAiHandler.chat_completion(model, system, user)` interface is the **single clean injection point**. Implement it with the opencode-ai SDK and you get deep reviews on every platform PR-Agent supports.

### What OpenCode Adds

| Capability | OpenCode | PR-Agent Default |
|---|---|---|
| Multi-turn reasoning | ✅ Explores repo, follows call chains | ❌ One-shot |
| File exploration | ✅ Reads related files beyond diff | ❌ Diff only |
| Test verification | ✅ Checks if tests exist/cover changes | ❌ No |
| Session continuity | ✅ Context persists across turns | ❌ Stateless |
| Luthien routing | ✅ Via opencode-luthien plugin | ❌ Direct LLM |

## Bitbucket Specifically

PR-Agent's `BitbucketProvider` already handles:
- Bearer token + JWT authentication (Atlassian Connect)
- `publish_code_suggestions` as unified diff blocks
- Webhook validation with HMAC `x-hub-signature`
- Persistent comment updates (reduce notification noise)
- 31,000 char comment size limit awareness

You configure it with 5 lines of TOML and point your Bitbucket webhook at the server. Nothing else required.

## Conclusion

Build on PR-Agent's shoulders. The `BaseAiHandler` interface is your integration point. OpenCode becomes the "brain" while PR-Agent handles all platform plumbing — including Bitbucket. The `opencode-luthien` plugin threads Luthien's session routing and observability through the entire stack.
