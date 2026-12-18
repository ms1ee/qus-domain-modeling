"""Command parsing, input validation and the interactive command loop."""

from __future__ import annotations

import logging
import math
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from config import CONFIG
from display import DisplayManager
from path_planner import route_length
from system import SystemManager

try:  # enables arrow-key command history where available
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - platform dependent
    readline = None  # type: ignore[assignment]

LOGGER = logging.getLogger("dispatch.input")

BANNER = (
    "Food Delivery Order Dispatch System\n"
    "Type 'help' for the list of commands."
)

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Place an order (restaurant x y, customer x y, 0-800)
  status  (st)         Show funds, riders and their orders
  orders  (o)          Show all orders
  riders  (r)          Show every rider status change record
  map     (m)          Show the ASCII map
  history              Show command history
  help    (h, ?)       Show this help
  quit / exit (q, x)   Save state and exit"""


class InputManager:
    """Parses and executes user commands.

    Attributes:
        system: The system manager being controlled.
        display: Display manager used for output.
        command_history: Every non-empty line entered by the user.
    """

    SHORTCUTS: Dict[str, str] = {
        "s": "start",
        "st": "status",
        "o": "orders",
        "r": "riders",
        "m": "map",
        "h": "help",
        "?": "help",
        "q": "quit",
        "x": "exit",
    }

    def __init__(
        self, system: SystemManager, display: Optional[DisplayManager] = None
    ) -> None:
        """Create the input manager.

        Args:
            system: System manager to control.
            display: Optional display manager; created if omitted.
        """
        self.system = system
        self.display = display or DisplayManager()
        self.command_history: List[str] = []
        self._running = True
        self._handlers: Dict[str, Callable[[List[str]], None]] = {
            "start": self._cmd_start,
            "status": self._cmd_status,
            "orders": self._cmd_orders,
            "riders": self._cmd_riders,
            "map": self._cmd_map,
            "history": self._cmd_history,
            "help": self._cmd_help,
            "quit": self._cmd_quit,
            "exit": self._cmd_quit,
        }

    # ----- parsing and validation ---------------------------------------
    def parse_command(self, line: str) -> Tuple[str, List[str]]:
        """Split a line into a command name (shortcuts expanded) and args."""
        parts = line.strip().split()
        if not parts:
            return "", []
        name = parts[0].lower()
        name = self.SHORTCUTS.get(name, name)
        return name, parts[1:]

    def parse_coordinates(self, tokens: Sequence[str]) -> List[int]:
        """Validate four integer coordinates in the range 0-800.

        Commas are accepted as separators.

        Args:
            tokens: Raw input tokens.

        Returns:
            [restaurant_x, restaurant_y, customer_x, customer_y].

        Raises:
            ValueError: With a user-readable message on invalid input.
        """
        cleaned = " ".join(tokens).replace(",", " ").split()
        if len(cleaned) != 4:
            raise ValueError(
                f"expected 4 integer coordinates, got {len(cleaned)}"
            )
        limit = int(CONFIG["map_size"])
        values: List[int] = []
        for token in cleaned:
            try:
                value = int(token)
            except ValueError:
                raise ValueError(f"'{token}' is not an integer") from None
            if not 0 <= value <= limit:
                raise ValueError(
                    f"coordinate {value} out of range 0-{limit}"
                )
            values.append(value)
        return values

    # ----- main loop ----------------------------------------------------
    def _read_line(self, prompt: str) -> Optional[str]:
        """Read a line of input; return None at end of input."""
        try:
            return input(prompt)
        except EOFError:
            return None

    def run(self) -> None:
        """Run the interactive command loop until quit or end of input."""
        print(BANNER)
        while self._running and self.system.is_running:
            line = self._read_line("dispatch> ")
            if line is None:
                print()
                break
            line = line.strip()
            if not line:
                continue
            self.command_history.append(line)
            try:
                self.execute(line)
            except Exception as exc:  # graceful recovery
                LOGGER.error("command failed: %s", line, exc_info=True)
                print(f"Error: {exc}. The system state is preserved.")
        self.system.shutdown()

    def execute(self, line: str) -> None:
        """Dispatch a single command line to its handler."""
        name, args = self.parse_command(line)
        if not name:
            return
        handler = self._handlers.get(name)
        if handler is None:
            print(f"Unknown command '{name}'. Type 'help' for the command list.")
            return
        handler(args)

    # ----- command handlers ---------------------------------------------
    def _cmd_start(self, args: List[str]) -> None:
        """Place an order and simulate it until delivery."""
        tokens = list(args)
        if not tokens:
            print("Enter: restaurant_x restaurant_y customer_x customer_y "
                  "(integers 0-800), e.g. 100 200 700 600")
            raw = self._read_line("coordinates> ")
            if raw is None or not raw.strip():
                print("Order cancelled.")
                return
            tokens = raw.split()
        try:
            rx, ry, cx, cy = self.parse_coordinates(tokens)
        except ValueError as exc:
            print(f"Invalid input: {exc}")
            return

        result = self.system.submit_order((rx, ry), (cx, cy))
        order = result.order
        rider = result.rider
        print(f"Order #{order.id} created at tick {order.start_time}.")
        print(f"  Restaurant: input ({rx}, {ry}) -> grid center {order.res_pos}")
        print(f"  Customer:   input ({cx}, {cy}) -> grid center {order.cus_pos}")
        if result.new_rider_added:
            ids = ", ".join(f"#{r.rider_id}" for r in result.new_riders)
            print(f"  New rider added: yes (Rider {ids})")
        else:
            print("  New rider added: no")

        if rider is None:
            print("  No rider is available; the order is queued.")
            return

        route = result.route
        distance = route_length(route[0], route[1:])
        estimate = math.ceil(distance / max(1, rider.speed))
        print(
            f"  Assigned to Rider #{rider.rider_id} "
            f"(speed {rider.speed} units/tick)"
        )
        print(
            f"  Planned route: {distance} units, "
            f"about {estimate} tick(s) to deliver"
        )
        print(self.display.render_map(riders=[rider], orders=[order], route=route))
        print("Simulating delivery...")

        self.system.run_until_order_done(order)
        if order.is_completed:
            print(
                f"Order #{order.id} delivered at tick {order.completion_time}; "
                f"time taken {order.time_taken} tick(s); "
                f"distance {order.distance} units."
            )
        else:
            print(
                f"Order #{order.id} is not completed yet "
                f"(status: {order.status})."
            )

    def _cmd_status(self, _args: List[str]) -> None:
        """Print the system status snapshot."""
        print(
            self.display.format_status(
                self.system.funds,
                self.system.simulated_time,
                self.system.riders,
                len(self.system.order_manager.pending),
            )
        )

    def _cmd_orders(self, _args: List[str]) -> None:
        """Print all orders."""
        print(self.display.format_orders(self.system.order_manager.orders))

    def _cmd_riders(self, _args: List[str]) -> None:
        """Print every rider status change record."""
        print(self.display.format_rider_logs(self.system.riders))

    def _cmd_map(self, _args: List[str]) -> None:
        """Print the ASCII map with riders and active orders."""
        print(
            self.display.render_map(
                riders=self.system.riders,
                orders=self.system.order_manager.active_orders(),
            )
        )

    def _cmd_history(self, _args: List[str]) -> None:
        """Print the command history."""
        if not self.command_history:
            print("(no commands yet)")
        for index, entry in enumerate(self.command_history, start=1):
            print(f"{index:>4}  {entry}")

    def _cmd_help(self, _args: List[str]) -> None:
        """Print the command help."""
        print(HELP_TEXT)

    def _cmd_quit(self, _args: List[str]) -> None:
        """Stop the loop; state is saved by the shutdown routine."""
        self._running = False
        print("Saving state and exiting.")
