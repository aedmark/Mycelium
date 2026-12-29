"""One-command CLI launcher for the Mycelium Network (P7-02).

Uses string ASGI targets (`"hub:app"`, `"lichen.api:app"`, etc.) so `mycelium/`
never imports from the fruiting bodies (INV-001).
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import Callable, Sequence

TARGET_APPS: dict[str, str] = {
    "hub": "mycelium_hub.app:app",
    "serve": "mycelium_hub.app:app",
    "core": "mycelium.api:app",
    "lichen": "lichen.api:app",
    "muscaria": "muscaria.api:app",
    "spore": "spore.api:app",
}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mycelium",
        description="Boot the Mycelium Network Hub, run a single fruiting body, or check substrate readiness.",
    )
    parser.add_argument(
        "command",
        nargs="?",
        default="hub",
        choices=["hub", "serve", "core", "lichen", "muscaria", "spore", "doctor"],
        help="What to run (default: hub).",
    )
    parser.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1).")
    parser.add_argument("--port", type=int, default=42069, help="Bind port (default: 42069).")
    parser.add_argument(
        "--workspace",
        default=None,
        help="Enable Spore's jailed workspace sandbox rooted at PATH (sets SPORE_WORKSPACE).",
    )
    parser.add_argument(
        "--verify-cmd",
        default=None,
        help=(
            "Optional verification command for Spore /confirm rollback, checked by the same policy as "
            "/test (pytest, ruff, mypy, node --test, cargo, go; sets SPORE_VERIFY_CMD)."
        ),
    )
    parser.add_argument(
        "--no-probe",
        action="store_true",
        help="For 'doctor': skip the live 8-token Ollama chat probe.",
    )
    return parser


def _default_run_server(target: str, host: str, port: int) -> None:
    import uvicorn

    uvicorn.run(target, host=host, port=port)


def _default_run_doctor(probe_chat: bool) -> int:
    from .doctor import render_report, run_doctor

    checks = run_doctor(probe_chat=probe_chat)
    print(render_report(checks))
    return 1 if any(c.status == "FAIL" for c in checks) else 0


def main(
    argv: Sequence[str] | None = None,
    *,
    run_server: Callable[[str, str, int], None] | None = None,
    run_doctor_fn: Callable[[bool], int] | None = None,
) -> int:
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

    if args.command == "doctor":
        fn = run_doctor_fn or _default_run_doctor
        return fn(not args.no_probe)

    if args.workspace is not None:
        ws = Path(args.workspace).expanduser().resolve()
        if not ws.exists() or not ws.is_dir():
            print(f"[mycelium] Error: --workspace path is not an existing directory: {args.workspace}", file=sys.stderr)
            return 2
        os.environ["SPORE_WORKSPACE"] = str(ws)

    if args.verify_cmd is not None:
        os.environ["SPORE_VERIFY_CMD"] = args.verify_cmd.strip()

    target = TARGET_APPS[args.command]
    url = f"http://{args.host}:{args.port}"
    print(f"[mycelium] Starting {args.command} ({target}) at {url}")
    if os.environ.get("SPORE_WORKSPACE"):
        print(f"[mycelium] Spore sandbox jailed to: {os.environ['SPORE_WORKSPACE']}")
    runner = run_server or _default_run_server
    runner(target, args.host, args.port)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
