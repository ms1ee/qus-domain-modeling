"""Command-line entry point for the food delivery dispatch simulator.

Run with:  python src/main.py [--config config.json] [--state-file PATH] [--debug]
"""

import argparse
import logging
import os
import sys

try:  # Enables arrow-key editing and history on platforms that support it.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - e.g. Windows without pyreadline
    pass

import globalvar
from config import get_setting, load_settings
from display_manager import DisplayManager, estimate_ticks
from input_manager import InputManager, parse_coordinates
from order import OrderManager
from path_planner import PathPlanner, path_length, to_cell_index
from system import init_system

logger = logging.getLogger("dispatch")

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy]  (s)   Create an order. Restaurant and customer coordinates 0-800.
  status               (st)  Funds, riders and their state/orders.
  orders               (o)   Details of all orders.
  riders               (r)   Status-change log of every rider.
  map                  (m)   ASCII map with riders and active orders.
  tick [n]             (t)   Advance the simulation n extra ticks (default 1).
  history                    Show command history. Use !! or !n to repeat.
  save                       Save the simulator state to the state file.
  help                 (h)   Show this help.
  quit / exit          (q)   Save and leave the program.
Every command is followed by one simulation tick."""


class Application:
    """Interactive command loop tying the modules together."""

    def __init__(self, system, state_file, input_func=input):
        """Create the application.

        Args:
            system (SystemManager): Initialized system manager.
            state_file (str): Path used for persistence.
            input_func (callable): Line reader (default ``input``).
        """
        self.system = system
        self.state_file = state_file
        self.inputs = InputManager(input_func, history_limit=get_setting("history_size"))
        self.display = DisplayManager()
        self.orders = OrderManager()
        self.planner = PathPlanner()
        self.handlers = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "tick": self.cmd_tick,
            "history": self.cmd_history,
            "save": self.cmd_save,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
        }

    # ------------------------------------------------------------------ #
    # Main loop
    # ------------------------------------------------------------------ #
    def run(self):
        """Run the interactive loop until the user quits."""
        print("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while self.system.running:
            line = self.inputs.read_line("> ")
            try:
                expanded = self.inputs.resolve(line)
                command, args = self.inputs.parse(expanded)
                if command is not None:
                    self.inputs.record(expanded)
                    self.handlers[command](args)
            except Exception as exc:  # Graceful recovery: report and continue.
                logger.debug("Command failed", exc_info=True)
                print(f"Error: {exc}")
            if self.system.running:
                self._advance_time()

    def _advance_time(self):
        """Advance the simulation by one tick and verify consistency."""
        try:
            self.system.tick()
            issues = self.system.consistency_check()
            for issue in issues:
                logger.info("Recovered: %s", issue)
        except Exception as exc:
            logger.exception("Simulation tick failed")
            print(f"Warning: simulation error recovered ({exc})")

    # ------------------------------------------------------------------ #
    # Commands
    # ------------------------------------------------------------------ #
    def cmd_start(self, args):
        """Create an order from four coordinates and dispatch it."""
        if not args:
            coords = self.inputs.prompt_coordinates()
            if coords is None:
                print("Order cancelled.")
                return
        else:
            coords = parse_coordinates(args)

        new_riders = self.system.check_recruitment()
        order, rider = self.orders.create_and_dispatch(coords[:2], coords[2:])

        print(f"Order #{order.id} created at tick {order.start_tick}.")
        if new_riders:
            ids = ", ".join(f"#{r.rider_id}" for r in new_riders)
            print(f"New rider added: {ids}")
        else:
            print("No new rider was added.")

        route = self.planner.plan_multi(rider.position, [order.res_pos, order.cus_pos])
        route = route or []
        distance = path_length(rider.position, route)
        route_points = [rider.position] + route
        print(self.display.format_route_summary(order, rider, route_points, distance))

    def cmd_status(self, args):
        """Print the system status snapshot."""
        print(self.display.format_status(
            self.system.funds, self.system.riders, self.orders.active_orders()))

    def cmd_orders(self, args):
        """Print details of all active and completed orders."""
        rows = [order.to_dict() for order in self.orders.active_orders()]
        rows += self.orders.completed_orders()
        print(self.display.format_orders(rows))

    def cmd_riders(self, args):
        """Print the status-change log of every rider."""
        print(self.display.format_rider_logs(self.system.riders))

    def cmd_map(self, args):
        """Print the ASCII map with riders and active orders."""
        print(self.display.render_map(self.system.riders, self.orders.active_orders()))

    def cmd_tick(self, args):
        """Advance the simulation by ``n`` additional ticks."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError as exc:
                raise ValueError(f"'{args[0]}' is not an integer") from exc
        if not 1 <= count <= 1000:
            raise ValueError("tick count must be between 1 and 1000")
        for _ in range(count):
            self._advance_time()
        print(f"Advanced {count} tick(s). Current time: {self.system.tick_count}. "
              f"Funds: {self.system.funds}")

    def cmd_history(self, args):
        """Print the command history."""
        if not self.inputs.history:
            print("History is empty.")
            return
        for index, line in enumerate(self.inputs.history, start=1):
            print(f"{index:>3}  {line}")

    def cmd_save(self, args):
        """Persist the simulator state."""
        self.system.save_state(self.state_file)
        print(f"State saved to {self.state_file}.")

    def cmd_help(self, args):
        """Print the help text."""
        print(HELP_TEXT)

    def cmd_quit(self, args):
        """Stop the main loop; state is saved on exit."""
        self.system.shutdown()
        print("Goodbye.")

    def save_on_exit(self):
        """Save state when the program ends; errors are logged, not raised."""
        try:
            self.system.save_state(self.state_file)
        except OSError as exc:
            logger.error("Could not save state: %s", exc)
            print(f"Warning: state could not be saved ({exc})")


def main(argv=None):
    """Program entry point.

    Args:
        argv (list[str] | None): Command-line arguments (default ``sys.argv[1:]``).

    Returns:
        int: Process exit code.
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--config", default="config.json",
                        help="JSON configuration file (optional)")
    parser.add_argument("--state-file", default=None,
                        help="JSON file used to load and save simulator state")
    parser.add_argument("--debug", action="store_true", help="enable debug logging")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        stream=sys.stderr,
    )

    if os.path.exists(args.config):
        load_settings(args.config)

    state_file = args.state_file or get_setting("state_file")
    system = init_system()

    if os.path.exists(state_file):
        try:
            system.load_state(state_file)
            print(f"Loaded state from {state_file}.")
        except (OSError, ValueError) as exc:
            logger.warning("Could not load state from %s: %s", state_file, exc)
            print(f"Warning: could not load state ({exc}); starting fresh.")
            system = init_system()

    app = Application(system, state_file)
    try:
        app.run()
    except KeyboardInterrupt:
        print()
    finally:
        app.save_on_exit()
    return 0


if __name__ == "__main__":
    sys.exit(main())
