"""Command-line interface: reads commands from stdin line by line."""
import shlex
import sys

from .client import Client
from .config import ensure_directories, ensure_default_configs
from .errors import FSError
from .proxy import Proxy


def _format_replicas(statuses):
    if not statuses:
        return "none"
    return ", ".join(f"{server}={statuses[server]}" for server in sorted(statuses))


class Shell:
    """Dispatches user commands to the client."""

    def __init__(self, proxy, client):
        self.proxy = proxy
        self.client = client
        self.commands = {
            "login": self._cmd_login,
            "logout": self._cmd_logout,
            "exit": self._cmd_exit,
            "create": self._cmd_create,
            "read": self._cmd_read,
            "write": self._cmd_write,
            "delete": self._cmd_delete,
            "search": self._cmd_search,
            "ls": self._cmd_ls,
            "clear-cache": self._cmd_clear_cache,
            "integrity": self._cmd_integrity,
            "status": self._cmd_status,
            "config": self._cmd_config,
            "init": self._cmd_init,
            "cleanup": self._cmd_cleanup,
        }

    def run(self, lines):
        try:
            for raw in lines:
                line = raw.strip()
                if not line:
                    continue
                if not self.execute(line):
                    break
        finally:
            self.shutdown()

    def shutdown(self):
        try:
            if self.client.session_id is not None:
                self.client.logout()
            else:
                self.client.close()
        except FSError:
            pass

    def execute(self, line):
        """Execute one command line. Returns False when the shell should stop."""
        try:
            parts = shlex.split(line)
        except ValueError:
            print("Invalid command syntax.")
            return True
        if not parts:
            return True
        name = parts[0].lower()
        args = parts[1:]
        handler = self.commands.get(name)
        if handler is None:
            print(f"Unknown command: {parts[0]}")
            return True
        result = None
        try:
            result = handler(args)
        except FSError as exc:
            print(str(exc))
        except Exception as exc:  # keep the shell alive on unexpected errors
            print(f"Error: {exc}")
        return result is not False

    # ------------------------------------------------------------------
    # Command handlers
    # ------------------------------------------------------------------
    def _cmd_login(self, args):
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return
        if self.client.session_id is not None:
            print(f"Already logged in as {self.client.username}. Use logout first.")
            return
        self.client.login(args[0], args[1])
        print("Login successful.")

    def _cmd_logout(self, args):
        if self.client.session_id is None:
            print("Not logged in.")
            return
        self.client.logout()
        print("Logged out.")

    def _cmd_exit(self, args):
        self.shutdown()
        print("Goodbye.")
        return False

    def _cmd_create(self, args):
        if len(args) != 2:
            print("Usage: create <filename> <permission>")
            return
        self.client.create_file(args[0], args[1])
        print("File created successfully.")

    def _cmd_read(self, args):
        if len(args) != 1:
            print("Usage: read <filename>")
            return
        content = self.client.read_file(args[0])
        print(f"--- Content of {args[0]} ---")
        sys.stdout.write(content)
        if content and not content.endswith("\n"):
            sys.stdout.write("\n")
        print("--- End of content ---")

    def _cmd_write(self, args):
        if not args:
            print('Usage: write <filename> "<content>"')
            return
        content = " ".join(args[1:])
        self.client.write_file(args[0], content)
        print("File written successfully.")

    def _cmd_delete(self, args):
        if len(args) != 1:
            print("Usage: delete <filename>")
            return
        self.client.delete_file(args[0])
        print("File deleted successfully.")

    def _cmd_search(self, args):
        if len(args) != 1:
            print("Usage: search <keyword>")
            return
        result = self.client.search(args[0])
        print("Local cache matches:")
        if not result["cache"]:
            print("  (none)")
        for name in result["cache"]:
            print(f"  {name}")
        print("Storage server matches:")
        if not result["storage"]:
            print("  (none)")
        for row in result["storage"]:
            print(f"  {row['file_name']} owner={row['owner']} permission={row['permission']} "
                  f"replicas: {_format_replicas(row['replicas'])}")

    def _cmd_ls(self, args):
        if len(args) > 1:
            print("Usage: ls [username]")
            return
        owner = args[0] if args else None
        rows = self.client.ls(owner)
        print(f"Files of {owner or self.client.username}:")
        if not rows:
            print("  (no files)")
        for row in rows:
            print(f"  {row['file_name']:<20} {row['permission']:<9} {row['size']:>8} bytes  "
                  f"replicas: {_format_replicas(row['replicas'])}")

    def _cmd_clear_cache(self, args):
        self.client.clear_cache()
        print("Cache cleared.")

    def _cmd_integrity(self, args):
        report = self.client.integrity()
        if not report:
            print("No files to check.")
        for item in report:
            state = "consistent" if item["consistent"] else "INCONSISTENT"
            print(f"{item['file_name']} (owner={item['owner']}): {state}")
            print(f"   replicas: {_format_replicas(item['statuses'])}")
            if item["repaired"]:
                print(f"   recovered replicas: {', '.join(item['repaired'])}")

    def _cmd_status(self, args):
        status = self.client.status()
        print(f"Active Sessions: {status['active_sessions']} / {status['max_clients']}")
        print("Storage Servers:")
        for server in sorted(status["servers"]):
            print(f"  {server}: {status['servers'][server]}")
        print("File Distribution:")
        for server in sorted(status["distribution"]):
            print(f"  {server}: {status['distribution'][server]} replica(s)")
        print(f"Total files: {status['file_count']}")

    def _cmd_config(self, args):
        config = self.client.config()
        print("System configuration:")
        print(f"  Storage server count: {config['storage_server_count']}")
        print(f"  Maximum clients: {config['max_clients']}")
        print(f"  Cache capacity limit: {config['cache_capacity']} files")
        print(f"  Operation timeout: {config['operation_timeout']} seconds")

    def _cmd_init(self, args):
        ensure_directories()
        ensure_default_configs()
        print("System initialized.")

    def _cmd_cleanup(self, args):
        self.client.cleanup()
        print("System cleanup completed.")


def main(stream=None):
    ensure_directories()
    ensure_default_configs()
    proxy = Proxy()
    client = Client(proxy)
    Shell(proxy, client).run(stream or sys.stdin)
    return 0
