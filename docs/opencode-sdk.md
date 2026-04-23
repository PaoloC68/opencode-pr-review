# opencode-ai Python SDK Reference

Source: [anomalyco/opencode-sdk-python](https://github.com/anomalyco/opencode-sdk-python)

## Installation

```bash
pip install opencode-ai
```

## Key Classes

- `Opencode` — synchronous client
- `AsyncOpencode` — async client (use this with PR-Agent's async tools)

## Session Lifecycle

```python
from opencode_ai import AsyncOpencode
from opencode_ai.types import TextPartInput, TextPart

async with AsyncOpencode(base_url="http://localhost:4096") as client:
    # 1. Create session
    session = await client.session.create()
    # session.id is the session identifier

    # 2. Initialize (working directory + model)
    await client.session.init(
        session.id,
        workdir="/path/to/cloned/repo",
        modelid="anthropic/claude-sonnet-4-5",
    )

    # 3. Send a message
    from opencode_ai.types import TextPartInput
    response = await client.session.chat(
        session.id,
        parts=[TextPartInput(type="text", text="Review this code: ...")],
    )
    # response is AssistantMessage with .parts list

    # 4. Extract text
    for part in response.parts:
        if isinstance(part, TextPart):
            print(part.text)

    # 5. Cleanup
    await client.session.delete(session.id)
```

## AssistantMessage.parts Types

| Type | Class | Key field |
|---|---|---|
| Text response | `TextPart` | `.text` |
| Tool call | `ToolPart` | `.state` (ToolStateCompleted, ToolStateError, etc.) |
| Step start | `StepStartPart` | metadata |
| Step finish | `StepFinishPart` | metadata |
| Snapshot | `SnapshotPart` | file state |

## Other Useful Methods

```python
# List all sessions
sessions = await client.session.list()

# Get full message history for a session
msgs = await client.session.messages(session_id)

# Abort a running session
await client.session.abort(session_id)

# Find symbols in codebase (available during session)
result = await client.find.symbols(query="MyClass")

# Find files
result = await client.find.files(pattern="*.py")

# Read a specific file
result = await client.file.read(path="/abs/path/to/file.py")

# Search text in codebase
result = await client.find.text(query="def process_data")
```

## Streaming Events

```python
# Stream events from a running session
stream = await client.event.list()
async for event in stream:
    print(event)
```

## Notes

- The SDK talks to a **running OpenCode server** (not to an LLM directly)
- OpenCode server URL: `http://localhost:4096` by default
- The server must have the `opencode-luthien` plugin loaded to route through Luthien
- Sessions are isolated — each PR review gets its own session context
- `session.init(workdir=...)` is critical — sets the working directory OpenCode operates in
