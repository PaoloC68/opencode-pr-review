"""
How to register OpenCodeAIHandler in your PR-Agent installation.

Patch pr_agent/agent/pr_agent.py (or create a monkey-patch module)
to use OpenCodeAIHandler when ai_handler = "opencode" is configured.
"""

# Option A: Patch the handler factory (minimal change to PR-Agent)
# In pr_agent/algo/ai_handlers/__init__.py, add:


def get_ai_handler():
    """Factory that returns the configured AI handler."""
    from pr_agent.config_loader import get_settings
    handler_type = get_settings().config.get("ai_handler", "litellm")

    if handler_type == "opencode":
        from pr_agent.algo.ai_handlers.opencode_ai_handler import OpenCodeAIHandler
        return OpenCodeAIHandler()

    # Default: LiteLLM
    from pr_agent.algo.ai_handlers.litellm_ai_handler import LiteLLMAIHandler
    return LiteLLMAIHandler()


# Option B: Register /deepreview command in PR-Agent's command2class map
# In pr_agent/agent/pr_agent.py, add to command2class:
#
#   from pr_agent.tools.pr_deep_review import PRDeepReview
#
#   command2class = {
#       ...
#       "deepreview": PRDeepReview,
#       "deep_review": PRDeepReview,
#   }


# Option C: Runtime patch (no file modification needed, for testing)
import sys


def patch_pr_agent_for_opencode():
    """Apply runtime patches to use OpenCode handler."""
    # Patch handler selection
    import pr_agent.algo.ai_handlers as handlers_module
    from pr_agent.algo.ai_handlers.opencode_ai_handler import OpenCodeAIHandler
    handlers_module.get_ai_handler = lambda: OpenCodeAIHandler()

    # Register deepreview command
    from pr_agent.agent.pr_agent import PRAgent
    from pr_agent.tools.pr_deep_review import PRDeepReview
    PRAgent.command2class["deepreview"] = PRDeepReview
    PRAgent.command2class["deep_review"] = PRDeepReview

    print("PR-Agent patched for OpenCode deep reviews")


if __name__ == "__main__":
    patch_pr_agent_for_opencode()
