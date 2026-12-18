"""Command-line entry point for the food delivery dispatch simulator.

Run with:  python src/main.py [--config path/to/config.json] [--debug]
"""

import argparse
import logging
import math
import sys

import globalvar
import system
from display import DisplayManager
from input_manager import InputManager
from order import OrderManager
from path_planner import PathPlanner
from rider import STATE_NAMES

logger = logging.getLogger("dispatch")

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order (restaurant then customer, 0-800).
                       Prompts for the values if omitted.
  status (s)           System funds and every rider's state and orders.
  orders (o)           All orders with timing and assignment details.
  riders (r)           Log of every rider status change.
  map (m)              ASCII map of riders, restaurants and customers.
  tick [n] (t)         Advance simulated time by n ticks (default 1).
  save [path]          Save a JSON snapshot (default: snapshot.json).
  history (hist)       Show command history.
  help (h, ?)          Show this help.
  quit / exit (q, x)   Leave the program."""


class App:
    """Ties together the managers and runs the interactive loop.

    Attributes:
        display (DisplayManager): Rendering helper.
        input_manager (InputManager): Command reader and validator.
        order_manager (OrderManager): Order creation and dispatch.
        planner (PathPlanner): Route computation.
    """

    def __init__(self):
        """Create the managers used by the command handlers."""
        self.display = DisplayManager()
        self.input_manager = InputManager()
        self.order_manager = OrderManager()
        self.planner = PathPlanner()
        self.handlers = {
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

    @staticmethod
    def _cell_text(pos):
        """Return 'x,y' coordinates plus the grid cell index for a point."""
        x, y = pos
        return f"({x}, {y}) grid cell ({min(x // 100, 7)}, {min(y // 100, 7)})"

    def cmd_start(self, args):
        """Handle the ``start`` command: create and dispatch an order.

        Args:
            args: Either empty (interactive prompts) or four coordinate strings.
        """
        if not args:
            coords = self.input_manager.prompt_coordinates()
        else:
            coords = self.input_manager.parse_coordinate_tokens(args)
        rx, ry, cx, cy = coords

        if not globalvar.get_value("riders", []):
            new_rider = system.maybe_recruit_rider()
        else:
            new_rider = system.maybe_recruit_rider()

        if not globalvar.get_value("riders", []):
            print("Order rejected: no rider available and insufficient funds "
                  f"(funds {system.get_funds()}, cost "
                  f"{globalvar.get_value('recruitment_cost')}).")
            return

        order = self.order_manager.create_order((rx, ry), (cx, cy))
        rider = self.order_manager.dispatch_order(order)
        if rider is None:
            print("Order rejected: no rider could be assigned.")
            return

        route = self.planner.plan_route((rider.x, rider.y), order.restaurant_pos)
        route_tail = self.planner.plan_route(order.restaurant_pos, order.customer_pos)
        full_route = route + route_tail[1:]
        length = PathPlanner.route_length(full_route)
        ticks = int(math.ceil(length / rider.speed)) if length else 0

        print(f"Order #{order.id} accepted.")
        print(f"  Restaurant: {self._cell_text(order.restaurant_pos)}")
        print(f"  Customer:   {self._cell_text(order.customer_pos)}")
        print(f"  New rider recruited: {'yes' if new_rider is not None else 'no'}")
        print(f"  Assigned rider: #{rider.rider_id} (speed {rider.speed} units/tick)")
        print(f"  Route length: {length:.0f} units, estimated {ticks} ticks")
        print("Route map:")
        print(self.display.render_map(route=full_route))

    def cmd_status(self, args):
        """Handle ``status``: print funds and every rider's details."""
        print(self.display.render_status())

    def cmd_orders(self, args):
        """Handle ``orders``: print the order table."""
        print(self.display.render_orders())

    def cmd_riders(self, args):
        """Handle ``riders``: print every recorded status change."""
        print(self.display.render_rider_log())

    def cmd_map(self, args):
        """Handle ``map``: print the ASCII map."""
        print(self.display.render_map())

    def cmd_tick(self, args):
        """Handle ``tick [n]``: advance the simulation.

        Args:
            args: Optional single positive integer (1-1000).

        Raises:
            ValueError: If the count is not a valid integer.
        """
        count = 1
        if args:
            if len(args) != 1 or not args[0].isdigit():
                raise ValueError("tick takes one positive integer")
            count = int(args[0])
            if not 1 <= count <= 1000:
                raise ValueError("tick count must be between 1 and 1000")
        for _ in range(count):
            system.advance_tick()
        completed = sum(1 for o in globalvar.get_value("orders", [])
                        if o.status == "completed")
        print(f"Time is now tick {globalvar.get_value('current_tick', 0)}; "
              f"completed orders: {completed}.")

    def cmd_save(self, args):
        """Handle ``save [path]``: write a JSON snapshot."""
        path = args[0] if args else "snapshot.json"
        system.save_snapshot(path)
        print(f"Snapshot saved to {path}.")

    def cmd_history(self, args):
        """Handle ``history``: list previously entered commands."""
        for index, line in enumerate(self.input_manager.command_history, 1):
            print(f"{index:>4}  {line}")

    def cmd_help(self, args):
        """Handle ``help``: print the command reference."""
        print(HELP_TEXT)

    def cmd_quit(self, args):
        """Handle ``quit`` / ``exit``: stop the main loop."""
        globalvar.set_value("is_running", False)
        print("Exiting dispatch simulator.")

    def handle_line(self, line):
        """Parse and execute one command line.

        Args:
            line: The raw command text.
        """
        command, args = self.input_manager.resolve(line)
        if not command:
            return
        handler = self.handlers.get(command)
        if handler is None:
            print(f"Unknown command '{command}'. Type 'help' for the command list.")
            return
        try:
            handler(args)
        except ValueError as exc:
            print(f"Input error: {exc}")
        except Exception:  # error recovery: keep the simulation alive
            logger.exception("Unexpected error while running '%s'", command)
            print("An unexpected error occurred; system state preserved.")

    def run(self):
        """Run the interactive loop until quit or end of input."""
        print("Food Delivery Order Dispatch Simulator. Type 'help' for commands.")
        while globalvar.get_value("is_running", False):
            try:
                line = self.input_manager.read_command()
            except EOFError:
                print()
                break
            except KeyboardInterrupt:
                print("\nInterrupted. Type 'quit' to exit.")
                continue
            self.handle_line(line)


def main(argv=None):
    """Program entry point.

    Args:
        argv: Optional argument list (defaults to ``sys.argv[1:]``).

    Returns:
        Process exit code.
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--config", help="path to a JSON configuration file")
    parser.add_argument("--debug", action="store_true", help="enable debug logging")
    options = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if options.debug else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    system.init_system()
    if options.config:
        try:
            system.load_config(options.config)
        except (OSError, ValueError) as exc:
            print(f"Could not load configuration: {exc}. Using defaults.")
    App().run()
    print("Goodbye.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
