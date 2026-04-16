"""SSE (Server-Sent Events) streaming utilities for FastAPI."""
import json
import asyncio
from typing import AsyncGenerator


async def stream_tokens(chunks: AsyncGenerator[str, None]) -> AsyncGenerator[dict, None]:
    """Wrap an async generator of text chunks into SSE-formatted events."""
    async for chunk in chunks:
        yield {"data": json.dumps({"type": "token", "content": chunk})}
        await asyncio.sleep(0)  # yield control

    yield {"data": json.dumps({"type": "done"})}
