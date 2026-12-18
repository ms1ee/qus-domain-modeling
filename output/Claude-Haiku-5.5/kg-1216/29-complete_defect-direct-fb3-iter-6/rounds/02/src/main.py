"""Command-line entry point for the food delivery dispatch simulator.

Run from the project root with::

    python src/main.py [--config dispatch_config.json] [--log-level WARNING]

Each tick advances the simulated clock by one unit. Ticks advance when the
``start`` command runs an order to completion or when ``tick [n]`` is entered.
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
from typing import Sequence

import globalvar
from display import DisplayManager
from input_manager import InputManager
from order import OrderManager, find_best_rider_for_order
from order_model import Order, grid_index, manhattan
from system import DEFAULT_CONFIG, SystemManager, init_system

logger = logging.getLogger("dispatch")

DEFAULT_CONFIG_FILE = "dispatch_config.json"
MAX_TICK_COMMAND = 1000
PROMPT = "dispatch> "

BANNER = """\
==============================================
 Food Delivery Order Dispatch Simulator
 Type 'help' for commands. Map 800x800, 8x8 grid.
=============================================="""

HELP_TEXT = """\
Commands (shortcut in brackets):
  start [rx ry cx cy]  (s)   Create an order; prompts if no coordinates given.
                              Runs the simulation until the order is delivered.
  status               (st)  Funds, riders and their current orders.
  orders               (o)   Table of all orders.
  riders               (r)   Event log of every rider.
  map                  (m)   ASCII map with riders, restaurants and customers.
  tick [n]             (t)   Advance the simulation by n ticks (default 1).
  save [file]                Save state to JSON.
  load [file]                Load state from JSON.
  history              (hist) Show command history. Use !! or !n to repeat.
  help                 (h)   Show this help.
  quit                 (q)   Exit (alias: exit)."""


class DispatchApp:
    """Interactive front end that wires together the simulator modules."""

    def __init__(self, config_path: str | None = None) -> None:
        """Initialise the system and all helper managers.

        Args:
            config_path: Optional JSON configuration file.
        """
        self.system: SystemManager = init_system(config_path)
        self.orders = OrderManager(self.system)
        self.display = DisplayManager()
        self.inputs = InputManager()
        self._handlers = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "tick": self.cmd_tick,
            "save": self.cmd_save,
            "load": self.cmd_load,
            "history": self.cmd_history,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
        }

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------
    def run(self) -> None:
        """Run the interactive command loop until the system stops."""
        print(BANNER)
        while self.system.running:
            try:
                line = self.inputs.read_line(PROMPT)
            except EOFError:
                print()
                break
            except KeyboardInterrupt:
                print("\nUse 'quit' to exit.")
                continue
            if not line:
                continue
            self.execute(line)
        print("Goodbye.")

    def execute(self, line: str) -> None:
        """Parse and run one command line with error recovery.

        Args:
            line: Raw user input.
        """
        try:
            expanded = self.inputs.expand(line)
        except ValueError as exc:
            print(f"Error: {exc}")
            return
        if not expanded:
            return
        self.inputs.record(expanded)
        word, args = InputManager.parse(expanded)
        command = self.inputs.resolve(word)
        if command is None:
            print(f"Unknown command '{word}'. Type 'help' for a list of commands.")
            return
        try:
            self._handlers[command](args)
        except ValueError as exc:
            print(f"Invalid input: {exc}")
        except Exception as exc:  # error recovery: keep the simulation alive
            logger.exception("Unexpected error while running '%s'", command)
            print(f"Unexpected error: {exc}. Running consistency checks...")
            for issue in self.orders.check_consistency():
                print(f"  repaired: {issue}")
            print("System state restored where possible.")

    # ------------------------------------------------------------------
    # Command handlers
    # ------------------------------------------------------------------
    def cmd_start(self, args: Sequence[str]) -> None:
        """Create an order, recruit if eligible, assign and run it to completion."""
        tokens = list(args)
        if not tokens:
            prompt = "Enter restaurant_x restaurant_y customer_x customer_y: "
            tokens = self.inputs.read_line(prompt).replace(",", " ").split()
        coords = InputManager.parse_coordinates(tokens)

        order = self.orders.create_order(coords)
        r_cell = grid_index(order.input_restaurant[0], order.input_restaurant[1])
        c_cell = grid_index(order.input_customer[0], order.input_customer[1])
        print(
            f"Order #{order.id} created.\n"
            f"  Restaurant: input {order.input_restaurant} -> grid cell {r_cell} "
            f"-> centre {order.res_pos}\n"
            f"  Customer  : input {order.input_customer} -> grid cell {c_cell} "
            f"-> centre {order.cus_pos}"
        )

        new_rider = self.system.recruit_if_eligible()
        if new_rider is not None:
            print(
                f"New rider #{new_rider.rider_id} was added "
                f"(funds now {self.system.funds})."
            )
        else:
            print(
                f"No new rider added (funds {self.system.funds}, "
                f"recruit threshold {self.system.config_value('recruit_threshold')})."
            )

        candidate = find_best_rider_for_order(order)
        rider = self.orders.assign(order)
        if rider is None:
            print(
                "No rider is available. The order is queued and will be assigned "
                "automatically once a rider is recruited (use 'tick' to advance time)."
            )
            return
        print(
            f"Assigned to rider #{rider.rider_id} "
            f"(distance to restaurant {manhattan(rider.position(), order.res_pos)} units"
            f"{', closest candidate' if candidate is rider else ''})."
        )

        limit = int(self.system.config_value("max_ticks_per_order"))
        elapsed = self.orders.run_until_completed(order, limit)
        if elapsed is None:
            print(
                f"Order #{order.id} is still in progress after {limit} ticks "
                f"(status: {order.status}). Use 'status' or 'tick' to continue."
            )
            return

        print(
            f"Order #{order.id} delivered by rider #{order.rider_id}.\n"
            f"  Timing   : created tick {order.start_tick}, picked up tick "
            f"{order.picked_up_tick}, delivered tick {order.complete_tick} "
            f"({order.time_taken} ticks total)\n"
            f"  Distance : {order.distance} units | Efficiency: {order.efficiency} "
            f"units/tick | Rider speed: {rider.speed} units/tick\n"
            f"  Fee      : {order.delivery_fee()} credited | Funds now {self.system.funds}"
        )
        print(self.display.render_route_map(rider, order))

    def cmd_status(self, _args: Sequence[str]) -> None:
        """Show funds, rider count and per-rider state and orders."""
        print(
            self.display.render_status(
                self.system.funds,
                self.system.riders,
                self.orders.pending_orders(),
                self.system.current_tick,
            )
        )

    def cmd_orders(self, _args: Sequence[str]) -> None:
        """Show the details of every order."""
        print(self.display.render_orders(self.orders.all_orders))

    def cmd_riders(self, _args: Sequence[str]) -> None:
        """Show the recorded status-change log for all riders."""
        print(self.display.render_riders(self.system.riders))

    def cmd_map(self, _args: Sequence[str]) -> None:
        """Show the ASCII map with riders and active orders."""
        print(
            self.display.render_map(
                riders=self.system.riders,
                orders=self.orders.active_orders(),
            )
        )

    def cmd_tick(self, args: Sequence[str]) -> None:
        """Advance the simulation by one or more ticks.

        Raises:
            ValueError: If the count is not an integer between 1 and 1000.
        """
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError as exc:
                raise ValueError(f"tick count '{args[0]}' is not an integer") from exc
        if not 1 <= count <= MAX_TICK_COMMAND:
            raise ValueError(f"tick count must be between 1 and {MAX_TICK_COMMAND}")
        before = sum(1 for o in self.orders.all_orders if o.status == Order.COMPLETED)
        for _ in range(count):
            self.orders.tick()
        after = sum(1 for o in self.orders.all_orders if o.status == Order.COMPLETED)
        print(
            f"Advanced {count} tick(s). Now at tick {self.system.current_tick}; "
            f"funds {self.system.funds}; riders {self.system.rider_count()}; "
            f"orders delivered this session {after} (+{after - before}); "
            f"pending {len(self.orders.pending_orders())}."
        )

    def cmd_save(self, args: Sequence[str]) -> None:
        """Save the complete state to a JSON file."""
        path = self.system.save_state(args[0] if args else None)
        print(f"State saved to {path}.")

    def cmd_load(self, args: Sequence[str]) -> None:
        """Load state from a JSON file, replacing the current state.

        Raises:
            ValueError: If the file cannot be read or parsed.
        """
        try:
            path = self.system.load_state(args[0] if args else None)
        except OSError as exc:
            raise ValueError(f"cannot read state file: {exc}") from exc
        print(f"State loaded from {path}.")

    def cmd_history(self, _args: Sequence[str]) -> None:
        """Print the command history with 1-based indices."""
        history = self.inputs.history
        if not history:
            print("History is empty.")
            return
        for index, command in enumerate(history, start=1):
            print(f"  {index:>3}  {command}")

    def cmd_help(self, _args: Sequence[str]) -> None:
        """Print the command summary."""
        print(HELP_TEXT)

    def cmd_quit(self, _args: Sequence[str]) -> None:
        """Stop the main loop."""
        self.system.stop()


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Parse command-line options.

    Args:
        argv: Argument list (defaults to ``sys.argv[1:]``).

    Returns:
        Parsed namespace with ``config`` and ``log_level``.
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--config", default=None, help="JSON configuration file")
    parser.add_argument(
        "--log-level",
        default=os.environ.get("DISPATCH_LOG_LEVEL", "WARNING"),
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="logging verbosity written to stderr",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    """Program entry point.

    Args:
        argv: Optional argument list for testing.

    Returns:
        Process exit code.
    """
    args = parse_args(argv)
    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        stream=sys.stderr,
    )
    config_path = args.config
    if config_path is None and os.path.exists(DEFAULT_CONFIG_FILE):
        config_path = DEFAULT_CONFIG_FILE
    app = DispatchApp(config_path)
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
