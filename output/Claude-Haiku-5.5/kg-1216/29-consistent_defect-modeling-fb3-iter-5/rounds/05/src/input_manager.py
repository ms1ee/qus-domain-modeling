"""Command parsing, input validation and the interactive command menu.

Commands:
    start [rx ry cx cy]  create an order (prompts if coordinates are omitted)
    status               system funds and every rider's state
    orders               all orders with times, distances and riders
    riders               every rider status change
    map                  ASCII map with riders and active orders
    history              list previous commands
    !!  / !N             repeat the last command / the N-th command in history
    help                 show the command list
    quit / exit          leave the program

Shortcut keys: s=status, o=orders, r=riders, m=map, n=start, h/?=help, q/x=quit.
"""

import logging
from typing import List, Optional, Sequence

from display import DisplayManager

logger = logging.getLogger(__name__)

MIN_COORD = 0
MAX_COORD = 1000

COMMAND_ALIASES = {
    "s": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "n": "start",
    "h": "help",
    "?": "help",
    "q": "quit",
    "x": "exit",
}

COORD_LABELS = ["Restaurant X", "Restaurant Y", "Customer X", "Customer Y"]

HELP_TEXT = """Commands:
  start [rx ry cx cy]  create an order (restaurant and customer coordinates 0-1000)
  status               show system funds and rider states
  orders               show all orders
  riders               show every rider status change
  map                  show the ASCII map
  history              show command history
  !!  or  !N           repeat the last command or history item N
  help                 show this help
  quit / exit          leave the program
Shortcuts: s=status o=orders r=riders m=map n=start h=help q=quit
Each command line advances the simulation by one tick (an empty line only ticks)."""


class InputManager:
    """Parses user commands and dispatches them to the system and display."""

    def __init__(self, system, display: Optional[DisplayManager] = None) -> None:
        """Create an input manager.

        Args:
            system: The SystemManager instance to operate on.
            display: Display manager used for rendering output.
        """
        self.system = system
        self.display = display or DisplayManager()
        self.command_history: List[str] = []

    def handle(self, line: str) -> None:
        """Process one line of user input.

        Errors are reported to the user and never propagate, so the main loop
        keeps running.

        Args:
            line: Raw text entered by the user.
        """
        raw = (line or "").strip()
        try:
            if raw == "!!":
                if not self.command_history:
                    print("No previous command to repeat.")
                    return
                raw = self.command_history[-1]
                print(f"Repeating: {raw}")
            elif raw.startswith("!") and raw[1:].isdigit():
                index = int(raw[1:])
                if not 1 <= index <= len(self.command_history):
                    print(f"No history item {index}.")
                    return
                raw = self.command_history[index - 1]
                print(f"Repeating: {raw}")

            if not raw:
                return

            self.command_history.append(raw)
            parts = raw.split()
            command = parts[0].lower()
            args = parts[1:]
            command = COMMAND_ALIASES.get(command, command)
            self._dispatch(command, args)
        except ValueError as exc:
            print(f"Input error: {exc}")
        except (EOFError, KeyboardInterrupt):
            raise
        except Exception as exc:  # defensive: keep the loop alive
            logger.exception("Unexpected error while handling %r", raw)
            print(f"Unexpected error: {exc}")

    def _dispatch(self, command: str, args: Sequence[str]) -> None:
        """Route a command name to its handler."""
        handlers = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "history": self.cmd_history,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
            "exit": self.cmd_quit,
        }
        handler = handlers.get(command)
        if handler is None:
            print(f"Unknown command '{command}'. Type 'help' for the command list.")
            return
        handler(args)

    # ------------------------------------------------------------------
    # Input helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _prompt_int(label: str) -> int:
        """Prompt until the user enters an integer within 0-1000."""
        while True:
            text = input(f"{label} ({MIN_COORD}-{MAX_COORD}): ").strip()
            try:
                value = int(text)
            except ValueError:
                print("Please enter an integer.")
                continue
            if not MIN_COORD <= value <= MAX_COORD:
                print(f"Value must be between {MIN_COORD} and {MAX_COORD}.")
                continue
            return value

    def _read_coordinates(self, args: Sequence[str]) -> List[int]:
        """Return the four order coordinates from arguments or prompts.

        Raises:
            ValueError: If arguments are provided but malformed.
        """
        if not args:
            return [self._prompt_int(label) for label in COORD_LABELS]
        if len(args) != 4:
            raise ValueError("start expects 4 integers: rx ry cx cy")
        values: List[int] = []
        for token in args:
            try:
                value = int(token)
            except ValueError:
                raise ValueError(f"'{token}' is not an integer")
            if not MIN_COORD <= value <= MAX_COORD:
                raise ValueError(
                    f"coordinate {value} is out of range {MIN_COORD}-{MAX_COORD}"
                )
            values.append(value)
        return values

    # ------------------------------------------------------------------
    # Command handlers
    # ------------------------------------------------------------------
    def cmd_start(self, args: Sequence[str]) -> None:
        """Create and dispatch an order, then print the assignment result."""
        coords = self._read_coordinates(args)
        result = self.system.submit_order(coords)
        rider = result["rider"]
        order = result["order"]

        print(f"Order #{order.id} created.")
        print(f"Restaurant grid position: {result['restaurant']}")
        print(f"Customer grid position: {result['customer']}")
        if result["new_rider"]:
            print(f"New rider added: yes (rider #{rider.rider_id if rider else '-'})")
        else:
            print("New rider added: no")

        if rider is None:
            print("No rider available. Order is pending until a rider is recruited.")
            return

        print(f"Assigned rider: #{rider.rider_id} at ({rider.x}, {rider.y})")
        print(
            f"Speed: {rider.speed} units/tick, "
            f"estimated time: {result['estimated_ticks']} ticks"
        )
        print("Route map:")
        print(self.display.render_map(riders=[rider], orders=[order], route=result["route"]))

    def cmd_status(self, args: Sequence[str]) -> None:
        """Print the system status snapshot."""
        print(self.display.render_status(self.system))

    def cmd_orders(self, args: Sequence[str]) -> None:
        """Print all orders."""
        print(self.display.render_orders(self.system))

    def cmd_riders(self, args: Sequence[str]) -> None:
        """Print every rider status change."""
        print(self.display.render_rider_log(self.system))

    def cmd_map(self, args: Sequence[str]) -> None:
        """Print the ASCII map with riders and active orders."""
        active = self.system.order_manager.active_orders()
        print(self.display.render_map(riders=self.system.riders, orders=active))

    def cmd_history(self, args: Sequence[str]) -> None:
        """Print the numbered command history."""
        if not self.command_history:
            print("History is empty.")
            return
        for index, entry in enumerate(self.command_history, start=1):
            print(f"{index:>3}  {entry}")

    def cmd_help(self, args: Sequence[str]) -> None:
        """Print the command help text."""
        print(HELP_TEXT)

    def cmd_quit(self, args: Sequence[str]) -> None:
        """Stop the simulation main loop."""
        self.system.stop()
        print("Exiting dispatch simulator.")
