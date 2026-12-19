"""Command-line entry point.

Run from the task root as a script:  python src/distributed_fs/main.py
Commands are read line by line from stdin until 'exit' or end of input.
"""

import os
import shlex
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_SRC_DIR = os.path.dirname(_HERE)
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
  ls [username]
  clear-cache
  integrity
  status
  config
  init
  cleanup
  help
  exit"""


class Shell:
    def __init__(self, proxy=None):
        self.proxy = proxy if proxy is not None else Proxy()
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
        }

    # ------------------------------------------------------------ utils
    def _need_login(self):
        if not self.client.session_id:
            raise FSError("Please login first.")

    # --------------------------------------------------------- handlers
    def cmd_login(self, args):
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return
        if self.client.session_id:
            print(f"Already logged in as {self.client.username}. Please logout first.")
            return
        self.client.login(args[0], args[1])
        print("Login successful.")

    def cmd_logout(self, args):
        self._need_login()
        print(self.client.logout())

    def cmd_create(self, args):
        if len(args) != 2:
            print("Usage: create <filename> <permission>")
            return
        self._need_login()
        print(self.client.create_file(args[0], args[1]))

    def cmd_read(self, args):
        if len(args) != 1:
            print("Usage: read <filename>")
            return
        self._need_login()
        content = self.client.read_file(args[0])
        print(f"--- Content of {args[0]} ---")
        print(content)

    def cmd_write(self, args):
        if len(args) < 2:
            print('Usage: write <filename> "<content>"')
            return
        self._need_login()
        content = " ".join(args[1:])
        print(self.client.write_file(args[0], content))

    def cmd_delete(self, args):
        if len(args) != 1:
            print("Usage: delete <filename>")
            return
        self._need_login()
        print(self.client.delete_file(args[0]))

    def cmd_search(self, args):
        if len(args) != 1:
            print("Usage: search <keyword>")
            return
        self._need_login()
        results = self.client.search_files(args[0])
        if not results:
            print("No files found.")
            return
        for item in results:
            print(f"{item['file']}: {', '.join(item['locations'])}")

    def cmd_ls(self, args):
        if len(args) > 1:
            print("Usage: ls [username]")
            return
        self._need_login()
        files = self.client.list_files(args[0] if args else None)
        if not files:
            print("No files found.")
            return
        for f in files:
            reps = ",".join(f"{s}:{st}" for s, st in f["replicas"].items())
            print(
                f"{f['file']}  owner={f['owner']} permission={f['permission']} "
                f"size={f['size']} replicas=[{reps}] "
                f"cached={'yes' if f['cached'] else 'no'}"
            )

    def cmd_clear_cache(self, args):
        print(self.client.clear_cache())

    def cmd_integrity(self, args):
        self._need_login()
        results = self.client.integrity_check()
        if not results:
            print("No files to check.")
            return
        for item in results:
            print(f"{item['file']}: {item['status']}")
            for server, state in item["replicas"].items():
                print(f"  {server}: {state}")
        print(f"Checked {len(results)} file(s).")

    def cmd_status(self, args):
        info = self.proxy.status()
        print(f"Active Sessions: {info['active_sessions']} / {info['max_clients']}")
        print("Storage servers:")
        for name, st in info["servers"].items():
            state = "ONLINE" if st["available"] else "OFFLINE"
            print(f"  {name}: {state} ({st['path']})")
        print("File distribution:")
        if not info["distribution"]:
            print("  (no files)")
        for fid, locs in info["distribution"].items():
            print(f"  {fid}: {', '.join(locs) if locs else 'none'}")

    def cmd_config(self, args):
        info = self.proxy.config_info()
        print(f"Storage servers: {info['storage_servers']}")
        print(f"Max clients: {info['max_clients']}")
        print(f"Cache capacity: {info['cache_size']} files per client")
        print(f"Operation timeout: {info['operation_timeout']} seconds")

    def cmd_init(self, args):
        print(self.proxy.init_system())

    def cmd_cleanup(self, args):
        print(self.proxy.cleanup_system())

    def cmd_help(self, args):
        print(HELP_TEXT)

    # -------------------------------------------------------------- loop
    def run(self, lines):
        for raw in lines:
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            try:
                tokens = shlex.split(line)
            except ValueError:
                print("Error: unbalanced quotes in command.")
                continue
            cmd, args = tokens[0].lower(), tokens[1:]
            if cmd in ("exit", "quit"):
                break
            handler = self.handlers.get(cmd)
            if handler is None:
                print(f"Unknown command: {cmd}. Type 'help' for a list of commands.")
                continue
            try:
                handler(args)
            except FSError as exc:
                print(str(exc))
            except OSError as exc:
                print(f"Error: {exc}")
            sys.stdout.flush()
        self.shutdown()

    def shutdown(self):
        if self.client.session_id:
            try:
                self.client.logout()
            except (FSError, OSError):
                pass


def main():
    shell = Shell()
    shell.run(iter(sys.stdin.readline, ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
