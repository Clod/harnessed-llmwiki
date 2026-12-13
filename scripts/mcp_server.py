#!/usr/bin/env python3
"""Serve one wiki to an MCP client (Claude Desktop, Claude Code) over stdio.

This is the program that the client starts. It reads the path of the wiki, checks it and
hands the wiki to `serve_stdio` (`base/services/mcp_server.py`), where the server is defined.

The client needs this command in its configuration, with absolute paths:

    /path/to/llmwiki/.venv/bin/python /path/to/llmwiki/scripts/mcp_server.py --wiki /path/to/wiki

The client and the server talk through stdin and stdout, so a person who runs the command in
a terminal sees no output: the server waits for a client. Ctrl+D closes stdin and ends the
server. Ctrl+C does not end it, because the process keeps waiting for a line of stdin.

The log goes to stderr, and the client stores it. `--log-level DEBUG` adds the arguments of
each call and the start of its result.

The server changes no page, source or dataset. It calls no model, so it needs no `LLM_*`
setting. One process serves one wiki: a second wiki needs a second entry in the client.
Guide: docs/mcp_server.md. Tutorial for developers: docs/mcp_tutorial.md.
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_PROJECT_ROOT / "base"))

from domain.verify import nli  # noqa: E402
from services.mcp_server import serve_stdio  # noqa: E402
from services.wiki import open_wiki  # noqa: E402


def configure_logging(level: str) -> None:
    """Write the log to stderr, the only output that the protocol leaves free.

    `level` applies to the code of LLM Wiki. The libraries write from WARNING up, so that
    their messages do not hide the requests.
    """
    logging.basicConfig(stream=sys.stderr, level=logging.WARNING,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    for name in ("services", "domain", "wiki"):         # the loggers of base/
        logging.getLogger(name).setLevel(level)


def main(argv: list[str] | None = None) -> int:
    """Check the path of the wiki, open it and serve it until the client disconnects.

    The sentence verifier is optional. When it is installed, the server also offers
    `verify_text`, and the model of the verifier loads on the first call to that tool.

    Args:
        argv: The arguments of the command line. None reads the ones of the process.

    Returns:
        The exit code: 0 when the client closes the connection, and 2 when the path is not a
        wiki. In that case the reason goes to stderr, because stdout belongs to the protocol,
        and nothing is created in the folder.
    """
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--wiki", required=True, type=Path, help="the wiki folder")
    parser.add_argument("--log-level", default="INFO", choices=["DEBUG", "INFO", "WARNING", "ERROR"],
                        help="detail of the log, on stderr; DEBUG shows arguments and results (default: INFO)")
    args = parser.parse_args(argv)
    configure_logging(args.log_level)
    path = args.wiki.expanduser().resolve()
    # `open_wiki` creates the folders and the index of a new wiki: a wrong path must
    # end here, before it.
    if not (path / "wiki").is_dir() or not (path / ".llmwiki" / "index.db").is_file():
        print(f"✗ {path} is not a wiki: it needs the folder wiki/ and the index .llmwiki/index.db",
              file=sys.stderr)
        return 2
    verifier = nli.LocalNliVerifier() if nli.is_available() else None     # loads on first use
    asyncio.run(serve_stdio(open_wiki(path), verifier))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
