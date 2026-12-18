"""Command-line entry point for the Food Delivery Order Dispatch simulator.

Run with: ``python src/main.py``
Each loop iteration processes one command and then advances the simulation
by one tick.
"""

import logging
import os
import sys

from display import DisplayManager
from input_manager import InputError, InputManager
from system import BASE_DIR, SimulationError, init_system, load_config

logger = logging.getLogger("dispatch.main")

HEADER = """\
========================================================
  Food Delivery Order Dispatch System (8x8 grid simulator)
  Type 'help' for commands.
========================================================"""

HELP_TEXT = """\
Commands (shortcut in brackets):
  start [rx ry cx cy] [s]  Create an order (restaurant then customer, 0-800)
  status [st]              Show funds, riders and their states
  orders [o]               Show all orders
  riders [r]               Show every rider's status-change log
  map [m]                  Show the ASCII map
  tick [n] [t]             Advance the simulation n ticks (default 1)
  save                     Save state to the JSON state file
  history                  Show command history
  !! / !n                  Repeat the last command / history entry n
  help [h, ?]              Show this help
  quit [q] / exit [x]      Save and exit"""


class Console:
    """Maps user commands to simulation actions and prints the results."""

    def __init__(self, system):
        """Create the console bound to a :class:`system.SystemManager`.

        Args:
            system: The initialized system manager.
        """
        self.system = system
        self.cli = system.input_manager
        self.display = system.display
        self._handlers = {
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

    def execute(self, command, args):
        """Run the handler for ``command`` with ``args``."""
        if not command:
            return
        self._handlers[command](args)

    def cmd_start(self, args):
        """Handle order creation and print the assignment details."""
        if args:
            coords = InputManager.parse_coordinates(args)
        else:
            coords = self.cli.prompt_coordinates()
        restaurant = (coords[0], coords[1])
        customer = (coords[2], coords[3])
        result = self.system.dispatch_order(restaurant, customer)
        rx, ry = result["restaurant"]
        cx, cy = result["customer"]
        print(f"Order #{result['order_id']} accepted.")
        print(f"  Restaurant grid point : ({rx}, {ry})  cell ({rx // 100}, {ry // 100})")
        print(f"  Customer grid point   : ({cx}, {cy})  cell ({cx // 100}, {cy // 100})")
        print(f"  New rider recruited   : {'yes' if result['new_rider'] else 'no'}")
        print(f"  Assigned rider        : #{result['rider_id']} "
              f"(speed {result['speed']} units/tick)")
        print(f"  ETA pickup / delivery : {result['eta_pickup']} / "
              f"{result['eta_delivery']} ticks")
        print("Route map:")
        riders = self.system.riders
        orders = self.system.order_manager.active_orders()
        print(self.display.render_map(riders=riders, orders=orders, route=result["route"]))

    def cmd_status(self, args):
        """Print the system status snapshot."""
        print(self.display.render_status(
            self.system.riders,
            self.system.funds,
            self.system.simulated_time,
            len(self.system.order_manager.active_orders()),
        ))

    def cmd_orders(self, args):
        """Print all orders."""
        print(self.display.render_orders(self.system.order_manager.orders))

    def cmd_riders(self, args):
        """Print the status-change history of every rider."""
        print(self.display.render_rider_logs(self.system.riders))

    def cmd_map(self, args):
        """Print the ASCII map with riders and active orders."""
        print(self.display.render_map(
            riders=self.system.riders,
            orders=self.system.order_manager.active_orders(),
        ))

    def cmd_tick(self, args):
        """Advance the simulation by the requested number of ticks."""
        count = InputManager.parse_count(args)
        for _ in range(count):
            self.system.tick()
        print(f"Advanced {count} tick(s). Current time: {self.system.simulated_time}")

    def cmd_save(self, args):
        """Persist the current state to disk."""
        path = self.system.save_state()
        print(f"State saved to {path}")

    def cmd_history(self, args):
        """Print the command history."""
        history = self.cli.command_history
        if not history:
            print("No commands in history.")
            return
        for index, entry in enumerate(history, start=1):
            print(f"  {index:>3}  {entry}")

    def cmd_help(self, args):
        """Print the help text."""
        print(HELP_TEXT)

    def cmd_quit(self, args):
        """Stop the main loop."""
        self.system.is_running = False
        print("Goodbye.")


def main():
    """Configure logging, initialize the system and run the command loop."""
    config = load_config()
    log_path = config["log_file"]
    if not os.path.isabs(log_path):
        log_path = os.path.join(BASE_DIR, log_path)
    logging.basicConfig(
        filename=log_path,
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    try:
        import readline  # noqa: F401  (enables arrow-key history where available)
    except ImportError:
        pass

    system = init_system()
    console = Console(system)
    print(HEADER)
    try:
        while system.is_running:
            try:
                raw = console.cli.read_command()
            except (EOFError, KeyboardInterrupt):
                print()
                system.is_running = False
                break
            try:
                raw = console.cli.resolve(raw)
                console.cli.record(raw)
                command, args = console.cli.parse(raw)
                console.execute(command, args)
            except InputError as exc:
                print(f"Input error: {exc}")
            except SimulationError as exc:
                print(f"Simulation error: {exc}")
            except Exception:  # Keep the simulation alive on unexpected errors.
                logger.exception("Unexpected error while executing command %r", raw)
                print("An unexpected internal error occurred; state preserved. See log.")
            if system.is_running:
                system.tick()
    finally:
        system.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
