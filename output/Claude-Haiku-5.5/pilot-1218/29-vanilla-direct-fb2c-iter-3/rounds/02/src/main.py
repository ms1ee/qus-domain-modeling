"""Command-line entry point for the food delivery dispatch simulator."""

import argparse
import logging
import sys

import globalvar
from display import DisplayManager
from input_manager import InputError, InputManager
from order import OrderManager
from path_planner import PathPlanner
from system import init_system

STATE_FILE = "delivery_state.json"
MAX_TICKS_PER_COMMAND = 10000

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy]  (s) Create an order; restaurant then customer, 0-800
  status               (st) Funds and rider snapshot
  orders               (o) All orders with timing and rider
  riders               (r) Full rider status-change log
  map                  (m) ASCII map of riders and active orders
  tick [n]             (t) Advance the simulation n ticks (default 1)
  save                 (v) Save state to JSON file
  history              List previously entered commands
  help                 (h, ?) Show this help
  quit / exit          (q, e) Save and exit"""


class Console:
    """Runs the interactive command loop and dispatches commands."""

    def __init__(self, system, display, inputs):
        """Bind the system manager, display and input manager.

        Args:
            system: SystemManager instance.
            display: DisplayManager instance.
            inputs: InputManager instance.
        """
        self.system = system
        self.display = display
        self.inputs = inputs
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

    def run(self):
        """Run the main loop until quit, EOF or interrupt."""
        print("Food Delivery Dispatch Simulator (8x8 grid, 800x800 units)")
        print(HELP_TEXT)
        while globalvar.get_value("running"):
            try:
                line = self.inputs.read_line("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                print()
                self.cmd_quit([])
                break
            if not line.strip():
                continue
            self.execute(line)

    def execute(self, line):
        """Parse and run one command, recovering from any error.

        Args:
            line: Raw user input.
        """
        try:
            command, args = self.inputs.parse(line)
            if not command:
                return
            self.handlers[command](args)
        except InputError as exc:
            print(f"Input error: {exc}")
        except Exception:  # keep the simulator alive on unexpected failures
            logging.getLogger(__name__).exception("Unexpected error while running command")
            print("An unexpected error occurred; the system state was preserved.")

    def cmd_start(self, args):
        """Create an order, assign it and show the planned route.

        Args:
            args: Four coordinate tokens, or empty to be prompted.
        """
        coords = self.inputs.parse_coordinates(args) if args else self.inputs.prompt_coordinates()
        result = self.system.submit_order(coords[0:2], coords[2:4])
        order = result["order"]
        rider = result["rider"]
        print(f"Order #{order.id} created at tick {order.start_time}")
        print(f"Restaurant grid point: {order.res_pos}")
        print(f"Customer grid point:   {order.cus_pos}")
        print("New rider added: " + ("yes" if result["new_rider"] else "no"))
        if rider is None:
            print("No rider available; the order stays pending until a rider is recruited.")
            return
        points, ticks = PathPlanner.plan_route(
            rider.position, [order.res_pos, order.cus_pos], rider.speed
        )
        print(f"Assigned to rider #{rider.rider_id} (speed {rider.speed} units/tick)")
        print(f"Estimated time for this order: {ticks} tick(s), "
              f"{len(points) - 1} unit step(s)")
        print(self.display.render_map(
            riders=self.system.riders,
            orders=[order],
            route=points,
        ))

    def cmd_status(self, args):
        """Print funds and every rider's status.

        Args:
            args: Unused.
        """
        print(self.display.format_status(self.system.funds, self.system.riders))

    def cmd_orders(self, args):
        """Print all orders with timing details.

        Args:
            args: Unused.
        """
        print(self.display.format_orders(OrderManager.all_orders()))

    def cmd_riders(self, args):
        """Print the full status-change log of every rider.

        Args:
            args: Unused.
        """
        print(self.display.format_rider_logs(self.system.riders))

    def cmd_map(self, args):
        """Print the ASCII map of riders and active orders.

        Args:
            args: Unused.
        """
        print(self.display.render_map(
            riders=self.system.riders,
            orders=OrderManager.active_orders(),
        ))

    def cmd_tick(self, args):
        """Advance the simulation.

        Args:
            args: Optional number of ticks.
        """
        count = self.inputs.parse_positive_int(args, 1, MAX_TICKS_PER_COMMAND)
        before = len(OrderManager.all_orders()) - len(OrderManager.active_orders())
        for _ in range(count):
            self.system.tick()
        after = len(OrderManager.all_orders()) - len(OrderManager.active_orders())
        print(f"Advanced {count} tick(s); current tick: {self.system.tick_count}")
        print(f"Orders completed during this step: {after - before}")

    def cmd_save(self, args):
        """Save the system state to the JSON file.

        Args:
            args: Unused.
        """
        try:
            self.system.save_state(STATE_FILE)
            print(f"State saved to {STATE_FILE}")
        except OSError as exc:
            print(f"Could not save state: {exc}")

    def cmd_history(self, args):
        """Print previously entered commands.

        Args:
            args: Unused.
        """
        if not self.inputs.history:
            print("No history yet.")
            return
        for index, entry in enumerate(self.inputs.history, start=1):
            print(f"{index:>4}  {entry}")

    def cmd_help(self, args):
        """Print the command reference.

        Args:
            args: Unused.
        """
        print(HELP_TEXT)

    def cmd_quit(self, args):
        """Save the state and stop the main loop.

        Args:
            args: Unused.
        """
        try:
            self.system.save_state(STATE_FILE)
        except OSError as exc:
            print(f"Warning: could not save state: {exc}")
        self.system.shutdown()
        print("Goodbye.")


def main(argv=None):
    """Program entry point.

    Args:
        argv: Optional argument list (defaults to ``sys.argv[1:]``).

    Returns:
        Process exit code.
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--debug", action="store_true", help="enable debug logging")
    args = parser.parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    system = init_system()
    console = Console(system, DisplayManager(), InputManager())
    console.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
