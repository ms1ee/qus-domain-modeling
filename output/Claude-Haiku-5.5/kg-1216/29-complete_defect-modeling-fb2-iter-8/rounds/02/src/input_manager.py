"""Command parsing, input validation, and the interactive command loop."""

import logging
import math
import re

from display import DisplayManager
from path_planner import MAP_SIZE, PathPlanner, validate_coordinate

logger = logging.getLogger(__name__)

COMMAND_ALIASES = {
    "s": "start", "start": "start",
    "st": "status", "status": "status",
    "o": "orders", "orders": "orders",
    "r": "riders", "riders": "riders",
    "m": "map", "map": "map",
    "w": "wait", "wait": "wait",
    "h": "help", "help": "help", "?": "help",
    "history": "history",
    "q": "quit", "quit": "quit", "exit": "quit",
}

# Commands that do not advance the simulation by one tick.
NO_TICK_COMMANDS = {"help", "history", "quit", "wait"}

HELP_TEXT = f"""
Commands (shortcut in brackets):
  start [rx ry cx cy]  (s)  Create an order. Restaurant then customer, 0-{MAP_SIZE}.
  status               (st) System funds, riders, and their states.
  orders               (o)  All orders with timing and assigned rider.
  riders               (r)  Full status-change log for every rider.
  map                  (m)  ASCII map of riders, orders, and routes.
  wait [n]             (w)  Advance the simulation by n ticks (default 1).
  history                   Show command history. Use !! or !N to repeat.
  help                 (h)  Show this help.
  quit                 (q)  Save state and exit.
Each command other than help/history/quit/wait advances the simulation by one tick.
"""

_INT_PATTERN = re.compile(r"^[+-]?\d+$")
_COORD_LABELS = ["restaurant x", "restaurant y", "customer x", "customer y"]


class InputManager:
    """Reads, validates, and dispatches user commands."""

    def __init__(self, input_func=None, output_func=None):
        """Create the input manager.

        Args:
            input_func (callable | None): Function used to read input.
                Defaults to the built-in ``input``.
            output_func (callable | None): Function used for output.
                Defaults to the built-in ``print``.
        """
        self._input = input_func or input
        self._output = output_func or print
        self.command_history = []
        self._handlers = {
            "start": self._cmd_start,
            "status": self._cmd_status,
            "orders": self._cmd_orders,
            "riders": self._cmd_riders,
            "map": self._cmd_map,
            "wait": self._cmd_wait,
            "history": self._cmd_history,
            "help": self._cmd_help,
            "quit": self._cmd_quit,
        }

    # ------------------------------------------------------------------ input
    def read_command(self, prompt="> "):
        """Read one command line and expand history shortcuts.

        Args:
            prompt (str): Prompt shown to the user.

        Returns:
            str: The command text to execute, or an empty string.
        """
        raw = self._input(prompt).strip()
        if not raw:
            return ""
        if raw == "!!":
            if not self.command_history:
                self._output("No previous command.")
                return ""
            raw = self.command_history[-1]
        elif raw.startswith("!") and raw[1:].isdigit():
            index = int(raw[1:]) - 1
            if not 0 <= index < len(self.command_history):
                self._output(f"No history entry {raw[1:]}.")
                return ""
            raw = self.command_history[index]
        self.command_history.append(raw)
        return raw

    @staticmethod
    def parse_command(line):
        """Split a command line into a canonical name and arguments.

        Args:
            line (str): Raw command text.

        Returns:
            tuple[str | None, list[str]]: Canonical command name (None if
            unknown) and the remaining arguments.
        """
        parts = line.split()
        if not parts:
            return None, []
        name = COMMAND_ALIASES.get(parts[0].lower())
        return name, parts[1:]

    @staticmethod
    def parse_coordinates(text):
        """Parse and validate four integer coordinates.

        Args:
            text (str): Text containing four integers separated by spaces or commas.

        Returns:
            list[int]: ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Raises:
            ValueError: If the count, type, or range is invalid.
        """
        tokens = [t for t in re.split(r"[\s,]+", text.strip()) if t]
        if len(tokens) != 4:
            raise ValueError(
                "Expected 4 integer coordinates: restaurant_x restaurant_y "
                "customer_x customer_y")
        values = []
        for token, label in zip(tokens, _COORD_LABELS):
            if not _INT_PATTERN.match(token):
                raise ValueError(f"{label} '{token}' is not an integer")
            values.append(validate_coordinate(int(token), label))
        return values

    def read_coordinates(self):
        """Prompt until four valid coordinates are entered or input is blank.

        Returns:
            list[int] | None: Validated coordinates, or None if cancelled.
        """
        prompt = (f"Enter restaurant_x restaurant_y customer_x customer_y "
                  f"(0-{MAP_SIZE}, blank to cancel): ")
        while True:
            text = self._input(prompt).strip()
            if not text:
                return None
            try:
                return self.parse_coordinates(text)
            except ValueError as exc:
                self._output(f"Input error: {exc}. Please try again.")

    # ------------------------------------------------------------------ loop
    def run(self, system, display=None):
        """Run the interactive command loop until quit.

        Args:
            system (SystemManager): The simulation to control.
            display (DisplayManager | None): Renderer. Created if omitted.

        Returns:
            None
        """
        display = display or DisplayManager()
        self._output(HELP_TEXT)
        while system.is_running:
            try:
                line = self.read_command("\nmenu> ")
            except (EOFError, KeyboardInterrupt):
                self._output("\nExiting.")
                system.is_running = False
                break
            if not line:
                continue
            name, args = self.parse_command(line)
            if name is None:
                self._output(f"Unknown command '{line}'. Type 'help' for the list of commands.")
                continue
            try:
                self._handlers[name](system, display, args)
            except (EOFError, KeyboardInterrupt):
                self._output("\nExiting.")
                system.is_running = False
                break
            except ValueError as exc:
                self._output(f"Error: {exc}")
            except Exception:  # pylint: disable=broad-except
                logger.exception("Unexpected error while running '%s'", name)
                self._output("Unexpected error. The system state has been kept consistent; "
                             "see the log for details.")
            if name not in NO_TICK_COMMANDS and system.is_running:
                self._advance(system, display, 1)

    def _advance(self, system, display, count):
        """Advance the simulation and print any rider events.

        Args:
            system (SystemManager): The simulation.
            display (DisplayManager): Renderer for event lines.
            count (int): Number of ticks to run.

        Returns:
            None
        """
        for _ in range(count):
            for entry in system.tick():
                self._output("  " + display.format_event(entry))

    # -------------------------------------------------------------- handlers
    def _cmd_start(self, system, display, args):
        """Create an order and show the assigned rider's route.

        Args:
            system (SystemManager): The simulation.
            display (DisplayManager): Renderer.
            args (list[str]): Optional four coordinates.

        Returns:
            None
        """
        coords = self.parse_coordinates(" ".join(args)) if args else self.read_coordinates()
        if coords is None:
            self._output("Order cancelled.")
            return
        rx, ry, cx, cy = coords
        result = system.submit_order((rx, ry), (cx, cy))
        order = result["order"]
        rider = result["rider"]
        self._output(f"Order #{order.id} created. Restaurant grid centre "
                     f"({order.restaurant_x}, {order.restaurant_y}), customer grid centre "
                     f"({order.customer_x}, {order.customer_y}).")
        self._output(f"New rider added: {'yes' if result['new_rider'] else 'no'}")
        if rider is None:
            self._output("No rider is available. The order is pending until a rider is "
                         "recruited (funds reach the hiring threshold).")
            return

        stops = [
            (order.restaurant_x, order.restaurant_y, None, None),
            (order.customer_x, order.customer_y, None, None),
        ]
        planner = PathPlanner()
        route = planner.plan_stops((rider.x, rider.y), stops)
        length = planner.route_length((rider.x, rider.y), route)
        ticks = math.ceil(length / rider.speed) if rider.speed else 0
        waypoints = " -> ".join(f"({p[0]},{p[1]})" for p in planner.route_points((rider.x, rider.y), route))
        self._output(f"Assigned to rider #{rider.rider_id} (speed {rider.speed} units/tick).")
        self._output(f"Route (for this order alone): {waypoints}")
        self._output(f"Estimated travel: {length} units, about {ticks} tick(s).")
        points = planner.route_points((rider.x, rider.y), route)
        self._output(display.render_map(riders=system.riders,
                                        orders=system.order_manager.active_orders(),
                                        routes=[points]))

    def _cmd_status(self, system, display, args):
        """Print the system status snapshot."""
        self._output(display.format_status(system.funds, system.current_tick,
                                           system.riders,
                                           system.order_manager.active_orders()))

    def _cmd_orders(self, system, display, args):
        """Print the order table."""
        self._output(display.format_orders(system.order_manager.orders))

    def _cmd_riders(self, system, display, args):
        """Print the rider status-change log."""
        self._output(display.format_rider_logs(system.riders))

    def _cmd_map(self, system, display, args):
        """Print the ASCII map with riders, orders, and routes."""
        routes = []
        for rider in system.riders:
            if rider.route:
                routes.append(PathPlanner.route_points((rider.x, rider.y), rider.route))
        self._output(display.render_map(riders=system.riders,
                                        orders=system.order_manager.active_orders(),
                                        routes=routes))

    def _cmd_wait(self, system, display, args):
        """Advance the simulation by n ticks."""
        count = 1
        if args:
            if not _INT_PATTERN.match(args[0]):
                raise ValueError(f"wait count '{args[0]}' is not an integer")
            count = int(args[0])
        if not 1 <= count <= 10000:
            raise ValueError("wait count must be between 1 and 10000")
        self._advance(system, display, count)

    def _cmd_history(self, system, display, args):
        """Print the numbered command history."""
        if not self.command_history:
            self._output("No commands yet.")
            return
        for index, command in enumerate(self.command_history, start=1):
            self._output(f"{index:>4}  {command}")

    def _cmd_help(self, system, display, args):
        """Print the help text."""
        self._output(HELP_TEXT)

    def _cmd_quit(self, system, display, args):
        """Save state and stop the main loop."""
        system.is_running = False
        try:
            path = system.save_state()
            self._output(f"State saved to {path}.")
        except OSError as exc:
            logger.error("Could not save state: %s", exc)
            self._output(f"Warning: could not save state: {exc}")
        self._output("Goodbye.")
