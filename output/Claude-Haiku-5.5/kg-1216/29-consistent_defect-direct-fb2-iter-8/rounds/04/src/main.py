"""Command-line entry point for the food delivery dispatch simulator.

Run with ``python src/main.py [--config FILE] [--debug]``.
"""

import argparse
import logging
import sys
from typing import Callable, Dict, List, Optional

import globalvar
from display import DisplayManager
from input_manager import InputCancelled, InputError, InputManager
from order_model import Order
from path_planner import PathPlanner
from system import SystemManager, init_system

logger = logging.getLogger("dispatch")

BANNER = (
    "=== Food Delivery Order Dispatch System ===\n"
    "Type 'help' for commands, 'quit' to exit."
)


class DispatchApp:
    """Interactive application wiring together the managers."""

    def __init__(self, system: SystemManager, display: DisplayManager,
                 inp: InputManager) -> None:
        """Create the application.

        Args:
            system: The system manager.
            display: The display manager.
            inp: The input manager.
        """
        self.system = system
        self.display = display
        self.inp = inp
        self.handlers: Dict[str, Callable[[List[str]], None]] = {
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

    # ------------------------------------------------------------ main loop
    def run(self) -> None:
        """Run the interactive loop until the user quits or input ends."""
        print(BANNER)
        while self.system.running:
            try:
                line = self.inp.read_line("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            try:
                name, args = self.inp.parse_command(line)
                if not name:
                    continue
                self.handlers[name](args)
            except InputError as exc:
                print(f"Error: {exc}")
            except InputCancelled as exc:
                print(f"{exc}.")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            except Exception:  # Error recovery: keep the system running.
                logger.exception("Unexpected error while handling command")
                print("An unexpected error occurred; system state preserved.")
            for issue in self.system.check_consistency():
                logger.warning("Consistency issue: %s", issue)
        print("Goodbye.")

    # -------------------------------------------------------------- commands
    def cmd_start(self, args: List[str]) -> None:
        """Create an order: ``start [rx ry cx cy]``."""
        coords = self.inp.parse_coordinates(args) if args else self.inp.prompt_coordinates()
        res_pos = (coords[0], coords[1])
        cus_pos = (coords[2], coords[3])
        order, rider, new_riders = self.system.dispatch_order(res_pos, cus_pos)
        print(f"Order #{order.id} created.")
        print(
            f"Restaurant grid cell: ({order.res_pos[0]}, {order.res_pos[1]})   "
            f"Customer grid cell: ({order.cus_pos[0]}, {order.cus_pos[1]})"
        )
        if new_riders:
            ids = ", ".join(f"#{r.rider_id}" for r in new_riders)
            print(f"New rider(s) added: {ids} (cost {self.system.config['recruit_cost']} each)")
        else:
            print("No new rider added.")
        if rider is None:
            print("No rider could be assigned; the order remains pending.")
            return
        queued = len(rider.pending_orders()) + (1 if rider.current_order else 0)
        print(f"Assigned to rider #{rider.rider_id} (orders in its queue: {queued}).")
        route = PathPlanner.plan_multi(rider.position, [order.res_pos, order.cus_pos])
        print(self.display.render_route_summary(rider, order, route))
        print(self.display.render_map(
            riders=[rider], orders=[order], route=[rider.position] + route))
        ticks = self.system.run_until_completed(order)
        if order.status == Order.STATUS_COMPLETED:
            print(
                f"Order #{order.id} delivered after {ticks} tick(s). "
                f"Time taken: {order.time_taken}, distance: {order.distance}, "
                f"efficiency: {order.efficiency}"
            )
        else:
            print(f"Order #{order.id} not completed within the tick limit.")

    def cmd_status(self, _args: List[str]) -> None:
        """Show fund balance, riders and their orders."""
        unfinished = len(self.system.order_manager.unfinished_orders())
        print(self.display.render_status(self.system.funds, self.system.riders, unfinished))

    def cmd_orders(self, _args: List[str]) -> None:
        """Show details for all orders."""
        print(self.display.render_orders(self.system.order_manager.orders))

    def cmd_riders(self, _args: List[str]) -> None:
        """Show every recorded rider status change."""
        print(self.display.render_riders(self.system.riders))
        print(self.display.render_rider_log(self.system.riders))

    def cmd_map(self, _args: List[str]) -> None:
        """Show the ASCII map with riders and unfinished orders."""
        orders = self.system.order_manager.unfinished_orders()
        print(self.display.render_map(riders=self.system.riders, orders=orders))

    def cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation: ``tick [n]``."""
        count = self.inp.parse_positive_int(args, default=1, maximum=100000)
        for _ in range(count):
            self.system.tick()
        print(f"Simulated time: {self.system.now}")

    def cmd_save(self, args: List[str]) -> None:
        """Save state to JSON: ``save [path]``."""
        path = self.system.save_state(args[0] if args else None)
        print(f"State saved to {path}")

    def cmd_history(self, _args: List[str]) -> None:
        """Print the command history."""
        if not self.inp.history:
            print("History is empty.")
        for index, line in enumerate(self.inp.history, 1):
            print(f"{index:>4}  {line}")

    def cmd_help(self, _args: List[str]) -> None:
        """Print help text."""
        print(self.display.render_help())

    def cmd_quit(self, _args: List[str]) -> None:
        """Stop the main loop."""
        self.system.shutdown()


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    """Parse command-line options."""
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--config", default=None, help="path to a JSON configuration file")
    parser.add_argument("--debug", action="store_true", help="enable debug logging")
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    """Program entry point.

    Args:
        argv: Optional argument list (defaults to ``sys.argv[1:]``).

    Returns:
        Process exit code.
    """
    options = parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if options.debug else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    try:
        system = init_system(options.config)
    except Exception:
        logger.exception("System initialisation failed")
        return 1
    app = DispatchApp(system, DisplayManager(), InputManager())
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
