"""Command parsing, validation and dispatch for the interactive console.

Commands (shortcut in brackets):
    start [s]   Enter restaurant and customer coordinates, create and assign an order.
    status [st] Show funds, tick and every rider's state.
    orders [o]  Show all orders.
    riders [r]  Show all rider status records.
    map [m]     Show the ASCII map.
    tick [t] N  Advance the simulation by N ticks (default 1).
    save [w] F  Save the system state to a JSON file.
    help [h]    Show command help.
    quit / exit Leave the program.
    !!          Repeat the previous command.
"""

import logging
import math
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Sequence

from display import DisplayManager
from globalvar import get_value
from order import OrderManager
from path_planner import PathPlanner
from system import SystemManager

logger = logging.getLogger("dispatch.input")

COMMAND_ALIASES = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "w": "save",
    "h": "help",
    "?": "help",
    "q": "quit",
    "x": "quit",
    "exit": "quit",
}

HELP_TEXT = """Commands:
  start [s] x1 y1 x2 y2   Order from restaurant (x1,y1) to customer (x2,y2), 0-800
  status [st]             System funds, tick, and each rider's status and orders
  orders [o]              All orders with timing, distance and rider
  riders [r]              Every rider status change (time, location, order)
  map [m]                 ASCII map of the 800x800 city
  tick [t] [N]            Advance simulated time by N ticks (default 1)
  save [w] [file]         Save system state to JSON (default dispatch_state.json)
  help [h]                Show this help
  quit / exit [q]         Leave the program
  !!                      Repeat the previous command
"""


@dataclass
class Command:
    """A parsed user command.

    Attributes:
        name: Canonical command name.
        raw_input: Text as entered (after history expansion).
        timestamp: Simulated tick when the command was entered.
    """

    name: str
    raw_input: str
    timestamp: int


class InputManager:
    """Reads commands, validates them and dispatches to handlers.

    Attributes:
        manager: The SystemManager.
        display: The DisplayManager.
        order_manager: Creates and assigns orders.
        planner: Route planner used for estimates.
        command_history: Previously executed commands.
    """

    PROMPT = "dispatch> "

    def __init__(
        self,
        manager: SystemManager,
        display: Optional[DisplayManager] = None,
        input_func: Callable[[str], str] = input,
        output_func: Callable[..., None] = print,
    ) -> None:
        """Create the input manager.

        Args:
            manager: The system manager to operate on.
            display: Display helper; created if omitted.
            input_func: Function used to read lines (injectable for testing).
            output_func: Function used to print lines (injectable for testing).
        """
        self.manager = manager
        self.display = display or DisplayManager(manager.grid_map)
        self.order_manager = OrderManager()
        self.planner = PathPlanner(manager.grid_map)
        self.command_history: List[Command] = []
        self._input = input_func
        self._output = output_func
        self._handlers: Dict[str, Callable[[Sequence[str]], None]] = {
            "start": self._cmd_start,
            "status": self._cmd_status,
            "orders": self._cmd_orders,
            "riders": self._cmd_riders,
            "map": self._cmd_map,
            "tick": self._cmd_tick,
            "save": self._cmd_save,
            "help": self._cmd_help,
            "quit": self._cmd_quit,
        }

    def _print(self, text: str = "") -> None:
        """Write a line to the output."""
        self._output(text)

    def parse_command(self, raw: str) -> Command:
        """Parse raw text into a Command, expanding aliases and ``!!``.

        Args:
            raw: The line typed by the user.

        Returns:
            A Command object.

        Raises:
            ValueError: If the text is empty, or ``!!`` has no history.
        """
        text = raw.strip()
        if not text:
            raise ValueError("Empty command.")
        if text == "!!":
            if not self.command_history:
                raise ValueError("No previous command to repeat.")
            text = self.command_history[-1].raw_input
        name = text.split()[0].lower()
        name = COMMAND_ALIASES.get(name, name)
        return Command(name=name, raw_input=text, timestamp=self.manager.current_tick)

    def run(self) -> None:
        """Run the interactive loop until the system stops or input ends."""
        self._enable_history()
        self._print("Food delivery dispatch simulator. Type 'help' for commands.")
        while self.manager.is_running:
            try:
                raw = self._input(self.PROMPT)
            except (EOFError, KeyboardInterrupt):
                self._print("")
                break
            if not raw.strip():
                continue
            try:
                cmd = self.parse_command(raw)
            except ValueError as exc:
                self._print(f"Error: {exc}")
                continue
            self.dispatch(cmd)
            self.command_history.append(cmd)
        self._print("Goodbye.")

    @staticmethod
    def _enable_history() -> None:
        """Enable arrow-key line history when readline is available."""
        try:
            import readline  # noqa: F401  (side effect: line editing/history)
        except ImportError:
            pass

    def dispatch(self, cmd: Command) -> None:
        """Execute a parsed command, reporting any error without crashing.

        Args:
            cmd: The command to execute.
        """
        handler = self._handlers.get(cmd.name)
        if handler is None:
            self._print(f"Unknown command '{cmd.name}'. Type 'help' for a list.")
            return
        args = cmd.raw_input.split()[1:]
        try:
            handler(args)
        except Exception as exc:  # noqa: BLE001 - keep the console alive
            logger.exception("Command '%s' failed", cmd.name)
            self._print(f"Error while running '{cmd.name}': {exc}")

    def _read_coordinates(self) -> List[str]:
        """Prompt the user for four coordinates."""
        return self._input(
            "Enter restaurant_x restaurant_y customer_x customer_y (0-800): "
        ).split()

    def _cmd_start(self, args: Sequence[str]) -> None:
        """Create an order, assign it and show the route map and estimates."""
        tokens = list(args) if len(args) == 4 else self._read_coordinates()
        if len(tokens) != 4:
            self._print("Error: please enter exactly four integer coordinates.")
            return
        values: List[int] = []
        for token in tokens:
            try:
                values.append(int(token))
            except ValueError:
                self._print(f"Error: '{token}' is not an integer coordinate.")
                return

        riders = get_value("riders")
        known_ids = {r.rider_id for r in riders}
        funds_before = self.manager.funds
        try:
            order = self.order_manager.create_order(values)
        except ValueError as exc:
            self._print(f"Error: {exc}")
            return

        rider = self.order_manager.assign_order(order)
        new_rider = rider.rider_id not in known_ids
        route = self.planner.plan_route((rider.x, rider.y), [order.res_pos, order.cus_pos])
        distance = self.planner.path_length((rider.x, rider.y), route)
        ticks = max(1, math.ceil(distance / rider.speed)) if distance else 0

        grid = self.manager.grid_map
        rgx, rgy = grid.cell_index(*order.res_pos)
        cgx, cgy = grid.cell_index(*order.cus_pos)
        self._print(f"Order #{order.id} created at tick {order.start_time}.")
        self._print(
            f"  Restaurant grid point: {order.res_pos} (cell column {rgx}, row {rgy})"
        )
        self._print(
            f"  Customer grid point:   {order.cus_pos} (cell column {cgx}, row {cgy})"
        )
        if new_rider:
            self._print(
                f"  New rider recruited: #{rider.rider_id} "
                f"(cost {funds_before - self.manager.funds}, funds now {self.manager.funds})"
            )
        else:
            self._print(f"  Assigned to existing rider #{rider.rider_id}.")
        self._print(self.display.render_route_summary(rider, distance, ticks))
        self._print("Route map (starts at rider position, pickup then delivery):")
        self._print(
            self.display.render_map(
                riders=riders,
                orders=[order],
                route=[(rider.x, rider.y)] + route,
            )
        )

    def _cmd_status(self, args: Sequence[str]) -> None:
        """Print the system snapshot."""
        self._print(self.display.render_status(self.manager, get_value("riders")))

    def _cmd_orders(self, args: Sequence[str]) -> None:
        """Print all orders."""
        self._print(self.display.render_orders(OrderManager.all_orders()))

    def _cmd_riders(self, args: Sequence[str]) -> None:
        """Print the status change history of all riders."""
        self._print(self.display.render_riders_log(get_value("riders")))

    def _cmd_map(self, args: Sequence[str]) -> None:
        """Print the ASCII map with riders and active orders."""
        self._print(
            self.display.render_map(
                riders=get_value("riders"),
                orders=OrderManager.active_orders(),
            )
        )

    def _cmd_tick(self, args: Sequence[str]) -> None:
        """Advance the simulation and print the events that occurred."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                self._print(f"Error: '{args[0]}' is not an integer tick count.")
                return
        if not 1 <= count <= 1000:
            self._print("Error: tick count must be between 1 and 1000.")
            return
        for _ in range(count):
            for event in self.manager.tick():
                order = "-" if event["order_id"] is None else str(event["order_id"])
                self._print(
                    f"  t={event['time']} rider #{event['rider_id']} {event['event']} "
                    f"order={order} at ({event['x']}, {event['y']})"
                )
        self._print(f"Advanced {count} tick(s); current tick is {self.manager.current_tick}.")

    def _cmd_save(self, args: Sequence[str]) -> None:
        """Save the system state to a JSON file."""
        path = args[0] if args else "dispatch_state.json"
        try:
            self.manager.save_state(path)
        except OSError as exc:
            self._print(f"Error: could not save to '{path}': {exc}")
            return
        self._print(f"State saved to {path}.")

    def _cmd_help(self, args: Sequence[str]) -> None:
        """Print command help."""
        self._print(HELP_TEXT)

    def _cmd_quit(self, args: Sequence[str]) -> None:
        """Stop the main loop."""
        self.manager.stop()
