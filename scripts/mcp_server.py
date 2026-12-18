#!/usr/bin/env python3
"""Serve one wiki to an MCP client (Claude Desktop, Claude Code), over stdio or HTTP.

It reads the path of the wiki, checks it and hands the wiki to `base/services/mcp_server.py`,
where the server is defined. Without `--http` it calls `serve_stdio`; with `--http`, `serve_http`.

Over stdio, the client starts this program. The client needs this command in its
configuration, with absolute paths:

    /path/to/llmwiki/.venv/bin/python /path/to/llmwiki/scripts/mcp_server.py --wiki /path/to/wiki

The client and the server talk through stdin and stdout, so a person who runs the command in
a terminal sees no output: the server waits for a client. Ctrl+D closes stdin and ends the
server. Ctrl+C does not end it, because the process keeps waiting for a line of stdin.

Over HTTP, a person starts this program, and clients connect to `http://<host>:<port>/mcp`:

    LLMWIKI_MCP_TOKEN=<token> python scripts/mcp_server.py --wiki /path/to/wiki --http

With `LLMWIKI_MCP_TOKEN`, each request must carry that token. Without it, the server only
listens on this machine. The token is not an option of the command line, because the list of
processes would show it. Ctrl+C ends the server.

The log goes to stderr, and over stdio the client stores it. `--log-level DEBUG` adds the arguments of
each call and the start of its result.

The server changes no page, source or dataset. It calls no model, so it needs no `LLM_*`
setting. One process serves one wiki: a second wiki needs a second entry in the client.
Guide: docs/mcp_server.md.
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import logging
import os
import sys
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_PROJECT_ROOT / "base"))

from domain.vectors import install as vectors_install  # noqa: E402
from domain.vectors.embedder import LocalEmbedder  # noqa: E402
from domain.verify import nli  # noqa: E402
from domain.wiki_settings import LEXICAL, load_vectors_config  # noqa: E402
from services.mcp_server import TOKEN_VARIABLE, check_http, serve_http, serve_stdio  # noqa: E402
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
    """Check the options and the path of the wiki, open it and serve it.

    Over stdio it ends when the client disconnects; over HTTP, with Ctrl+C.

    The sentence verifier is optional. When it is installed, the server also offers
    `verify_text`, and the model of the verifier loads on the first call to that tool. The
    vector search is optional too: the tools use the search mode of the wiki (`[vectors] search`).

    Args:
        argv: The arguments of the command line. None reads the ones of the process.

    Returns:
        The exit code: 0 when the server ends, and 2 when the path is not a wiki or the
        options are not valid. In that case the reason goes to stderr, because stdout belongs to the protocol,
        and nothing is created in the folder.
    """
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--wiki", required=True, type=Path, help="the wiki folder")
    parser.add_argument("--log-level", default="INFO", choices=["DEBUG", "INFO", "WARNING", "ERROR"],
                        help="detail of the log, on stderr; DEBUG shows arguments and results (default: INFO)")
    parser.add_argument("--http", action="store_true", help="serve over HTTP instead of stdio")
    parser.add_argument("--host", help="with --http, the address to listen on (default: 127.0.0.1); "
                                       f"another machine needs {TOKEN_VARIABLE}")
    parser.add_argument("--port", type=int, help="with --http, the port to listen on (default: 8766)")
    parser.add_argument("--auth-server", metavar="URL",
                        help="with --http, the authorization server that the 401 announces; "
                             f"only the token of {TOKEN_VARIABLE} is accepted")
    args = parser.parse_args(argv)
    if not args.http and (args.host, args.port, args.auth_server) != (None, None, None):
        parser.error("--host, --port and --auth-server need --http")
    host = args.host or "127.0.0.1"
    token = os.environ.get(TOKEN_VARIABLE, "").strip() or None
    if args.http:
        try:
            check_http(host, token, args.auth_server)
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
    verifier = nli.LocalNliVerifier() if nli.is_available() else None     # loads on first use
    embedder = None
    if load_vectors_config(path).search != LEXICAL and vectors_install.status() == "installed":
        embedder = LocalEmbedder()                                       # loads on first use
    if not args.http:
        asyncio.run(serve_stdio(open_wiki(path), verifier, embedder))
        return 0
    with contextlib.suppress(KeyboardInterrupt):        # Ctrl+C, after uvicorn closed the connections
        asyncio.run(serve_http(open_wiki(path), verifier, embedder, host=host, port=args.port or 8766, token=token,
                               auth_server=args.auth_server))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
