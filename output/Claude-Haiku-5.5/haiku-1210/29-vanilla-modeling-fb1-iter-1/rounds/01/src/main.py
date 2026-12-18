"""Command-line entry point for the Food Delivery Order Dispatch simulator.

Each loop iteration processes one command and then advances simulated time
by one tick. The ``tick [n]`` command advances time by ``n`` ticks at once.
"""

import argparse
import logging
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from config import CONFIG  # noqa: E402
from display import DisplayManager  # noqa: E402
from input_manager import InputManager  # noqa: E402
from system import SystemManager, init_system  # noqa: E402

logger = logging.getLogger("dispatch")

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order (restaurant then customer, 0-800)
  status  (s)          Show funds, riders and their orders
  orders  (o)          Show details for all orders
  riders  (r)          Show every rider status change log
  map     (m)          Show the ASCII map
  tick [n]  (t, n)     Advance simulated time by n ticks (default 1)
  save                 Save state to the configured JSON file
  history (hist)       Show command history
  !!                   Repeat the previous command
  help    (h, ?)       Show this help
  quit    (q, exit)    Exit the program"""


class Application:
    """Connects the system, display and input components."""

    def __init__(
        self,
        system: SystemManager,
        display: DisplayManager,
        input_manager: InputManager,
    ) -> None:
        """Create the application.

        Args:
            system: The system manager holding simulation state.
            display: Renderer for text output.
            input_manager: Command reader and validator.
        """
        self.system = system
        self.display = display
        self.input = input_manager
        self._handlers = {
            "start": self._cmd_start,
            "status": self._cmd_status,
            "orders": self._cmd_orders,
            "riders": self._cmd_riders,
            "map": self._cmd_map,
            "tick": self._cmd_tick,
            "save": self._cmd_save,
            "history": self._cmd_history,
            "help": self._cmd_help,
            "quit": self._cmd_quit,
        }

    def run(self) -> None:
        """Run the main loop until the user quits."""
        while self.system.is_running:
            try:
                line = self.input.read_command("> ")
            except (EOFError, KeyboardInterrupt):
                print()
                self.system.stop()
                break
            except ValueError as exc:
                print(f"Error: {exc}")
                line = ""
            try:
                self.handle(line)
            except ValueError as exc:
                print(f"Error: {exc}")
            except Exception:  # Error recovery: keep the simulation alive.
                logger.exception("Unexpected error while handling command")
                print("An internal error occurred; the system state "
                      "has been preserved.")
            if self.system.is_running:
                self.system.tick()

    def handle(self, line: str) -> None:
        """Parse and execute one command line.

        Raises:
            ValueError: For invalid commands or arguments.
        """
        if not line:
            return
        command, args = self.input.parse_command(line)
        if not command:
            return
        handler = self._handlers.get(command)
        if handler is None:
            raise ValueError(f"Command '{command}' is not supported.")
        handler(args)

    def _cmd_start(self, args) -> None:
        """Create an order and dispatch it to the closest rider."""
        if args:
            coords = self.input.parse_coordinates(args)
        else:
            text = self.input.read_line(
                "Enter restaurant_x restaurant_y customer_x customer_y: "
            )
            coords = self.input.parse_coordinates([text])
        rx, ry, cx, cy = coords
        result = self.system.submit_order((rx, ry), (cx, cy))
        order = result["order"]
        rider = result["rider"]
        print(f"Order #{order.id} accepted at tick {self.system.current_tick}")
        print(f"  Restaurant grid point: {order.restaurant_pos} "
              f"(input {rx}, {ry})")
        print(f"  Customer grid point:   {order.customer_pos} "
              f"(input {cx}, {cy})")
        print(f"  New rider added: {'yes' if result['new_rider'] else 'no'}")
        if rider is None:
            print("  No rider available: order is pending and will be "
                  "dispatched when a rider becomes free.")
            return
        print(f"  Assigned rider: #{rider.rider_id} at "
              f"({rider.x}, {rider.y}), speed {rider.speed} units/tick")
        print(f"  Route distance: "
              f"{self.system.planner.route_length(result['route'])} units, "
              f"estimated time: {result['eta']} ticks")
        print(self.display.render_map(
            riders=[rider], orders=[order], route=result["route"]
        ))

    def _cmd_status(self, args) -> None:
        """Print the system status snapshot."""
        print(self.display.render_status(
            self.system.funds,
            self.system.current_tick,
            self.system.riders,
            len(self.system.pending_orders()),
        ))

    def _cmd_orders(self, args) -> None:
        """Print the order table."""
        print(self.display.render_orders(self.system.order_manager.orders))

    def _cmd_riders(self, args) -> None:
        """Print the rider status change log."""
        print(self.display.render_rider_log(self.system.riders))

    def _cmd_map(self, args) -> None:
        """Print the ASCII map with riders and active orders."""
        active = [o for o in self.system.order_manager.orders
                  if o.status != "completed"]
        print(self.display.render_map(self.system.riders, active))

    def _cmd_tick(self, args) -> None:
        """Advance simulated time by a number of ticks."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise ValueError(f"'{args[0]}' is not an integer.") from None
        limit = int(CONFIG["max_ticks_per_command"])
        if not 1 <= count <= limit:
            raise ValueError(f"Tick count must be between 1 and {limit}.")
        self.system.run_ticks(count)
        print(f"Advanced {count} tick(s); current tick: "
              f"{self.system.current_tick}")

    def _cmd_save(self, args) -> None:
        """Save the state to the JSON file."""
        path = self.system.save_state()
        print(f"State saved to {path}")

    def _cmd_history(self, args) -> None:
        """Print previously entered commands."""
        history = self.input.command_history
        if not history:
            print("No command history.")
            return
        for index, entry in enumerate(history, start=1):
            print(f"{index:>4}  {entry}")

    def _cmd_help(self, args) -> None:
        """Print the command help."""
        print(HELP_TEXT)

    def _cmd_quit(self, args) -> None:
        """Exit the program."""
        self.system.stop()
        print("Goodbye.")


def main(argv=None) -> int:
    """Program entry point.

    Args:
        argv: Optional command-line arguments (defaults to ``sys.argv``).

    Returns:
        Process exit code.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--debug", action="store_true",
                        help="enable debug logging")
    args = parser.parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    system = init_system()
    app = Application(system, DisplayManager(system.grid_map),
                      InputManager())
    print("Food Delivery Order Dispatch System. Type 'help' for commands.")
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
