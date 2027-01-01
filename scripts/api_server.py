#!/usr/bin/env python3
"""Serve the answers of one wiki over HTTP, as JSON, for another program such as a chatbot.

It reads the path of the wiki, checks it and serves the application of `web/api.py`:

    LLMWIKI_API_KEY=<key> uv run --group web python scripts/api_server.py --wiki /path/to/wiki

Each request carries `Authorization: Bearer <key>`, also from this machine. The key is not an
option of the command line, because the list of processes would show it. `LLMWIKI_API_RATE`
sets the questions accepted per minute (60 by default). Both variables are read from the
environment, and not from `.env`, as `LLMWIKI_MCP_TOKEN` is. The model is the one of the web
interface (`LLM_*`, from the environment or `.env`). Ctrl+C ends the server.

The log goes to stderr. The connection is not encrypted: from another machine, use a proxy
with HTTPS or a private network. One process serves one wiki. Guide: docs/api_server.md.
"""

from __future__ import annotations

import argparse
import contextlib
import logging
import os
import sys
from pathlib import Path

import uvicorn

from services.wiki import open_wiki
from web.api import KEY_VARIABLE, RATE_VARIABLE, create_api, parse_rate

DEFAULT_PORT = 8767


def configure_logging(level: str) -> None:
    """Write the log to stderr. `level` applies to the code of LLM Wiki. The libraries write
    from WARNING up, so that their messages do not hide the requests."""
    logging.basicConfig(stream=sys.stderr, level=logging.WARNING,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    for name in ("services", "domain", "wiki", "web"):
        logging.getLogger(name).setLevel(level)


def main(argv: list[str] | None = None) -> int:
    """Check the key, the rate and the path of the wiki, open it and serve it.

    Args:
        argv: The arguments of the command line. None reads the ones of the process.

    Returns:
        The exit code: 0 when the server ends, and 2 when the key is missing, the rate is not
        valid, the path is not a wiki or its `[conversations]` cannot be used. In that case the
        reason goes to stderr.
    """
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    parser.add_argument("--wiki", required=True, type=Path, help="the wiki folder")
    parser.add_argument("--host", default="127.0.0.1", help="the address to listen on (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help=f"the port to listen on (default: {DEFAULT_PORT})")
    parser.add_argument("--log-level", default="INFO", choices=["DEBUG", "INFO", "WARNING", "ERROR"],
                        help="detail of the log, on stderr (default: INFO)")
    args = parser.parse_args(argv)
    key = os.environ.get(KEY_VARIABLE, "").strip()
    if not key:
        print(f"✗ the API needs a key, also on this machine: set {KEY_VARIABLE}", file=sys.stderr)
        return 2
    try:
        rate = parse_rate(os.environ.get(RATE_VARIABLE))
    except ValueError as exc:
        print(f"✗ {exc}", file=sys.stderr)
        return 2
    configure_logging(args.log_level)
    path = args.wiki.expanduser().resolve()
    # `open_wiki` creates the folders and the index of a new wiki: a wrong path must
    # end here, before it.
    if not (path / "wiki").is_dir() or not (path / ".llmwiki" / "index.db").is_file():
        print(f"✗ {path} is not a wiki: it needs the folder wiki/ and the index .llmwiki/index.db",
              file=sys.stderr)
        return 2
    try:
        app = create_api(open_wiki(path), key=key, rate=rate)
    except ValueError as exc:     # `[conversations]`, or the file of the record
        print(f"✗ {exc}", file=sys.stderr)
        return 2
    logging.getLogger("web.api").info("serving %s on http://%s:%d/v1/answers, %d question(s) per minute",
                                      path, f"[{args.host}]" if ":" in args.host else args.host, args.port, rate)
    with contextlib.suppress(KeyboardInterrupt):        # Ctrl+C, after uvicorn closed the connections
        uvicorn.Server(uvicorn.Config(app, host=args.host, port=args.port, log_config=None)).run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
