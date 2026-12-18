"""Command-line shell reading commands line by line from stdin."""

import shlex
import sys

from .client import Client
from .errors import FSError
from .op_queue import complete, enqueue
from .proxy import Proxy

HELP_TEXT = """Available commands:
  login <username> <password>          Log in to the system
  logout                               Log out of the current session
  create <filename> <permission>       Create a file (full|writable|readonly|private)
  read <filename>                      Read a file
  write <filename> "<content>"         Write content to a file
  delete <filename>                    Delete a file
  search <keyword>                     Search local cache and storage servers
  ls [username]                        List files of a user and their distribution
  clear-cache                          Clear the local cache
  integrity                            Check data integrity of all files
  status                               Show system status
  config                               Show system configuration
  init                                 Initialize system directories
  cleanup                              Delete all user data (keeps config/)
  help                                 Show this help
  exit                                 Exit the system"""


class Shell:
    def __init__(self, proxy=None):
        self.proxy = proxy or Proxy()
        self.client = Client(self.proxy)
        self.commands = {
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
        }

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------
    def run(self, stream):
        interactive = False
        try:
            interactive = stream.isatty()
        except (AttributeError, ValueError):
            pass
        while True:
            if interactive:
                print("> ", end="", flush=True)
            raw = stream.readline()
            if raw == "":
                break
            line = raw.strip()
            if not line:
                continue
            if not self.execute(line):
                break
        self.shutdown()
        sys.stdout.flush()
        return 0

    def execute(self, line):
        """Execute one command line. Returns False when the shell should exit."""
        try:
            tokens = shlex.split(line)
        except ValueError as exc:
            print(f"Invalid command syntax: {exc}")
            return True
        if not tokens:
            return True
        command, args = tokens[0].lower(), tokens[1:]
        if command in ("exit", "quit"):
            self.shutdown()
            return False
        handler = self.commands.get(command)
        if handler is None:
            print(f"Unknown command: {command}. Type 'help' for a list of commands.")
            return True

        target = args[0] if args else None
        queue_path, queue_record = enqueue(
            command, target=target, user=self.client.username, args=args
        )
        status = "done"
        try:
            handler(args)
        except FSError as exc:
            print(exc)
            status = "failed"
        except Exception as exc:
            print(f"Error: {exc}")
            status = "failed"
        complete(queue_path, queue_record, status)
        sys.stdout.flush()
        return True

    def shutdown(self):
        if self.client.session_id:
            try:
                self.proxy.logout(self.client.session_id)
            except FSError:
                pass
            self.client.detach()

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _require_login(self):
        if not self.client.session_id:
            raise FSError("Please login first.")
        return self.client.session_id

    @staticmethod
    def _usage(text):
        print(f"Usage: {text}")

    # ------------------------------------------------------------------
    # Command handlers
    # ------------------------------------------------------------------
    def cmd_login(self, args):
        if len(args) != 2:
            return self._usage("login <username> <password>")
        if self.client.session_id:
            print(f"Already logged in as {self.client.username}. Please logout first.")
            return
        username, password = args
        session_id = self.proxy.login(username, password)
        self.client.attach(session_id, username)
        print(f"Login successful. Welcome, {username}!")

    def cmd_logout(self, args):
        session_id = self._require_login()
        self.proxy.logout(session_id)
        self.client.detach()
        print("Logged out.")

    def cmd_create(self, args):
        if len(args) != 2:
            return self._usage("create <filename> <permission>")
        self.client.create_file(args[0], args[1])
        print("File created successfully.")

    def cmd_read(self, args):
        if len(args) != 1:
            return self._usage("read <filename>")
        content = self.client.read_file(args[0])
        if content.endswith("\n"):
            print(content, end="")
        else:
            print(content)

    def cmd_write(self, args):
        if not args:
            return self._usage('write <filename> "<content>"')
        content = " ".join(args[1:])
        self.client.write_file(args[0], content)
        print("File written successfully.")

    def cmd_delete(self, args):
        if len(args) != 1:
            return self._usage("delete <filename>")
        self.client.delete_file(args[0])
        print("File deleted successfully.")

    def cmd_search(self, args):
        if len(args) != 1:
            return self._usage("search <keyword>")
        session_id = self._require_login()
        cached = self.client.search_cache(args[0])
        remote = self.proxy.search(session_id, args[0])
        if cached:
            print("Local cache:")
            for name in cached:
                print(f"  {name}")
        if remote:
            print("Storage servers:")
            for item in remote:
                locations = ", ".join(item["locations"])
                print(f"  {item['identifier']} (name={item['name']}, owner={item['owner']}) -> {locations}")
        if not cached and not remote:
            print("No files found.")

    def cmd_ls(self, args):
        if len(args) > 1:
            return self._usage("ls [username]")
        session_id = self._require_login()
        owner = args[0] if args else self.client.username
        files = self.proxy.list_files(session_id, owner)
        if not files:
            print(f"No files found for user '{owner}'.")
            return
        for item in files:
            replicas = " ".join(f"{s}={st}" for s, st in item["replicas"].items())
            print(
                f"{item['name']:<20} owner={item['owner']:<10} "
                f"permission={item['permission']:<9} size={item['size']:<8} {replicas}"
            )

    def cmd_clear_cache(self, args):
        self.client.clear_cache()
        print("Cache cleared.")

    def cmd_integrity(self, args):
        results = self.proxy.integrity_check()
        if not results:
            print("No files to check.")
            return
        consistent = 0
        for item in results:
            if item.get("error"):
                print(f"{item['identifier']}: ERROR - {item['error']}")
                continue
            if item["consistent"]:
                consistent += 1
            state = "CONSISTENT" if item["consistent"] else "INCONSISTENT"
            replicas = " ".join(f"{s}={st}" for s, st in item["replicas"].items())
            extra = f" (recovered: {', '.join(item['repaired'])})" if item["repaired"] else ""
            print(f"{item['identifier']}: {state} [{replicas}]{extra}")
        print(f"Integrity check finished: {consistent}/{len(results)} files consistent.")

    def cmd_status(self, args):
        status = self.proxy.status()
        print(f"Active clients: {len(status['active_clients'])}/{status['max_clients']}")
        for client in status["active_clients"]:
            print(
                f"  session={client['session_id'][:8]} user={client['username']} pid={client['pid']}"
            )
        print("Storage servers:")
        for server, online in status["servers"].items():
            print(f"  {server}: {'ONLINE' if online else 'OFFLINE'}")
        print("File distribution:")
        if not status["files"]:
            print("  (no files)")
        for item in status["files"]:
            replicas = " ".join(f"{s}={st}" for s, st in item["replicas"].items())
            print(f"  {item['identifier']} owner={item['owner']}: {replicas}")

    def cmd_config(self, args):
        config = self.proxy.config()
        print(f"Storage servers: {len(config['servers'])} ({', '.join(config['servers'])})")
        print(f"Maximum clients: {config['max_clients']}")
        print(f"Cache capacity limit: {config['cache_size']} files")
        print(f"Operation timeout: {config['operation_timeout']} seconds")
        print(f"Maximum file size: {config['max_file_size']} bytes")

    def cmd_init(self, args):
        self.proxy.init_system()
        print("System initialized.")

    def cmd_cleanup(self, args):
        self.proxy.cleanup_system()
        self.client.clear_cache()
        print("System cleaned up.")

    def cmd_help(self, args):
        print(HELP_TEXT)


def main():
    shell = Shell()
    return shell.run(sys.stdin)
