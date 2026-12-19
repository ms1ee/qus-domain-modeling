"""Command-line entry point. Run as: python src/distributed_fs/main.py"""

import os
import shlex
import sys

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs.client import Client  # noqa: E402
from distributed_fs.errors import FSError  # noqa: E402
from distributed_fs.proxy import Proxy  # noqa: E402

HELP_TEXT = """Commands:
  login <username> <password>
  logout
  create <filename> <permission>     permission: writable | readonly | private | shared
  read <filename>
  write <filename> "<content>"
  delete <filename>
  search <keyword>
  ls
  clear-cache
  integrity
  status
  config
  init
  cleanup
  help
  exit"""

LABELS = {"ok": "OK", "missing": "MISSING", "corrupt": "CORRUPT", "unavailable": "UNAVAILABLE"}


def _need(args, count, usage):
    if len(args) < count:
        raise FSError(f"Usage: {usage}")


class Shell:
    """Reads commands line by line and dispatches them to the client and proxy."""

    def __init__(self):
        self.proxy = Proxy()
        self.client = Client(self.proxy)
        self.handlers = {
            "login": self.cmd_login,
            "logout": self.cmd_logout,
            "create": self.cmd_create,
            "read": self.cmd_read,
            "write": self.cmd_write,
            "delete": self.cmd_delete,
            "search": self.cmd_search,
            "ls": self.cmd_ls,
            "clear-cache": self.cmd_clear_cache,
            "integrity": self.cmd_integrity,
            "status": self.cmd_status,
            "config": self.cmd_config,
            "init": self.cmd_init,
            "cleanup": self.cmd_cleanup,
            "help": self.cmd_help,
            "exit": self.cmd_exit,
        }

    def require_login(self):
        if not self.client.is_logged_in():
            raise FSError("Please login first.")
        return self.client.session_id

    # ----------------------------------------------------------- handlers

    def cmd_help(self, args):
        print(HELP_TEXT)

    def cmd_login(self, args):
        _need(args, 2, "login <username> <password>")
        if self.client.is_logged_in():
            raise FSError(f"Already logged in as {self.client.username}. Logout first.")
        self.client.login(args[0], args[1])
        print("Login successful.")

    def cmd_logout(self, args):
        self.require_login()
        self.client.logout()
        print("Logged out.")

    def cmd_create(self, args):
        _need(args, 2, "create <filename> <permission>")
        self.require_login()
        self.client.create_file(args[0], args[1])
        print("File created successfully.")

    def cmd_read(self, args):
        _need(args, 1, "read <filename>")
        self.require_login()
        content = self.client.read_file(args[0])
        print(f"--- Content of {args[0]} ---")
        print(content)

    def cmd_write(self, args):
        _need(args, 2, 'write <filename> "<content>"')
        self.require_login()
        content = " ".join(args[1:])
        self.client.write_file(args[0], content)
        print("File written successfully.")

    def cmd_delete(self, args):
        _need(args, 1, "delete <filename>")
        self.require_login()
        self.client.delete_file(args[0])
        print("File deleted successfully.")

    def cmd_search(self, args):
        _need(args, 1, "search <keyword>")
        session_id = self.require_login()
        local = self.client.search_cache(args[0])
        print("Local cache: " + (", ".join(local) if local else "no matches"))
        results = self.proxy.search(session_id, args[0])
        if not results:
            print("No matching files found on storage servers.")
        for item in results:
            locations = ", ".join(item["locations"]) or "none"
            print(f"{item['file_name']} (owner: {item['owner']}, permission: {item['permission']}) "
                  f"on: {locations}")

    def cmd_ls(self, args):
        session_id = self.require_login()
        files = self.proxy.list_files(session_id)
        if not files:
            print("No files found.")
            return
        print(f"{'File':<24}{'Permission':<12}{'Size':>8}  Replicas")
        for item in files:
            print(f"{item['file_name']:<24}{item['permission']:<12}{item['size']:>8}  {item['replica_status']}")

    def cmd_clear_cache(self, args):
        self.client.clear_cache()
        print("Cache cleared.")

    def cmd_integrity(self, args):
        session_id = self.require_login()
        results = self.proxy.integrity_check(session_id)
        if not results:
            print("No files to check.")
            return
        for item in results:
            replicas = ", ".join(f"{s}={LABELS.get(state, state)}" for s, state in item["states"].items())
            print(f"{item['identifier']}: {replicas} -> {item['result']}")
        print(f"Checked {len(results)} file(s).")

    def cmd_status(self, args):
        info = self.proxy.status()
        print(f"Active Sessions: {info['active_sessions']} / {info['max_clients']}")
        print("Storage servers:")
        for server, state in info["servers"].items():
            print(f"  {server}: {state}")
        print("File distribution (replicas per server):")
        for server, count in info["distribution"].items():
            print(f"  {server}: {count}")
        print(f"Files stored: {info['file_count']}")

    def cmd_config(self, args):
        info = self.proxy.config()
        print(f"Storage servers: {info['storage_servers']}")
        print(f"Maximum clients: {info['max_clients']}")
        print(f"Cache capacity: {info['cache_capacity']} files")
        print(f"Operation timeout: {info['operation_timeout']} seconds")

    def cmd_init(self, args):
        self.proxy.init_system()
        print("System initialized.")

    def cmd_cleanup(self, args):
        self.proxy.cleanup()
        self.client.clear_cache()
        print("System cleaned up.")

    def cmd_exit(self, args):
        print("Exiting system.")
        return False

    # ---------------------------------------------------------- main loop

    def execute(self, line):
        """Execute one command line. Returns False when the shell should stop."""
        try:
            tokens = shlex.split(line)
        except ValueError:
            print("Invalid command syntax (check quotes).")
            return True
        if not tokens:
            return True
        handler = self.handlers.get(tokens[0].lower())
        if handler is None:
            print("Unknown command. Type 'help' for a list of commands.")
            return True
        try:
            result = handler(tokens[1:])
        except FSError as exc:
            print(exc)
            return True
        except OSError as exc:
            print(f"System error: {exc}")
            return True
        return result is not False

    def shutdown(self):
        if self.client.is_logged_in():
            try:
                self.client.logout()
            except FSError:
                pass
        self.client.release()

    def run(self):
        interactive = sys.stdin.isatty()
        try:
            while True:
                if interactive:
                    print("dfs> ", end="", flush=True)
                line = sys.stdin.readline()
                if line == "":
                    break
                if not self.execute(line.strip()):
                    break
        finally:
            self.shutdown()


def main():
    Shell().run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
