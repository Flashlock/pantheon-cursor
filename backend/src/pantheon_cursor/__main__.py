from __future__ import annotations

import uvicorn

from .app import create_app
from .config import Settings
from .logging_setup import configure_logging


def main() -> None:
    configure_logging()
    settings = Settings.from_env()
    # The direct entry point preserves Windows' subprocess-capable event loop.
    uvicorn.run(
        create_app(settings),
        host="0.0.0.0",
        port=settings.port,
        log_config=None,
    )


if __name__ == "__main__":
    main()
