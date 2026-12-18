"""Command-line entry point for the food delivery dispatch simulator.

Each command is one step of the simulated clock when it advances time: the
``tick [n]`` command runs n iterations of the simulation loop, and every
iteration represents one unit of time (a tick).

Run with:  python src/main.py [--debug]
"""

import logging
import sys
from typing import Callable, Dict, List

import globalvar
from display import DisplayManager
from input_manager import InputManager
from path_planner import PathPlanner
from system import SystemManager, init_system

logger = logging.getLogger("dispatch")

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy] [s]  Create an order: restaurant then customer coordinates (0-800).
  status [t]               Show funds, riders and their orders.
  orders [o]               Show details of all orders.
  riders [r]               Show the status change log of every rider.
  map [m]                  Show the ASCII map with riders and orders.
  tick [n] [k]             Advance the simulation by n ticks (default 1).
  check [c]                Verify internal state consistency.
  save [path] [w]          Save configuration, riders and orders to JSON.
  history [h]              Show previously entered commands.
  help [?]                 Show this help.
  quit / exit [q]          Leave the program."""


class DispatchApp:
    """Interactive application that connects user input to the system.

    Attributes:
        system: Active SystemManager.
        display: DisplayManager used for all output.
        inputs: InputManager used for parsing and history.
        planner: PathPlanner used for route previews.
    """

    def __init__(self, system: SystemManager = None) -> None:
        """Create the application, initialising the system when needed.

        Args:
            system: Optional pre-built SystemManager.
        """
        self.system = system or init_system()
        self.display = DisplayManager()
        self.inputs = InputManager()
        self.planner = PathPlanner()
        self._handlers: Dict[str, Callable[[List[str]], None]] = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "tick": self.cmd_tick,
            "check": self.cmd_check,
            "save": self.cmd_save,
            "history": self.cmd_history,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
            "exit": self.cmd_quit,
        }

    def run(self) -> None:
        """Run the main command loop until the system stops."""
        print("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        self.system.is_running = True
        while self.system.is_running:
            try:
                line = self.inputs.read_line("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                print()
                self.system.is_running = False
                break
            if not line:
                continue
            self.inputs.record(line)
            try:
                self.execute(line)
            except ValueError as exc:
                print(f"Error: {exc}")
            except Exception:  # keep the simulation alive after unexpected faults
                logger.exception("Unexpected error while handling '%s'", line)
                print("Unexpected internal error; the system state has been preserved.")

    def execute(self, line: str) -> None:
        """Parse and run one command line.

        Args:
            line: Raw command line.

        Raises:
            ValueError: For unknown commands or invalid arguments.
        """
        command, args = self.inputs.parse(line)
        if not command:
            return
        self._handlers[command](args)

    def cmd_start(self, args: List[str]) -> None:
        """Create an order, recruit riders if funds allow and assign it.

        Args:
            args: Optional four coordinates; prompts when missing.
        """
        if len(args) != 4:
            tokens = self.inputs.read_line(
                "Enter restaurant_x restaurant_y customer_x customer_y: "
            ).split()
            args = tokens
        rx, ry, cx, cy = self.inputs.parse_coordinates(args)
        order = self.system.order_manager.create_order((rx, ry), (cx, cy))
        new_riders = self.system.recruit_riders()
        self.system.order_manager.assign_pending()

        print(f"Order #{order.id} created at tick {order.start_time}.")
        print(f"Restaurant: input ({rx},{ry}) -> grid center {order.restaurant_pos}")
        print(f"Customer  : input ({cx},{cy}) -> grid center {order.customer_pos}")
        if new_riders:
            ids = ", ".join(f"#{r.rider_id}" for r in new_riders)
            print(f"New rider(s) recruited: {ids}")
        else:
            print(f"No new rider recruited (funds {self.system.funds}).")
        if order.rider_id is None:
            print("No rider available; the order is pending.")
            return
        rider = self.system.get_rider(order.rider_id)
        print(f"Assigned to rider #{order.rider_id}.")
        print(self.display.render_route(rider, order, self.planner))

    def cmd_status(self, args: List[str]) -> None:
        """Print the system status snapshot.

        Args:
            args: Ignored.
        """
        print(self.display.render_status(self.system))

    def cmd_orders(self, args: List[str]) -> None:
        """Print the table of all orders.

        Args:
            args: Ignored.
        """
        print(self.display.render_orders(self.system.order_manager.orders))

    def cmd_riders(self, args: List[str]) -> None:
        """Print the status change records of all riders.

        Args:
            args: Ignored.
        """
        print(self.display.render_rider_logs(self.system.riders))

    def cmd_map(self, args: List[str]) -> None:
        """Print the ASCII map with riders and active orders.

        Args:
            args: Ignored.
        """
        orders = self.system.order_manager.active_orders()
        print(self.display.render_map(riders=self.system.riders, orders=orders))

    def cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation by the requested number of ticks.

        Args:
            args: Optional tick count between 1 and 10000.

        Raises:
            ValueError: If the count is invalid.
        """
        count = self.inputs.parse_int(args[0], "tick count") if args else 1
        if not 1 <= count <= 10000:
            raise ValueError("tick count must be between 1 and 10000")
        for _ in range(count):
            for order in self.system.tick():
                print(f"Tick {self.system.current_tick}: order #{order.id} delivered by "
                      f"rider #{order.rider_id} in {order.time_taken} tick(s).")
        print(f"Simulation time: tick {self.system.current_tick}")

    def cmd_check(self, args: List[str]) -> None:
        """Run the state consistency checks and print the result.

        Args:
            args: Ignored.
        """
        issues = self.system.check_consistency()
        if not issues:
            print("System state is consistent.")
        for issue in issues:
            print(f"Inconsistency: {issue}")

    def cmd_save(self, args: List[str]) -> None:
        """Save the system state to a JSON file.

        Args:
            args: Optional destination path.
        """
        path = args[0] if args else str(self.system.config["save_file"])
        self.system.save_state(path)
        print(f"State saved to {path}.")

    def cmd_history(self, args: List[str]) -> None:
        """Print the command history.

        Args:
            args: Ignored.
        """
        if not self.inputs.command_history:
            print("No commands yet.")
            return
        for index, line in enumerate(self.inputs.command_history, start=1):
            print(f"{index:>4}  {line}")

    def cmd_help(self, args: List[str]) -> None:
        """Print the command reference.

        Args:
            args: Ignored.
        """
        print(HELP_TEXT)

    def cmd_quit(self, args: List[str]) -> None:
        """Stop the main loop.

        Args:
            args: Ignored.
        """
        self.system.is_running = False
        print("Goodbye.")


def main(argv: List[str] = None) -> int:
    """Program entry point.

    Args:
        argv: Command-line arguments excluding the program name.

    Returns:
        Process exit status.
    """
    argv = list(sys.argv[1:] if argv is None else argv)
    level = logging.DEBUG if "--debug" in argv else logging.WARNING
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        stream=sys.stderr,
    )
    app = DispatchApp()
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
