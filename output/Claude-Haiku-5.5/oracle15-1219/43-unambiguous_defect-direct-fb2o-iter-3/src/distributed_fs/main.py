"""Command-line entry point for the distributed file system.

Run as: python src/distributed_fs/main.py
Commands are read line by line from stdin.
"""

import os
import sys

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs.client import Client  # noqa: E402
from distributed_fs.errors import AuthenticationError, FileSystemError  # noqa: E402
from distributed_fs.proxy import Proxy  # noqa: E402
from distributed_fs.settings import PERMISSION_LEVELS  # noqa: E402

HELP_TEXT = """Available commands:
  login <username> <password>     Log in to the system
  logout                          Log out
  create <filename> <permission>  Create a file (full|writable|readonly|private)
  read <filename>                 Read a file
  write <filename> "<content>"    Write content to a file
  delete <filename>               Delete a file
  search <keyword>                Search cache and storage servers
  ls [username]                   List files of a user and their distribution
  clear-cache                     Clear the local cache
  integrity                       Check data integrity of all files
  status                          Show system status
  config                          Show system configuration
  init                            Initialize the system directories
  cleanup                         Remove all user data (configuration kept)
  help                            Show this help
  exit                            Exit the system"""


def parse_write_args(args):
    """Parse '<filename> "<content>"'. Returns (filename, content) or None."""
    parts = args.strip().split(None, 1)
    if len(parts) < 2:
        return None
    name, rest = parts[0], parts[1]
    if len(rest) >= 2 and rest[0] == rest[-1] and rest[0] in ("\"", "'"):
        content = rest[1:-1]
        content = content.replace('\\"', '"').replace("\\n", "\n")
    else:
        content = rest
    return name, content


class Shell:
    def __init__(self, proxy, client):
        self.proxy = proxy
        self.client = client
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
            "quit": self.cmd_exit,
        }

    # --------------------------------------------------------------- loop

    def run(self, stream):
        interactive = hasattr(stream, "isatty") and stream.isatty()
        while True:
            if interactive:
                print("dfs> ", end="", flush=True)
            line = stream.readline()
            if line == "":
                break
            line = line.rstrip("\r\n")
            if not line.strip():
                continue
            keep_running = self.dispatch(line)
            if keep_running is False:
                break
        self._shutdown()

    def dispatch(self, line):
        parts = line.strip().split(None, 1)
        command = parts[0].lower()
        args = parts[1] if len(parts) > 1 else ""
        handler = self.commands.get(command)
        if handler is None:
            print(f"Unknown command: {command}. Type 'help' for a list of commands.")
            return True
        try:
            return handler(args)
        except FileSystemError as exc:
            print(exc)
        except Exception as exc:  # pragma: no cover - defensive
            print(f"Unexpected error: {exc}")
        return True

    def _shutdown(self):
        if self.client.session_id is not None:
            try:
                self.client.logout()
            except FileSystemError:
                pass

    def _require_login(self):
        if self.client.session_id is None:
            raise AuthenticationError("Not logged in. Use: login <username> <password>")

    # ----------------------------------------------------------- commands

    def cmd_help(self, args):
        print(HELP_TEXT)
        return True

    def cmd_login(self, args):
        tokens = args.split()
        if len(tokens) != 2:
            print("Usage: login <username> <password>")
            return True
        if self.client.session_id is not None:
            print(f"Already logged in as {self.client.username}. Logout first.")
            return True
        username, password = tokens
        self.client.login(username, password)
        print(f"Login successful. Welcome, {username}!")
        return True

    def cmd_logout(self, args):
        if self.client.session_id is None:
            print("Not logged in.")
            return True
        self.client.logout()
        print("Logged out successfully.")
        return True

    def cmd_create(self, args):
        tokens = args.split()
        if len(tokens) != 2:
            print(f"Usage: create <filename> <permission>  ({'|'.join(PERMISSION_LEVELS)})")
            return True
        self._require_login()
        self.client.create_file(tokens[0], tokens[1])
        print("File created successfully.")
        return True

    def cmd_read(self, args):
        tokens = args.split()
        if len(tokens) != 1:
            print("Usage: read <filename>")
            return True
        self._require_login()
        content = self.client.read_file(tokens[0])
        print(f"--- {tokens[0]} ---")
        print(content, end="" if content.endswith("\n") else "\n")
        return True

    def cmd_write(self, args):
        parsed = parse_write_args(args)
        if parsed is None:
            print('Usage: write <filename> "<content>"')
            return True
        self._require_login()
        name, content = parsed
        self.client.write_file(name, content)
        print("File written successfully.")
        return True

    def cmd_delete(self, args):
        tokens = args.split()
        if len(tokens) != 1:
            print("Usage: delete <filename>")
            return True
        self._require_login()
        self.client.delete_file(tokens[0])
        print("File deleted successfully.")
        return True

    def cmd_search(self, args):
        tokens = args.split()
        if len(tokens) != 1:
            print("Usage: search <keyword>")
            return True
        self._require_login()
        result = self.client.search(tokens[0])
        if not result["cache"] and not result["servers"]:
            print("No files found.")
            return True
        for name in result["cache"]:
            print(f"[cache] {name}")
        for entry in result["servers"]:
            print(f"[server] {entry['file_id']} owner={entry['owner']} "
                  f"permission={entry['permission']} servers={','.join(entry['servers'])}")
        return True

    def cmd_ls(self, args):
        tokens = args.split()
        if len(tokens) > 1:
            print("Usage: ls [username]")
            return True
        self._require_login()
        rows = self.client.list_files(tokens[0] if tokens else None)
        if not rows:
            print("No files found.")
            return True
        print(f"{'FILE':<24} {'OWNER':<10} {'PERMISSION':<11} {'SIZE':>8}  REPLICAS")
        for row in rows:
            replicas = ", ".join(row["replicas"]) or "none"
            print(f"{row['name']:<24} {row['owner']:<10} {row['permission']:<11} "
                  f"{row['size']:>8}  {replicas}")
        return True

    def cmd_clear_cache(self, args):
        self.client.clear_cache()
        print("Cache cleared.")
        return True

    def cmd_integrity(self, args):
        self._require_login()
        results = self.client.integrity()
        if not results:
            print("No files to check.")
            return True
        for item in results:
            states = ", ".join(f"{s}={st}" for s, st in item["states"].items())
            line = f"{item['file_id']}: {item['summary']} [{states}]"
            if item["repaired"]:
                line += f" recovered={','.join(item['repaired'])}"
            print(line)
        print(f"Integrity check complete: {len(results)} file(s).")
        return True

    def cmd_status(self, args):
        info = self.proxy.status()
        print("Active clients:")
        if not info["active_clients"]:
            print("  (none)")
        for sess in info["active_clients"]:
            print(f"  {sess.get('client_id')}  user={sess.get('username')}  "
                  f"session={sess.get('session_id')}  status={sess.get('status')}")
        print("Storage servers:")
        for server, state in info["servers"].items():
            print(f"  {server}: {state}")
        print("File distribution:")
        if not info["files"]:
            print("  (no files)")
        for fid, entry in info["files"].items():
            replicas = ", ".join(entry["replicas"]) or "none"
            print(f"  {fid} (owner={entry['owner']}): {replicas}")
        return True

    def cmd_config(self, args):
        cfg = self.proxy.get_config()
        print("System configuration:")
        print(f"  Storage servers: {cfg['storage_server_count']} ({', '.join(cfg['storage_servers'])})")
        print(f"  Maximum clients: {cfg['max_clients']}")
        print(f"  Cache capacity limit: {cfg['cache_size']} files")
        print(f"  Operation timeout: {cfg['operation_timeout']} seconds")
        return True

    def cmd_init(self, args):
        self.proxy.initialize()
        print("System initialized.")
        return True

    def cmd_cleanup(self, args):
        self.proxy.cleanup()
        self.client.clear_cache()
        print("System cleaned up. Configuration files preserved.")
        return True

    def cmd_exit(self, args):
        print("Goodbye.")
        return False


def main():
    proxy = Proxy()
    client = Client(proxy)
    Shell(proxy, client).run(sys.stdin)


if __name__ == "__main__":
    main()
