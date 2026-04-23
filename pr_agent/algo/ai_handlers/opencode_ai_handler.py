"""OpenCode AI Handler for PR-Agent.

Drop-in replacement for LiteLLMAIHandler that delegates to a running
OpenCode server via the opencode-ai Python SDK.

The OpenCode server must have the opencode-luthien plugin loaded so all
session.chat() calls are automatically routed through the Luthien proxy
with session context headers injected.

Install:
    pip install opencode-ai

Configuration (.pr_agent.toml or configuration.toml):
    [config]
    ai_handler = "opencode"

    [opencode]
    base_url = "http://localhost:4096"
    model_id = "anthropic/claude-sonnet-4-5"
    workdir = "/tmp"
    timeout = 300
"""

from __future__ import annotations

import asyncio
from typing import Optional, Tuple

try:
    from opencode_ai import AsyncOpencode
    from opencode_ai.types import TextPartInput, TextPart
except ImportError as e:
    raise ImportError(
        "opencode-ai package is required for OpenCodeAIHandler. "
        "Install with: pip install opencode-ai"
    ) from e

from pr_agent.algo.ai_handlers.base_ai_handler import BaseAiHandler
from pr_agent.config_loader import get_settings
from pr_agent.log import get_logger

logger = get_logger()


class OpenCodeAIHandler(BaseAiHandler):
    """AIHandler that delegates to a running OpenCode server.

    Uses the opencode-ai Python SDK to create isolated sessions per
    review, send prompts as chat messages, and extract text responses.
    The opencode-luthien plugin on the server side handles Luthien routing.
    """

    def __init__(self):
        cfg = get_settings().get("opencode", {})
        self.base_url: str = cfg.get("base_url", "http://localhost:4096")
        self.model_id: str = cfg.get("model_id", "anthropic/claude-sonnet-4-5")
        self.workdir: str = cfg.get("workdir", "/tmp")
        self.timeout: int = int(cfg.get("timeout", 300))

    @property
    def deployment_id(self) -> str:
        return self.model_id

    async def chat_completion(
        self,
        model: str,
        system: str,
        user: str,
        temperature: float = 0.2,
        img_path: Optional[str] = None,
    ) -> Tuple[str, str]:
        """Create an OpenCode session, send the prompt, return (text, finish_reason).

        Args:
            model: Ignored — model is set via opencode.model_id config.
            system: System prompt / persona.
            user: User message / task description.
            temperature: Ignored — OpenCode manages sampling internally.
            img_path: Optional image path (not currently supported).

        Returns:
            Tuple of (response_text, finish_reason). finish_reason is always "stop".
        """
        # Merge system and user into a single structured prompt.
        # OpenCode sessions are task-oriented, not turn-by-turn like OpenAI.
        if system:
            full_prompt = (
                f"<system_context>\n{system}\n</system_context>\n\n"
                f"<task>\n{user}\n</task>"
            )
        else:
            full_prompt = user

        logger.info(
            f"OpenCodeAIHandler: starting session "
            f"[model={self.model_id}, workdir={self.workdir}, "
            f"timeout={self.timeout}s, prompt_len={len(full_prompt)}]"
        )

        async with AsyncOpencode(base_url=self.base_url) as client:
            # 1. Create isolated session
            session = await client.session.create()
            session_id = session.id
            logger.debug(f"OpenCode session created: {session_id}")

            try:
                # 2. Initialize with working directory and model
                await client.session.init(
                    session_id,
                    workdir=self.workdir,
                    modelid=self.model_id,
                )

                # 3. Send the review task and wait for AssistantMessage
                response = await asyncio.wait_for(
                    client.session.chat(
                        session_id,
                        parts=[TextPartInput(type="text", text=full_prompt)],
                    ),
                    timeout=self.timeout,
                )

                # 4. Extract text from response parts
                result = self._extract_text(response)

                if not result:
                    logger.warning(
                        f"OpenCode session {session_id} returned empty response"
                    )
                    result = "(No response from OpenCode)"

                logger.info(
                    f"OpenCode session {session_id} complete: "
                    f"{len(result)} chars"
                )
                return result, "stop"

            except asyncio.TimeoutError:
                logger.error(
                    f"OpenCode session {session_id} timed out after {self.timeout}s"
                )
                raise
            except Exception as e:
                logger.error(
                    f"OpenCode session {session_id} error: {type(e).__name__}: {e}"
                )
                raise
            finally:
                # Always clean up the session to free server resources
                try:
                    await client.session.delete(session_id)
                    logger.debug(f"OpenCode session {session_id} deleted")
                except Exception:
                    pass

    @staticmethod
    def _extract_text(response) -> str:
        """Extract concatenated text from AssistantMessage.parts."""
        if not response or not response.parts:
            return ""

        texts = []
        for part in response.parts:
            # TextPart has a .text attribute
            if isinstance(part, TextPart) and part.text:
                texts.append(part.text.strip())
            # ToolPart may have output in its state (fallback)
            elif hasattr(part, "state"):
                state = part.state
                if hasattr(state, "output") and state.output:
                    output = str(state.output).strip()
                    if output:
                        texts.append(output)

        return "\n\n".join(texts)
