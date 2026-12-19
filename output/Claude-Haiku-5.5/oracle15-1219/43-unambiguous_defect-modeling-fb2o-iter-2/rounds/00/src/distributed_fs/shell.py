"""Command shell: reads commands line by line and drives one client process."""

import shlex
import sys

from distributed_fs.client import Client
from distributed_fs.errors import FSError
from distributed_fs.proxy import Proxy

HELP_TEXT = """Available commands:
  login <username> <password>        Log in as a user
  logout                             Log out the current user
  create <filename> <permission>     Create a file (full, writable, readonly, private)
  read <filename>                    Read a file
  write <filename> "<content>"       Write text content to a file
  delete <filename>                  Delete a file
  search <keyword>                   Search local cache and storage servers
  ls [username]                      List files and their distribution status
  clear-cache                        Clear the local cache
  integrity                          Check data integrity of all files
  status                             Show active clients, storage servers and files
  config                             Show system configuration
  init                               Initialize system directories
  cleanup                            Delete all user data (configuration is kept)
  help                               Show this help
  exit                               Log out (if needed) and exit"""


class Shell:
    def __init__(self, proxy, output=None):
        self.proxy = proxy
        self.client = None
        self.output = output or sys.stdout
        self.commands = {
            "help": self.cmd_help,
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
            "exit": self.cmd_exit,
        }

    def say(self, text=""):
        print(text, file=self.output)
        self.output.flush()

    def _require_client(self):
        if self.client is None or not self.client.session_id:
            raise FSError("Not logged in. Please login first.")
        return self.client

    def execute(self, line):
        """Execute one command line. Returns False when the program should exit."""
        try:
            tokens = shlex.split(line)
        except ValueError:
            self.say("Invalid command syntax: unbalanced quotes.")
            return True
        if not tokens:
            return True
        name = tokens[0].lower()
        handler = self.commands.get(name)
        if handler is None:
            self.say(f"Unknown command: {name}. Type 'help' for a list of commands.")
            return True
        try:
            result = handler(tokens[1:])
        except FSError as err:
            self.say(err.message)
            return True
        except Exception as err:  # keep the shell alive on unexpected errors
            self.say(f"Error: {err}")
            return True
        return result is not False

    def shutdown(self):
        """Log out the current user, if any, and release client resources."""
        if self.client is None:
            return
        client = self.client
        try:
            self.proxy.logout(client.session_id, client.client_id)
        except FSError:
            pass
        finally:
            client.close()
            self.client = None

    # ------------------------------------------------------------------ commands

    def cmd_help(self, args):
        self.say(HELP_TEXT)

    def cmd_login(self, args):
        if len(args) != 2:
            raise FSError("Usage: login <username> <password>")
        if self.client is not None:
            raise FSError(f"Already logged in as {self.client.username}. Please logout first.")
        username, password = args
        client = Client(self.proxy)
        try:
            session_id = self.proxy.login(username, password, client.client_id)
        except FSError:
            client.close()
            raise
        client.attach(session_id, username)
        self.client = client
        self.say(f"Login successful. Welcome, {username}!")

    def cmd_logout(self, args):
        client = self._require_client()
        try:
            self.proxy.logout(client.session_id, client.client_id)
        finally:
            client.close()
            self.client = None
        self.say("Logged out successfully.")

    def cmd_create(self, args):
        if len(args) != 2:
            raise FSError("Usage: create <filename> <permission>")
        client = self._require_client()
        client.create_file(args[0], args[1])
        self.say("File created successfully.")

    def cmd_read(self, args):
        if len(args) != 1:
            raise FSError("Usage: read <filename>")
        client = self._require_client()
        self.say(client.read_file(args[0]))

    def cmd_write(self, args):
        if len(args) < 2:
            raise FSError('Usage: write <filename> "<content>"')
        client = self._require_client()
        client.write_file(args[0], " ".join(args[1:]))
        self.say("File written successfully.")

    def cmd_delete(self, args):
        if len(args) != 1:
            raise FSError("Usage: delete <filename>")
        client = self._require_client()
        client.delete_file(args[0])
        self.say("File deleted successfully.")

    def cmd_search(self, args):
        if not args:
            raise FSError("Usage: search <keyword>")
        client = self._require_client()
        result = client.search(" ".join(args))
        self.say("Local cache matches:")
        if result["cache"]:
            for name in result["cache"]:
                self.say(f"  {name}")
        else:
            self.say("  (none)")
        self.say("Storage server matches:")
        if result["servers"]:
            for item in result["servers"]:
                locations = ", ".join(item["locations"]) or "-"
                self.say(f"  {item['file_name']} owner={item['owner']} locations={locations}")
        else:
            self.say("  (none)")

    def cmd_ls(self, args):
        if len(args) > 1:
            raise FSError("Usage: ls [username]")
        client = self._require_client()
        files = client.list_files(args[0] if args else None)
        if not files:
            self.say("No files found.")
            return
        self.say(f"{'FILE':<20} {'OWNER':<10} {'PERMISSION':<11} {'SIZE':>8}  REPLICAS")
        for item in files:
            replicas = ", ".join(f"{server}={state}" for server, state in sorted(item["replicas"].items()))
            self.say(
                f"{item['file_name']:<20} {item['owner']:<10} {item['permission']:<11} "
                f"{item['size']:>8}  {replicas}"
            )

    def cmd_clear_cache(self, args):
        if self.client is not None:
            self.client.clear_cache()
        self.say("Cache cleared.")

    def cmd_integrity(self, args):
        client = self._require_client()
        results = self.proxy.integrity_check(client.session_id)
        if not results:
            self.say("No files to check.")
            return
        for item in results:
            replicas = ", ".join(f"{server}={state}" for server, state in sorted(item["replicas"].items()))
            line = f"{item['file_name']} (owner={item['owner']}): {item['status']} | {replicas}"
            if item["repaired"]:
                line += f" | repaired: {', '.join(item['repaired'])}"
            self.say(line)
        self.say(f"Integrity check completed: {len(results)} file(s) checked.")

    def cmd_status(self, args):
        client = self._require_client()
        info = self.proxy.status(client.session_id)
        self.say(f"Active clients ({len(info['active_clients'])}):")
        if info["active_clients"]:
            for item in info["active_clients"]:
                self.say(f"  {item['client_id']} user={item['username']} pid={item['pid']}")
        else:
            self.say("  (none)")
        self.say("Storage servers:")
        for server, state in sorted(info["storage_servers"].items()):
            self.say(f"  {server}: {state}")
        self.say("File distribution:")
        if info["files"]:
            for item in info["files"]:
                locations = ", ".join(item["locations"]) or "-"
                self.say(f"  {item['file_name']} (owner={item['owner']}): {locations}")
        else:
            self.say("  (no files)")

    def cmd_config(self, args):
        config = self.proxy.system_config
        servers = config["storage_servers"]
        self.say(f"Storage servers: {len(servers)} ({', '.join(servers)})")
        self.say(f"Maximum clients: {config['max_clients']}")
        self.say(f"Cache capacity limit: {config['cache_size']} files")
        self.say(f"Operation timeout: {config['operation_timeout']} seconds")
        self.say(f"Maximum file size: {config['max_file_size'] // 1024}KB")

    def cmd_init(self, args):
        self.proxy.init_system()
        self.say("System initialized.")

    def cmd_cleanup(self, args):
        self.proxy.cleanup_system()
        self.say("System cleaned up. User data was deleted; configuration was preserved.")

    def cmd_exit(self, args):
        self.shutdown()
        self.say("Goodbye.")
        return False


def run(stdin=None, output=None):
    """Read commands from stdin until exit or end of input."""
    stdin = stdin or sys.stdin
    proxy = Proxy()
    shell = Shell(proxy, output)
    interactive = hasattr(stdin, "isatty") and stdin.isatty()
    try:
        while True:
            if interactive:
                print("> ", end="", flush=True, file=shell.output)
            line = stdin.readline()
            if line == "":
                break
            line = line.strip()
            if not line:
                continue
            if shell.execute(line) is False:
                break
    except KeyboardInterrupt:
        pass
    finally:
        shell.shutdown()
    return 0
