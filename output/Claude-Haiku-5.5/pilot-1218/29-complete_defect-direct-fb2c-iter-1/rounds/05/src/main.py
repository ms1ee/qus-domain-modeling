"""Entry point for the command-line food delivery dispatch simulator.

Run with ``python src/main.py [--config FILE] [--log-level LEVEL]``.
"""

import argparse
import logging
import sys
from typing import List, Optional

from display import DisplayManager
from globalvar import get_value, set_value
from input_manager import InputError, InputManager
from order_model import ORDER_COMPLETED
from system import SystemManager, init_system

logger = logging.getLogger("dispatch")


class DispatchApp:
    """Wires the command menu to the system, order and display modules.

    Attributes:
        system: The active ``SystemManager``.
        inputs: The ``InputManager`` used for reading commands.
        display: The ``DisplayManager`` used for output.
    """

    def __init__(
        self,
        inputs: InputManager,
        display: DisplayManager,
        config_path: Optional[str] = None,
        writer=print,
    ) -> None:
        """Initialise the system and command table.

        Args:
            inputs: Input manager instance.
            display: Display manager instance.
            config_path: Optional JSON configuration file.
            writer: Output function (default ``print``).
        """
        self.system: SystemManager = init_system()
        self.inputs = inputs
        self.display = display
        self.out = writer
        if config_path:
            try:
                self.system.load_config(config_path)
                self.out(f"Loaded configuration from {config_path}.")
            except (OSError, ValueError) as exc:
                self.out(f"Warning: could not load configuration ({exc}); using defaults.")
        self.commands = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "tick": self.cmd_tick,
            "history": self.cmd_history,
            "save": self.cmd_save,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
            "exit": self.cmd_quit,
        }

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------
    def run(self) -> None:
        """Run the interactive command loop until the user quits."""
        self.out("Food delivery dispatch simulator. Type 'help' for commands.")
        while get_value("running", True):
            try:
                line = self.inputs.read_line()
            except (EOFError, KeyboardInterrupt):
                self.out("")
                set_value("running", False)
                break
            command, args = self.inputs.parse_command(line)
            if not command:
                continue
            handler = self.commands.get(command)
            if handler is None:
                self.out(f"Unknown command '{command}'. Type 'help' for the list of commands.")
                continue
            try:
                handler(args)
            except InputError as exc:
                self.out(f"Input error: {exc}")
            except Exception as exc:  # error recovery: keep the program alive
                logger.exception("command '%s' failed", command)
                self.out(f"Unexpected error: {exc}. Checking system state...")
                for fix in self.system.check_consistency():
                    self.out(f"  repaired: {fix}")

    # ------------------------------------------------------------------
    # Commands
    # ------------------------------------------------------------------
    def cmd_start(self, args: List[str]) -> None:
        """Create an order, assign it and run the simulation until delivery.

        Shows the grid coordinates of the restaurant and customer, whether a
        new rider was recruited, and a route map of the assigned rider.
        """
        if len(args) == 4:
            values = InputManager.parse_coordinates(args)
        elif args:
            values = InputManager.parse_coordinates(args)
        else:
            values = self.inputs.prompt_coordinates()

        riders_before = {rider.rider_id for rider in self.system.riders}
        orders = self.system.order_manager
        order = orders.create_order(values)
        self.system.check_recruitment()
        rider = orders.assign_order(order)

        trail = []
        if rider is not None:
            trail.append(rider.position)

        max_ticks = int(self.system.config.get("max_ticks_per_order", 1000))
        ticks = 0
        while order.status != ORDER_COMPLETED and ticks < max_ticks:
            self.system.tick()
            ticks += 1
            if order.rider_id is not None:
                assigned = self.system.get_rider(order.rider_id)
                if assigned is not None and (not trail or trail[-1] != assigned.position):
                    trail.append(assigned.position)

        new_riders = [
            rider_obj.rider_id
            for rider_obj in self.system.riders
            if rider_obj.rider_id not in riders_before
        ]
        self.out(f"Order #{order.id} created.")
        self.out(f"Restaurant grid centre: {order.res_center}")
        self.out(f"Customer grid centre:   {order.cus_center}")
        if new_riders:
            self.out(f"New rider added: Yes (rider #{', #'.join(map(str, new_riders))})")
        else:
            self.out("New rider added: No")

        assigned_rider = self.system.get_rider(order.rider_id) if order.rider_id is not None else None
        if assigned_rider is None:
            self.out(
                f"No rider available yet; order is pending after {ticks} tick(s). "
                "Use 'tick' to advance time."
            )
            self.out(self.display.render_map(self.system.riders, [order]))
            return

        self.out(f"Assigned rider: #{assigned_rider.rider_id} (speed {assigned_rider.speed} units/tick)")
        if order.status == ORDER_COMPLETED:
            self.out(
                f"Delivered after {order.time_taken} tick(s); distance {order.distance} "
                f"grid units; efficiency {order.efficiency}"
            )
        else:
            self.out(
                f"Order not completed after {ticks} tick(s); status: {order.status}. "
                "Use 'tick' to continue."
            )
        self.out("Route map:")
        self.out(self.display.render_map([assigned_rider], [order], trail))

    def cmd_status(self, args: List[str]) -> None:
        """Show funds, rider count and each rider's state and orders."""
        self.out(
            self.display.format_status(
                self.system.funds, self.system.riders, self.system.tick_count
            )
        )

    def cmd_orders(self, args: List[str]) -> None:
        """Show details of every order."""
        self.out(self.display.format_orders(get_value("orders", [])))

    def cmd_riders(self, args: List[str]) -> None:
        """Show the recorded status-change log of every rider."""
        self.out(self.display.format_rider_logs(self.system.riders))

    def cmd_map(self, args: List[str]) -> None:
        """Show the map with riders and active orders."""
        active = [order for order in get_value("orders", []) if order.status != ORDER_COMPLETED]
        self.out(self.display.render_map(self.system.riders, active))

    def cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation by one or more ticks."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise InputError(f"'{args[0]}' is not an integer") from None
        if not 1 <= count <= 10000:
            raise InputError("tick count must be between 1 and 10000")
        for _ in range(count):
            self.system.tick()
        self.out(f"Advanced {count} tick(s). Current tick: {self.system.tick_count}.")

    def cmd_history(self, args: List[str]) -> None:
        """Show the command history."""
        if not self.inputs.history:
            self.out("History is empty.")
            return
        for index, line in enumerate(self.inputs.history, start=1):
            self.out(f"{index:>4}  {line}")

    def cmd_save(self, args: List[str]) -> None:
        """Save configuration, riders and orders to a JSON file."""
        path = args[0] if args else str(self.system.config.get("state_file", "dispatch_state.json"))
        try:
            self.system.save_state(path)
        except OSError as exc:
            raise InputError(f"could not write '{path}': {exc}") from None
        self.out(f"State saved to {path}.")

    def cmd_help(self, args: List[str]) -> None:
        """Show the list of commands."""
        self.out(self.inputs.help_text())

    def cmd_quit(self, args: List[str]) -> None:
        """Exit the program."""
        set_value("running", False)
        self.out("Goodbye.")


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--config", help="JSON file with system parameters")
    parser.add_argument(
        "--log-level",
        default="WARNING",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="logging verbosity (default WARNING)",
    )
    parser.add_argument("--log-file", help="write logs to this file instead of stderr")
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    """Program entry point.

    Args:
        argv: Optional argument list (defaults to ``sys.argv[1:]``).

    Returns:
        Process exit code.
    """
    args = parse_args(argv)
    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        filename=args.log_file,
    )
    app = DispatchApp(InputManager(), DisplayManager(), config_path=args.config)
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
