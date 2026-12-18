"""Command-line entry point for the food delivery dispatch simulator.

Run with ``python src/main.py`` (add ``--debug`` for verbose logging).
"""

import logging
import sys

from display import DisplayManager
from globalvar import get_value
from grid import cell_index
from input_manager import InputManager
from order import OrderManager
from system import SystemManager, init_system

logger = logging.getLogger("dispatch")

MAX_TICKS_PER_ORDER = 5000
MAX_TICKS_PER_TICK_COMMAND = 1000
DEFAULT_SAVE_PATH = "dispatch_state.json"

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Enter an order (restaurant then customer, 0-800).
                       Runs the simulation until the order is delivered and
                       shows the assigned rider's route map.
  status (st)          System funds, riders and their state/orders.
  orders (o)           Details of all orders.
  riders (r)           Event log of every rider status change.
  map (m)              ASCII map with riders and active orders.
  tick [n] (t)         Advance simulated time by n ticks (default 1).
  save [path] (sv)     Save state to a JSON file (default dispatch_state.json).
  history (hist)       Show command history.
  !! / !n              Re-run the last command / history entry n.
  help (h, ?)          Show this help.
  quit (q) / exit (x)  Exit the program."""


class DispatchApp:
    """Interactive application wiring together all managers."""

    def __init__(self) -> None:
        """Initialise the system and build the command table."""
        init_system()
        self.order_manager = OrderManager(recruiter=SystemManager.recruit_if_funded)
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

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------
    def run(self) -> None:
        """Run the interactive command loop until quit or end of input."""
        print("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while SystemManager.is_running():
            try:
                raw = self.inputs.read_line()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not raw:
                continue
            try:
                line = self.inputs.expand_history(raw)
                command, args = self.inputs.parse_command(line)
                if not command:
                    continue
                handler = self.commands.get(command)
                if handler is None:
                    print(f"Unknown command '{command}'. Type 'help' for the command list.")
                    continue
                if line != raw:
                    print(f"-> {line}")
                self.inputs.record(line)
                handler(args)
            except ValueError as exc:
                print(f"Error: {exc}")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            except Exception:  # noqa: BLE001 - keep the simulator alive
                logger.exception("Unexpected failure while running %r", raw)
                print("Internal error occurred; the system state has been preserved.")
                issues = SystemManager.check_consistency()
                if issues:
                    print("Consistency issues detected: " + "; ".join(issues))
        print("Goodbye.")

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _rider_by_id(rider_id):
        """Return the rider with ``rider_id`` or None."""
        if rider_id is None:
            return None
        for rider in get_value("riders") or []:
            if rider.rider_id == rider_id:
                return rider
        return None

    @staticmethod
    def _active_orders() -> list:
        """Return orders that have not been completed yet."""
        return [o for o in get_value("orders") or [] if o.status != "completed"]

    # ------------------------------------------------------------------
    # Commands
    # ------------------------------------------------------------------
    def cmd_start(self, args: list) -> None:
        """Create an order, run the simulation until it completes and show the route."""
        if args:
            coords = self.inputs.parse_coordinates(args)
        else:
            coords = self.inputs.prompt_coordinates()
            if coords is None:
                print("Order input cancelled.")
                return

        restaurant = (coords[0], coords[1])
        customer = (coords[2], coords[3])
        riders_before = len(get_value("riders") or [])

        order = self.order_manager.create_order(restaurant, customer)
        self.order_manager.dispatch(order)

        print(
            f"Order #{order.id}: restaurant {order.raw_res_pos} -> cell "
            f"({cell_index(order.res_pos[0])}, {cell_index(order.res_pos[1])}) "
            f"centre {order.res_pos}"
        )
        print(
            f"           customer {order.raw_cus_pos} -> cell "
            f"({cell_index(order.cus_pos[0])}, {cell_index(order.cus_pos[1])}) "
            f"centre {order.cus_pos}"
        )

        rider = self._rider_by_id(order.rider_id)
        trail_start = len(rider.trail) - 1 if rider else None
        ticks = 0
        while order.status != "completed" and ticks < MAX_TICKS_PER_ORDER:
            SystemManager.step(self.order_manager)
            ticks += 1
            if rider is None and order.rider_id is not None:
                rider = self._rider_by_id(order.rider_id)
                if rider is not None:
                    trail_start = len(rider.trail) - 1

        new_riders = len(get_value("riders") or []) - riders_before
        if new_riders > 0:
            new_ids = [r.rider_id for r in (get_value("riders") or [])[riders_before:]]
            print(f"New rider(s) added: {', '.join('#' + str(i) for i in new_ids)}")
        else:
            print("New rider added: no")

        if order.status == "completed":
            print(
                f"Assigned rider: #{order.rider_id} (speed {rider.speed} units/tick)"
            )
            print(
                f"Time taken: {order.time_taken} ticks, distance {order.distance} units, "
                f"efficiency {order.efficiency}"
            )
        else:
            print(
                f"Order not completed after {ticks} ticks (status: {order.status}). "
                "It remains in progress."
            )

        route_trail = []
        if rider is not None and trail_start is not None:
            route_trail = rider.trail[trail_start:]
        print("Route map:")
        print(
            self.display.render_map(
                riders=[rider] if rider else [],
                orders=[order],
                trail=route_trail,
            )
        )

    def cmd_status(self, args: list) -> None:
        """Print the system status snapshot."""
        issues = SystemManager.check_consistency()
        print(
            self.display.render_status(
                tick=get_value("tick", 0),
                funds=SystemManager.fund_balance(),
                riders=get_value("riders") or [],
                pending_count=len(get_value("pending_orders") or []),
            )
        )
        if issues:
            print("Consistency issues: " + "; ".join(issues))
        else:
            print("Consistency check: OK")

    def cmd_orders(self, args: list) -> None:
        """Print details for all orders."""
        print(self.display.render_orders(get_value("orders") or []))

    def cmd_riders(self, args: list) -> None:
        """Print the status-change history of all riders."""
        print(self.display.render_rider_logs(get_value("riders") or []))

    def cmd_map(self, args: list) -> None:
        """Print the ASCII map with riders and active orders."""
        print(
            self.display.render_map(
                riders=get_value("riders") or [],
                orders=self._active_orders(),
            )
        )

    def cmd_tick(self, args: list) -> None:
        """Advance the simulated clock by one or more ticks."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise ValueError(f"tick count '{args[0]}' is not an integer") from None
        if not 1 <= count <= MAX_TICKS_PER_TICK_COMMAND:
            raise ValueError(
                f"tick count must be between 1 and {MAX_TICKS_PER_TICK_COMMAND}"
            )
        for _ in range(count):
            SystemManager.step(self.order_manager)
        print(
            f"Advanced {count} tick(s). Now at tick {get_value('tick', 0)}, "
            f"funds {SystemManager.fund_balance()}, riders {len(get_value('riders') or [])}."
        )

    def cmd_save(self, args: list) -> None:
        """Save the current system state to a JSON file."""
        path = args[0] if args else DEFAULT_SAVE_PATH
        try:
            SystemManager.save_state(path)
        except OSError as exc:
            raise ValueError(f"could not save state to '{path}': {exc}") from None
        print(f"State saved to {path}.")

    def cmd_history(self, args: list) -> None:
        """Print the command history with 1-based indices."""
        if not self.inputs.history:
            print("History is empty.")
            return
        for index, entry in enumerate(self.inputs.history, start=1):
            print(f"  {index:>3}  {entry}")

    def cmd_help(self, args: list) -> None:
        """Print the command reference."""
        print(HELP_TEXT)

    def cmd_quit(self, args: list) -> None:
        """Stop the main loop."""
        SystemManager.stop()


def main(argv=None) -> int:
    """Program entry point.

    Args:
        argv: Optional argument list (defaults to ``sys.argv[1:]``).

    Returns:
        Process exit code.
    """
    argv = sys.argv[1:] if argv is None else argv
    level = logging.DEBUG if "--debug" in argv else logging.WARNING
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    app = DispatchApp()
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
