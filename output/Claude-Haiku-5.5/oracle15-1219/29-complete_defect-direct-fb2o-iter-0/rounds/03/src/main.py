"""Command-line entry point for the food delivery dispatch simulator.

Run with:  python src/main.py [--config FILE] [--save FILE] [--log-level LEVEL]
"""

import argparse
import logging
import sys
from typing import Callable, Dict, List, Optional, Sequence

import config
import globalvar
from display import DisplayManager
from input_manager import InputError, InputManager
from order import OrderManager
from system import SystemManager

logger = logging.getLogger("dispatch")

DEFAULT_SAVE_PATH = "state.json"
MAX_TICK_COMMAND = 10000


class DispatchApp:
    """Interactive command loop tying all modules together."""

    def __init__(self, config_path: Optional[str] = None, save_path: Optional[str] = None) -> None:
        """Load configuration and build the subsystems.

        Args:
            config_path: Optional JSON configuration file.
            save_path: Optional path to save the state to on exit.
        """
        self.cfg = config.load_config(config_path)
        self.system = SystemManager(self.cfg)
        self.orders = OrderManager()
        self.display = DisplayManager(
            map_size=int(self.cfg["map_size"]),
        )
        self.input = InputManager()
        self.save_path = save_path
        self.max_ticks = int(self.cfg["max_ticks_per_order"])
        self.handlers: Dict[str, Callable[[List[str]], None]] = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "tick": self.cmd_tick,
            "save": self.cmd_save,
            "history": self.cmd_history,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
            "exit": self.cmd_quit,
        }

    # ------------------------------------------------------------------ #
    # Main loop
    # ------------------------------------------------------------------ #
    def run(self) -> None:
        """Run the read-evaluate-print loop until quit or end of input."""
        print("Food Delivery Dispatch Simulator (8x8 grid, 800x800 units)")
        print("Type 'help' for commands, 'quit' to exit.")
        while self.system.is_running:
            try:
                line = self.input.read_line("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            try:
                cmd, args = self.input.parse(line)
                if not cmd:
                    continue
                self.handlers[cmd](args)
            except InputError as exc:
                print(f"Input error: {exc}")
            except EOFError:
                print()
                break
            except KeyboardInterrupt:
                print()
                break
            except Exception as exc:  # error recovery: keep the system alive
                logger.exception("command failed")
                print(f"Error: {exc}. Attempting state recovery...")
                repairs = self.system.repair()
                print(f"Recovery finished ({repairs} repair(s)).")
        self.shutdown()

    def shutdown(self) -> None:
        """Save state if a save path was configured."""
        if self.save_path:
            try:
                self.save(self.save_path)
                print(f"State saved to {self.save_path}.")
            except OSError as exc:
                print(f"Could not save state: {exc}")
        print("Goodbye.")

    def save(self, path: str) -> None:
        """Write configuration, system state and order history to JSON."""
        data = {
            "config": self.cfg,
            "system": self.system.snapshot(),
            "orders": self.orders.snapshot(),
        }
        config.save_json(path, data)

    # ------------------------------------------------------------------ #
    # Commands
    # ------------------------------------------------------------------ #
    def cmd_start(self, args: List[str]) -> None:
        """Place an order, dispatch it and run the simulation until delivered."""
        restaurant, customer = self.input.read_order_points(args)
        order = self.orders.create_order(restaurant, customer)
        print(f"Order #{order.id} created.")
        print(f"  Restaurant: input {order.raw_restaurant}, "
              f"grid cell {self.display_cell(order.res_pos)}, centre {order.res_pos}")
        print(f"  Customer:   input {order.raw_customer}, "
              f"grid cell {self.display_cell(order.cus_pos)}, centre {order.cus_pos}")

        new_riders = self.system.recruit_if_eligible()
        if new_riders:
            for rider in new_riders:
                print(f"New rider added: #{rider.rider_id} (status idle).")
        else:
            print(f"No new rider added (funds {self.system.funds}).")

        rider = self.orders.assign(order)
        if rider is None:
            print("No rider available: order queued as pending. "
                  "Use 'tick' to advance time.")
            return
        print(f"Assigned to rider #{rider.rider_id} "
              f"(speed {rider.speed} units/tick).")

        finished = self._run_until_done(order)
        if not finished:
            print(f"Order #{order.id} not completed within "
                  f"{self.max_ticks} ticks; use 'status' to inspect.")
            return
        print(self.display.format_route_summary(order, rider))
        print("Route map:")
        print(self.display.render_map(riders=[rider], orders=[order], routes=[order.route]))

    def cmd_status(self, args: List[str]) -> None:
        """Print funds, rider count and each rider's state and orders."""
        problems = self.system.check_consistency()
        print(self.display.format_status(self.system.funds, self.system.riders, problems))

    def cmd_orders(self, args: List[str]) -> None:
        """Print a table with all orders."""
        print(self.display.format_orders(self.orders.orders))

    def cmd_riders(self, args: List[str]) -> None:
        """Print the status-change log of every rider."""
        print(self.display.format_rider_log(self.system.riders))

    def cmd_map(self, args: List[str]) -> None:
        """Print the ASCII map with riders and active orders."""
        active = self.orders.active_orders()
        print(self.display.render_map(
            riders=self.system.riders,
            orders=active,
            routes=[o.route for o in active if o.route],
        ))

    def cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation by one or more ticks."""
        count = 1
        if args:
            count = self.input.parse_int(args[0], "tick count")
            if not 1 <= count <= MAX_TICK_COMMAND:
                raise InputError(f"tick count must be between 1 and {MAX_TICK_COMMAND}")
        for _ in range(count):
            completed = self.system.step(self.orders)
            for order in completed:
                print(f"Tick {self.system.current_tick}: order #{order.id} delivered.")
        print(f"Current tick: {self.system.current_tick}, funds: {self.system.funds}")

    def cmd_save(self, args: List[str]) -> None:
        """Save the state to JSON (optional path argument)."""
        path = args[0] if args else (self.save_path or DEFAULT_SAVE_PATH)
        self.save(path)
        print(f"State saved to {path}.")

    def cmd_history(self, args: List[str]) -> None:
        """List previously entered commands."""
        if not self.input.history:
            print("No history yet.")
            return
        for index, entry in enumerate(self.input.history, start=1):
            print(f"  {index:>3}  {entry}")

    def cmd_help(self, args: List[str]) -> None:
        """Print the command help."""
        print(InputManager.help_text())

    def cmd_quit(self, args: List[str]) -> None:
        """Stop the main loop."""
        self.system.stop()

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    def display_cell(self, point: Sequence[int]) -> str:
        """Return the 'col,row' grid cell label for a coordinate."""
        return f"({point[0] // 100},{point[1] // 100})"

    def _run_until_done(self, order) -> bool:
        """Advance ticks until ``order`` is completed or the limit is reached."""
        for _ in range(self.max_ticks):
            self.system.step(self.orders)
            if order.status == "completed":
                return True
        return False


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Parse arguments, configure logging and run the application.

    Returns:
        Process exit code.
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--config", help="JSON file with system parameters")
    parser.add_argument("--save", help="JSON file to save state to on exit")
    parser.add_argument("--log-level", default="WARNING",
                        help="logging level (DEBUG, INFO, WARNING, ERROR)")
    parser.add_argument("--log-file", help="write logs to this file")
    args = parser.parse_args(argv)

    level = getattr(logging, args.log_level.upper(), logging.WARNING)
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        filename=args.log_file,
    )
    app = DispatchApp(config_path=args.config, save_path=args.save)
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
