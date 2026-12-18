"""Command-line entry point for the food delivery dispatch simulator."""

import argparse
import logging
import sys
from typing import Callable, Dict, List, Optional, Sequence, Tuple

import system
from config import DEFAULT_STATE_FILE, MAX_SIMULATION_TICKS, RIDER_SPEED
from display import DisplayManager
from input_manager import HELP_TEXT, InputManager
from order import OrderManager
from order_model import STATUS_COMPLETED, Order
from rider import Rider

logger = logging.getLogger("dispatch")


class DispatchApp:
    """Interactive command loop tying all modules together.

    Attributes:
        inputs: Command reader and parser.
        display: Output formatter.
        order_manager: Order creation and dispatch.
        out: Output function (defaults to print).
    """

    def __init__(
        self,
        input_manager: Optional[InputManager] = None,
        display: Optional[DisplayManager] = None,
        out: Callable[[str], None] = print,
    ) -> None:
        """Create the application with optional injected collaborators."""
        self.inputs = input_manager or InputManager()
        self.display = display or DisplayManager()
        self.out = out
        self.order_manager = OrderManager()
        self.handlers: Dict[str, Callable[[List[str]], None]] = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "tick": self.cmd_tick,
            "save": self.cmd_save,
            "load": self.cmd_load,
            "history": self.cmd_history,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
        }

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------
    def run(self) -> None:
        """Run the interactive loop until the user quits."""
        system.init_system()
        self.out("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while system.is_running():
            try:
                line = self.inputs.read_line("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                self.out("")
                break
            try:
                self.execute(line)
            except Exception as exc:  # noqa: BLE001 - keep the loop alive
                logger.exception("Unhandled error while executing command")
                self.out(f"Error: {exc}. The system state was kept; please try again.")

    def execute(self, line: str) -> None:
        """Resolve and dispatch one command line."""
        try:
            text = self.inputs.resolve(line)
        except ValueError as exc:
            self.out(f"Error: {exc}")
            return
        command, args = self.inputs.parse_command(text)
        if not command:
            return
        handler = self.handlers.get(command)
        if handler is None:
            self.out(f"Unknown command '{command}'. Type 'help' for the list of commands.")
            return
        handler(args)

    # ------------------------------------------------------------------
    # Command handlers
    # ------------------------------------------------------------------
    def cmd_start(self, args: List[str]) -> None:
        """Create an order, assign a rider, and simulate until it is delivered."""
        try:
            if args:
                coords = self.inputs.parse_coordinates(" ".join(args))
            else:
                text = self.inputs.read_line("Enter restaurant x y and customer x y (0-1000): ")
                coords = self.inputs.parse_coordinates(text)
        except ValueError as exc:
            self.out(f"Invalid input: {exc}")
            return

        riders_before = len(system.get_riders())
        try:
            order = self.order_manager.create_order(coords)
        except ValueError as exc:
            self.out(f"Invalid order: {exc}")
            return

        dispatched = self.order_manager.dispatch_pending()
        rider = next((r for o, r in dispatched if o is order), None)
        new_riders = system.get_riders()[riders_before:]

        self.out(f"Order #{order.id} created at tick {order.start_tick}")
        self.out(
            f"Restaurant: input ({coords[0]},{coords[1]}) -> grid point {order.res_pos} "
            f"cell {order.res_pos[0] // 100},{order.res_pos[1] // 100}"
        )
        self.out(
            f"Customer:   input ({coords[2]},{coords[3]}) -> grid point {order.cus_pos} "
            f"cell {order.cus_pos[0] // 100},{order.cus_pos[1] // 100}"
        )
        for new in new_riders:
            self.out(f"New rider R{new.rider_id} recruited (funds now {system.get_funds()})")
        if not new_riders:
            self.out("No new rider recruited.")

        if rider is None:
            self.out(
                "Order queued: no rider available (funds too low to recruit). "
                "It will be dispatched once a rider can be recruited."
            )
            return

        self.out(f"Assigned to R{rider.rider_id} (active orders: {rider.active_order_count()})")
        route, ticks = self._simulate_until_done(order, rider)
        taken = order.time_taken()
        self.out(f"Speed: {rider.speed} units/tick  Time: {taken if taken is not None else ticks} ticks")
        if order.status == STATUS_COMPLETED:
            self.out(f"Order #{order.id} delivered. Efficiency: {order.efficiency():.2f} units/tick")
        else:
            self.out(f"Order #{order.id} still in progress after {ticks} ticks.")
        self.out(self.display.render_map(riders=[rider], orders=[order], route=route))

    def cmd_status(self, args: List[str]) -> None:
        """Print the system status snapshot."""
        self.out(self.display.render_status(system.get_funds(), system.get_riders(), system.get_tick()))

    def cmd_orders(self, args: List[str]) -> None:
        """Print details for all orders."""
        self.out(self.display.render_orders(self.order_manager.all_orders()))

    def cmd_riders(self, args: List[str]) -> None:
        """Print the recorded status-change log for every rider."""
        self.out(self.display.render_rider_logs(system.get_riders()))

    def cmd_map(self, args: List[str]) -> None:
        """Print the ASCII map with riders and active orders."""
        active = [o for o in self.order_manager.all_orders() if o.status != STATUS_COMPLETED]
        self.out(self.display.render_map(riders=system.get_riders(), orders=active))

    def cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation by one or more ticks."""
        try:
            count = self.inputs.parse_int(args, 1)
        except ValueError as exc:
            self.out(f"Invalid input: {exc}")
            return
        if count < 1 or count > MAX_SIMULATION_TICKS:
            self.out(f"Tick count must be between 1 and {MAX_SIMULATION_TICKS}.")
            return
        for _ in range(count):
            self.order_manager.dispatch_pending()
            system.advance_tick()
        self.out(f"Advanced {count} tick(s). Current tick: {system.get_tick()}")

    def cmd_save(self, args: List[str]) -> None:
        """Save the simulation state to a JSON file."""
        path = args[0] if args else DEFAULT_STATE_FILE
        try:
            system.save_state(path)
            self.out(f"State saved to {path}")
        except OSError as exc:
            self.out(f"Could not save state: {exc}")

    def cmd_load(self, args: List[str]) -> None:
        """Load the simulation state from a JSON file."""
        path = args[0] if args else DEFAULT_STATE_FILE
        try:
            system.load_state(path)
            self.out(f"State loaded from {path}")
        except (OSError, ValueError, KeyError) as exc:
            self.out(f"Could not load state: {exc}")

    def cmd_history(self, args: List[str]) -> None:
        """Print the command history."""
        if not self.inputs.history:
            self.out("History is empty.")
            return
        for index, entry in enumerate(self.inputs.history, start=1):
            self.out(f"{index:>4}  {entry}")

    def cmd_help(self, args: List[str]) -> None:
        """Print the command help text."""
        self.out(HELP_TEXT)

    def cmd_quit(self, args: List[str]) -> None:
        """Stop the main loop."""
        system.stop()
        self.out("Goodbye.")

    # ------------------------------------------------------------------
    # Simulation helper
    # ------------------------------------------------------------------
    def _simulate_until_done(self, order: Order, rider: Rider) -> Tuple[List[Tuple[int, int]], int]:
        """Advance the world until ``order`` is delivered or the bound is reached.

        Args:
            order: Order being tracked.
            rider: Rider assigned to the order.

        Returns:
            ``(route, ticks)`` where route lists the rider's positions per tick.
        """
        route: List[Tuple[int, int]] = [rider.position]
        ticks = 0
        while order.status != STATUS_COMPLETED and ticks < MAX_SIMULATION_TICKS:
            self.order_manager.dispatch_pending()
            system.advance_tick()
            ticks += 1
            route.append(rider.position)
        return route, ticks


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Parse arguments, configure logging, and run the dispatch simulator."""
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--debug", action="store_true", help="enable debug logging to stderr")
    parser.add_argument("--log-file", default=None, help="write log output to this file")
    options = parser.parse_args(argv)

    level = logging.DEBUG if options.debug else logging.WARNING
    handlers: List[logging.Handler] = [logging.StreamHandler(sys.stderr)]
    if options.log_file:
        handlers.append(logging.FileHandler(options.log_file, encoding="utf-8"))
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=handlers,
    )

    app = DispatchApp()
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
