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
  login <username> <password>        Log in to the system
  logout                             Log out
  create <filename> <permission>     Create a file (full, writable, readonly, private)
  read <filename>                    Read a file
  write <filename> "<content>"       Write content to a file
  delete <filename>                  Delete a file
  search <keyword>                   Search files (local cache and storage servers)
  ls [username]                      List files of a user with replica status
  clear-cache                        Clear the local cache
  integrity                          Check replica integrity of all files
  status                             Show active sessions, servers and distribution
  config                             Show core configuration
  init                               Initialize directory structure
  cleanup                            Delete user data (keeps config/)
  help                               Show this help
  exit                               Exit the system"""


class Shell:
    def __init__(self):
        self.proxy = Proxy()
        self.client = Client(self.proxy)

    def _require_login(self):
        if self.client.session_id is None:
            raise FSError("Please login first.")

    def handle(self, line):
        """Process one command line. Returns False when the shell should stop."""
        try:
            tokens = shlex.split(line)
        except ValueError:
            print("Error: unmatched quotes in command.")
            return True
        if not tokens:
            return True
        command, args = tokens[0].lower(), tokens[1:]
        try:
            return self._dispatch(command, args)
        except FSError as exc:
            print(str(exc))
        except Exception as exc:  # keep the shell alive on unexpected errors
            print(f"Error: {exc}")
        return True

    def _dispatch(self, command, args):
        if command == "login":
            self._login(args)
        elif command == "logout":
            self._logout()
        elif command == "create":
            self._create(args)
        elif command == "read":
            self._read(args)
        elif command == "write":
            self._write(args)
        elif command == "delete":
            self._delete(args)
        elif command == "search":
            self._search(args)
        elif command == "ls":
            self._ls(args)
        elif command == "clear-cache":
            print(self.client.clear_cache())
        elif command == "integrity":
            self._integrity()
        elif command == "status":
            self._status()
        elif command == "config":
            self._config()
        elif command == "init":
            print(self.proxy.init_system())
        elif command == "cleanup":
            print(self.proxy.cleanup_system())
            self.client.clear_cache()
        elif command == "help":
            print(HELP_TEXT)
        elif command in ("exit", "quit"):
            return False
        else:
            print(f"Unknown command: {command}. Type 'help' for commands.")
        return True

    def _login(self, args):
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return
        if self.client.session_id is not None:
            raise FSError(f"Already logged in as {self.client.username}. Logout first.")
        self.client.login(args[0], args[1])
        print("Login successful.")

    def _logout(self):
        if self.client.session_id is None:
            print("Not logged in.")
            return
        self.client.logout()
        print("Logged out.")

    def _create(self, args):
        if len(args) != 2:
            print("Usage: create <filename> <permission>")
            return
        self._require_login()
        print(self.client.create_file(args[0], args[1]))

    def _read(self, args):
        if len(args) != 1:
            print("Usage: read <filename>")
            return
        self._require_login()
        name = args[0]
        content = self.client.read_file(name)
        print(f"--- Content of {name} ---")
        print(content)

    def _write(self, args):
        if len(args) < 2:
            print('Usage: write <filename> "<content>"')
            return
        self._require_login()
        content = " ".join(args[1:])
        print(self.client.write_file(args[0], content))

    def _delete(self, args):
        if len(args) != 1:
            print("Usage: delete <filename>")
            return
        self._require_login()
        print(self.client.delete_file(args[0]))

    def _search(self, args):
        if len(args) != 1:
            print("Usage: search <keyword>")
            return
        self._require_login()
        remote, local = self.client.search(args[0])
        if not remote and not local:
            print("No matching files found.")
            return
        for item in remote:
            access = "accessible" if item["accessible"] else "no read access"
            print(
                f"  {item['owner']}/{item['name']}  permission={item['permission']}  "
                f"replicas={','.join(item['servers'])}  ({access})"
            )
        for name in local:
            print(f"  [cache] {name}")

    def _ls(self, args):
        if len(args) > 1:
            print("Usage: ls [username]")
            return
        self._require_login()
        target = args[0] if args else None
        files = self.proxy.list_files(self.client.session_id, target)
        owner = target or self.client.username
        if not files:
            print(f"No files found for {owner}.")
            return
        print(f"Files of {owner}:")
        for item in files:
            print(
                f"  {item['name']}  permission={item['permission']}  "
                f"replicas={len(item['replicas'])} ({', '.join(item['replicas'])})"
            )

    def _integrity(self):
        self._require_login()
        results = self.proxy.integrity_check(self.client.session_id)
        if not results:
            print("No files to check.")
            return
        for result in results:
            exists = "yes" if result["exists"] else "no"
            consistent = "yes" if result["consistent"] else "no"
            print(f"{result['file']}: exists={exists} consistent={consistent}")
            for server, state in sorted(result["replicas"].items()):
                print(f"    {server}: {state}")
        print(f"Integrity check completed: {len(results)} file(s).")

    def _status(self):
        status = self.proxy.status()
        print(f"Active Sessions: {status['active_sessions']} / {status['max_clients']}")
        print("Storage Servers:")
        for server, state in sorted(status["servers"].items()):
            print(f"  {server}: {state}")
        print("File Distribution:")
        for server, count in sorted(status["distribution"].items()):
            print(f"  {server}: {count} file(s)")
        print(f"Total files: {status['total_files']}")

    def _config(self):
        cfg = self.proxy.get_config()
        print(f"Storage servers: {cfg['storage_servers']}")
        print(f"Maximum clients: {cfg['max_clients']}")
        print(f"Cache capacity limit: {cfg['cache_size']} files")
        print(f"Operation timeout threshold: {cfg['operation_timeout']:g} seconds")

    def shutdown(self):
        try:
            if self.client.session_id is not None:
                self.client.logout()
        finally:
            self.client.close()


def main():
    shell = Shell()
    interactive = sys.stdin.isatty()
    print("Distributed file system ready. Type 'help' for commands.")
    try:
        while True:
            if interactive:
                sys.stdout.write("> ")
                sys.stdout.flush()
            line = sys.stdin.readline()
            if not line:
                break
            line = line.strip()
            if not line:
                continue
            if not shell.handle(line):
                break
    except KeyboardInterrupt:
        print()
    finally:
        shell.shutdown()


if __name__ == "__main__":
    main()
