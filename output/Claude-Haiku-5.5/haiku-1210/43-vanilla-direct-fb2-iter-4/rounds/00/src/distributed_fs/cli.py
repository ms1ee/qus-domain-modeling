"""Command-line interface: reads commands from stdin and prints results."""

import sys

from distributed_fs.client import Client
from distributed_fs.errors import DFSError
from distributed_fs.logger import log_operation
from distributed_fs.proxy import Proxy

HELP_TEXT = """Commands:
  login <username> <password>
  logout
  create <filename> <permission>     permission: full | writable | readonly | private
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


def parse_content(raw):
    """Strip surrounding quotes and unescape \\" and \\n in write content."""
    text = raw.strip()
    if len(text) >= 2 and text[0] == '"' and text[-1] == '"':
        text = text[1:-1]
    return text.replace('\\"', '"').replace("\\n", "\n")


class Shell:
    """Dispatches commands and holds the current login state."""

    def __init__(self, proxy=None):
        self.proxy = proxy if proxy is not None else Proxy()
        self.client = Client(self.proxy)
        self.session_id = None
        self.username = None
        self.handlers = {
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
        }

    # ------------------------------------------------------------------
    def run(self, stream):
        for raw in stream:
            line = raw.strip()
            if not line:
                continue
            parts = line.split(None, 1)
            command = parts[0].lower()
            rest = parts[1] if len(parts) > 1 else ""
            if command == "exit":
                self.shutdown()
                print("Exiting system.")
                sys.stdout.flush()
                return
            handler = self.handlers.get(command)
            if handler is None:
                print(f"Unknown command: {parts[0]}. Type 'help' for a list of commands.")
            else:
                try:
                    handler(rest)
                except DFSError as exc:
                    print(str(exc))
                except Exception as exc:  # keep the shell alive on unexpected errors
                    print(f"Error: {exc}")
            sys.stdout.flush()
        self.shutdown()

    def shutdown(self):
        self._end_session()
        self.client.cleanup()

    def _require_login(self):
        if self.session_id is None:
            print("Please login first: login <username> <password>")
            return False
        return True

    def _end_session(self):
        if self.session_id is not None:
            try:
                self.proxy.logout(self.session_id)
            except DFSError:
                pass
        self.session_id = None
        self.username = None
        self.client.unbind_session()

    # ------------------------------------------------------------------
    def cmd_help(self, rest):
        print(HELP_TEXT)

    def cmd_login(self, rest):
        args = rest.split()
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return
        username, password = args
        if self.session_id is not None:
            self._end_session()
        session_id = self.proxy.login(username, password)
        self.session_id = session_id
        self.username = username
        self.client.bind_session(session_id, username)
        print("Login successful.")

    def cmd_logout(self, rest):
        if not self._require_login():
            return
        self._end_session()
        self.client.cleanup()
        print("Logged out.")

    def cmd_create(self, rest):
        if not self._require_login():
            return
        args = rest.split()
        if len(args) != 2:
            print("Usage: create <filename> <permission>")
            return
        self.proxy.create_file(self.session_id, args[0], args[1])
        print("File created successfully.")

    def cmd_read(self, rest):
        if not self._require_login():
            return
        name = rest.strip()
        if not name:
            print("Usage: read <filename>")
            return
        file_id = self.proxy.resolve_access(self.session_id, name, "read")
        content = self.client.read_file(file_id)
        if self.client.last_source == "cache":
            log_operation("READ_FILE", user=self.username, target=name, result="SUCCESS",
                          detail=f"file_id={file_id} source=cache")
        print(f"--- Content of {name} ---")
        print(content)

    def cmd_write(self, rest):
        if not self._require_login():
            return
        parts = rest.strip().split(None, 1)
        if len(parts) < 2:
            print('Usage: write <filename> "<content>"')
            return
        name = parts[0]
        content = parse_content(parts[1])
        file_id = self.proxy.write_file(self.session_id, name, content)
        self.client.update_cache(file_id, content)
        print("File written successfully.")

    def cmd_delete(self, rest):
        if not self._require_login():
            return
        name = rest.strip()
        if not name:
            print("Usage: delete <filename>")
            return
        self.proxy.delete_file(self.session_id, name)
        print("File deleted successfully.")

    def cmd_search(self, rest):
        if not self._require_login():
            return
        keyword = rest.strip()
        if not keyword:
            print("Usage: search <keyword>")
            return
        results = self.proxy.search(self.session_id, keyword)
        if not results:
            print("No matching files found.")
            return
        for item in results:
            locations = ", ".join(item["locations"]) or "none"
            print(f"{item['name']} (owner: {item['owner']}) locations: {locations}")

    def cmd_ls(self, rest):
        if not self._require_login():
            return
        owner = rest.strip() or None
        rows = self.proxy.list_files(self.session_id, owner)
        if not rows:
            print("No files found.")
            return
        for row in rows:
            replicas = ", ".join(f"{s}={st}" for s, st in row["replicas"].items())
            print(f"{row['name']}  owner={row['owner']}  permission={row['permission']}  "
                  f"size={row['size']}  replicas: {replicas}  status={row['status']}")

    def cmd_clear_cache(self, rest):
        self.client.clear_cache()
        print("Cache cleared.")

    def cmd_integrity(self, rest):
        if not self._require_login():
            return
        results = self.proxy.integrity(self.session_id)
        if not results:
            print("No files to check.")
            return
        for item in results:
            states = ", ".join(f"{s}={st}" for s, st in item["states"].items())
            print(f"{item['name']} (owner: {item['owner']}): {states} -> {item['result']}")
        print("Integrity check completed.")

    def cmd_status(self, rest):
        info = self.proxy.status()
        print(f"Active Sessions: {len(info['active_sessions'])} / {info['max_clients']}")
        if not info["active_sessions"]:
            print("  (none)")
        for session in info["active_sessions"]:
            print(f"  {session['username']} (client {session['client_id']})")
        print("Storage servers:")
        for server, data in info["servers"].items():
            state = "online" if data["online"] else "offline"
            print(f"  {server}: {state} ({data['replicas']} replicas)")
        print("File distribution:")
        if not info["distribution"]:
            print("  (no files)")
        for file_id, servers in info["distribution"].items():
            print(f"  {file_id}: {', '.join(servers) if servers else 'none'}")
        print(f"Total files: {info['file_count']}")

    def cmd_config(self, rest):
        cfg = self.proxy.system_config
        servers = cfg["storage_servers"]
        print("System configuration:")
        print(f"  Storage servers: {len(servers)} ({', '.join(servers)})")
        print(f"  Maximum clients: {cfg['max_clients']}")
        print(f"  Cache capacity: {cfg['cache_size']} files")
        print(f"  Operation timeout: {cfg['operation_timeout']} seconds")
        print(f"  Replicas per file: {cfg['replica_count']}")

    def cmd_init(self, rest):
        self.proxy.init_system()
        print("System initialized.")

    def cmd_cleanup(self, rest):
        self.proxy.cleanup_data()
        print("System cleanup completed. Configuration preserved.")


def main():
    shell = Shell()
    try:
        shell.run(sys.stdin)
    except KeyboardInterrupt:
        pass
    finally:
        shell.shutdown()
    return 0
