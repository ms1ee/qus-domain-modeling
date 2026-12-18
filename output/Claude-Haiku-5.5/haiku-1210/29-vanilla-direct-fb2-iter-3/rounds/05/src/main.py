"""Entry point: interactive command-line food delivery dispatch simulator.

Run with:  python src/main.py
"""

import logging
import math
import sys

import grid
from display import DisplayManager
from input_manager import InputError, InputManager
from order_model import STATUS_COMPLETED
from path_planner import PathPlanner
from system import init_system

CONFIG_PATH = "config.json"
STATE_PATH = "dispatch_state.json"
MAX_STEPS = 1000

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy] [s]  Create an order: restaurant then customer, 0-800.
                           Prompts for the four integers when omitted.
  status [st]              System funds, tick, riders and their orders.
  orders [o]               Table of all orders.
  riders [r]               Status-change log for every rider.
  map [m]                  ASCII map with riders and active orders.
  step [n] [n]             Advance the simulation by n ticks (default 1).
  save [path]              Save state to JSON (default dispatch_state.json).
  history [hist]           Show command history.
  !!                       Repeat the previous command.
  help [h]                 Show this help.
  quit [q] / exit          Leave the program."""


class DispatchApp:
    """Interactive application wiring the managers to the command set."""

    def __init__(self, system, reader=input):
        """Create the application.

        Args:
            system: SystemManager instance.
            reader: Callable used to read input lines.
        """
        self.system = system
        self.display = DisplayManager()
        self.inp = InputManager(reader)
        self.planner = PathPlanner()
        self.logger = logging.getLogger("dispatch.app")
        self.handlers = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "step": self.cmd_step,
            "save": self.cmd_save,
            "history": self.cmd_history,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
        }

    def run(self):
        """Run the command loop until quit, EOF or interrupt."""
        print("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while self.system.running:
            try:
                raw = self.inp.read_line("dispatch> ")
                if not raw:
                    continue
                line = self.inp.expand(raw)
                self.inp.record(line)
                command, args = self.inp.parse(line)
                self.handlers[command](args)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            except InputError as exc:
                print(f"Error: {exc}")
            except Exception:  # noqa: BLE001 - recover and keep running
                self.logger.exception("Unexpected error while handling command")
                print("Internal error occurred; checking system state...")
                issues = self.system.check_consistency()
                for fix in self.system.repair():
                    print(f"  Repaired: {fix}")
                for issue in issues:
                    print(f"  Issue: {issue}")
        print("Goodbye.")

    # ------------------------------------------------------------------
    # Command handlers
    # ------------------------------------------------------------------
    def cmd_start(self, args):
        """Create an order, dispatch it and show the assigned route."""
        if args:
            coords = InputManager.parse_coordinates(args)
        else:
            print("Enter: restaurant_x restaurant_y customer_x customer_y (0-800)")
            coords = InputManager.parse_coordinates(
                self.inp.read_line("coords> ").split())
        res_raw, cus_raw = coords

        order = self.system.submit_order(res_raw, cus_raw)
        recruited, assigned = self.system.dispatch_pending()
        rider = next((r for o, r in assigned if o is order), None)

        print(f"Order #{order.id} created at tick {order.start_tick}.")
        print(f"  Restaurant: input {res_raw} -> grid cell "
              f"({grid.cell_index(res_raw[0])}, {grid.cell_index(res_raw[1])}) "
              f"centre {order.res_pos}")
        print(f"  Customer:   input {cus_raw} -> grid cell "
              f"({grid.cell_index(cus_raw[0])}, {grid.cell_index(cus_raw[1])}) "
              f"centre {order.cus_pos}")
        if recruited:
            ids = ", ".join(f"#{r.rider_id}" for r in recruited)
            print(f"  New rider added: yes ({ids}, cost "
                  f"{self.system.params['recruit_cost']}, funds "
                  f"{self.system.funds})")
        else:
            print("  New rider added: no")

        if rider is None:
            print(f"  No rider available; order #{order.id} stays pending "
                  f"(funds {self.system.funds}).")
            return

        print(f"  Assigned rider: #{rider.rider_id} at ({rider.x}, {rider.y}), "
              f"state {rider.state_name}, queued orders {len(rider.orders)}")
        route = self.planner.plan_route(rider.position(),
                                        [order.res_pos, order.cus_pos])
        ticks = math.ceil(len(route) / rider.speed) if rider.speed else 0
        print(f"  Route (speed {rider.speed} units/tick, route length "
              f"{len(route)} units, estimated time {ticks} ticks; "
              f"direct route from current position):")
        print(self.display.render_map(riders=[rider], orders=[order], route=route))

    def cmd_status(self, _args):
        """Print the system status snapshot."""
        print(self.display.format_status(self.system.funds,
                                         self.system.tick_count,
                                         self.system.riders))

    def cmd_orders(self, _args):
        """Print the table of all orders."""
        print(self.display.format_orders(self.system.orders.all_orders()))

    def cmd_riders(self, _args):
        """Print the status-change log of every rider."""
        print(self.display.format_rider_log(self.system.riders))

    def cmd_map(self, _args):
        """Print the ASCII map with riders and active orders."""
        orders = [o for o in self.system.orders.all_orders()
                  if o.status != STATUS_COMPLETED]
        print(self.display.render_map(riders=self.system.riders, orders=orders))

    def cmd_step(self, args):
        """Advance the simulation by the requested number of ticks."""
        count = 1
        if args:
            count = self.inp.parse_positive_int(args[0], "steps", MAX_STEPS)
        completed_before = sum(1 for o in self.system.orders.all_orders()
                               if o.status == STATUS_COMPLETED)
        for _ in range(count):
            self.system.tick()
        completed_after = sum(1 for o in self.system.orders.all_orders()
                              if o.status == STATUS_COMPLETED)
        print(f"Advanced {count} tick(s). Current tick: {self.system.tick_count}. "
              f"Orders completed this step: {completed_after - completed_before}.")

    def cmd_save(self, args):
        """Save the current state to a JSON file."""
        path = args[0] if args else STATE_PATH
        try:
            self.system.save_state(path)
        except OSError as exc:
            raise InputError(f"could not write '{path}': {exc}") from None
        print(f"State saved to {path}.")

    def cmd_history(self, _args):
        """Print the numbered command history."""
        if not self.inp.history:
            print("No commands yet.")
            return
        for index, line in enumerate(self.inp.history, start=1):
            print(f"{index:>4}  {line}")

    def cmd_help(self, _args):
        """Print the help text."""
        print(HELP_TEXT)

    def cmd_quit(self, _args):
        """Stop the main loop."""
        self.system.stop()


def main():
    """Program entry point.

    Returns:
        int: Process exit code.
    """
    try:
        logging.basicConfig(filename="dispatch.log", level=logging.INFO,
                            format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    except OSError:
        logging.basicConfig(level=logging.WARNING)
    try:
        import readline  # noqa: F401 - enables line editing and history
    except ImportError:
        pass

    system = init_system(CONFIG_PATH)
    app = DispatchApp(system)
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
