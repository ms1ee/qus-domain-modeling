"""Command line entry point of the distributed file system.

Run as a script from the task root:  python src/distributed_fs/main.py
Commands are read line by line from stdin until 'exit' or end of input.
"""
import os
import shlex
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_SRC = os.path.dirname(_HERE)
# Make the package importable as "distributed_fs" and avoid shadowing by this directory.
sys.path[:] = [p for p in sys.path if os.path.abspath(p or os.curdir) != _HERE]
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)

from distributed_fs.client import Client  # noqa: E402
from distributed_fs.config import VALID_PERMISSIONS, ensure_default_config  # noqa: E402
from distributed_fs.errors import DFSError  # noqa: E402
from distributed_fs.paths import ensure_base_dirs  # noqa: E402
from distributed_fs.proxy import Proxy  # noqa: E402

HELP_TEXT = """Commands:
  init                              create system directories and default configuration
  login <username> <password>       log in
  logout                            log out
  create <filename> <permission>    create a file (full | writable | readonly | private)
  read <filename>                   read a file
  write <filename> "<content>"      write text content to a file
  delete <filename>                 delete a file
  search <keyword>                  search local cache and storage servers
  ls [username]                     list files of a user with distribution status
  clear-cache                       clear the local cache
  integrity                         check replica integrity and repair damaged replicas
  status                            show active clients, storage servers and file distribution
  config                            show system configuration
  cleanup                           delete user data (configuration is kept)
  help                              show this help
  exit                              exit the system"""


class Shell:
    def __init__(self):
        self.proxy = Proxy()
        self.client = Client(self.proxy)

    def run(self, stream):
        print("Distributed file system ready. Type 'help' for commands.")
        try:
            while True:
                line = stream.readline()
                if line == "":
                    break
                line = line.strip()
                if not line:
                    continue
                if not self.execute(line):
                    break
        finally:
            self.shutdown()

    def shutdown(self):
        try:
            self.client.disconnect()
        except OSError:
            pass

    def execute(self, line):
        """Execute one command line. Returns False when the shell should stop."""
        try:
            parts = shlex.split(line)
        except ValueError:
            print("Invalid command: unbalanced quotes.")
            return True
        if not parts:
            return True
        command, args = parts[0].lower(), parts[1:]
        if command in ("exit", "quit"):
            print("Goodbye.")
            return False
        handler = self.HANDLERS.get(command)
        if handler is None:
            print(f"Unknown command: {command}. Type 'help' for usage.")
            return True
        try:
            handler(self, args)
        except DFSError as error:
            print(error.message)
        except OSError as error:
            print(f"System error: {error}")
        return True

    def _require_login(self):
        if not self.client.session_id:
            raise DFSError("Please login first.")

    # ----- handlers ---------------------------------------------------------
    def _cmd_help(self, args):
        print(HELP_TEXT)

    def _cmd_init(self, args):
        ensure_base_dirs()
        ensure_default_config()
        print("System initialized.")

    def _cmd_login(self, args):
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return
        if self.client.session_id:
            print(f"Already logged in as {self.client.username}.")
            return
        self.client.login(args[0], args[1])
        print(f"Login successful. Welcome, {args[0]}.")

    def _cmd_logout(self, args):
        if not self.client.session_id:
            print("Not logged in.")
            return
        self.client.logout()
        print("Logged out.")

    def _cmd_create(self, args):
        self._require_login()
        if len(args) != 2:
            print("Usage: create <filename> <permission>")
            return
        permission = args[1].lower()
        if permission not in VALID_PERMISSIONS:
            print("Invalid permission. Use full, writable, readonly or private.")
            return
        self.client.create_file(args[0], permission)
        print("File created successfully.")

    def _cmd_read(self, args):
        self._require_login()
        if len(args) != 1:
            print("Usage: read <filename>")
            return
        content = self.client.read_file(args[0])
        print(content)
        print(f"-- {args[0]} (source: {self.client.last_source}, "
              f"bytes: {len(content.encode('utf-8'))})")

    def _cmd_write(self, args):
        self._require_login()
        if len(args) < 2:
            print('Usage: write <filename> "<content>"')
            return
        self.client.write_file(args[0], " ".join(args[1:]))
        print("File written successfully.")

    def _cmd_delete(self, args):
        self._require_login()
        if len(args) != 1:
            print("Usage: delete <filename>")
            return
        self.client.delete_file(args[0])
        print("File deleted successfully.")

    def _cmd_search(self, args):
        self._require_login()
        if len(args) != 1:
            print("Usage: search <keyword>")
            return
        local, remote = self.client.search(args[0])
        print("Local cache matches:")
        if local:
            for name in local:
                print(f"  {name}")
        else:
            print("  (none)")
        print("Storage server matches:")
        if not remote:
            print("  (none)")
        for row in remote:
            replicas = ",".join(row["replicas"]) or "-"
            print(f"  {row['file_name']}  owner={row['owner']}  "
                  f"permission={row['permission']}  replicas={replicas}")

    def _cmd_ls(self, args):
        self._require_login()
        if len(args) > 1:
            print("Usage: ls [username]")
            return
        owner = args[0] if args else None
        target = owner or self.client.username
        rows = self.client.list_files(owner)
        if not rows:
            print(f"No files for user {target}.")
            return
        servers = self.client.get_config()["storage_servers"]
        print(f"Files of {target}:")
        for row in rows:
            distribution = " ".join(
                f"{server}={'yes' if server in row['replicas'] else 'no'}" for server in servers
            )
            print(f"  {row['file_name']}  permission={row['permission']}  "
                  f"size={row['size']}  {distribution}")

    def _cmd_clear_cache(self, args):
        self.client.clear_cache()
        print("Cache cleared.")

    def _cmd_integrity(self, args):
        self._require_login()
        rows = self.client.integrity()
        if not rows:
            print("No files to check.")
            return
        consistent = 0
        for row in rows:
            states = ", ".join(f"{name}={state}" for name, state in sorted(row["statuses"].items()))
            if row["consistent"]:
                consistent += 1
            repaired = f" (repaired: {', '.join(row['repaired'])})" if row["repaired"] else ""
            print(f"{row['file_id']}: {states}{repaired}")
        print(f"Integrity check finished: {consistent}/{len(rows)} files consistent.")

    def _cmd_status(self, args):
        status = self.client.system_status()
        print(f"Proxy: {status['proxy_status']}  max clients: {status['max_clients']}")
        print(f"Active clients ({len(status['clients'])}):")
        if not status["clients"]:
            print("  (none)")
        for client in status["clients"]:
            print(f"  {client['client_id']}  user={client['username']}  "
                  f"session={client['session_id'][:8]}  pid={client['pid']}  "
                  f"since={client['login_time']}")
        print("Storage servers:")
        for name, info in status["servers"].items():
            print(f"  {name}: {info['health']}, files={info['file_count']}")
        print(f"File distribution ({status['total_files']} files):")
        for name, files in status["distribution"].items():
            print(f"  {name}: {', '.join(files) if files else '(none)'}")

    def _cmd_config(self, args):
        config = self.client.get_config()
        print(f"Storage servers: {config['storage_server_count']} "
              f"({', '.join(config['storage_servers'])})")
        print(f"Maximum clients: {config['max_clients']}")
        print(f"Cache capacity limit: {config['cache_size']} files")
        print(f"Operation timeout: {config['operation_timeout']} seconds")
        print(f"Maximum file size: {config['max_file_size'] // 1024} KB")

    def _cmd_cleanup(self, args):
        self.client.cleanup()
        print("System cleaned up.")


Shell.HANDLERS = {
    "help": Shell._cmd_help,
    "init": Shell._cmd_init,
    "login": Shell._cmd_login,
    "logout": Shell._cmd_logout,
    "create": Shell._cmd_create,
    "read": Shell._cmd_read,
    "write": Shell._cmd_write,
    "delete": Shell._cmd_delete,
    "search": Shell._cmd_search,
    "ls": Shell._cmd_ls,
    "clear-cache": Shell._cmd_clear_cache,
    "integrity": Shell._cmd_integrity,
    "status": Shell._cmd_status,
    "config": Shell._cmd_config,
    "cleanup": Shell._cmd_cleanup,
}


def main():
    shell = Shell()
    shell.run(sys.stdin)
    return 0


if __name__ == "__main__":
    sys.exit(main())
