import io
import sys
from collections.abc import Sequence
from typing import Any

from ..client import WttdClient
from ..exceptions import WttdError
from ..jsonapi import error_dict
from .formatting import print_json
from .parser import build_parser


def main(argv: Sequence[str] | None = None) -> int:
    """
    Run the ``wttd`` command line interface.

    :param argv: Arguments without the program name, ``sys.argv[1:]`` if omitted.
    :return: Exit code: ``0`` success, ``1`` request or lookup error, ``130``
        interrupted. Wrong usage exits with ``2`` through :class:`SystemExit`.

    **Usage**

    .. code-block:: python

        from wttd.cli import main

        exit_code = main(["top", "--json"])
    """
    args = build_parser().parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(errors="replace")
    options: dict[str, Any] = {"timeout": args.timeout}
    if args.user_agent:
        options["user_agent"] = args.user_agent
    try:
        with WttdClient(**options) as client:
            args.handler(client, args)
    except KeyboardInterrupt:
        return 130
    except (WttdError, ValueError, OSError) as error:
        if args.json:
            print_json({"ok": False, "error": error_dict(error)})
            return 1
        print(f"wttd: error: {error}", file=sys.stderr)
        return 1
    return 0
