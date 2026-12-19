"""Command-line entry point: python src/distributed_fs/main.py

Commands are read line by line from stdin until 'exit' or end of input.
"""
import os
import shlex
import sys

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs.client import Client  # noqa: E402
from distributed_fs.errors import DFSError  # noqa: E402
from distributed_fs.proxy import Proxy  # noqa: E402

HELP_TEXT = """Commands:
  init                                   Initialize system directories
  cleanup                                Delete all user data (config is kept)
  config                                 Show system configuration
  status                                 Show clients, storage servers and file distribution
  login <username> <password>            Log in
  logout                                 Log out
  create <filename> <permission>         Create a file (full|writable|readonly|private)
  read <filename>                        Read a file
  write <filename> "<content>"           Write a file
  delete <filename>                      Delete a file
  search <keyword>                       Search cache and storage servers
  ls [username]                          List files and their distribution
  clear-cache                            Clear the local cache
  integrity                              Check and repair replica integrity
  help                                   Show this help
  exit                                   Exit the system"""


class Shell:
    def __init__(self):
        self.proxy = Proxy()
        self.client = Client(self.proxy)
        self.handlers = {
            "help": self.cmd_help,
            "init": self.cmd_init,
            "cleanup": self.cmd_cleanup,
            "config": self.cmd_config,
            "status": self.cmd_status,
            "login": self.cmd_login,
            "logout": self.cmd_logout,
            "create": self.cmd_create,
            "read": self.cmd_read,
            "write": self.cmd_write,
            "delete": self.cmd_delete,
            "search": self.cmd_search,
            "ls": self.cmd_ls,
            "clear-cache": self.cmd_clear_cache,
            "clear_cache": self.cmd_clear_cache,
            "integrity": self.cmd_integrity,
        }

    # ------------------------------------------------------------ utilities

    def _require_login(self):
        if self.client.session_id is None:
            raise DFSError("Please login first.")

    def _end_session(self):
        if self.client.session_id is not None:
            self.proxy.logout(self.client.session_id)
            self.client.clear_cache()
            self.client.session_id = None
            self.client.username = None

    def shutdown(self):
        self._end_session()

    # ------------------------------------------------------------ dispatch

    def dispatch(self, line):
        """Execute one command line. Returns False when the shell should exit."""
        try:
            tokens = shlex.split(line)
        except ValueError as exc:
            print(f"Error: invalid command syntax ({exc}).")
            return True
        if not tokens:
            return True
        command, args = tokens[0].lower(), tokens[1:]
        if command == "exit":
            return False
        handler = self.handlers.get(command)
        if handler is None:
            print(f"Unknown command: {command}. Type 'help' for the command list.")
            return True
        try:
            handler(args)
        except DFSError as exc:
            print(exc)
        except OSError as exc:
            print(f"Error: {exc}")
        return True

    def run(self):
        interactive = sys.stdin.isatty()
        try:
            while True:
                if interactive:
                    print("dfs> ", end="", flush=True)
                line = sys.stdin.readline()
                if line == "":
                    break
                line = line.strip()
                if not line:
                    continue
                if not self.dispatch(line):
                    break
        finally:
            self.shutdown()

    # ------------------------------------------------------------ commands

    def cmd_help(self, args):
        print(HELP_TEXT)

    def cmd_init(self, args):
        print(self.proxy.initialize())

    def cmd_cleanup(self, args):
        self._end_session()
        print(self.proxy.cleanup())

    def cmd_config(self, args):
        info = self.proxy.config_info()
        print(f"Storage server count: {info['storage_server_count']}")
        print(f"Maximum clients: {info['max_clients']}")
        print(f"Cache capacity limit: {info['cache_size']} files")
        print(f"Operation timeout: {info['operation_timeout']} seconds")
        print(f"Replica count: {info['replica_count']}")
        print(f"Maximum file size: {info['max_file_size']} bytes")

    def cmd_status(self, args):
        info = self.proxy.status()
        print(f"Active clients: {len(info['active_clients'])}/{info['max_clients']}")
        for client in info["active_clients"]:
            print(f"  {client['client_id']} user={client['username']} since={client['login_time']}")
        print("Storage servers:")
        for server, state in info["storage_servers"].items():
            print(f"  {server}: {state}")
        print("File distribution:")
        if not info["files"]:
            print("  (no files)")
        for entry in info["files"]:
            replicas = ", ".join(entry["replicas"]) or "none"
            print(f"  {entry['identifier']} -> {replicas}")

    def cmd_login(self, args):
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return
        if self.client.session_id is not None:
            print(f"Already logged in as {self.client.username}. Logout first.")
            return
        session_id = self.proxy.login(args[0], args[1])
        self.client.session_id = session_id
        self.client.username = args[0]
        print(f"Login successful. Welcome, {args[0]}.")

    def cmd_logout(self, args):
        if self.client.session_id is None:
            print("Not logged in.")
            return
        self._end_session()
        print("Logged out.")

    def cmd_create(self, args):
        if len(args) != 2:
            print("Usage: create <filename> <permission>")
            return
        self._require_login()
        self.proxy.create_file(self.client.session_id, args[0], args[1])
        print("File created successfully.")

    def cmd_read(self, args):
        if len(args) != 1:
            print("Usage: read <filename>")
            return
        self._require_login()
        name = args[0]
        if self.client.is_cached(name):
            # Permission is verified before serving from the local cache.
            self.proxy.check_access(self.client.session_id, name, "read")
        content = self.client.read_file(name)
        print(content)

    def cmd_write(self, args):
        if len(args) < 2:
            print('Usage: write <filename> "<content>"')
            return
        self._require_login()
        name = args[0]
        content = " ".join(args[1:])
        self.proxy.write_file(self.client.session_id, name, content)
        self.client.update_cache(name, content)
        print("File written successfully.")

    def cmd_delete(self, args):
        if len(args) != 1:
            print("Usage: delete <filename>")
            return
        self._require_login()
        self.proxy.delete_file(self.client.session_id, args[0])
        self.client.drop_cached(args[0])
        print("File deleted successfully.")

    def cmd_search(self, args):
        if len(args) != 1:
            print("Usage: search <keyword>")
            return
        self._require_login()
        results = self.proxy.search(self.client.session_id, args[0])
        if not results:
            print("No files found.")
            return
        for entry in results:
            locations = ",".join(entry["locations"]) or "-"
            cached = "yes" if entry["cached"] else "no"
            owner = entry["owner"] or "-"
            permission = entry["permission"] or "-"
            print(f"{entry['name']} owner={owner} permission={permission} "
                  f"locations={locations} cached={cached}")

    def cmd_ls(self, args):
        if len(args) > 1:
            print("Usage: ls [username]")
            return
        self._require_login()
        target = args[0] if args else None
        rows = self.proxy.list_files(self.client.session_id, target)
        if not rows:
            print("No files found.")
            return
        for row in rows:
            dist = ", ".join(f"{s}={st}" for s, st in sorted(row["distribution"].items()))
            print(f"{row['name']} | owner={row['owner']} | permission={row['permission']} | "
                  f"size={row['size']} | {dist}")

    def cmd_clear_cache(self, args):
        self.client.clear_cache()
        print("Cache cleared.")

    def cmd_integrity(self, args):
        results = self.proxy.integrity_check()
        if not results:
            print("No files to check.")
            return
        for entry in results:
            replicas = " ".join(f"{s}={st}" for s, st in sorted(entry["replicas"].items()))
            print(f"{entry['name']} (owner={entry['owner']}): {entry['status']} [{replicas}]")
        consistent = sum(1 for e in results if e["status"] in ("CONSISTENT", "RECOVERED"))
        print(f"Integrity summary: {consistent}/{len(results)} files consistent.")


def main():
    shell = Shell()
    shell.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
