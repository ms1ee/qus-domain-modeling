"""Command-line entry point for the food delivery dispatch simulator.

Run with ``python src/main.py`` (optionally ``--config path.json``).
"""

from __future__ import annotations

import argparse
import logging
import sys
from typing import Callable, Dict, List, Optional

import config
from display import DisplayManager
from grid import GridMap
from input_manager import InputManager
from order import OrderManager
from rider import Rider
from system import SystemManager, init_system

logger = logging.getLogger("dispatch")

MAX_TICKS_PER_COMMAND = 1000

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy]  (s)  Create an order: restaurant and customer coordinates
                             (0-800). Prompts if no coordinates are given.
  status               (st) Funds, every rider's state, location and orders.
  orders               (o)  All orders with time, distance, time taken, rider.
  riders               (r)  Every rider status change (spawn, accepted order,
                             arrived at merchant, delivered to customer).
  map                  (m)  ASCII map with riders and active orders.
  tick [n]             (t)  Advance the simulation by n ticks (default 1).
  save [path]          (sv) Save funds, riders, orders and settings as JSON.
  history              (hist) Show command history.
  !! / !n                   Repeat the last command / history entry n.
  help                 (h,?) Show this help.
  quit | exit          (q,x) Leave the program."""


class DispatchCLI:
    """Interactive command loop tying all modules together."""

    def __init__(
        self,
        input_manager: Optional[InputManager] = None,
        output: Optional[Callable[..., None]] = None,
    ) -> None:
        """Initialise the system and the user interface.

        Args:
            input_manager: Command reader (a default one if omitted).
            output: Function used to print text (``print`` by default).
        """
        self.system: SystemManager = init_system()
        self.orders = OrderManager()
        self.display = DisplayManager(GridMap())
        self.input = input_manager or InputManager()
        self._grid = GridMap()
        self._out = output or print
        self._handlers: Dict[str, Callable[[List[str]], None]] = {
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

    def say(self, text: str = "") -> None:
        """Print one block of text."""
        self._out(text)

    def run(self) -> None:
        """Run the main loop until the user quits or input ends."""
        self.say("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while self.system.running:
            try:
                line = self.input.read_command()
            except (EOFError, KeyboardInterrupt):
                self.say()
                break
            except ValueError as exc:
                self.say(f"Error: {exc}")
                continue

            if not line:
                continue
            name, args = self.input.parse_command(line)
            handler = self._handlers.get(name)
            if handler is None:
                self.say(f"Unknown command '{name}'. Type 'help' for the list.")
                continue
            try:
                handler(args)
            except ValueError as exc:
                self.say(f"Error: {exc}")
            except (EOFError, KeyboardInterrupt):
                self.say()
                break
            except Exception:
                logger.exception("command failed: %s", line)
                self.say("Unexpected internal error; the system state was preserved.")
        self.say("Goodbye.")

    def cmd_start(self, args: List[str]) -> None:
        """Create an order, assign it and show the rider's route."""
        if args:
            coords = InputManager.parse_coordinates(args)
        else:
            coords = self.input.read_coordinates()
            if coords is None:
                self.say("Order input cancelled.")
                return

        restaurant = self._grid.snap_location(coords[0], coords[1])
        customer = self._grid.snap_location(coords[2], coords[3])
        riders_before = len(self.system.riders)
        order = self.orders.create_order(coords[0:2], coords[2:4])
        rider = self.orders.assign_order(order)
        if rider is None:
            self.say("Order rejected: no rider available (insufficient funds to recruit).")
            return

        new_rider = len(self.system.riders) > riders_before
        self.say(f"Order #{order.id} accepted.")
        self.say(f"Restaurant grid point: ({restaurant.x}, {restaurant.y})")
        self.say(f"Customer grid point:   ({customer.x}, {customer.y})")
        if new_rider:
            self.say(f"New rider added: yes (rider {rider.rider_id})")
        else:
            self.say("New rider added: no")
        self.say(
            f"Assigned rider: {rider.rider_id} | speed {rider.speed} units/tick | "
            f"route {order.distance} units | estimated {order.estimated_time} ticks"
        )
        self.say(
            self.display.render_map(
                riders=[rider],
                orders=[order],
                route_start=rider.location,
                route_waypoints=rider.pending_waypoints(),
            )
        )

    def cmd_status(self, args: List[str]) -> None:
        """Show the system snapshot."""
        self.say(
            self.display.render_status(
                self.system.current_tick,
                self.system.funds,
                self.system.riders,
                self.system.check_consistency(),
            )
        )

    def cmd_orders(self, args: List[str]) -> None:
        """Show every order's details."""
        self.say(self.display.render_orders(self.orders.orders))

    def cmd_riders(self, args: List[str]) -> None:
        """Show every rider status-change record."""
        self.say(self.display.render_rider_events(self.system.riders))

    def cmd_map(self, args: List[str]) -> None:
        """Show the map with riders and active orders."""
        self.say(
            self.display.render_map(
                riders=self.system.riders,
                orders=self.orders.orders,
            )
        )

    def cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation and report the events that occurred."""
        steps = 1
        if args:
            try:
                steps = int(args[0])
            except ValueError:
                raise ValueError(f"'{args[0]}' is not a valid tick count") from None
            if not 1 <= steps <= MAX_TICKS_PER_COMMAND:
                raise ValueError(f"tick count must be between 1 and {MAX_TICKS_PER_COMMAND}")

        start_tick = self.system.current_tick
        for _ in range(steps):
            self.system.tick()
        end_tick = self.system.current_tick

        events = [
            entry
            for rider in self.system.riders
            for entry in rider.log
            if start_tick < entry["tick"] <= end_tick
        ]
        events.sort(key=lambda e: (e["tick"], e["rider_id"]))
        self.say(f"Advanced {steps} tick(s); now at tick {end_tick}.")
        if events:
            self.say(self.display.render_events(events))
        else:
            self.say("No rider events in this period.")

    def cmd_save(self, args: List[str]) -> None:
        """Save the system state to a JSON file."""
        path = args[0] if args else "dispatch_state.json"
        try:
            self.system.save_state(path)
        except OSError as exc:
            raise ValueError(f"could not save state to {path}: {exc}") from None
        self.say(f"State saved to {path}.")

    def cmd_history(self, args: List[str]) -> None:
        """Show the command history."""
        if not self.input.command_history:
            self.say("History is empty.")
            return
        for index, entry in enumerate(self.input.command_history, start=1):
            self.say(f"  {index:>3}  {entry}")

    def cmd_help(self, args: List[str]) -> None:
        """Show the command reference."""
        self.say(HELP_TEXT)

    def cmd_quit(self, args: List[str]) -> None:
        """Stop the main loop."""
        self.system.stop()


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--config", default=None, help="path to a JSON settings file")
    parser.add_argument("--debug", action="store_true", help="enable debug logging")
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    """Program entry point.

    Args:
        argv: Optional argument list (``sys.argv[1:]`` by default).

    Returns:
        Process exit code.
    """
    args = parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    config.load_config(args.config)
    app = DispatchCLI()
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
