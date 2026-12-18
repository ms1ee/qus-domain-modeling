"""Command-line interface reading commands from stdin."""

import shlex
import sys

from distributed_fs.access_control import DEFAULT_PERMISSION
from distributed_fs.client import Client
from distributed_fs.proxy import FileSystemError, Proxy

HELP_TEXT = """Commands:
  login <username> <password>        Log in to the system
  logout                             Log out and clean up local resources
  create <filename> <permission>     Create a file (writable, readonly, private)
  read <filename>                    Read a file (cache first)
  write <filename> "<content>"       Write text content to a file
  delete <filename>                  Delete a file
  search <keyword>                   Search local cache and storage servers
  ls [username]                      List files of a user and their distribution
  clear-cache                        Clear the local cache
  integrity                          Check replica existence and content integrity
  status                             Show active sessions, servers and file distribution
  config                             Show system configuration
  init                               Initialize the system directory structure
  cleanup                            Delete user data (keeps config/)
  help                               Show this help
  exit                               Exit the program"""


class CommandShell:
    """Dispatches command lines to proxy and client operations."""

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

    def _require_session(self):
        if not self.client.session_id:
            raise FileSystemError("Please login first.")
        return self.client.session_id

    # ------------------------------------------------------------ dispatch

    def run(self, lines):
        try:
            for raw in lines:
                line = raw.strip()
                if not line:
                    continue
                try:
                    tokens = shlex.split(line)
                except ValueError:
                    print("Error: invalid quoting in command.")
                    continue
                if not tokens:
                    continue
                command, args = tokens[0].lower(), tokens[1:]
                if command == "exit":
                    break
                handler = self.commands.get(command)
                if handler is None:
                    print(f"Unknown command: {command}. Type 'help' for a list of commands.")
                    continue
                try:
                    handler(args)
                except FileSystemError as exc:
                    print(str(exc))
                except Exception as exc:  # keep the shell alive on unexpected errors
                    print(f"Error: {exc}")
                sys.stdout.flush()
        except KeyboardInterrupt:
            pass
        finally:
            self.shutdown()

    def shutdown(self):
        if self.client.session_id:
            self.proxy.logout(self.client.session_id)
            self.client.cleanup_resources()

    # ------------------------------------------------------------ commands

    def cmd_login(self, args):
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return
        if self.client.session_id:
            print(f"Already logged in as {self.client.username}. Please logout first.")
            return
        username, password = args
        session_id, message = self.proxy.login(username, password)
        if session_id is None:
            print(message)
            return
        self.client.set_session(session_id, username)
        print(message)

    def cmd_logout(self, args):
        if not self.client.session_id:
            print("Not logged in.")
            return
        self.proxy.logout(self.client.session_id)
        self.client.cleanup_resources()
        print("Logged out.")

    def cmd_create(self, args):
        if not args or len(args) > 2:
            print("Usage: create <filename> <permission>")
            return
        permission = args[1] if len(args) == 2 else DEFAULT_PERMISSION
        self._require_session()
        print(self.client.create_file(args[0], permission))

    def cmd_read(self, args):
        if len(args) != 1:
            print("Usage: read <filename>")
            return
        self._require_session()
        content = self.client.read_file(args[0])
        print(f"--- Content of {args[0]} ---")
        print(content)

    def cmd_write(self, args):
        if len(args) < 2:
            print('Usage: write <filename> "<content>"')
            return
        self._require_session()
        content = " ".join(args[1:])
        print(self.client.write_file(args[0], content))

    def cmd_delete(self, args):
        if len(args) != 1:
            print("Usage: delete <filename>")
            return
        self._require_session()
        print(self.client.delete_file(args[0]))

    def cmd_search(self, args):
        if not args:
            print("Usage: search <keyword>")
            return
        session_id = self._require_session()
        keyword = " ".join(args)
        server_results = self.proxy.search_files(session_id, keyword)
        cache_hits = self.client.search_cache(keyword)
        if not server_results and not cache_hits:
            print("No matching files found.")
            return
        print(f"Search results for '{keyword}':")
        for name in cache_hits:
            print(f"  {name}  [local cache]")
        for result in server_results:
            locations = ", ".join(result["locations"]) or "none"
            print(f"  {result['file_name']}  owner={result['owner']}  locations={locations}")

    def cmd_ls(self, args):
        session_id = self._require_session()
        if len(args) > 1:
            print("Usage: ls [username]")
            return
        target = args[0] if args else self.client.username
        results = self.proxy.list_files(session_id, target)
        if not results:
            print(f"No files found for {target}.")
            return
        print(f"Files of {target}:")
        for result in results:
            distribution = ", ".join(f"{s}={st}" for s, st in result["distribution"].items())
            print(f"  {result['file_name']}  owner={result['owner']}  "
                  f"permission={result['permission']}  size={result['size']}  "
                  f"replicas: {distribution}")

    def cmd_clear_cache(self, args):
        print(self.client.clear_cache())

    def cmd_integrity(self, args):
        results = self.proxy.integrity_check()
        if not results:
            print("No files to check.")
            return
        for result in results:
            status = "CONSISTENT" if result["consistent"] else "INCONSISTENT"
            print(f"{result['file_name']} (owner={result['owner']}): {status}")
            for server, state in result["replicas"].items():
                print(f"    {server}: {state}")
            if result["recovered"]:
                print(f"    recovered on: {', '.join(result['recovered'])}")

    def cmd_status(self, args):
        status = self.proxy.system_status()
        print(f"Active Sessions: {status['active_sessions']} / {status['max_clients']}")
        if status["active_users"]:
            print(f"Logged in users: {', '.join(status['active_users'])}")
        print("Storage servers:")
        for server, state in status["servers"].items():
            print(f"  {server}: {state}")
        print("File distribution:")
        for server, count in status["distribution"].items():
            print(f"  {server}: {count} replica(s)")
        print(f"Total files: {status['file_count']}")

    def cmd_config(self, args):
        config = self.proxy.get_config()
        print("System configuration:")
        print(f"  Storage server count: {config['storage_server_count']}")
        print(f"  Maximum client count: {config['max_clients']}")
        print(f"  Cache capacity limit: {config['cache_capacity']} files")
        print(f"  Operation timeout threshold: {config['operation_timeout']} seconds")

    def cmd_init(self, args):
        print(self.proxy.init_system())

    def cmd_cleanup(self, args):
        print(self.proxy.cleanup_system())
        self.client.clear_cache()

    def cmd_help(self, args):
        print(HELP_TEXT)


def main(stdin=None):
    """Run the interactive command loop. Returns the process exit code."""
    shell = CommandShell()
    shell.run(stdin or sys.stdin)
    return 0
