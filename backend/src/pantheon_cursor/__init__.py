"""Pantheon Cursor ACP backend."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("pantheon-cursor-backend")
except PackageNotFoundError:
    __version__ = "0.1.0"

API_PREFIX = "/api/v1"
MAX_NDJSON_BYTES = 8 * 1024 * 1024
MAX_FILE_BYTES = 2 * 1024 * 1024
MAX_SEARCH_RESULTS = 500
