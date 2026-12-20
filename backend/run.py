
"""TrustShare backend server launcher."""

import asyncio
import sys

import uvicorn


async def serve() -> None:
    """Start the TrustShare FastAPI server."""

    config = uvicorn.Config(
        app="app.main:app",
        host="127.0.0.1",
        port=8000,
        log_level="info",
        lifespan="on",
        reload=False,
    )

    server = uvicorn.Server(config)

    await server.serve()


if __name__ == "__main__":
    try:
        if sys.platform == "win32":
            asyncio.run(
                serve(),
                loop_factory=asyncio.SelectorEventLoop,
            )
        else:
            asyncio.run(serve())

    except KeyboardInterrupt:
        print("\nTrustShare backend interrupted by user.")
