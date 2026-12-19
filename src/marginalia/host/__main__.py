"""CLI entry: runner, webchat, scheduler, and startup checks."""

from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime
from pathlib import Path

from marginalia.host.config import HostConfig, load_host_config

_HELP_EPILOG = """\
Components (start each in its own process):

  1. python -m marginalia.host --config <host.yaml> runner
  2. python -m marginalia.host --config <host.yaml> webchat
  3. python -m marginalia.host --config <host.yaml> scheduler

The example config writes runtime state under examples/minimal-host/.state/.
ghdag settings (for example the models file) are read from .ghdag/ next to host.yaml.
"""


def _fail(reasons: list[str]) -> None:
    for line in reasons:
        print(line, file=sys.stderr)
    raise SystemExit(1)


def _run_runner(config: HostConfig) -> None:
    jobs_dir = config.jobs_dir
    jobs_dir.mkdir(parents=True, exist_ok=True)
    exec_path = jobs_dir / "exec.jsonl"
    exec_path.touch(exist_ok=True)
    os.execvp("ghdag", ["ghdag", "run", str(exec_path)])


def _run_webchat(config: HostConfig) -> None:
    from mltgnt.media import MediaBridge
    from mltgnt.media.webchat.app import create_app, serve
    from mltgnt.media.webchat.client import WebChatClient
    from mltgnt.media.webchat.config import WebChatMediaConfig

    from marginalia.host.turn import build_turn_handler

    root = config.webchat_dir
    media_config = WebChatMediaConfig(
        state_dir=root / "media-state",
        pending_dir=root / "media-pending",
        events_dir=root / "media-events",
        store_dir=root / "store",
        host="127.0.0.1",
        port=config.webchat_port,
    )
    for path in (
        media_config.state_dir,
        media_config.pending_dir,
        media_config.events_dir,
        media_config.store_dir,
    ):
        path.mkdir(parents=True, exist_ok=True)

    handler = build_turn_handler(config)
    client = WebChatClient(media_config)
    bridge = MediaBridge(client, handler, media_config)
    app = create_app(media_config, bridge)
    serve(app, media_config)


def _run_scheduler(config: HostConfig) -> None:
    from mltgnt.scheduler import PersonaScheduler

    from marginalia.host.callout_action import callout_action
    from marginalia.host.nightly import review_action
    from marginalia.host.turn import build_turn_handler
    from marginalia.host.watch import observe_action

    handler = build_turn_handler(config)
    state_dir = config.schedule_state_dir
    state_dir.mkdir(parents=True, exist_ok=True)
    scheduler = PersonaScheduler(
        None,
        state_dir=state_dir,
        yaml_path=config.schedule,
        repo_root=config.state_dir,
        persona_dir=config.agents_dir,
    )
    scheduler.register_action(
        "review",
        lambda job: review_action(job, handler=handler, config=config),
    )
    scheduler.register_action(
        "observe",
        lambda job: observe_action(job, handler=handler, config=config),
    )

    def _now() -> datetime:
        return datetime.now().astimezone()

    scheduler.register_action(
        "callout",
        lambda job: callout_action(job, handler=handler, config=config, now=_now),
    )
    scheduler.loop()


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description="Marginalia minimal host",
        epilog=_HELP_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--config", type=Path, required=True, help="Path to host.yaml")
    parser.add_argument(
        "component",
        choices=("runner", "webchat", "scheduler", "check"),
        help="Process to start (check runs startup validation only)",
    )
    args = parser.parse_args(argv)

    config_path = args.config.resolve()
    if not config_path.is_file():
        _fail([f"config file not found: {config_path}"])

    os.chdir(config_path.parent)

    from marginalia.host.checks import run_checks

    reasons = run_checks(config_path)
    if reasons:
        _fail(reasons)

    config = load_host_config(config_path)

    if args.component == "check":
        return

    if args.component == "runner":
        _run_runner(config)
    elif args.component == "webchat":
        _run_webchat(config)
    elif args.component == "scheduler":
        _run_scheduler(config)


if __name__ == "__main__":
    main()