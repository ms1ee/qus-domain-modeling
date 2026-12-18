"""Command-line entry point for the food delivery dispatch simulator.

Run from the project root with ``python src/main.py`` (optionally
``--config path/to/config.json``). Each ``start`` command submits an order and
advances the simulation until the order is delivered. ``tick [n]`` advances
time manually. Other commands display status, orders, rider logs and the map.
"""

from __future__ import annotations

import argparse
import logging
import sys
from typing import Callable

import globalvar
from config import load_config, save_default_config, save_json
from display import DisplayManager
from input_manager import InputError, InputManager
from order_model import STATUS_COMPLETED
from system import SystemManager, init_system

logger = logging.getLogger("dispatch")

MAX_MANUAL_TICKS = 1000

HELP_TEXT = """Commands (aliases in brackets):
  start [rx ry cx cy] [s]  Submit an order: restaurant x y, then customer x y
                           (0-800). Prompts if omitted. Simulates until delivered.
  status [st]              Funds, riders (state, position, orders), active orders.
  orders [o]               Table of all orders with times, distance and rider.
  riders [r]               Log of every rider status change.
  map [m]                  ASCII map with riders (R), restaurants (S), customers (C).
  tick [n] [t]             Advance the simulation by n ticks (default 1).
  history [h]              Show previously entered commands.
  help [?]                 Show this help.
  quit [q] / exit [x]      Save a snapshot and exit."""


class DispatchApp:
    """Interactive application that dispatches user commands to handlers."""

    def __init__(self, config: dict, state_path: str) -> None:
        """Create the application.

        Args:
            config: Loaded system configuration.
            state_path: File where the snapshot is written on exit.
        """
        self.config = config
        self.state_path = state_path
        self.system = SystemManager()
        self.display = DisplayManager()
        self.input = InputManager()
        self._handlers: dict[str, Callable[[list[str]], None]] = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "tick": self.cmd_tick,
            "history": self.cmd_history,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
            "exit": self.cmd_quit,
        }

    def run(self) -> None:
        """Run the main loop until the running flag is cleared."""
        print("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while globalvar.get_value("running", True):
            line = self.input.read_line()
            if not line:
                continue
            try:
                self.execute(line)
                self.input.record(line)
            except InputError as exc:
                print(f"Input error: {exc}")
            except Exception:  # error recovery: never crash the simulator
                logger.exception("Unexpected failure while executing %r", line)
                print("An unexpected error occurred. System state has been checked and repaired.")
                for problem in self.system.repair():
                    print(f"  repaired: {problem}")
        print("Goodbye.")

    def execute(self, line: str) -> None:
        """Parse and run one command line.

        Args:
            line: Raw command text.

        Raises:
            InputError: If the command or its arguments are invalid.
        """
        name, args = self.input.parse_command(line)
        self._handlers[name](args)

    # ----- command handlers -------------------------------------------
    def cmd_start(self, args: list[str]) -> None:
        """Submit an order and simulate until it is delivered.

        Args:
            args: Optional four coordinate tokens.
        """
        coords = self.input.parse_coordinates(args) if args else self.input.prompt_coordinates()
        riders_before = len(self.system.get_riders())
        order = self.system.submit_order(coords[:2], coords[2:])
        rider = self.system.get_rider(order.rider_id)
        trace = [(rider.x, rider.y)]
        limit = int(self.config["max_ticks_per_order"])
        ticks = 0
        while order.status != STATUS_COMPLETED and ticks < limit:
            self.system.tick()
            ticks += 1
            if order.status == STATUS_COMPLETED or (rider.orders and rider.orders[0] is order):
                trace.append((rider.x, rider.y))
        new_rider = len(self.system.get_riders()) > riders_before
        if order.status != STATUS_COMPLETED:
            print(f"Warning: order #{order.id} not delivered within {limit} ticks; it remains active.")
        print(self.display.render_route_report(order, rider, trace, new_rider, ticks))

    def cmd_status(self, args: list[str]) -> None:
        """Print the system status snapshot.

        Args:
            args: Ignored.
        """
        active = [o for o in self.system.get_orders() if o.status != STATUS_COMPLETED]
        print(
            self.display.render_status(
                tick=self.system.current_tick(),
                funds=self.system.funds(),
                riders=self.system.get_riders(),
                active_orders=active,
                problems=self.system.check_consistency(),
            )
        )

    def cmd_orders(self, args: list[str]) -> None:
        """Print the order table.

        Args:
            args: Ignored.
        """
        print(self.display.render_orders(self.system.get_orders()))

    def cmd_riders(self, args: list[str]) -> None:
        """Print the rider status-change log.

        Args:
            args: Ignored.
        """
        print(self.display.render_rider_log(self.system.get_riders()))

    def cmd_map(self, args: list[str]) -> None:
        """Print the current map with riders and active orders.

        Args:
            args: Ignored.
        """
        active = [o for o in self.system.get_orders() if o.status != STATUS_COMPLETED]
        print(self.display.render_map(riders=self.system.get_riders(), orders=active))

    def cmd_tick(self, args: list[str]) -> None:
        """Advance the simulation manually.

        Args:
            args: Optional number of ticks (1-1000).

        Raises:
            InputError: If the count is invalid.
        """
        count = 1
        if args:
            if len(args) != 1:
                raise InputError("usage: tick [n]")
            count = InputManager.parse_int(args[0], "tick count")
            if not 1 <= count <= MAX_MANUAL_TICKS:
                raise InputError(f"tick count must be between 1 and {MAX_MANUAL_TICKS}")
        for _ in range(count):
            self.system.tick()
        print(
            f"Advanced {count} tick(s). Current tick: {self.system.current_tick()}, "
            f"funds: {self.system.funds()}, riders: {len(self.system.get_riders())}"
        )

    def cmd_history(self, args: list[str]) -> None:
        """Print the command history.

        Args:
            args: Ignored.
        """
        if not self.input.history:
            print("No commands entered yet.")
            return
        for index, line in enumerate(self.input.history, start=1):
            print(f"{index:>4}  {line}")

    def cmd_help(self, args: list[str]) -> None:
        """Print the command help.

        Args:
            args: Ignored.
        """
        print(HELP_TEXT)

    def cmd_quit(self, args: list[str]) -> None:
        """Save a snapshot and stop the main loop.

        Args:
            args: Ignored.
        """
        globalvar.set_value("running", False)
        try:
            save_json(self.state_path, self.system.snapshot())
            print(f"State saved to {self.state_path}.")
        except OSError as exc:
            logger.error("Cannot save state to %s: %s", self.state_path, exc)
            print(f"Warning: could not save state: {exc}")


def main(argv: list[str] | None = None) -> int:
    """Program entry point.

    Args:
        argv: Command-line arguments (defaults to ``sys.argv[1:]``).

    Returns:
        Process exit code.
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--config", default="dispatch_config.json", help="JSON configuration file")
    parser.add_argument(
        "--log-level",
        default="WARNING",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="log verbosity",
    )
    args = parser.parse_args(argv)

    config = load_config(args.config)
    save_default_config(args.config)
    try:
        logging.basicConfig(
            filename=config["log_file"],
            level=getattr(logging, args.log_level),
            format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        )
    except OSError as exc:
        logging.basicConfig(level=logging.WARNING)
        logger.warning("Cannot open log file %s: %s", config["log_file"], exc)

    init_system(config)
    app = DispatchApp(config, config["state_file"])
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
