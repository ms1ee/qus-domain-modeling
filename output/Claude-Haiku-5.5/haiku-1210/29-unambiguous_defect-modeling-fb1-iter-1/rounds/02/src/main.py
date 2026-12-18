"""Entry point: interactive command-line loop for the dispatch simulator.

Run with ``python src/main.py``. Each ``tick`` command advances simulated time
by one unit (or more when a count is given), moving every rider.
"""

import logging
import math
import sys

import config
from display import DisplayManager
from input_manager import InputManager
from order import OrderManager, NoRiderAvailableError
from path_planner import PathPlanner
from system import init_system

logger = logging.getLogger("dispatch")

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy] [s]  Create an order (restaurant then customer, 0-800).
                           Prompts for coordinates if none are given.
  status [st]              Show funds, riders, their positions, states, orders.
  orders [o]               Show all orders with timing and distance data.
  riders [r]               Show every rider status change log entry.
  tick [n] [t]             Advance simulated time by n ticks (default 1).
  map [m]                  Show the ASCII map with riders and orders.
  check [c]                Run system consistency checks.
  save [path] [sv]         Save state to a JSON file.
  history [hist]           Show previously entered commands.
  !!                       Repeat the previous command.
  help [h, ?]              Show this help.
  quit [q] / exit [x]      Leave the simulator."""


class Application:
    """Wires the managers together and runs the command loop."""

    def __init__(self):
        self.system = init_system()
        self.orders = OrderManager(self.system)
        self.inputs = InputManager()
        self.display = DisplayManager()
        self.planner = PathPlanner()
        self._handlers = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "tick": self.cmd_tick,
            "map": self.cmd_map,
            "check": self.cmd_check,
            "save": self.cmd_save,
            "history": self.cmd_history,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
            "exit": self.cmd_quit,
        }

    def run(self):
        """Run the read-evaluate loop until the system stops."""
        print("Food Delivery Dispatch Simulator (8x8 grid, 800x800 units)")
        print("Type 'help' for commands.")
        while self.system.is_running:
            try:
                line = input("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            try:
                parsed = self.inputs.parse(line)
                if parsed is None:
                    continue
                command, args = parsed
                self._handlers[command](args)
            except ValueError as exc:
                print(f"Error: {exc}")
            except Exception as exc:  # pylint: disable=broad-except
                logger.exception("Unexpected error while handling command")
                print(f"Unexpected error: {exc}. The system state was preserved; "
                      f"see the log for details.")
        print("Goodbye.")

    def cmd_start(self, args):
        """Create an order, assign a rider, and print the route plan."""
        if args:
            coords = self.inputs.parse_coordinates(args)
        else:
            coords = self.inputs.read_coordinates(input)
            if coords is None:
                print("Order input cancelled.")
                return
        riders_before = len(self.system.riders)
        order = self.orders.create_order(coords)
        try:
            rider, recruited = self.orders.assign_order(order)
        except NoRiderAvailableError as exc:
            print(f"Order rejected: {exc}")
            return
        waypoints, distance = self.planner.plan_route(
            rider.position, order.res_pos, order.cus_pos)
        res_cell = PathPlanner.cell_of(*order.res_pos)
        cus_cell = PathPlanner.cell_of(*order.cus_pos)
        print(f"Order #{order.id} created at tick {order.start_time}.")
        print(f"Input coordinates: restaurant {order.raw_input[:2]}, "
              f"customer {order.raw_input[2:]}")
        print(f"Grid positions: restaurant {order.res_pos} (cell {res_cell}), "
              f"customer {order.cus_pos} (cell {cus_cell})")
        if recruited and len(self.system.riders) > riders_before:
            print(f"New rider recruited: #{rider.rider_id} "
                  f"(cost {self.system.recruitment_cost}, funds {self.system.funds})")
        else:
            print(f"Assigned to existing rider #{rider.rider_id} "
                  f"({len(rider.orders)} order(s) queued)")
        eta = math.ceil(distance / rider.speed) if distance > 0 else 0
        print(f"Rider speed: {rider.speed} units/tick; estimated time: {eta} tick(s)"
              f" over {distance:.0f} units.")
        print(self.display.render_route_plan(rider, order, waypoints, distance))
        print("Use 'tick' to advance simulated time and move the riders.")

    def cmd_status(self, _args):
        """Print the system snapshot."""
        print(self.display.render_status(
            self.system.current_tick, self.system.funds, self.system.riders))

    def cmd_orders(self, _args):
        """Print the order table."""
        print(self.display.render_orders(self.orders.orders))

    def cmd_riders(self, _args):
        """Print every rider status-change record."""
        print(self.display.render_rider_logs(self.system.riders))

    def cmd_tick(self, args):
        """Advance the simulation by one or more ticks and report events."""
        steps = 1
        if args:
            try:
                steps = int(args[0])
            except ValueError:
                raise ValueError("tick count must be an integer") from None
        if not 1 <= steps <= config.MAX_TICKS_PER_COMMAND:
            raise ValueError(
                f"tick count must be between 1 and {config.MAX_TICKS_PER_COMMAND}")
        events = []
        for _ in range(steps):
            events.extend(self.system.advance_tick())
        for event in events:
            print(self.display.render_event(event))
        print(f"Advanced {steps} tick(s); current tick is {self.system.current_tick}.")

    def cmd_map(self, _args):
        """Print the ASCII map."""
        print(self.display.render_map(self.system.riders, self.orders.active_orders()))

    def cmd_check(self, _args):
        """Print the result of system consistency checks."""
        problems = self.system.check_consistency()
        if not problems:
            print("Consistency check passed.")
        else:
            print("Consistency problems found:")
            for problem in problems:
                print(f"  - {problem}")

    def cmd_save(self, args):
        """Persist the current state to JSON."""
        path = self.system.save_state(args[0] if args else None)
        print(f"State saved to {path}.")

    def cmd_history(self, _args):
        """Print the command history."""
        if not self.inputs.command_history:
            print("No commands yet.")
        for index, text in enumerate(self.inputs.command_history, start=1):
            print(f"{index:>4}  {text}")

    def cmd_help(self, _args):
        """Print the help text."""
        print(HELP_TEXT)

    def cmd_quit(self, _args):
        """Stop the main loop."""
        self.system.stop()


def main():
    """Configure logging, load settings, and run the application.

    Returns:
        int: Process exit code.
    """
    config.load_config()
    logging.basicConfig(
        filename=config.LOG_FILE,
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    Application().run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
