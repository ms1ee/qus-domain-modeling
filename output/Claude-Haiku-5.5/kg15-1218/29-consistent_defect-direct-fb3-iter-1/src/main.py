"""Command-line entry point for the food delivery dispatch simulator.

Run with ``python main.py`` from the ``src`` directory. The main loop reads
commands; each ``tick`` advances the simulation by one unit of time.
"""

import logging
import math

import globalvar
from display import DisplayManager
from input_manager import InputManager
from order import OrderManager
from path_planner import PathPlanner
from system import SystemManager, init_system

logger = logging.getLogger("dispatch")

WELCOME = (
    "Food Delivery Dispatch Simulator\n"
    "Type 'help' for a list of commands."
)

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order (restaurant then customer, 0-1000)
  status (s)           Show funds and rider states
  orders (o)           Show all orders
  riders (r)           Show every rider status change
  map (m)              Show the ASCII map
  tick [n] (t)         Advance the simulation n ticks (default 1)
  save [file] (w)      Save state to a JSON file (default dispatch_state.json)
  history (hist)       Show command history
  !!                   Repeat the previous command
  help (h, ?)          Show this help
  quit (q) / exit (x)  Leave the program"""


class DispatchApp:
    """Holds the application objects and dispatches user commands."""

    def __init__(self):
        """Initialise the system state and helper managers."""
        init_system()
        self.system = SystemManager()
        self.orders = OrderManager()
        self.display = DisplayManager()
        self.inputs = InputManager()
        self.commands = {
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

    def run(self):
        """Run the main command loop until the system stops or input ends."""
        print(WELCOME)
        while globalvar.get_value("running", False):
            try:
                line = input("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            line = line.strip()
            if not line:
                continue
            try:
                self.execute(line)
            except ValueError as exc:
                print(f"Input error: {exc}")
            except Exception as exc:  # keep the system alive on unexpected errors
                logger.exception("Unexpected error while executing '%s'", line)
                print(f"Unexpected error: {exc}. System state preserved; please retry.")
        print("Goodbye.")

    def execute(self, line):
        """Resolve, record and run one command line.

        Args:
            line: Raw command text entered by the user.
        """
        resolved = self.inputs.resolve(line)
        self.inputs.record(resolved)
        parts = resolved.split()
        name = self.inputs.command_name(parts[0])
        handler = self.commands.get(name)
        if handler is None:
            print(f"Unknown command '{parts[0]}'. Type 'help' for a list of commands.")
            return
        handler(parts[1:])

    def cmd_start(self, args):
        """Create an order, recruit if needed, assign it and show the route.

        Args:
            args: Four coordinate tokens; prompts when omitted.
        """
        if not args:
            args = input("Enter restaurant_x restaurant_y customer_x customer_y: ").split()
        coords = self.inputs.parse_coordinates(args)
        order = self.orders.create_order(coords[0:2], coords[2:4])

        riders_before = len(self.system.riders())
        self.system.dispatch_pending(self.orders)
        new_rider_added = len(self.system.riders()) > riders_before

        print(f"Order #{order.id} created.")
        print(f"Restaurant grid coordinate: {order.restaurant}")
        print(f"Customer grid coordinate:   {order.customer}")
        print(f"New rider added: {'yes' if new_rider_added else 'no'}")

        rider = next((r for r in self.system.riders() if r.rider_id == order.rider_id), None)
        if rider is None:
            print("No rider could be assigned (funds too low to recruit). "
                  "The order remains pending.")
            return

        route = PathPlanner.plan_multi_route(
            [(rider.x, rider.y), order.restaurant, order.customer])
        distance = PathPlanner.path_length(route)
        ticks = PathPlanner.ticks_needed(distance, rider.speed)
        print(f"Assigned to rider #{rider.rider_id} (speed {rider.speed} units/tick).")
        print(f"Estimated route distance: {distance} units, about {ticks} ticks "
              f"(excludes any queued orders).")
        print(self.display.render_map(self.system.riders(), self.orders.orders, route))

    def cmd_status(self, args):
        """Print funds and the status of every rider."""
        print(self.display.render_status(self.system.funds, self.system.riders()))

    def cmd_orders(self, args):
        """Print the details of all orders."""
        print(self.display.render_orders(self.orders.orders))

    def cmd_riders(self, args):
        """Print the recorded status change history of every rider."""
        print(self.display.render_rider_log(self.system.riders()))

    def cmd_map(self, args):
        """Print the ASCII map with riders and active orders."""
        print(self.display.render_map(self.system.riders(), self.orders.orders))

    def cmd_tick(self, args):
        """Advance the simulation by the requested number of ticks.

        Args:
            args: Optional tick count.
        """
        count = self.inputs.parse_tick_count(args)
        for _ in range(count):
            self.system.advance_tick(self.orders)
        pending = len(self.orders.pending_orders())
        completed = len(self.orders.completed_orders())
        print(f"Tick {self.system.tick}: {completed} completed, {pending} pending, "
              f"{len(self.system.riders())} riders.")

    def cmd_save(self, args):
        """Save the current state to a JSON file.

        Args:
            args: Optional file path.
        """
        path = args[0] if args else "dispatch_state.json"
        self.system.save_state(path)
        print(f"State saved to {path}.")

    def cmd_history(self, args):
        """Print the command history."""
        history = self.inputs.history()
        if not history:
            print("No commands yet.")
            return
        for index, command in enumerate(history, start=1):
            print(f"{index:>3}  {command}")

    def cmd_help(self, args):
        """Print the help text."""
        print(HELP_TEXT)

    def cmd_quit(self, args):
        """Stop the main loop."""
        globalvar.set_value("running", False)


def main():
    """Configure logging and start the interactive dispatch session."""
    logging.basicConfig(
        filename="dispatch.log",
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    app = DispatchApp()
    app.run()


if __name__ == "__main__":
    main()
