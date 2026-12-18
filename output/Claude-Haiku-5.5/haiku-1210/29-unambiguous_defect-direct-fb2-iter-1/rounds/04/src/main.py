"""Entry point and command loop for the food delivery dispatch simulator.

Run with ``python main.py`` from the ``src`` directory. Use ``--debug`` for
verbose logging.
"""

import logging
import math
import sys
from typing import Callable, Dict, List, Optional

import globalvar
from display import DisplayManager
from input_manager import InputError, InputManager
from order import NoRiderAvailableError, OrderManager
from path_planner import PathPlanner
from system import SystemManager, init_system

LOGGER = logging.getLogger("dispatch")

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy]  [n]  Create an order (restaurant + customer coordinates 0-800).
                             Prompts for the four values when none are given.
  status               [s]  Show system funds, riders, states and order lists.
  orders               [o]  Show details for all orders.
  riders               [r]  Show the status-change log of every rider.
  map                  [m]  Show the ASCII map with riders and active orders.
  tick [n]             [t]  Advance the simulation by n ticks (default 1).
  save [file]          [w]  Save riders, orders and parameters to JSON.
  check                [c]  Run a system consistency check.
  history              [y]  Show command history.
  help                 [h]  Show this help.
  quit | exit          [q/x] Leave the program."""


class Simulator:
    """Interactive controller that connects commands to the subsystems."""

    def __init__(self, system_mgr: SystemManager,
                 input_mgr: Optional[InputManager] = None,
                 display: Optional[DisplayManager] = None,
                 order_manager: Optional[OrderManager] = None,
                 planner: Optional[PathPlanner] = None) -> None:
        """Wire the subsystems together.

        Args:
            system_mgr: System manager instance.
            input_mgr: Input parser; created when omitted.
            display: Display helper; created when omitted.
            order_manager: Order manager; created when omitted.
            planner: Path planner; created when omitted.
        """
        self.system = system_mgr
        self.input = input_mgr or InputManager()
        self.display = display or DisplayManager()
        self.orders = order_manager or OrderManager()
        self.planner = planner or PathPlanner()
        self._handlers: Dict[str, Callable[[List[str]], None]] = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "tick": self.cmd_tick,
            "save": self.cmd_save,
            "check": self.cmd_check,
            "history": self.cmd_history,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
            "exit": self.cmd_quit,
        }

    def run(self) -> None:
        """Run the main command loop until quit or end of input."""
        print("Food Delivery Dispatch Simulator (8x8 grid, 800x800 units)")
        print("Type 'help' for commands.")
        while self.system.is_running():
            try:
                line = self.input.read_line()
            except (EOFError, KeyboardInterrupt):
                print()
                self.system.stop()
                break
            if not line.strip():
                continue
            self.execute(line)
        print("Simulator stopped.")

    def execute(self, line: str) -> None:
        """Parse and execute one command line with error recovery.

        Args:
            line: Raw command line.
        """
        try:
            command, args = self.input.parse_command(line)
            handler = self._handlers.get(command)
            if handler is None:
                print(f"Unknown command {command!r}. Type 'help' for commands.")
                return
            handler(args)
        except InputError as exc:
            print(f"Input error: {exc}")
        except NoRiderAvailableError as exc:
            print(f"Cannot assign order: {exc}")
        except Exception as exc:  # keep the simulator alive
            LOGGER.exception("Unexpected error while executing %r", line)
            print(f"Unexpected error: {exc}. The system state was kept; "
                  "you can continue.")
            self._recover()

    def _recover(self) -> None:
        """Run consistency checks and repair state after an unexpected error."""
        for issue in self.system.check_consistency(repair=True):
            LOGGER.warning("Repaired: %s", issue)

    def cmd_start(self, args: List[str]) -> None:
        """Create an order, assign a rider and show the planned route.

        Args:
            args: Optional four coordinate tokens.
        """
        if args:
            coords = self.input.parse_coordinates(args)
        else:
            coords = self.input.prompt_coordinates(self.input.read_line)
            if coords is None:
                print("Order entry cancelled.")
                return
        res_x, res_y, cus_x, cus_y = coords
        order = self.orders.create_order((res_x, res_y), (cus_x, cus_y))
        rider, added = self.orders.dispatch(order)
        seg_to_res = self.planner.plan(rider.position, order.res_pos)
        seg_to_cus = self.planner.plan(order.res_pos, order.cus_pos)
        eta = (math.ceil(len(seg_to_res) / rider.speed)
               + math.ceil(len(seg_to_cus) / rider.speed))
        ahead = len(rider.orders) - 1
        print(f"Order #{order.id} created at tick {order.start_time}.")
        print(f"  Restaurant grid point: {order.res_pos} (input {order.raw_res_pos})")
        print(f"  Customer grid point:   {order.cus_pos} (input {order.raw_cus_pos})")
        print(f"  Distance: {order.distance} units")
        print(f"  Assigned rider: {rider.rider_id}"
              f"{' (newly recruited)' if added else ''}")
        print(f"  Rider speed: {rider.speed} units/tick; orders ahead: {ahead}")
        print(f"  Estimated time: {eta} tick(s) (pickup + delivery)")
        print(self.display.render_map(riders=[rider], orders=[order],
                                      routes=[seg_to_res, seg_to_cus]))

    def cmd_status(self, args: List[str]) -> None:
        """Print a snapshot of funds, riders and their orders.

        Args:
            args: Unused.
        """
        riders = self.system.riders
        print(self.display.format_status(self.system.funds,
                                         self.system.tick_count, riders))

    def cmd_orders(self, args: List[str]) -> None:
        """Print details for all orders.

        Args:
            args: Unused.
        """
        print(self.display.format_orders(self.orders.all_orders()))

    def cmd_riders(self, args: List[str]) -> None:
        """Print the status-change history of all riders.

        Args:
            args: Unused.
        """
        print(self.display.format_rider_logs(self.system.riders))

    def cmd_map(self, args: List[str]) -> None:
        """Print the ASCII map with riders and active orders.

        Args:
            args: Unused.
        """
        print(self.display.render_map(riders=self.system.riders,
                                      orders=self.orders.pending_orders()))

    def cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation clock.

        Args:
            args: Optional number of ticks.
        """
        count = self.input.parse_tick_count(args)
        for _ in range(count):
            self.system.tick()
        for issue in self.system.check_consistency(repair=True):
            print(f"Warning (repaired): {issue}")
        busy = sum(1 for r in self.system.riders if r.orders)
        print(f"Advanced {count} tick(s). Now at tick {self.system.tick_count}. "
              f"Funds: {self.system.funds}. Riders: {len(self.system.riders)} "
              f"(busy: {busy}).")

    def cmd_save(self, args: List[str]) -> None:
        """Save the simulation state to a JSON file.

        Args:
            args: Optional destination path.
        """
        path = self.system.save_state(args[0] if args else None)
        print(f"State saved to {path}")

    def cmd_check(self, args: List[str]) -> None:
        """Run the system consistency check.

        Args:
            args: Unused.
        """
        issues = self.system.check_consistency(repair=True)
        if not issues:
            print("System state is consistent.")
        else:
            for issue in issues:
                print(f"Issue (repaired): {issue}")

    def cmd_history(self, args: List[str]) -> None:
        """Print previously entered commands.

        Args:
            args: Unused.
        """
        items = self.input.history_items()
        if not items:
            print("No command history available.")
            return
        for index, item in enumerate(items, start=1):
            print(f"{index:>4}  {item}")

    def cmd_help(self, args: List[str]) -> None:
        """Print the command reference.

        Args:
            args: Unused.
        """
        print(HELP_TEXT)

    def cmd_quit(self, args: List[str]) -> None:
        """Stop the simulator.

        Args:
            args: Unused.
        """
        self.system.stop()
        print("Goodbye.")


def main(argv: Optional[List[str]] = None) -> int:
    """Program entry point.

    Args:
        argv: Command line arguments (defaults to ``sys.argv[1:]``).

    Returns:
        Process exit code.
    """
    argv = list(sys.argv[1:] if argv is None else argv)
    level = logging.DEBUG if "--debug" in argv else logging.WARNING
    logging.basicConfig(level=level,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    system_mgr = init_system()
    simulator = Simulator(system_mgr)
    try:
        simulator.run()
    finally:
        LOGGER.info("Final tick %s, funds %s",
                    globalvar.get_value("tick"), globalvar.get_value("funds"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
