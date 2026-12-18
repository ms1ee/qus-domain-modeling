"""Command parsing, interactive menu loop and input validation."""

import logging
from typing import Callable, Dict, List, Optional, Sequence

import config
import globalvar
import system
from display import DisplayManager
from order import OrderManager
from path_planner import PathPlanner, validate_coordinate

logger = logging.getLogger(__name__)

COORDINATE_NAMES = ("restaurant_x", "restaurant_y", "customer_x", "customer_y")


class InputManager:
    """Interactive command-line interface for the dispatch simulator.

    Each iteration of the main loop advances simulated time by one tick and
    then waits for a command. Supports aliases, '!!' to repeat the last
    command, and a command history.
    """

    ALIASES: Dict[str, str] = {
        "s": "start",
        "st": "status",
        "o": "orders",
        "r": "riders",
        "m": "map",
        "t": "tick",
        "h": "help",
        "?": "help",
        "hist": "history",
        "w": "save",
        "c": "check",
        "q": "quit",
        "x": "exit",
    }

    HELP_TEXT = (
        "Commands:\n"
        "  start [rx ry cx cy]  Create an order (restaurant, then customer)\n"
        "  status (st)          Funds, riders and their orders\n"
        "  orders (o)           Details of all orders\n"
        "  riders (r)           Rider status-change log\n"
        "  map (m)              Show the ASCII map\n"
        "  tick [n] (t)         Advance simulated time by n ticks (default 1)\n"
        "  save [path] (w)      Save state to a JSON file\n"
        "  check (c)            Run a system consistency check\n"
        "  history (hist)       Show command history; '!!' repeats the last command\n"
        "  help (h, ?)          Show this help\n"
        "  quit (q) / exit (x)  Leave the program"
    )

    def __init__(
        self,
        order_manager: Optional[OrderManager] = None,
        display: Optional[DisplayManager] = None,
        reader: Optional[Callable[[str], str]] = None,
        writer: Optional[Callable[..., None]] = None,
    ) -> None:
        """Create the input manager.

        Args:
            order_manager: Order manager used by the start command.
            display: Display manager used for all output formatting.
            reader: Function used to read a line (default: ``input``).
            writer: Function used to print output (default: ``print``).
        """
        self.order_manager = order_manager or OrderManager()
        self.display = display or DisplayManager()
        self.planner = PathPlanner(avoid_conflicts=config.get("avoid_conflicts"))
        self.command_history: List[str] = []
        self._reader = reader or input
        self._writer = writer or print
        self._handlers: Dict[str, Callable[[Sequence[str]], None]] = {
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
        self._enable_line_editing()

    # ------------------------------------------------------------------
    # Infrastructure
    # ------------------------------------------------------------------
    @staticmethod
    def _enable_line_editing() -> None:
        """Enable arrow-key history on platforms that provide readline."""
        try:
            import readline  # noqa: F401  pylint: disable=unused-import
        except ImportError:
            logger.debug("readline not available; line editing disabled")

    def _say(self, text: str = "") -> None:
        """Write a line of output."""
        self._writer(text)

    def _read(self, prompt: str) -> str:
        """Read one line of input."""
        return self._reader(prompt)

    def run(self) -> None:
        """Run the main simulation loop until the system stops.

        Each iteration advances one tick, prompts for a command and dispatches
        it. Unexpected errors are reported and a consistency check is run so
        the simulation can recover.
        """
        self._say("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while globalvar.get_value("running"):
            tick = system.advance_tick()
            try:
                line = self._read(f"[t={tick}] > ")
            except (EOFError, KeyboardInterrupt):
                self._say()
                self.cmd_quit([])
                break
            line = line.strip()
            if not line:
                continue
            if line == "!!":
                if not self.command_history:
                    self._say("No previous command.")
                    continue
                line = self.command_history[-1]
                self._say(f"Repeating: {line}")
            self.command_history.append(line)
            try:
                self.dispatch(line)
            except Exception as exc:  # graceful recovery
                logger.exception("Command failed: %s", line)
                self._say(f"Error: {exc}")
                issues = system.check_consistency()
                if issues:
                    self._say(f"Recovered {len(issues)} inconsistent state item(s).")

    def dispatch(self, line: str) -> None:
        """Parse a command line and call the matching handler."""
        parts = line.split()
        command = parts[0].lower()
        args = parts[1:]
        command = self.ALIASES.get(command, command)
        handler = self._handlers.get(command)
        if handler is None:
            self._say(f"Unknown command '{parts[0]}'. Type 'help' for a list.")
            return
        handler(args)

    # ------------------------------------------------------------------
    # Validation helpers
    # ------------------------------------------------------------------
    @staticmethod
    def parse_coordinates(tokens: Sequence[str]) -> List[int]:
        """Parse and validate the four order coordinates.

        Args:
            tokens: Four string tokens.

        Returns:
            Four validated integers.

        Raises:
            ValueError: If the count, type or range is invalid.
        """
        if len(tokens) != 4:
            raise ValueError(f"expected 4 integers, got {len(tokens)}")
        values: List[int] = []
        for name, token in zip(COORDINATE_NAMES, tokens):
            try:
                number = int(token)
            except ValueError:
                raise ValueError(f"{name} '{token}' is not an integer") from None
            values.append(validate_coordinate(number, name))
        return values

    # ------------------------------------------------------------------
    # Command handlers
    # ------------------------------------------------------------------
    def cmd_start(self, args: Sequence[str]) -> None:
        """Create an order, recruit riders if funded and assign the order."""
        if len(args) == 4:
            tokens = list(args)
        else:
            raw = self._read("Enter restaurant_x restaurant_y customer_x customer_y: ")
            tokens = raw.replace(",", " ").split()
        try:
            rx, ry, cx, cy = self.parse_coordinates(tokens)
        except (ValueError, TypeError) as exc:
            self._say(f"Invalid input: {exc}. Coordinates must be integers 0-800.")
            return

        order = self.order_manager.create_order((rx, ry), (cx, cy))
        new_rider = system.try_recruit_rider()
        self.order_manager.assign_pending()

        self._say(f"Order #{order.id} created at tick {order.start_time}")
        self._say(f"  Restaurant: input ({rx},{ry}) -> cell center {order.res_center}")
        self._say(f"  Customer:   input ({cx},{cy}) -> cell center {order.cus_center}")
        if new_rider is not None:
            self._say(f"New rider recruited: R{new_rider.rider_id} "
                      f"(funds now {system.get_funds()})")
        if order.rider_id is None:
            self._say("No rider available. The order is queued.")
            return

        rider = system.get_rider(order.rider_id)
        if rider is None:
            self._say("Internal error: assigned rider not found.")
            return
        route = self.planner.plan_route(
            rider.position(), order.res_center, order.cus_center, rider.speed
        )
        self._say(f"Assigned to rider R{rider.rider_id} "
                  f"(speed {rider.speed} units/tick, state: {rider.state_name()})")
        self._say(f"Route: {route.total_distance:.0f} units, "
                  f"estimated {route.estimated_time} ticks")
        self._say(self.display.render_map(riders=[rider], orders=[order],
                                          route=route.waypoints))

    def cmd_status(self, args: Sequence[str]) -> None:
        """Show the system status snapshot."""
        self._say(self.display.status_text())

    def cmd_orders(self, args: Sequence[str]) -> None:
        """Show details for all orders."""
        self._say(self.display.orders_text())

    def cmd_riders(self, args: Sequence[str]) -> None:
        """Show the rider status-change log."""
        self._say(self.display.riders_text())

    def cmd_map(self, args: Sequence[str]) -> None:
        """Show the ASCII map with riders and active orders."""
        self._say(self.display.render_map(
            riders=system.get_riders(),
            orders=self.order_manager.active_orders(),
        ))

    def cmd_tick(self, args: Sequence[str]) -> None:
        """Advance simulated time by the given number of ticks."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                self._say("Tick count must be an integer.")
                return
        if not 1 <= count <= 1000:
            self._say("Tick count must be between 1 and 1000.")
            return
        for _ in range(count):
            system.advance_tick()
        self._say(f"Advanced {count} tick(s). Current tick: {system.current_tick()}")

    def cmd_save(self, args: Sequence[str]) -> None:
        """Save the system state to a JSON file."""
        path = args[0] if args else "dispatch_state.json"
        if system.save_state(path):
            self._say(f"State saved to {path}")
        else:
            self._say(f"Failed to save state to {path}")

    def cmd_check(self, args: Sequence[str]) -> None:
        """Run the system consistency check."""
        issues = system.check_consistency()
        if issues:
            self._say("Issues found and repaired:")
            for issue in issues:
                self._say(f"  - {issue}")
        else:
            self._say("System state is consistent.")

    def cmd_history(self, args: Sequence[str]) -> None:
        """Print the command history."""
        if not self.command_history:
            self._say("History is empty.")
            return
        for index, command in enumerate(self.command_history, start=1):
            self._say(f"{index:>4}  {command}")

    def cmd_help(self, args: Sequence[str]) -> None:
        """Print the help text."""
        self._say(self.HELP_TEXT)

    def cmd_quit(self, args: Sequence[str]) -> None:
        """Stop the simulation loop."""
        globalvar.set_value("running", False)
        self._say("Goodbye.")
