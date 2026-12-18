"""Command-line entry point. Run as: python src/distributed_fs/main.py"""
import os
import re
import shlex
import sys

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs.client import Client  # noqa: E402
from distributed_fs.errors import DFSError  # noqa: E402
from distributed_fs.proxy import Proxy  # noqa: E402

WRITE_PATTERN = re.compile(r'^(\S+)\s+"(.*)"$', re.DOTALL)

HELP_TEXT = """Commands:
  init                              Create directory structure and default configuration
  cleanup                           Delete all user data (config/ is preserved)
  login <username> <password>       Log in
  logout                            Log out
  create <filename> <permission>    Create a file (writable, readonly, private, shared)
  read <filename>                   Read a file
  write <filename> "<content>"      Write content to a file
  delete <filename>                 Delete a file
  search <keyword>                  Search local cache and storage servers
  ls                                List your files and their distribution
  clear-cache                       Clear the local cache
  integrity                         Check integrity of all file replicas
  status                            Show active sessions, storage servers and distribution
  config                            Show system configuration
  logout                            Log out
  help                              Show this help
  exit                              Log out (if needed) and exit
"""


def _split(text):
    try:
        return shlex.split(text)
    except ValueError:
        raise DFSError("Invalid command syntax: unmatched quotes.")


def _parse_write(rest):
    text = rest.strip()
    match = WRITE_PATTERN.match(text)
    if match:
        name, content = match.group(1), match.group(2)
    else:
        parts = text.split(None, 1)
        if len(parts) != 2:
            raise DFSError('Usage: write <filename> "<content>"')
        name, content = parts[0], parts[1]
    content = content.replace("\\n", "\n").replace('\\"', '"')
    return name, content


class Shell:
    def __init__(self):
        self.proxy = Proxy()
        self.client = Client(self.proxy)
        self.handlers = {
            "init": self.cmd_init,
            "cleanup": self.cmd_cleanup,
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
        }

    # ------------------------------------------------------------ dispatch
    def execute(self, line):
        """Execute one command line. Returns False when the shell should exit."""
        parts = line.split(None, 1)
        cmd = parts[0].lower()
        rest = parts[1] if len(parts) > 1 else ""
        if cmd in ("exit", "quit"):
            print("Goodbye.")
            return False
        if cmd == "help":
            print(HELP_TEXT, end="")
            return True
        handler = self.handlers.get(cmd)
        if handler is None:
            print(f"Unknown command: {cmd}. Type 'help' for a list of commands.")
        else:
            handler(rest)
        return True

    def run(self, stream):
        interactive = hasattr(stream, "isatty") and stream.isatty()
        try:
            while True:
                if interactive:
                    sys.stdout.write("> ")
                    sys.stdout.flush()
                line = stream.readline()
                if not line:
                    break
                line = line.strip()
                if not line:
                    continue
                try:
                    if not self.execute(line):
                        break
                except DFSError as exc:
                    print(str(exc))
                except Exception as exc:  # keep the shell alive on unexpected errors
                    print(f"Error: {exc}")
                sys.stdout.flush()
        finally:
            self.shutdown()

    def shutdown(self):
        if self.client.is_logged_in():
            try:
                self.client.logout()
            except DFSError:
                pass

    # ------------------------------------------------------------ commands
    def cmd_init(self, rest):
        self.proxy.init_system()
        print("System initialized.")

    def cmd_cleanup(self, rest):
        self.proxy.cleanup_system()
        self.client.reset_local_cache()
        print("System cleaned up.")

    def cmd_login(self, rest):
        args = _split(rest)
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return
        self.client.login(args[0], args[1])
        print("Login successful.")

    def cmd_logout(self, rest):
        if not self.client.is_logged_in():
            raise DFSError("Not logged in.")
        self.client.logout()
        print("Logged out.")

    def cmd_create(self, rest):
        args = _split(rest)
        if len(args) != 2:
            print("Usage: create <filename> <permission>")
            return
        if not self.client.is_logged_in():
            raise DFSError("Please login first.")
        self.client.create_file(args[0], args[1])
        print("File created successfully.")

    def cmd_read(self, rest):
        args = _split(rest)
        if len(args) != 1:
            print("Usage: read <filename>")
            return
        if not self.client.is_logged_in():
            raise DFSError("Please login first.")
        content = self.client.read_file(args[0])
        print(f"--- Content of {args[0]} ---")
        print(content)

    def cmd_write(self, rest):
        if not rest.strip():
            print('Usage: write <filename> "<content>"')
            return
        if not self.client.is_logged_in():
            raise DFSError("Please login first.")
        name, content = _parse_write(rest)
        self.client.write_file(name, content)
        print("File written successfully.")

    def cmd_delete(self, rest):
        args = _split(rest)
        if len(args) != 1:
            print("Usage: delete <filename>")
            return
        if not self.client.is_logged_in():
            raise DFSError("Please login first.")
        self.client.delete_file(args[0])
        print("File deleted successfully.")

    def cmd_search(self, rest):
        keyword = rest.strip()
        if not keyword:
            print("Usage: search <keyword>")
            return
        if not self.client.is_logged_in():
            raise DFSError("Please login first.")
        lines = self.client.search(keyword)
        if not lines:
            print("No matching files found.")
            return
        print(f"Search results for '{keyword}':")
        for line in lines:
            print(line)

    def cmd_ls(self, rest):
        if not self.client.is_logged_in():
            raise DFSError("Please login first.")
        rows = self.client.list_files()
        if not rows:
            print("No files found.")
            return
        print(f"{'NAME':<24} {'PERMISSION':<11} {'SIZE':>8}  REPLICAS")
        for row in rows:
            replicas = ", ".join(row["replicas"]) or "none"
            print(f"{row['name']:<24} {row['permission']:<11} {row['size']:>8}  {replicas}")

    def cmd_clear_cache(self, rest):
        self.client.clear_cache()
        print("Cache cleared.")

    def cmd_integrity(self, rest):
        if not self.client.is_logged_in():
            raise DFSError("Please login first.")
        report = self.client.integrity()
        if not report:
            print("No files to check.")
            return
        consistent = 0
        for row in report:
            states = ", ".join(f"{server}={state}" for server, state in row["replicas"].items())
            verdict = "CONSISTENT" if row["consistent"] else "INCONSISTENT"
            if row["consistent"]:
                consistent += 1
            print(f"{row['file_id']}: {states} -> {verdict}")
        print(f"Checked {len(report)} file(s); {consistent} consistent.")

    def cmd_status(self, rest):
        status = self.client.status()
        print(f"Active Sessions: {status['active_sessions']} / {status['max_clients']}")
        print("Storage Servers:")
        for server in status["servers"]:
            print(f"  {server['name']}: {server['status']} ({server['files']} files)")
        print("File Distribution:")
        if not status["distribution"]:
            print("  (no files)")
        for file_id, locations in status["distribution"].items():
            print(f"  {file_id}: {', '.join(locations) or 'none'}")

    def cmd_config(self, rest):
        cfg = self.client.config()
        print("System Configuration:")
        print(f"  Storage servers: {cfg['storage_servers']}")
        print(f"  Maximum clients: {cfg['max_clients']}")
        print(f"  Cache capacity limit: {cfg['cache_capacity']} files")
        print(f"  Operation timeout threshold: {cfg['operation_timeout']} seconds")
        print(f"  Replicas per file: {cfg['replicas']}")


def main():
    shell = Shell()
    try:
        shell.run(sys.stdin)
    except KeyboardInterrupt:
        shell.shutdown()


if __name__ == "__main__":
    main()
