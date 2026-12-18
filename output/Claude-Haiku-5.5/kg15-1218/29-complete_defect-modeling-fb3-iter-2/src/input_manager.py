"""Command-line parsing, validation, command dispatch and history."""

import logging
from typing import Callable, Dict, List, Optional

import globalvar
from order_model import validate_coordinate, to_grid_index
from display import DisplayManager
from system import DEFAULT_STATE_PATH, SystemManager

logger = logging.getLogger(__name__)

MAX_TICKS_PER_ORDER = 10000
MAX_TICK_COMMAND = 1000

ALIASES = {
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
    "x": "exit",
}

WELCOME = (
    "Food Delivery Order Dispatch System\n"
    "Type 'help' for commands. Coordinates range from 0 to 800."
)

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order (restaurant x,y and customer x,y).
                       Prompts for the four values when none are given.
  status (st)          Show funds, riders and their current state.
  orders (o)           Show all orders with time, distance and rider.
  riders (r)           Show every recorded rider status change.
  map (m)              Show the 8x8 ASCII map.
  tick [n] (t)         Advance the simulation by n ticks (default 1).
  history (hist)       Show command history.
  !!  / !n             Repeat the last command / the n-th command in history.
  help (h, ?)          Show this help.
  quit (q) / exit (x)  Save state and exit.
"""


class InputManager:
    """Parses and executes user commands for the dispatch system.

    Attributes:
        system: The system manager being controlled.
        display: Renderer for status, map and logs.
        history: Commands entered so far.
    """

    def __init__(
        self,
        system: SystemManager,
        display: DisplayManager,
        state_path: str = DEFAULT_STATE_PATH,
        input_func: Optional[Callable[[str], str]] = None,
        output_func: Optional[Callable[[str], None]] = None,
    ) -> None:
        """Create the input manager.

        Args:
            system: System manager instance.
            display: Display manager instance.
            state_path: File where the state is saved on exit.
            input_func: Replaceable input function (defaults to ``input``).
            output_func: Replaceable output function (defaults to ``print``).
        """
        self.system = system
        self.display = display
        self.state_path = state_path
        self.history: List[str] = []
        self._input = input_func or input
        self._output = output_func or print
        self._commands: Dict[str, Callable[[List[str]], None]] = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "tick": self.cmd_tick,
            "history": self.cmd_history,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
            "exit": self.cmd_quit,
        }
        self._setup_readline()

    def _say(self, text: str) -> None:
        """Write a line to the user."""
        self._output(text)

    @staticmethod
    def _setup_readline() -> None:
        """Enable arrow-key line editing and history when readline exists."""
        try:
            import readline  # noqa: F401  (imported for its side effects)
        except ImportError:
            logger.info("readline not available; line editing disabled")

    # ------------------------------------------------------------------ #
    # Main loop
    # ------------------------------------------------------------------ #
    def run(self) -> None:
        """Run the interactive loop until the system stops running."""
        self._say(WELCOME)
        while globalvar.get_value("running", True):
            try:
                line = self._input("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                self._say("")
                line = "quit"
            line = (line or "").strip()
            if not line:
                continue
            expanded = self._expand_history(line)
            if expanded is None:
                continue
            self.history.append(expanded)
            try:
                self.execute(expanded)
            except Exception as exc:  # noqa: BLE001 - never crash the CLI
                logger.exception("Command failed: %s", expanded)
                self._say(f"Error: {exc}. The system state is unchanged; please try again.")

    def _expand_history(self, line: str) -> Optional[str]:
        """Resolve '!!' and '!n' shortcuts. Returns None if not resolvable."""
        if line == "!!":
            if not self.history:
                self._say("No previous command in history.")
                return None
            return self.history[-1]
        if line.startswith("!") and line[1:].isdigit():
            index = int(line[1:])
            if not 1 <= index <= len(self.history):
                self._say(f"No command #{index} in history.")
                return None
            return self.history[index - 1]
        return line

    def execute(self, line: str) -> None:
        """Parse and run one command line.

        Args:
            line: Raw command text.
        """
        tokens = line.split()
        if not tokens:
            return
        name = tokens[0].lower()
        name = ALIASES.get(name, name)
        handler = self._commands.get(name)
        if handler is None:
            self._say(f"Unknown command '{tokens[0]}'. Type 'help' for the command list.")
            return
        handler(tokens[1:])

    # ------------------------------------------------------------------ #
    # Parsing helpers
    # ------------------------------------------------------------------ #
    @staticmethod
    def parse_coordinate(token: str, name: str) -> int:
        """Parse and range-check one coordinate token.

        Args:
            token: Text entered by the user.
            name: Field name used in error messages.

        Returns:
            Integer coordinate in 0..800.

        Raises:
            ValueError: If the token is not an integer or is out of range.
        """
        try:
            value = int(token.strip())
        except (ValueError, AttributeError):
            raise ValueError(f"{name} must be an integer, got '{token}'") from None
        return validate_coordinate(value, name)

    # ------------------------------------------------------------------ #
    # Commands
    # ------------------------------------------------------------------ #
    def cmd_start(self, args: List[str]) -> None:
        """Create an order, assign a rider and simulate until it is delivered.

        Args:
            args: Either empty (prompt for values) or four integers.
        """
        labels = ("restaurant x", "restaurant y", "customer x", "customer y")
        if args and len(args) != 4:
            raise ValueError("start expects four integers: rx ry cx cy")
        if not args:
            args = [self._input(f"{label} (0-800): ") for label in labels]
        values = [self.parse_coordinate(t, n) for t, n in zip(args, labels)]
        res_pos = (values[0], values[1])
        cus_pos = (values[2], values[3])

        sm = self.system
        new_rider = sm.recruit_if_possible()
        order = sm.order_manager.create_order(res_pos, cus_pos)
        rider = sm.order_manager.assign_order(order)
        if rider is None:
            self._say("No rider is available for this order. Please try again later.")
            return

        trail = [rider.position]
        ticks = 0
        while order.status != "completed" and ticks < MAX_TICKS_PER_ORDER:
            sm.tick()
            ticks += 1
            trail.append(rider.position)
        if order.status != "completed":
            self._say(f"Warning: order {order.id} not completed after {ticks} ticks.")

        res_cell = (to_grid_index(res_pos[0]), to_grid_index(res_pos[1]))
        cus_cell = (to_grid_index(cus_pos[0]), to_grid_index(cus_pos[1]))
        lines = [
            f"Order #{order.id} processed.",
            f"  Restaurant: {res_pos} -> grid cell {res_cell}",
            f"  Customer:   {cus_pos} -> grid cell {cus_cell}",
        ]
        if new_rider is not None:
            lines.append(f"  New rider added: yes (rider #{new_rider.rider_id})")
        else:
            lines.append("  New rider added: no")
        lines.append(f"  Assigned rider: #{rider.rider_id}")
        lines.append(
            "  " + self.display.render_route_summary(
                rider.rider_id, rider.speed, ticks, len(set(trail))
            )
        )
        lines.append(f"  Distance: {order.distance:.1f} units, time taken: {order.time_taken} tick(s)")
        lines.append("Route map (rider trail):")
        lines.append(self.display.render_map(routes=[trail]))
        self._say("\n".join(lines))

    def cmd_status(self, args: List[str]) -> None:
        """Show the system status snapshot."""
        self._say(self.display.render_status())

    def cmd_orders(self, args: List[str]) -> None:
        """Show details of all orders."""
        self._say(self.display.render_orders())

    def cmd_riders(self, args: List[str]) -> None:
        """Show the status-change log of all riders."""
        self._say(self.display.render_riders())

    def cmd_map(self, args: List[str]) -> None:
        """Show the ASCII map with riders and active orders."""
        self._say(self.display.render_map())

    def cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation by one or more ticks.

        Args:
            args: Optional number of ticks.
        """
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise ValueError(f"tick count must be an integer, got '{args[0]}'") from None
        if not 1 <= count <= MAX_TICK_COMMAND:
            raise ValueError(f"tick count must be within 1..{MAX_TICK_COMMAND}")
        before = len(self.system.order_manager.completed_orders())
        for _ in range(count):
            self.system.tick()
        after = len(self.system.order_manager.completed_orders())
        self._say(
            f"Advanced {count} tick(s). Current time: {self.system.current_time}. "
            f"Orders completed in this step: {after - before}."
        )

    def cmd_history(self, args: List[str]) -> None:
        """Show the command history."""
        if not self.history:
            self._say("History is empty.")
            return
        self._say("\n".join(f"{i}: {cmd}" for i, cmd in enumerate(self.history, start=1)))

    def cmd_help(self, args: List[str]) -> None:
        """Show the command help text."""
        self._say(HELP_TEXT)

    def cmd_quit(self, args: List[str]) -> None:
        """Save the system state and stop the main loop."""
        try:
            self.system.save_state(self.state_path)
            self._say(f"State saved to {self.state_path}.")
        except OSError as exc:
            logger.error("Could not save state: %s", exc)
            self._say(f"Warning: could not save state: {exc}")
        globalvar.set_value("running", False)
        self._say("Goodbye.")
