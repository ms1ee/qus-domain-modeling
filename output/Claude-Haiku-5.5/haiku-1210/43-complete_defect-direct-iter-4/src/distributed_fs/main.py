"""Command-line entry point.

Run as a script from the task root:  python src/distributed_fs/main.py
Commands are read line by line from stdin until 'exit' or end of input.
"""
import os
import shlex
import sys

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs.client import Client  # noqa: E402
from distributed_fs.errors import FSError  # noqa: E402
from distributed_fs.proxy import PERMISSION_LEVELS, Proxy  # noqa: E402

HELP_TEXT = """Commands:
  login <username> <password>        Log in to the system
  logout                             Log out
  create <filename> <permission>     Create a file (full|writable|readonly|private)
  read <filename>                    Read a file
  write <filename> "<content>"       Write text content to a file (use \\n for newlines)
  delete <filename>                  Delete a file
  search <keyword>                   Search local cache and storage servers
  ls [username]                      List files and their distribution
  clear-cache                        Clear the local cache
  integrity                          Check and repair replica integrity
  status                             Show clients, storage servers and file distribution
  config                             Show system configuration
  init                               Initialize directory structure
  cleanup                            Delete user data (config is preserved)
  help                               Show this help
  exit                               Exit the system"""


def _usage(text):
    raise FSError(f"Usage: {text}")


class Shell:
    """Interprets commands for one client process."""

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

    # ------------------------------------------------------------------
    def _session(self):
        if self.client.session_id is None:
            raise FSError("Not logged in. Please use the login command first.")
        return self.client.session_id

    def _reset_session(self):
        self.client.session_id = None
        self.client.username = None

    def _logout_quietly(self):
        if self.client.session_id is not None:
            try:
                self.proxy.logout(self.client.session_id)
            except FSError:
                pass
            self._reset_session()

    def execute(self, line):
        """Run one command line. Returns False when the shell should stop."""
        try:
            tokens = shlex.split(line)
        except ValueError:
            print("Invalid command syntax: unmatched quote.")
            return True
        if not tokens:
            return True
        command, args = tokens[0].lower(), tokens[1:]
        handler = self.handlers.get(command)
        if handler is None:
            print(f"Unknown command: {command}. Type 'help' for usage.")
            return True
        try:
            result = handler(args)
        except FSError as exc:
            print(exc.message)
            return True
        except OSError as exc:
            print(f"Operation failed: {exc}")
            return True
        return result is not False

    # ------------------------------------------------------------------
    def cmd_login(self, args):
        if len(args) != 2:
            _usage("login <username> <password>")
        if self.client.session_id is not None:
            raise FSError("Already logged in. Please logout first.")
        session_id = self.proxy.login(args[0], args[1])
        self.client.session_id = session_id
        self.client.username = args[0]
        print(f"Login successful. Welcome, {args[0]}.")

    def cmd_logout(self, args):
        session_id = self._session()
        self.proxy.logout(session_id)
        self._reset_session()
        print("Logged out successfully.")

    def cmd_create(self, args):
        session_id = self._session()
        if len(args) != 2:
            _usage("create <filename> <permission>")
        permission = args[1].lower()
        if permission not in PERMISSION_LEVELS:
            raise FSError("Invalid permission. Choose one of: "
                          "full, writable, readonly, private.")
        self.proxy.create_file(session_id, args[0], permission)
        print("File created successfully.")

    def cmd_read(self, args):
        session_id = self._session()
        if len(args) != 1:
            _usage("read <filename>")
        name = args[0]
        meta = self.proxy.check_access(session_id, name, "read")
        self.client.validate(name, meta["checksum"])
        content = self.client.read_file(name)
        self.client.set_version(name, meta["checksum"])
        print(content)

    def cmd_write(self, args):
        session_id = self._session()
        if not args:
            _usage('write <filename> "<content>"')
        name = args[0]
        content = " ".join(args[1:]).replace("\\n", "\n")
        checksum = self.proxy.write_file(session_id, name, content)
        self.client.update_cache(name, content, checksum)
        print("File written successfully.")

    def cmd_delete(self, args):
        session_id = self._session()
        if len(args) != 1:
            _usage("delete <filename>")
        self.proxy.delete_file(session_id, args[0])
        self.client.invalidate(args[0])
        print("File deleted successfully.")

    def cmd_search(self, args):
        session_id = self._session()
        if not args:
            _usage("search <keyword>")
        keyword = " ".join(args)
        results = self.proxy.search_files(session_id, keyword)
        cached = self.client.search_cache(keyword)
        if not results and not cached:
            print("No files found.")
            return
        for row in results:
            print(f"{row['file_id']}  owner={row['owner']}  "
                  f"permission={row['permission']}  "
                  f"locations={','.join(row['locations'])}")
        for name in cached:
            print(f"{name}  [local cache]")

    def cmd_ls(self, args):
        session_id = self._session()
        if len(args) > 1:
            _usage("ls [username]")
        owner = args[0] if args else None
        rows = self.proxy.list_files(session_id, owner)
        if not rows:
            print("No files found.")
            return
        print(f"{'FILE':<30}{'OWNER':<10}{'PERMISSION':<12}{'SIZE':<8}DISTRIBUTION")
        for row in rows:
            distribution = " ".join(f"{srv}={st}"
                                    for srv, st in row["distribution"].items())
            print(f"{row['file_name']:<30}{row['owner']:<10}"
                  f"{row['permission']:<12}{row['size']:<8}{distribution}")

    def cmd_clear_cache(self, args):
        self.client.clear_cache()
        print("Cache cleared.")

    def cmd_integrity(self, args):
        reports = self.proxy.integrity_check()
        if not reports:
            print("No files to check.")
            return
        consistent = 0
        for report in reports:
            state = "CONSISTENT" if report["consistent"] else "INCONSISTENT"
            if report["consistent"]:
                consistent += 1
            replicas = " ".join(f"{srv}={st}" for srv, st in report["replicas"].items())
            print(f"{report['file_id']}  {state}  {replicas}  ({report['action']})")
        print(f"Integrity check complete: {consistent} consistent, "
              f"{len(reports) - consistent} inconsistent.")

    def cmd_status(self, args):
        status = self.proxy.system_status()
        print(f"Maximum clients: {status['max_clients']}")
        print(f"Active clients: {len(status['active_clients'])}")
        for client in status["active_clients"]:
            print(f"  client{client['client_id']}: user={client['username']} "
                  f"pid={client['pid']}")
        print("Storage servers:")
        for server, state in status["storage_servers"].items():
            print(f"  {server}: {state}")
        print(f"Files: {status['file_count']}")
        for item in status["files"]:
            print(f"  {item['file_id']}  permission={item['permission']}  "
                  f"replicas={','.join(item['replicas']) or '-'}")

    def cmd_config(self, args):
        config = self.proxy.system_config
        servers = config.get("storage_servers", [])
        print("System configuration:")
        print(f"  Storage servers: {len(servers)} ({', '.join(servers)})")
        print(f"  Maximum clients: {config.get('max_clients')}")
        print(f"  Cache capacity limit: {config.get('cache_size')} files")
        print(f"  Operation timeout: {config.get('operation_timeout')} seconds")
        print(f"  Maximum file size: {config.get('max_file_size')} bytes")

    def cmd_init(self, args):
        self.proxy.init_system()
        print("System initialized.")

    def cmd_cleanup(self, args):
        self.proxy.cleanup_system()
        self.client.clear_cache()
        print("System cleaned up.")

    def cmd_help(self, args):
        print(HELP_TEXT)

    def cmd_exit(self, args):
        self._logout_quietly()
        print("Goodbye.")
        return False


def main():
    shell = Shell()
    interactive = sys.stdin.isatty()
    try:
        while True:
            if interactive:
                print("> ", end="", flush=True)
            line = sys.stdin.readline()
            if line == "":
                break
            line = line.strip()
            if not line:
                continue
            if not shell.execute(line):
                break
    except KeyboardInterrupt:
        print()
    finally:
        shell._logout_quietly()


if __name__ == "__main__":
    main()
