"""Command-line entry point for the Food Delivery Order Dispatch System."""

import logging
import sys

import globalvar
import system
from display import DisplayManager
from input_manager import InputManager
from order import OrderManager
from system import SystemManager

logger = logging.getLogger("dispatch")


def configure_logging(log_file="dispatch.log"):
    """Send detailed logs to a file so the interactive output stays clean."""
    try:
        logging.basicConfig(
            filename=log_file,
            level=logging.INFO,
            format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        )
    except OSError:
        logging.basicConfig(level=logging.WARNING)


class Application:
    """Interactive command loop wiring all modules together."""

    def __init__(self):
        """Initialise the system and create the manager objects."""
        system.init_system()
        self.manager = SystemManager()
        self.orders = OrderManager()
        self.display = DisplayManager()
        self.inputs = InputManager()
        self.commands = {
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

    def run(self):
        """Run the main loop until quit, EOF or interrupt."""
        print("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while self.manager.is_running():
            try:
                raw = self.inputs.read_line()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            try:
                line = self.inputs.expand_history(raw)
                if not line.strip():
                    continue
                command, args = self.inputs.parse_command(line)
                self.inputs.add_history(line)
                self.commands[command](args)
            except ValueError as exc:
                print(f"Error: {exc}")
            except Exception:  # error recovery: keep the program alive
                logger.exception("Unexpected error handling command %r", raw)
                print("Unexpected internal error; the system state was kept. See dispatch.log.")
        print("Goodbye.")

    def cmd_start(self, args):
        """Create an order from arguments or interactive prompts."""
        if not args:
            coords = self.inputs.prompt_coordinates()
        else:
            coords = self.inputs.parse_coordinates(args)
        result = self.orders.create_and_dispatch(coords)
        print(self.display.render_order_result(result))
        print(self.display.render_map(
            self.manager.riders, globalvar.get_value("orders"), result["route"]
        ))
        print("Use 'tick' to advance the simulation and watch the rider.")

    def cmd_status(self, _args):
        """Print the system snapshot."""
        print(self.display.render_status(
            self.manager.funds, self.manager.riders, self.manager.time
        ))

    def cmd_orders(self, _args):
        """Print all orders."""
        print(self.display.render_orders(globalvar.get_value("orders") or []))

    def cmd_riders(self, _args):
        """Print the rider status change log."""
        print(self.display.render_rider_events(self.manager.riders))

    def cmd_map(self, _args):
        """Print the ASCII map with riders and active orders."""
        print(self.display.render_map(
            self.manager.riders, globalvar.get_value("orders") or []
        ))

    def cmd_tick(self, args):
        """Advance the simulation by the requested number of ticks."""
        count = self.inputs.parse_tick_count(args)
        for _ in range(count):
            self.manager.tick()
        print(f"Advanced {count} tick(s). Current time: {self.manager.time}. "
              f"Funds: {self.manager.funds}.")

    def cmd_save(self, _args):
        """Save the state to disk."""
        path = self.manager.save_state()
        if path:
            print(f"State saved to {path}.")
        else:
            print("Error: could not save state.")

    def cmd_history(self, _args):
        """Print the command history."""
        if not self.inputs.history:
            print("History is empty.")
            return
        for index, entry in enumerate(self.inputs.history, start=1):
            print(f"{index:>4}  {entry}")

    def cmd_help(self, _args):
        """Print the help text."""
        print(self.display.render_help())

    def cmd_quit(self, _args):
        """Stop the main loop."""
        self.manager.stop()


def main():
    """Program entry point. Returns the process exit code."""
    configure_logging()
    app = Application()
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
