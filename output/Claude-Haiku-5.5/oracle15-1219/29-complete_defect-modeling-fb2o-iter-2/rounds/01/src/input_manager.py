"""Command-line interface: command parsing, validation and dispatch."""

import logging
import math
import re

from display import DisplayManager
from order_model import validate_coordinates
from order import OrderManager

try:  # Enables line editing and arrow-key history where available.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - platform dependent
    readline = None

logger = logging.getLogger(__name__)

COMMAND_ALIASES = {
    "start": "start", "a": "start",
    "status": "status", "s": "status",
    "orders": "orders", "o": "orders",
    "riders": "riders", "r": "riders",
    "map": "map", "m": "map",
    "tick": "tick", "t": "tick",
    "history": "history",
    "help": "help", "h": "help", "?": "help",
    "quit": "quit", "exit": "quit", "q": "quit",
}

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy]  (a)  Create an order; prompts if no numbers given.
  status               (s)  System funds, time and rider states.
  orders               (o)  All orders with distance, time and rider.
  riders               (r)  Status-change log of every rider.
  map                  (m)  ASCII map with riders and active orders.
  tick [n]             (t)  Advance the simulation by n ticks (default 1).
  history                   Show recent commands.
  !!                        Repeat the previous command.
  help                 (h)  Show this help.
  quit / exit          (q)  Save state and leave the program.
Coordinates are integers in the range 0-800."""


def parse_coordinate_tokens(tokens):
    """Parse four integer coordinates from command tokens.

    Commas and spaces are both accepted as separators.

    Args:
        tokens (sequence[str]): Raw tokens.

    Returns:
        list[int]: Validated coordinates.

    Raises:
        ValueError: On wrong count, non-integer values or out-of-range values.
    """
    text = " ".join(tokens).replace(",", " ")
    parts = [p for p in re.split(r"\s+", text.strip()) if p]
    if len(parts) != 4:
        raise ValueError(
            "expected 4 integer coordinates: restaurant_x restaurant_y "
            f"customer_x customer_y (got {len(parts)})")
    values = []
    for part in parts:
        try:
            values.append(int(part))
        except ValueError:
            raise ValueError(f"'{part}' is not an integer") from None
    return validate_coordinates(values)


class InputManager:
    """Reads user commands and drives the system.

    Attributes:
        system (SystemManager): The simulated dispatch system.
        display (DisplayManager): Renderer for all output.
        history (list[str]): Previously entered commands.
    """

    def __init__(self, system, display=None, input_func=None, output_func=None):
        """Create the command interface.

        Args:
            system (SystemManager): The dispatch system.
            display (DisplayManager | None): Renderer.
            input_func (callable | None): Replaceable input function.
            output_func (callable | None): Replaceable output function.
        """
        self.system = system
        self.display = display or DisplayManager()
        self.input_func = input_func or input
        self.output_func = output_func or print
        self.history = []
        self.history_size = int(system.config["history_size"])

    def output(self, text=""):
        """Write a line of text to the user."""
        self.output_func(text)

    def run(self):
        """Run the interactive command loop until quit or end of input."""
        self.output("Food Delivery Dispatch Simulator - type 'help' for commands.")
        try:
            while self.system.is_running:
                try:
                    line = self.input_func("dispatch> ")
                except (EOFError, KeyboardInterrupt):
                    self.output("\nExiting.")
                    break
                try:
                    self.handle_line(line)
                except (EOFError, KeyboardInterrupt):
                    self.output("\nExiting.")
                    break
                except (ValueError, RuntimeError) as exc:
                    self.output(f"Error: {exc}")
                except Exception as exc:  # Graceful recovery for the user.
                    logger.exception("Unexpected error while handling command")
                    self.output(f"Unexpected error: {exc}. System state preserved.")
        finally:
            self.system.stop()
            path = self.system.save_state()
            if path:
                self.output(f"State saved to {path}.")

    def handle_line(self, line):
        """Parse and execute a single command line.

        Args:
            line (str): Raw user input.
        """
        text = (line or "").strip()
        if not text:
            return
        if text == "!!":
            if not self.history:
                self.output("No previous command.")
                return
            text = self.history[-1]
        self._remember(text)

        tokens = text.split()
        name = COMMAND_ALIASES.get(tokens[0].lower())
        if name is None:
            self.output(f"Unknown command '{tokens[0]}'. Type 'help' for the list.")
            return
        handler = getattr(self, f"_cmd_{name}")
        handler(tokens[1:])

    def _remember(self, text):
        """Add a command to the bounded history list."""
        self.history.append(text)
        if len(self.history) > self.history_size:
            del self.history[: len(self.history) - self.history_size]

    def _cmd_start(self, args):
        """Create an order, show its route and run it to completion."""
        if args:
            raw = args
        else:
            raw = [self.input_func(
                "Enter restaurant_x restaurant_y customer_x customer_y: ")]
        coordinates = parse_coordinate_tokens(raw)

        order, rider, new_riders = self.system.order_manager.create_order(coordinates)
        for new_rider in new_riders:
            self.output(f"New rider R{new_rider.rider_id} recruited "
                        f"(funds now {self.system.funds}).")

        route = self.system.order_manager.build_route(rider, order)
        est = OrderManager.estimated_ticks(order.distance, rider.speed)
        self.output(self.display.assignment_text(order, rider, est))
        self.output(self.display.render_map(riders=[rider], orders=[order], route=route))

        elapsed = self.system.run_until_order_done(order)
        if elapsed is None:
            self.output(f"Order #{order.id} was not completed within the tick limit.")
        else:
            self.output(f"Order #{order.id} delivered in {elapsed} tick(s); "
                        f"time taken {order.time_taken}, completed at "
                        f"t={order.completion_time}. Funds: {self.system.funds}.")

    def _cmd_status(self, args):
        """Show the system status snapshot."""
        self.output(self.display.status_text(self.system))

    def _cmd_orders(self, args):
        """Show the order table."""
        self.output(self.display.orders_text(self.system.orders))

    def _cmd_riders(self, args):
        """Show every rider's status-change log."""
        self.output(self.display.riders_text(self.system.riders))

    def _cmd_map(self, args):
        """Show the ASCII map."""
        self.output(self.display.render_map(riders=self.system.riders,
                                            orders=self.system.active_orders()))

    def _cmd_tick(self, args):
        """Advance the simulation by one or more ticks."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise ValueError(f"'{args[0]}' is not an integer") from None
            if not 1 <= count <= 10000:
                raise ValueError("tick count must be between 1 and 10000")
        recruited = self.system.run_ticks(count)
        self.output(f"Advanced {count} tick(s). Simulated time: "
                    f"{self.system.simulated_time}. Funds: {self.system.funds}.")
        for rider in recruited:
            self.output(f"New rider R{rider.rider_id} recruited.")

    def _cmd_history(self, args):
        """Print recent commands."""
        if not self.history:
            self.output("History is empty.")
            return
        recent = self.history[-20:]
        start = len(self.history) - len(recent) + 1
        for index, command in enumerate(recent, start=start):
            self.output(f"{index:>4}  {command}")

    def _cmd_help(self, args):
        """Print the command reference."""
        self.output(HELP_TEXT)

    def _cmd_quit(self, args):
        """Stop the main loop."""
        self.system.stop()
        self.output("Goodbye.")
