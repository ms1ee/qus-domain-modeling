"""Command-line parsing, validation and dispatch for the simulator.

Commands (shortcut in brackets):

* ``start`` [s]   - enter four coordinates and dispatch an order
* ``status`` [st] - system funds, riders and their states
* ``orders`` [o]  - order table
* ``riders`` [r]  - status change log of all riders
* ``map`` [m]     - ASCII street map
* ``tick [n]`` [t]- advance the simulation
* ``save [file]`` - save state as JSON
* ``history``     - list previous commands
* ``!!``          - repeat the last command
* ``help`` [h,?]  - show help
* ``quit`` [q, exit] - exit the program
"""

import logging
from typing import Callable, Dict, List, Optional, Sequence

import globalvar
from display import DisplayManager
from grid_map import grid_index, validate_coordinate

logger = logging.getLogger(__name__)

try:  # Line editing and arrow-key history where available.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - platform dependent
    readline = None

COMMAND_ALIASES: Dict[str, str] = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "h": "help",
    "?": "help",
    "hist": "history",
    "q": "quit",
    "exit": "quit",
    "x": "quit",
}

COORD_LABELS = ("restaurant_x", "restaurant_y", "customer_x", "customer_y")

HELP_TEXT = """Commands:
  start [rx ry cx cy]  (s)   Dispatch an order (restaurant x y, customer x y, 0-800)
  status               (st)  Funds, riders and their states
  orders               (o)   All orders with timing and assignment
  riders               (r)   Status change log for every rider
  map                  (m)   ASCII street map with riders and order points
  tick [n]             (t)   Advance the simulation by n ticks (default 1)
  save [file]                Save state to a JSON file
  history (hist)             Show command history
  !!                         Repeat the last command
  help                 (h)   Show this help
  quit                 (q)   Exit (also: exit)"""


class InputManager:
    """Parses and dispatches user commands.

    Attributes:
        system: The :class:`system.SystemManager` being driven.
        display: The :class:`display.DisplayManager` used for output.
        command_history: Every command entered, in order.
        last_command: The most recent command (used by ``!!``).
    """

    def __init__(self, system, display: DisplayManager,
                 input_func: Callable[[str], str] = input,
                 output_func: Callable[..., None] = print) -> None:
        self.system = system
        self.display = display
        self.command_history: List[str] = []
        self.last_command: str = ""
        self._input = input_func
        self._print = output_func
        self._handlers: Dict[str, Callable[[List[str]], Optional[bool]]] = {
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
        }

    # ------------------------------------------------------------ main loop
    def run(self) -> None:
        """Run the interactive loop until the user quits or input ends."""
        self._print("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while globalvar.get_value("is_running", True):
            try:
                raw = self._input("dispatch> ")
                keep_running = self.handle(raw)
            except (EOFError, KeyboardInterrupt):
                self._print("\nExiting.")
                break
            if not keep_running:
                break
        self.system.shutdown()

    def handle(self, raw: str) -> bool:
        """Process one input line.

        Returns:
            False if the program should exit, True otherwise.
        """
        line = (raw or "").strip()
        if not line:
            return True
        if line == "!!":
            if not self.last_command:
                self._print("No previous command to repeat.")
                return True
            line = self.last_command
            self._print(f"Repeating: {line}")
        self.command_history.append(line)
        self.last_command = line

        parts = line.split()
        name = parts[0].lower()
        args = parts[1:]
        name = COMMAND_ALIASES.get(name, name)
        handler = self._handlers.get(name)
        if handler is None:
            self._print(f"Unknown command '{parts[0]}'. Type 'help' for the command list.")
            return True
        try:
            result = handler(args)
        except (ValueError, TypeError) as exc:
            self._print(f"Input error: {exc}")
            return True
        except RuntimeError as exc:
            self._print(f"Error: {exc}")
            return True
        except (EOFError, KeyboardInterrupt):
            raise
        except Exception:  # Error recovery: log, repair state, keep running.
            logger.exception("unexpected error while handling '%s'", line)
            repairs = self.system.check_consistency()
            self._print("An internal error occurred; the system state was checked "
                        "and recovered where needed."
                        + (f" Repairs: {len(repairs)}." if repairs else ""))
            return True
        return result is not False

    # ------------------------------------------------------------- parsing
    @staticmethod
    def parse_coordinates(tokens: Sequence[str]) -> List[int]:
        """Parse and validate four integer coordinates.

        Raises:
            ValueError: If the count, type or range is wrong.
        """
        if len(tokens) != 4:
            raise ValueError("expected four integers: "
                             "restaurant_x restaurant_y customer_x customer_y")
        values: List[int] = []
        for label, token in zip(COORD_LABELS, tokens):
            try:
                number = int(token)
            except ValueError:
                raise ValueError(f"'{token}' is not an integer ({label})") from None
            values.append(validate_coordinate(number, label))
        return values

    def _prompt_coordinates(self) -> Optional[List[int]]:
        """Interactively ask for coordinates until valid or cancelled."""
        prompt = ("Enter restaurant_x restaurant_y customer_x customer_y "
                  "(0-800, blank to cancel): ")
        while True:
            line = self._input(prompt).strip()
            if not line:
                return None
            try:
                return self.parse_coordinates(line.split())
            except ValueError as exc:
                self._print(f"Input error: {exc}. Please try again.")

    # ------------------------------------------------------------ commands
    def cmd_start(self, args: List[str]) -> None:
        """Dispatch an order and show the route."""
        coords = self.parse_coordinates(args) if args else self._prompt_coordinates()
        if coords is None:
            self._print("Order input cancelled.")
            return None
        rx, ry, cx, cy = coords
        result = self.system.submit_order((rx, ry), (cx, cy))
        order = result["order"]
        rest_grid = (grid_index(rx), grid_index(ry))
        cust_grid = (grid_index(cx), grid_index(cy))
        self._print(f"Order #{order.id} delivered by rider #{result['rider_id']}.")
        self._print(f"  Restaurant: input ({rx},{ry}) -> grid (col={rest_grid[0]}, "
                    f"row={rest_grid[1]}) centre {result['restaurant']}")
        self._print(f"  Customer:   input ({cx},{cy}) -> grid (col={cust_grid[0]}, "
                    f"row={cust_grid[1]}) centre {result['customer']}")
        self._print(f"  New rider recruited: {'yes' if result['new_rider'] else 'no'}")
        self._print(f"  Rider #{result['rider_id']} speed: {result['speed']} units/tick")
        self._print(f"  Planned distance: {result['distance']:.0f} units")
        self._print(f"  Ticks to complete: {result['ticks']} "
                    f"(order time taken: {result['time_taken']})")
        self._print(self.display.render_route(
            result["trail"], result["restaurant"], result["customer"],
            speed=result["speed"]))
        return None

    def cmd_status(self, args: List[str]) -> None:
        """Show the system snapshot."""
        repairs = self.system.check_consistency()
        for message in repairs:
            self._print(f"Recovered: {message}")
        self._print(self.display.render_status(self.system.status_snapshot()))

    def cmd_orders(self, args: List[str]) -> None:
        """Show all orders."""
        self._print(self.display.render_orders(self.system.order_manager.orders))

    def cmd_riders(self, args: List[str]) -> None:
        """Show every rider's status change log."""
        self._print(self.display.render_riders(self.system.riders))

    def cmd_map(self, args: List[str]) -> None:
        """Show the street map."""
        self._print(self.display.render_map(self.system.riders,
                                            self.system.order_manager.orders))

    def cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation by ``n`` ticks."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise ValueError(f"'{args[0]}' is not an integer") from None
            if not 1 <= count <= 10000:
                raise ValueError("tick count must be between 1 and 10000")
        for _ in range(count):
            self.system.tick()
        self._print(f"Advanced {count} tick(s). Current tick: {self.system.current_tick}")

    def cmd_save(self, args: List[str]) -> None:
        """Save the system state to JSON."""
        path = args[0] if args else "dispatch_state.json"
        try:
            self.system.save_state(path)
        except OSError as exc:
            raise RuntimeError(f"could not save to {path}: {exc}") from None
        self._print(f"State saved to {path}.")

    def cmd_history(self, args: List[str]) -> None:
        """List previously entered commands."""
        if not self.command_history:
            self._print("No commands yet.")
            return None
        for index, command in enumerate(self.command_history, start=1):
            self._print(f"  {index:>3}  {command}")
        return None

    def cmd_help(self, args: List[str]) -> None:
        """Show the command list."""
        self._print(HELP_TEXT)

    def cmd_quit(self, args: List[str]) -> bool:
        """Exit the program."""
        self.system.shutdown()
        self._print("Goodbye.")
        return False
