"""Command-line entry point for the Food Delivery Order Dispatch System."""

import logging
import math
import sys

import globalvar
from display import DisplayManager
from input_manager import COMMANDS, InputError, InputManager
from order import OrderManager
from system import init_system

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order (restaurant + customer coords 0-800).
                       Without arguments you will be prompted.
  status  (s)          Show funds, riders and their orders.
  orders  (o)          Show all orders with timing and assignment.
  riders  (r)          Show every rider status change log entry.
  map     (m)          Show the ASCII map with riders and orders.
  tick [n] (t)         Advance the simulation by n ticks (default 1).
  history (hist)       Show command history ('!!' repeats the last command).
  save [path]          Save state to a JSON file.
  help    (h, ?)       Show this help.
  quit    (q, x, exit) Exit the program.
"""


def configure_logging():
    """Send diagnostic logs to ``dispatch.log`` so the console stays clean."""
    logging.basicConfig(
        filename="dispatch.log",
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


class Application:
    """Owns the managers and runs the interactive command loop."""

    def __init__(self):
        """Initialise the system and build the command dispatch table."""
        self.system = init_system()
        self.order_manager = OrderManager()
        self.display = DisplayManager(self.system)
        self.input_manager = InputManager()
        self.handlers = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "tick": self.cmd_tick,
            "history": self.cmd_history,
            "help": self.cmd_help,
            "save": self.cmd_save,
            "quit": self.cmd_quit,
        }

    def run(self):
        """Run the main interactive loop until quit or end of input."""
        print("Food Delivery Order Dispatch System (8x8 grid, 800x800 units)")
        print("Type 'help' for commands.")
        while self.system.running_state:
            try:
                command = self.input_manager.read_command()
            except InputError as exc:
                print(f"Error: {exc}")
                continue
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if command is None:
                continue
            self.dispatch(command)
        print("Goodbye.")

    def dispatch(self, command):
        """Execute a parsed command, reporting any unexpected error gracefully."""
        handler = self.handlers.get(command.name)
        if handler is None or command.name not in COMMANDS:
            print(f"Error: unsupported command '{command.name}'.")
            return
        try:
            handler(command)
        except ValueError as exc:
            print(f"Error: {exc}")
        except Exception:  # pylint: disable=broad-except
            logging.exception("Unexpected error while running '%s'.", command.name)
            print("Error: an unexpected problem occurred; the system state was kept.")

    def cmd_start(self, command):
        """Create an order, assign a rider and show the route map."""
        riders_before = len(globalvar.get_value("riders") or [])
        rx, ry, cx, cy = command.arguments
        order = self.order_manager.create_order(rx, ry, cx, cy)
        rider = self.order_manager.assign_order(order)
        print(f"Order {order.id} created.")
        print(f"  Restaurant grid position: {order.res_pos}")
        print(f"  Customer grid position:   {order.cus_pos}")
        print(f"  Distance: {order.distance}")
        riders_after = len(globalvar.get_value("riders") or [])
        if rider is None:
            print("No rider is available right now; the order is waiting.")
            return
        added = riders_after > riders_before
        print(f"  New rider added: {'yes' if added else 'no'}"
              + (f" (rider {rider.rider_id})" if added else ""))
        estimate = rider.estimated_ticks()
        print(f"Assigned rider: {rider.rider_id} | speed {rider.speed} units/tick | "
              f"estimated time {estimate} tick(s)")
        route = rider.future_route()
        print(self.display.render_map(route))

    def cmd_status(self, _command):
        """Print the status snapshot."""
        print(self.display.status_text())

    def cmd_orders(self, _command):
        """Print the order table."""
        print(self.display.orders_text())

    def cmd_riders(self, _command):
        """Print the rider event log."""
        print(self.display.riders_log_text())

    def cmd_map(self, _command):
        """Print the current map."""
        print(self.display.render_map())

    def cmd_tick(self, command):
        """Advance the simulation and report newly completed orders."""
        count = command.arguments[0] if command.arguments else 1
        before = {o.id for o in self.order_manager.completed_orders()}
        for _ in range(count):
            self.system.tick()
        after = self.order_manager.completed_orders()
        new_ids = [str(o.id) for o in after if o.id not in before]
        print(f"Advanced {count} tick(s). Current tick: {globalvar.get_value('tick', 0)}.")
        if new_ids:
            print(f"Delivered orders: {', '.join(new_ids)}")
        busy = sum(1 for r in self.system.riders if r.orders)
        print(f"Riders busy: {busy}/{len(self.system.riders)}")

    def cmd_history(self, _command):
        """Print the command history."""
        history = self.input_manager.history
        if not history:
            print("No commands yet.")
            return
        for index, entry in enumerate(history, start=1):
            print(f"{index:>4}  {entry}")

    def cmd_help(self, _command):
        """Print the help text."""
        print(HELP_TEXT)

    def cmd_save(self, command):
        """Save the system state to a JSON file."""
        path = command.raw_args
        self.system.save_state(path)
        print(f"State saved to {path}.")

    def cmd_quit(self, _command):
        """Stop the main loop."""
        self.system.shutdown()


def main():
    """Program entry point.

    Returns:
        int: Process exit code.
    """
    configure_logging()
    app = Application()
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
