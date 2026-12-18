"""Command-line entry point.

Run as a script from the task root:  python src/distributed_fs/main.py
Commands are read line by line from stdin until 'exit' or end of input.
"""
import os
import sys

_PKG_DIR = os.path.dirname(os.path.abspath(__file__))
_SRC_DIR = os.path.dirname(_PKG_DIR)
# When run as a script, sys.path[0] is the package directory itself. Remove it so
# that package modules cannot shadow standard library names, and put src/ first so
# that "distributed_fs.<module>" imports resolve.
while _PKG_DIR in sys.path:
    sys.path.remove(_PKG_DIR)
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs.proxy import Proxy, FSError  # noqa: E402
from distributed_fs.client import Client  # noqa: E402


HELP_TEXT = """Available commands:
  init                              Create the system directory structure
  login <username> <password>       Log in as a user
  logout                            Log out the current session
  create <filename> <permission>    Create a file (full|writable|readonly|private)
  read <filename>                   Read a file (cache first, then storage)
  write <filename> "<content>"      Write text content to a file
  delete <filename>                 Delete a file
  search <keyword>                  Search files by name (cache and storage locations)
  ls [username]                     List files of a user with distribution status
  clear-cache                       Clear the local cache of the current client
  integrity                         Check data integrity and replica consistency
  status                            Show active clients, storage servers, distribution
  config                            Show core system configuration
  cleanup                           Delete all user data (keeps config/)
  help                              Show this help
  exit                              Log out (if needed) and exit
"""


class Shell:
    """Dispatches command lines to the proxy and the client."""

    def __init__(self, proxy, client):
        self.proxy = proxy
        self.client = client
        self.commands = {
            "help": self.cmd_help,
            "init": self.cmd_init,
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
            "cleanup": self.cmd_cleanup,
        }

    # ------------------------------------------------------------ main loop
    def run(self, stream):
        interactive = hasattr(stream, "isatty") and stream.isatty()
        for raw in stream:
            line = raw.strip()
            if not line:
                if interactive:
                    self._prompt()
                continue
            parts = line.split(None, 1)
            cmd = parts[0].lower()
            rest = parts[1] if len(parts) > 1 else ""
            if cmd in ("exit", "quit"):
                self.cmd_exit("")
                break
            handler = self.commands.get(cmd)
            if handler is None:
                print(f"Unknown command: {cmd}. Type 'help' for the command list.")
            else:
                try:
                    handler(rest)
                except FSError as exc:
                    print(str(exc))
                except OSError as exc:
                    print(f"Error: {exc}")
            sys.stdout.flush()
            if interactive:
                self._prompt()
        self._logout_if_needed()

    def _prompt(self):
        print("> ", end="", flush=True)

    def _require_login(self):
        if not self.client.session_id:
            raise FSError("Please login first.")
        return self.client.session_id

    def _logout_if_needed(self):
        if self.client.session_id:
            try:
                self.proxy.logout(self.client.session_id)
            except FSError:
                pass
            self.client.end_session()

    # ------------------------------------------------------------ commands
    def cmd_help(self, rest):
        print(HELP_TEXT, end="")

    def cmd_init(self, rest):
        self.proxy.init_system()
        print("System initialized.")

    def cmd_login(self, rest):
        parts = rest.split()
        if len(parts) != 2:
            print("Usage: login <username> <password>")
            return
        if self.client.session_id:
            print(f"Already logged in as {self.client.username}. Please logout first.")
            return
        username, password = parts
        session_id = self.proxy.login(username, password)
        self.client.start_session(session_id, username)
        print(f"Login successful. Welcome, {username}! (session {session_id})")

    def cmd_logout(self, rest):
        session_id = self._require_login()
        self.proxy.logout(session_id)
        self.client.end_session()
        print("Logged out successfully.")

    def cmd_create(self, rest):
        parts = rest.split()
        if len(parts) != 2:
            print("Usage: create <filename> <permission>")
            return
        session_id = self._require_login()
        self.proxy.create_file(session_id, parts[0], parts[1])
        print("File created successfully.")

    def cmd_read(self, rest):
        name = rest.strip()
        if not name or len(name.split()) != 1:
            print("Usage: read <filename>")
            return
        session_id = self._require_login()
        file_id = self.proxy.check_access(session_id, name, "read")
        info = self.proxy.file_info(session_id, file_id)
        content = self.client.read_file(file_id)
        print(f"--- {info['name']} | owner: {info['owner']} | permission: {info['permission']} "
              f"| size: {info['size']} bytes | source: {self.client.last_source} ---")
        print(content)

    def cmd_write(self, rest):
        parts = rest.split(None, 1)
        if len(parts) != 2:
            print('Usage: write <filename> "<content>"')
            return
        name, text = parts[0], parts[1].strip()
        if len(text) >= 2 and text[0] == text[-1] and text[0] in "\"'":
            text = text[1:-1]
        text = text.replace("\\n", "\n")
        session_id = self._require_login()
        file_id = self.proxy.write_file(session_id, name, text)
        self.client.update_cache(file_id, text)
        print("File written successfully.")

    def cmd_delete(self, rest):
        name = rest.strip()
        if not name or len(name.split()) != 1:
            print("Usage: delete <filename>")
            return
        session_id = self._require_login()
        file_id = self.proxy.delete_file(session_id, name)
        self.client.drop(file_id)
        print("File deleted successfully.")

    def cmd_search(self, rest):
        keyword = rest.strip()
        if not keyword:
            print("Usage: search <keyword>")
            return
        session_id = self._require_login()
        rows = self.proxy.search(session_id, keyword)
        if not rows:
            print("No matching files.")
            return
        for row in rows:
            locations = []
            if self.client.is_cached(row["file_id"]):
                locations.append("cache")
            locations.extend(s for s, v in row["replicas"].items() if v == "OK")
            print(f"{row['file_id']}  owner={row['owner']}  permission={row['permission']}  "
                  f"size={row['size']}  location={', '.join(locations) or 'none'}")

    def cmd_ls(self, rest):
        owner = rest.strip() or None
        session_id = self._require_login()
        rows = self.proxy.list_files(session_id, owner)
        if not rows:
            print("No files found.")
            return
        for row in rows:
            reps = ", ".join(f"{s}={v}" for s, v in row["replicas"].items())
            print(f"{row['name']:<20} owner={row['owner']:<8} permission={row['permission']:<9} "
                  f"size={row['size']:<7} replicas: {reps}")

    def cmd_clear_cache(self, rest):
        self._require_login()
        self.client.clear_cache()
        print("Cache cleared.")

    def cmd_integrity(self, rest):
        session_id = self._require_login()
        results = self.proxy.integrity_check(session_id)
        if not results:
            print("No files to check.")
            return
        counts = {"CONSISTENT": 0, "REPAIRED": 0, "LOST": 0, "BUSY": 0}
        for r in results:
            counts[r["status"]] = counts.get(r["status"], 0) + 1
            reps = ", ".join(f"{s}={v}" for s, v in r["replicas"].items())
            print(f"{r['file_id']}: {r['status']} | {reps} | {r['elapsed']}s")
        print(f"Checked {len(results)} file(s): {counts.get('CONSISTENT', 0)} consistent, "
              f"{counts.get('REPAIRED', 0)} repaired, {counts.get('LOST', 0)} lost, "
              f"{counts.get('BUSY', 0)} busy.")

    def cmd_status(self, rest):
        st = self.proxy.status()
        print(f"Active clients ({len(st['active_clients'])}/{st['max_clients']}):")
        if not st["active_clients"]:
            print("  (none)")
        for c in st["active_clients"]:
            print(f"  {c['client_id']:<9} user={c['username']:<8} status={c['status']} "
                  f"pid={c['pid']} since={c['login_time']}")
        print("Storage servers:")
        for name, info in st["servers"].items():
            print(f"  {name:<9} {info['status']:<8} files={info['files']}")
        print("File distribution:")
        if not st["distribution"]:
            print("  (no files)")
        for d in st["distribution"]:
            reps = ", ".join(f"{s}={v}" for s, v in d["replicas"].items())
            print(f"  {d['file_id']} owner={d['owner']} permission={d['permission']} -> {reps}")

    def cmd_config(self, rest):
        cfg = self.proxy.config()
        print("System configuration:")
        print(f"  Storage servers: {cfg['storage_servers']}")
        print(f"  Maximum clients: {cfg['max_clients']}")
        print(f"  Cache capacity (files per client): {cfg['cache_size']}")
        print(f"  Operation timeout (seconds): {cfg['operation_timeout']}")

    def cmd_cleanup(self, rest):
        self.proxy.cleanup()
        if self.client.session_id:
            self.client.clear_cache()
        print("System cleanup completed.")

    def cmd_exit(self, rest):
        self._logout_if_needed()
        print("Goodbye.")


def main():
    proxy = Proxy()
    client = Client(proxy)
    Shell(proxy, client).run(sys.stdin)


if __name__ == "__main__":
    main()
