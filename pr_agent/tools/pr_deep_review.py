"""PRDeepReview — deep, repo-aware PR review via OpenCode.

Registers the /deepreview command in PR-Agent's command2class dispatch.
Clones the PR branch, points OpenCodeAIHandler at the repo, and lets
OpenCode explore files/symbols beyond the diff before posting the review.

Usage (comment on any PR):
    /deepreview

Enable auto-run in configuration.toml:
    [bitbucket_app]
    pr_commands = ["/describe", "/review", "/deepreview"]
"""

from __future__ import annotations

from pr_agent.config_loader import get_settings
from pr_agent.git_providers import get_git_provider_with_context
from pr_agent.log import get_logger

logger = get_logger()

DEEP_REVIEW_SYSTEM_PROMPT = """\
You are an expert software engineer performing a thorough code review.
You have access to the full repository — use it.

Your review MUST:
1. Read the diff to understand what changed.
2. Follow key function calls into related files to understand context and side effects.
3. Check whether tests exist for the changed code and whether edge cases are covered.
4. Identify: bugs, security issues, performance problems, missing error handling.
5. Note positive aspects briefly.

Format your review as:
## Summary
<1-3 sentence overview>

## Key Issues
<numbered list — only real problems, not style nits>

## Security & Edge Cases
<anything the author might have missed>

## Test Coverage
<assessment of test coverage for changed code>

## Suggestions
<optional improvements, clearly marked as non-blocking>

Be specific: always reference file paths and line numbers.
"""


class PRDeepReview:
    """Deep PR review using OpenCode with full repository access."""

    def __init__(self, pr_url: str, args=None):
        self.pr_url = pr_url
        self.args = args or []
        self.git_provider = get_git_provider_with_context(pr_url)

    async def run(self):
        """Execute the deep review and post the result as a PR comment."""
        import tempfile
        import os

        from pr_agent.algo.ai_handlers.opencode_ai_handler import OpenCodeAIHandler

        logger.info(f"PRDeepReview: starting for {self.pr_url}")

        # 1. Build the review prompt from diff + PR metadata
        diff = await self._get_pr_diff()
        prompt = self._build_prompt(diff)

        # 2. Determine working directory
        #    Try to clone the PR repo for full file access; fall back to /tmp
        workdir = "/tmp"
        clone_url = self._get_clone_url()
        cloned = False

        if clone_url:
            try:
                import asyncio
                tmpdir = tempfile.mkdtemp(prefix="pr-deepreview-")
                branch = self._get_pr_branch()
                cmd = ["git", "clone", "--depth", "5", "--single-branch"]
                if branch:
                    cmd += ["--branch", branch]
                cmd += [clone_url, tmpdir]
                proc = await asyncio.create_subprocess_exec(
                    *cmd,
                    stdout=asyncio.subprocess.DEVNULL,
                    stderr=asyncio.subprocess.DEVNULL,
                )
                await asyncio.wait_for(proc.wait(), timeout=120)
                if proc.returncode == 0:
                    workdir = tmpdir
                    cloned = True
                    logger.info(f"PRDeepReview: cloned to {workdir}")
            except Exception as e:
                logger.warning(f"PRDeepReview: clone failed ({e}), using /tmp")

        # 3. Run OpenCode review
        handler = OpenCodeAIHandler()
        handler.workdir = workdir

        try:
            review_text, _ = await handler.chat_completion(
                model=handler.model_id,
                system=DEEP_REVIEW_SYSTEM_PROMPT,
                user=prompt,
            )
        finally:
            # Clean up clone
            if cloned:
                try:
                    import shutil
                    shutil.rmtree(workdir, ignore_errors=True)
                except Exception:
                    pass

        # 4. Post review as PR comment
        header = "## 🔍 Deep Review (OpenCode)\n\n"
        await self.git_provider.publish_comment(header + review_text)
        logger.info("PRDeepReview: review posted")

    async def _get_pr_diff(self) -> str:
        """Fetch and format the PR diff for the prompt."""
        from pr_agent.algo.pr_processing import get_pr_diff
        try:
            diff = await get_pr_diff(self.git_provider, token_handler=None)
            return diff or "(diff unavailable)"
        except Exception as e:
            logger.warning(f"PRDeepReview: could not fetch diff: {e}")
            return "(diff unavailable)"

    def _build_prompt(self, diff: str) -> str:
        try:
            pr = self.git_provider.pr
            title = getattr(pr, "title", "")
            body = getattr(pr, "body", "") or ""
        except Exception:
            title, body = "", ""

        parts = []
        if title:
            parts.append(f"## PR Title\n{title}")
        if body:
            parts.append(f"## PR Description\n{body[:2000]}")
        parts.append(f"## Diff\n```diff\n{diff}\n```")
        return "\n\n".join(parts)

    def _get_clone_url(self) -> str | None:
        try:
            return self.git_provider.get_pr_branch_clone_url()
        except Exception:
            try:
                return self.git_provider.pr.html_url
            except Exception:
                return None

    def _get_pr_branch(self) -> str | None:
        try:
            return self.git_provider.pr.head.ref
        except Exception:
            try:
                return self.git_provider.pr.source_branch
            except Exception:
                return None
