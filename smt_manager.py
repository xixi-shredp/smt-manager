#!/usr/bin/env python3
"""Rich terminal UI for viewing and toggling Linux SMT state."""

from __future__ import annotations

import argparse
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional, Sequence

from rich import box
from rich.console import Console
from rich.panel import Panel
from rich.prompt import Confirm, Prompt
from rich.table import Table
from rich.text import Text


SYSFS_SMT_DIR = Path("/sys/devices/system/cpu/smt")
TOGGLEABLE_CONTROL_STATES = {"on", "off"}


Runner = Callable[..., subprocess.CompletedProcess]


@dataclass(frozen=True)
class SmtStatus:
    available: bool
    enabled: Optional[bool]
    control: Optional[str]
    message: str

    @property
    def can_toggle(self) -> bool:
        return (
            self.available
            and self.enabled is not None
            and self.control in TOGGLEABLE_CONTROL_STATES
        )

    @property
    def toggle_target(self) -> Optional[bool]:
        if not self.can_toggle or self.enabled is None:
            return None
        return not self.enabled

    @property
    def state_label(self) -> str:
        if not self.available or self.enabled is None:
            return "Unavailable"
        return "Enabled" if self.enabled else "Disabled"


def read_smt_status(sysfs_path: Path = SYSFS_SMT_DIR) -> SmtStatus:
    active_path = sysfs_path / "active"
    control_path = sysfs_path / "control"

    try:
        active_raw = active_path.read_text(encoding="utf-8").strip()
        control = control_path.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return SmtStatus(
            available=False,
            enabled=None,
            control=None,
            message="SMT sysfs controls are not available on this machine.",
        )
    except PermissionError as exc:
        return SmtStatus(
            available=False,
            enabled=None,
            control=None,
            message=f"SMT status cannot be read: {exc}",
        )

    if active_raw not in {"0", "1"}:
        return SmtStatus(
            available=True,
            enabled=None,
            control=control,
            message=f"Unexpected SMT active value: {active_raw!r}.",
        )

    enabled = active_raw == "1"
    if control not in TOGGLEABLE_CONTROL_STATES:
        return SmtStatus(
            available=True,
            enabled=enabled,
            control=control,
            message=f"SMT control state is {control!r}; toggling is unavailable.",
        )

    return SmtStatus(
        available=True,
        enabled=enabled,
        control=control,
        message=f"SMT is currently {'enabled' if enabled else 'disabled'}.",
    )


def target_control_value(enabled: bool) -> str:
    return "on" if enabled else "off"


def set_smt_enabled(
    enabled: bool,
    sysfs_path: Path = SYSFS_SMT_DIR,
    runner: Runner = subprocess.run,
) -> subprocess.CompletedProcess:
    value = target_control_value(enabled)
    control_path = sysfs_path / "control"
    return runner(
        ["sudo", "tee", str(control_path)],
        input=f"{value}\n",
        text=True,
        check=True,
        stdout=subprocess.DEVNULL,
    )


def status_style(status: SmtStatus) -> str:
    if not status.available or status.enabled is None:
        return "yellow"
    return "green" if status.enabled else "red"


def render_status(console: Console, status: SmtStatus) -> None:
    table = Table.grid(padding=(0, 2))
    table.add_column(style="bold")
    table.add_column()
    table.add_row("State", Text(status.state_label, style=status_style(status)))
    table.add_row("Control", status.control or "n/a")
    table.add_row("Message", status.message)

    actions = Table(box=box.SIMPLE, show_header=False, expand=False)
    actions.add_column("Key", style="bold cyan", justify="center", width=4)
    actions.add_column("Action")

    if status.can_toggle and status.toggle_target is not None:
        action = "Enable SMT" if status.toggle_target else "Disable SMT"
        actions.add_row("t", action)
    actions.add_row("r", "Refresh")
    actions.add_row("q", "Quit")

    console.print(
        Panel(
            table,
            title="SMT Manager",
            border_style=status_style(status),
            expand=False,
        )
    )
    console.print(actions)


def prompt_for_action(status: SmtStatus) -> str:
    choices = ["r", "q"]
    if status.can_toggle:
        choices.insert(0, "t")
    return Prompt.ask("Select action", choices=choices, default="q")


def wait_for_enter() -> None:
    input("Press Enter to continue...")


def run_ui(sysfs_path: Path = SYSFS_SMT_DIR, console: Optional[Console] = None) -> int:
    console = console or Console()

    while True:
        console.clear()
        status = read_smt_status(sysfs_path)
        render_status(console, status)
        action = prompt_for_action(status)

        if action == "q":
            return 0
        if action == "r":
            continue
        if action != "t" or status.toggle_target is None:
            continue

        desired_state = status.toggle_target
        verb = "enable" if desired_state else "disable"
        if not Confirm.ask(f"Use sudo to {verb} SMT?", default=False):
            continue

        console.print("sudo may ask for your password in this terminal.", style="yellow")
        try:
            set_smt_enabled(desired_state, sysfs_path)
        except FileNotFoundError:
            console.print("sudo command was not found.", style="bold red")
        except subprocess.CalledProcessError as exc:
            console.print(f"Failed to {verb} SMT: {exc}", style="bold red")
        else:
            console.print(f"Requested SMT {target_control_value(desired_state)!r}.", style="green")
            continue
        wait_for_enter()


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Show and toggle Linux SMT state with a Rich terminal UI.",
    )
    parser.add_argument(
        "--sysfs",
        type=Path,
        default=SYSFS_SMT_DIR,
        help=f"SMT sysfs directory (default: {SYSFS_SMT_DIR})",
    )
    parser.add_argument(
        "--status",
        action="store_true",
        help="print SMT status once and exit without prompting",
    )
    return parser.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = parse_args(argv)
    console = Console()
    if args.status:
        render_status(console, read_smt_status(args.sysfs))
        return 0
    return run_ui(args.sysfs, console)


if __name__ == "__main__":
    raise SystemExit(main())
