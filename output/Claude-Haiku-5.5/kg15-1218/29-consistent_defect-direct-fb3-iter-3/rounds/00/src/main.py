"""Command-line entry point for the food delivery dispatch simulator.

Run with::

    python src/main.py [--debug]
"""

import argparse
import logging
import sys
from typing import Callable, Dict, List

import globalvar
from display import DisplayManager
from input_manager import HELP_TEXT, InputManager
from order_model import STATUS_PENDING
from path_planner import PathPlanner
from system import DEFAULT_STATE_FILE, SystemManager, init_system

logger = logging.getLogger("dispatch")

BANNER = (
    "Food Delivery Order Dispatch System\n"
    "Type 'help' for commands. Map is 8x8 cells of 100 units."
)
MAX_TICKS_PER_COMMAND = 10000


class DispatchApp:
    """Interactive command loop wiring together all modules."""

    def __init__(
        self,
        system: SystemManager,
        display: DisplayManager,
        inputs: InputManager,
    ) -> None:
        """Create the application.

        Args:
            system: System manager holding funds, riders and orders.
            display: Display manager for text and map output.
            inputs: Input manager for reading and parsing commands.
        """
        self.system = system
        self.display = display
        self.inputs = inputs
        self._handlers: Dict[str, Callable[[List[str]], None]] = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "tick": self.cmd_tick,
            "run": self.cmd_run,
            "save": self.cmd_save,
            "load": self.cmd_load,
            "history": self.cmd_history,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
            "exit": self.cmd_quit,
        }

    def run(self) -> None:
        """Run the main loop until quit, EOF or interrupt."""
        print(BANNER)
        while self.system.running:
            try:
                line = self.inputs.read_line()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line.strip():
                continue
            self.execute(line)

    def execute(self, line: str) -> None:
        """Parse and run one command, reporting errors without crashing.

        Args:
            line: Raw command line.
        """
        try:
            name, args = InputManager.parse_command(line)
            handler = self._handlers.get(name)
            if handler is None:
                raise ValueError(f"unknown command '{name}'. Type 'help' for the list.")
            handler(args)
        except ValueError as exc:
            print(f"Error: {exc}")
        except LookupError as exc:
            print(f"Error: {exc}")
        except OSError as exc:
            print(f"File error: {exc}")
        except Exception:  # pylint: disable=broad-except
            logger.exception("Unexpected failure while executing '%s'", line)
            print("Unexpected internal error; system state was preserved.")
            issues = self.system.consistency_issues()
            if issues:
                fixed = self.system.repair_states()
                print(f"Repaired {fixed} rider state(s).")

    def cmd_start(self, args: List[str]) -> None:
        """Create an order and dispatch it to the best rider."""
        if args:
            coords = InputManager.parse_coordinates(args)
        else:
            coords = self.inputs.prompt_coordinates()

        order = self.system.orders.create_order(coords)
        recruited = self.system.recruit_if_needed()
        self.system.orders.dispatch_pending()

        print(f"Order #{order.id} created at tick {order.start_tick}.")
        print(
            f"Restaurant: input ({coords[0]},{coords[1]}) -> grid "
            f"{order.restaurant}"
        )
        print(
            f"Customer:   input ({coords[2]},{coords[3]}) -> grid "
            f"{order.customer}"
        )
        if recruited:
            new_ids = ", ".join(
                f"#{r.rider_id}" for r in self.system.riders[-recruited:]
            )
            print(f"New rider added: yes ({new_ids}), cost {recruited * 500}.")
        else:
            print("New rider added: no")

        if order.status == STATUS_PENDING:
            print(
                "No rider can take this order yet (no riders available and "
                "funds are insufficient to recruit)."
            )
            return

        rider = self.system.get_rider(order.rider_id)
        if rider is None:
            print("Error: assigned rider could not be found.")
            return
        pickup = PathPlanner.manhattan(rider.position, order.restaurant)
        total = pickup + order.distance
        ticks = PathPlanner.estimate_ticks(total, rider.speed)
        print(
            f"Assigned to rider #{rider.rider_id} at ({rider.x},{rider.y}), "
            f"speed {rider.speed} units/tick."
        )
        print(
            f"Pickup distance {pickup}, delivery distance {order.distance}, "
            f"estimated time {ticks} ticks."
        )
        route = PathPlanner.trace_route(
            rider.position, [order.restaurant, order.customer]
        )
        print("Route map (this order's pickup and delivery legs):")
        print(self.display.render_map(route=route, rider=rider))

    def cmd_status(self, args: List[str]) -> None:
        """Show funds, riders and any consistency issues."""
        print(self.display.status_text())
        issues = self.system.consistency_issues()
        if issues:
            print("Consistency warnings:")
            for issue in issues:
                print(f"  - {issue}")

    def cmd_orders(self, args: List[str]) -> None:
        """Show all orders."""
        print(self.display.orders_text())

    def cmd_riders(self, args: List[str]) -> None:
        """Show the full status-change log of every rider."""
        print(self.display.riders_log_text())

    def cmd_map(self, args: List[str]) -> None:
        """Show the ASCII map."""
        print(self.display.render_map())

    def cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation by ``n`` ticks (default 1)."""
        count = 1
        if args:
            count = InputManager.parse_coordinate(args[0]) if False else int(args[0])
        if count <= 0 or count > MAX_TICKS_PER_COMMAND:
            raise ValueError(f"tick count must be between 1 and {MAX_TICKS_PER_COMMAND}")
        completed_before = self._completed_count()
        for _ in range(count):
            self.system.step()
        completed = self._completed_count() - completed_before
        print(
            f"Advanced {count} tick(s); now at tick {self.system.tick}. "
            f"Orders completed: {completed}."
        )

    def cmd_run(self, args: List[str]) -> None:
        """Advance until every assigned order has been delivered."""
        executed = self.system.run_until_idle(MAX_TICKS_PER_COMMAND)
        pending = self.system.pending_count()
        print(f"Ran {executed} tick(s); now at tick {self.system.tick}.")
        if pending:
            print(f"{pending} order(s) remain pending (no rider available).")
        else:
            print("All orders are delivered or assigned.")

    def cmd_save(self, args: List[str]) -> None:
        """Save the system state to a JSON file."""
        path = args[0] if args else DEFAULT_STATE_FILE
        self.system.save_state(path)
        print(f"State saved to {path}.")

    def cmd_load(self, args: List[str]) -> None:
        """Load the system state from a JSON file."""
        path = args[0] if args else DEFAULT_STATE_FILE
        self.system.load_state(path)
        print(f"State loaded from {path} (tick {self.system.tick}).")

    def cmd_history(self, args: List[str]) -> None:
        """Print previously entered commands."""
        history = self.inputs.history
        if not history:
            print("No command history yet.")
            return
        for index, entry in enumerate(history, start=1):
            print(f"{index:>4}  {entry}")

    def cmd_help(self, args: List[str]) -> None:
        """Print the command reference."""
        print(HELP_TEXT)

    def cmd_quit(self, args: List[str]) -> None:
        """Stop the main loop."""
        self.system.stop()
        print("Goodbye.")

    def _completed_count(self) -> int:
        """Return the number of completed orders."""
        return sum(
            1 for o in (globalvar.get_value("orders") or [])
            if o.status == "completed"
        )


def main(argv=None) -> int:
    """Program entry point.

    Args:
        argv: Optional argument list (defaults to ``sys.argv[1:]``).

    Returns:
        Process exit code.
    """
    parser = argparse.ArgumentParser(
        description="Food delivery order dispatch simulator (CLI)."
    )
    parser.add_argument(
        "--debug", action="store_true", help="enable debug logging to stderr"
    )
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    system = init_system()
    app = DispatchApp(system, DisplayManager(), InputManager())
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
