"""VantageOS command line: demos, sessions, health, tools, eval, bench, serve."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys


def _runtime():
    from multimodal_os import MultimodalOS

    async def _init() -> object:
        runtime = MultimodalOS()
        await runtime.initialize()
        return runtime

    return asyncio.run(_init())


def cmd_demo(args: argparse.Namespace) -> int:
    from src.cli.demo import run_demo

    summary = asyncio.run(run_demo(args.vertical, manual_approval=args.manual))
    print(f"\nDone: {json.dumps(summary)}")
    return 0


def cmd_session_start(args: argparse.Namespace) -> int:
    async def _run() -> None:
        from multimodal_os import MultimodalOS

        runtime = MultimodalOS()
        await runtime.initialize()
        try:
            session = await runtime.start_session(user_id=args.user, vertical=args.vertical)
            print(json.dumps(session.to_dict(), indent=2))
        finally:
            await runtime.shutdown()

    asyncio.run(_run())
    return 0


def cmd_health(args: argparse.Namespace) -> int:
    async def _run() -> None:
        from multimodal_os import MultimodalOS

        runtime = MultimodalOS()
        await runtime.initialize()
        try:
            print(json.dumps({"health": runtime.health(), "ready": runtime.ready()}, indent=2))
        finally:
            await runtime.shutdown()

    asyncio.run(_run())
    return 0


def cmd_tools(args: argparse.Namespace) -> int:
    async def _run() -> None:
        from multimodal_os import MultimodalOS

        runtime = MultimodalOS()
        await runtime.initialize()
        try:
            print(json.dumps(runtime.list_tools(args.vertical), indent=2))
        finally:
            await runtime.shutdown()

    asyncio.run(_run())
    return 0


def cmd_verticals(args: argparse.Namespace) -> int:
    from multimodal_os import MultimodalOS

    print(json.dumps(MultimodalOS().list_verticals(), indent=2))
    return 0


def cmd_eval(args: argparse.Namespace) -> int:
    from src.eval.runner import run_eval

    report = asyncio.run(run_eval())
    print(json.dumps(report, indent=2))
    return 0 if report.get("failures", 0) == 0 else 1


def cmd_bench(args: argparse.Namespace) -> int:
    from scripts.bench import run_bench

    report = asyncio.run(run_bench(iterations=args.n))
    print(json.dumps(report, indent=2))
    return 0


def cmd_serve(args: argparse.Namespace) -> int:
    import uvicorn

    uvicorn.run("src.api.app:create_app", factory=True, host=args.host, port=args.port)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="vantageos", description="VantageOS multimodal runtime")
    sub = parser.add_subparsers(dest="command", required=True)

    demo = sub.add_parser("demo", help="Run an offline vertical demo")
    demo.add_argument(
        "vertical",
        nargs="?",
        default="field-technician",
        choices=["field-technician", "clinician", "creative", "sales"],
    )
    demo.add_argument("--manual", action="store_true", help="Ask before approving")
    demo.set_defaults(func=cmd_demo)

    start = sub.add_parser("session", help="Session commands")
    start_sub = start.add_subparsers(dest="session_command", required=True)
    s_start = start_sub.add_parser("start", help="Start a session")
    s_start.add_argument("--user", default="demo_user")
    s_start.add_argument("--vertical", default="field_technician")
    s_start.set_defaults(func=cmd_session_start)

    health = sub.add_parser("health", help="Show runtime health")
    health.set_defaults(func=cmd_health)

    tools = sub.add_parser("tools", help="Tool commands")
    tools_sub = tools.add_subparsers(dest="tools_command", required=True)
    t_list = tools_sub.add_parser("list", help="List tools")
    t_list.add_argument("--vertical", default=None)
    t_list.set_defaults(func=cmd_tools)

    verticals = sub.add_parser("verticals", help="Vertical commands")
    verticals_sub = verticals.add_subparsers(dest="verticals_command", required=True)
    v_list = verticals_sub.add_parser("list", help="List verticals")
    v_list.set_defaults(func=cmd_verticals)

    evaluation = sub.add_parser("eval", help="Run the evaluation harness")
    evaluation.set_defaults(func=cmd_eval)

    bench = sub.add_parser("bench", help="Run the latency benchmark")
    bench.add_argument("--n", type=int, default=20)
    bench.set_defaults(func=cmd_bench)

    serve = sub.add_parser("serve", help="Serve the HTTP API")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8000)
    serve.set_defaults(func=cmd_serve)
    return parser


def main(argv: list[str] | None = None) -> None:
    parser = build_parser()
    args = parser.parse_args(argv if argv is not None else sys.argv[1:])
    code = args.func(args)
    if code:
        sys.exit(code)


if __name__ == "__main__":
    main()
