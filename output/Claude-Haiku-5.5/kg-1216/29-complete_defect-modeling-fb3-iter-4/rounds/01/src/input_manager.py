"""Command parsing, input validation and the interactive loop."""

import logging
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from path_planner import validate_coordinate

logger = logging.getLogger(__name__)

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order (restaurant then customer, 0-800).
                       Prompts for the four values if not given.
  status (s)           Funds, riders and their state/orders.
  orders (o)           All orders with timing and assignment.
  riders (r)           Full rider status-change log.
  map (m)              ASCII map of riders, restaurants and customers.
  tick [n] (t)         Advance the simulation by n ticks (default 1).
  save [path]          Save the system state as JSON.
  history              Show command history.
  !! / !n              Repeat the last command / the n-th history entry.
  help (h, ?)          Show this help.
  quit (q) / exit (x)  Leave the program."""

ALIASES = {
    "s": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "h": "help",
    "?": "help",
    "q": "quit",
    "x": "exit",
}

COORD_LABELS = ("Restaurant X", "Restaurant Y", "Customer X", "Customer Y")


def parse_coordinate(text: str) -> int:
    """Parse and validate one coordinate string.

    Raises:
        ValueError: If the text is not an integer or is outside 0-800.
    """
    try:
        value = int(text)
    except (TypeError, ValueError):
        raise ValueError(f"'{text}' is not an integer") from None
    return validate_coordinate(value)


class InputManager:
    """Reads commands, validates them and dispatches to handlers."""

    def __init__(self, system, display, input_func: Optional[Callable] = None,
                 output_func: Optional[Callable] = None) -> None:
        """Create the command interface.

        Args:
            system: The :class:`system.SystemManager`.
            display: The :class:`display.DisplayManager`.
            input_func: Function used to read lines (default ``input``).
            output_func: Function used to print lines (default ``print``).
        """
        self.system = system
        self.display = display
        self.input_func = input_func or input
        self.output_func = output_func or print
        self.command_history: List[str] = []
        self._handlers: Dict[str, Callable[[List[str]], None]] = {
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

    def out(self, text: str = "") -> None:
        """Write a line to the output function."""
        self.output_func(text)

    def read_line(self, prompt: str = "> ") -> str:
        """Read and strip one line of input."""
        return self.input_func(prompt).strip()

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------
    def run(self) -> None:
        """Run the interactive loop until quit, EOF or interrupt."""
        self.out("Food Delivery Dispatch System. Type 'help' for commands.")
        while self.system.is_running:
            try:
                line = self.read_line()
            except (EOFError, KeyboardInterrupt):
                self.out()
                break
            if not line:
                continue
            self.handle_line(line)

    def resolve(self, line: str) -> Optional[str]:
        """Expand history shortcuts ``!!`` and ``!n``.

        Returns:
            The command to execute, or ``None`` if it cannot be resolved.
        """
        if line == "!!":
            if not self.command_history:
                self.out("No previous command.")
                return None
            return self.command_history[-1]
        if line.startswith("!") and line[1:].isdigit():
            index = int(line[1:])
            if not 1 <= index <= len(self.command_history):
                self.out(f"No history entry {index}.")
                return None
            return self.command_history[index - 1]
        return line

    def handle_line(self, line: str) -> None:
        """Parse and execute one input line, reporting errors gracefully."""
        command = self.resolve(line)
        if not command:
            return
        self.command_history.append(command)
        tokens = command.split()
        name = tokens[0].lower()
        name = ALIASES.get(name, name)
        args = tokens[1:]
        handler = self._handlers.get(name)
        if handler is None:
            self.out(f"Unknown command '{tokens[0]}'. Type 'help' for commands.")
            return
        try:
            handler(args)
        except (EOFError, KeyboardInterrupt):
            raise
        except ValueError as exc:
            self.out(f"Input error: {exc}")
        except Exception as exc:  # recovery: never crash the loop
            logger.exception("Command '%s' failed", command)
            self.out(f"Unexpected error: {exc}")

    # ------------------------------------------------------------------
    # Parsing helpers
    # ------------------------------------------------------------------
    @staticmethod
    def parse_coordinates(tokens: Sequence[str]) -> Tuple[List[int], List[int]]:
        """Parse four coordinate tokens into restaurant and customer points."""
        if len(tokens) != 4:
            raise ValueError(
                "expected four integers: restaurant_x restaurant_y "
                "customer_x customer_y"
            )
        values = [parse_coordinate(t) for t in tokens]
        return values[0:2], values[2:4]

    def prompt_coordinates(self) -> Optional[Tuple[List[int], List[int]]]:
        """Prompt for the four coordinates, re-asking on invalid input.

        Returns:
            ``(restaurant, customer)`` or ``None`` if the user typed 'cancel'.
        """
        values: List[int] = []
        for label in COORD_LABELS:
            while True:
                raw = self.read_line(f"{label} (0-800, or 'cancel'): ")
                if raw.lower() == "cancel":
                    return None
                try:
                    values.append(parse_coordinate(raw))
                    break
                except ValueError as exc:
                    self.out(f"Invalid input: {exc}. Try again.")
        return values[0:2], values[2:4]

    # ------------------------------------------------------------------
    # Command handlers
    # ------------------------------------------------------------------
    def cmd_start(self, args: List[str]) -> None:
        """Create an order, recruit if eligible, assign and show the route."""
        if args:
            coords = self.parse_coordinates(args)
        else:
            coords = self.prompt_coordinates()
            if coords is None:
                self.out("Order cancelled.")
                return
        res_pos, cus_pos = coords

        recruited = self.system.recruit_riders()
        manager = self.system.order_manager
        order = manager.create_order(res_pos, cus_pos)
        rider = manager.assign_order(order)
        route = rider.preview_route(order)
        ticks = rider.estimated_ticks(route)

        self.out(f"Order #{order.id} created at tick {order.start_time}.")
        self.out(f"Restaurant: input {tuple(res_pos)} -> grid centre {order.res_center}")
        self.out(f"Customer:   input {tuple(cus_pos)} -> grid centre {order.cus_center}")
        if recruited:
            ids = ", ".join(f"#{r.rider_id}" for r in recruited)
            self.out(f"New rider added: yes ({ids})")
        else:
            self.out("New rider added: no")
        self.out(
            f"Assigned to rider #{rider.rider_id} "
            f"(speed {rider.speed} units/tick, est. {ticks} ticks)"
        )
        self.out(self.display.render_map(route, rider.position))

    def cmd_status(self, args: List[str]) -> None:
        """Show system status."""
        self.out(self.display.format_status())

    def cmd_orders(self, args: List[str]) -> None:
        """Show all orders."""
        self.out(self.display.format_orders())

    def cmd_riders(self, args: List[str]) -> None:
        """Show rider status-change log."""
        self.out(self.display.format_rider_log())

    def cmd_map(self, args: List[str]) -> None:
        """Show the ASCII map."""
        self.out(self.display.render_map())

    def cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise ValueError(f"'{args[0]}' is not an integer") from None
        if not 1 <= count <= 1000:
            raise ValueError("tick count must be between 1 and 1000")
        before = len(self.system.order_manager.completed_orders())
        for _ in range(count):
            self.system.tick()
        after = len(self.system.order_manager.completed_orders())
        self.out(
            f"Advanced {count} tick(s); now at tick {self.system.current_tick}. "
            f"Orders completed: {after - before}. Funds: {self.system.funds}."
        )

    def cmd_save(self, args: List[str]) -> None:
        """Persist the system state to JSON."""
        path = self.system.save_state(args[0] if args else None)
        self.out(f"State saved to {path}.")

    def cmd_history(self, args: List[str]) -> None:
        """List previously entered commands."""
        if not self.command_history:
            self.out("History is empty.")
            return
        for index, command in enumerate(self.command_history, start=1):
            self.out(f"{index:>4}  {command}")

    def cmd_help(self, args: List[str]) -> None:
        """Show command help."""
        self.out(HELP_TEXT)

    def cmd_quit(self, args: List[str]) -> None:
        """Exit the program."""
        self.system.stop()
        self.out("Goodbye.")
