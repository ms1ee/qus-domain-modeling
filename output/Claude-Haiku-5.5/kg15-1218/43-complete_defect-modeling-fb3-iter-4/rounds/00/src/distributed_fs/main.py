"""Command-line entry point.

Run as a script from the task root:
    python src/distributed_fs/main.py
Commands are read line by line from stdin until 'exit' or end of input.
"""
import os
import sys

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs.client import Client  # noqa: E402
from distributed_fs.errors import FileSystemError  # noqa: E402
from distributed_fs.permissions import LEVELS  # noqa: E402
from distributed_fs.proxy import Proxy  # noqa: E402

HELP_TEXT = """Commands:
  login <username> <password>        Log in to the system
  logout                             Log out
  create <filename> <permission>     Create a file (full | writable | readonly | private)
  read <filename>                    Read a file
  write <filename> "<content>"       Write content to a file
  delete <filename>                  Delete a file
  search <keyword>                   Search cache and storage servers
  ls [username]                      List files and their distribution
  clear-cache                        Clear the local cache
  integrity                          Check replica integrity and repair
  status                             Show system status
  config                             Show system configuration
  init                               Initialize system directories
  cleanup                            Delete user data (keeps config/)
  help                               Show this help
  exit                               Exit the system"""

_ESCAPES = {"n": "\n", "t": "\t", '"': '"', "\\": "\\"}


def _unescape(raw):
    out = []
    i = 0
    while i < len(raw):
        ch = raw[i]
        if ch == "\\" and i + 1 < len(raw) and raw[i + 1] in _ESCAPES:
            out.append(_ESCAPES[raw[i + 1]])
            i += 2
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def _parse_write_args(args):
    parts = args.strip().split(None, 1)
    if len(parts) != 2:
        return None
    name, rest = parts[0], parts[1].strip()
    if len(rest) < 2 or not (rest.startswith('"') and rest.endswith('"')):
        return None
    return name, _unescape(rest[1:-1])


class Shell:
    """Interactive command interpreter."""

    def __init__(self):
        self.proxy = Proxy()
        self.client = Client(self.proxy)
        self.session_id = None
        self._handlers = {
            "help": self._cmd_help,
            "login": self._cmd_login,
            "logout": self._cmd_logout,
            "create": self._cmd_create,
            "read": self._cmd_read,
            "write": self._cmd_write,
            "delete": self._cmd_delete,
            "search": self._cmd_search,
            "ls": self._cmd_ls,
            "clear-cache": self._cmd_clear_cache,
            "integrity": self._cmd_integrity,
            "status": self._cmd_status,
            "config": self._cmd_config,
            "init": self._cmd_init,
            "cleanup": self._cmd_cleanup,
            "exit": self._cmd_exit,
        }

    # ----- driver -----
    def run(self, lines):
        try:
            for raw in lines:
                line = raw.strip()
                if not line:
                    continue
                try:
                    keep_going = self.execute(line)
                except FileSystemError as exc:
                    print(exc.message)
                    keep_going = True
                except Exception as exc:  # keep the shell alive on unexpected errors
                    print(f"Error: {exc}")
                    keep_going = True
                if not keep_going:
                    break
        finally:
            self._shutdown_session()

    def execute(self, line):
        parts = line.split(None, 1)
        command = parts[0].lower()
        args = parts[1] if len(parts) > 1 else ""
        handler = self._handlers.get(command)
        if handler is None:
            print(f"Unknown command: {command}. Type 'help' for a list of commands.")
            return True
        return handler(args) is not False

    def _shutdown_session(self):
        if self.session_id:
            try:
                self.proxy.logout(self.session_id)
            except FileSystemError:
                pass
            self.session_id = None
            self.client.detach()

    def _require_login(self):
        if not self.session_id:
            print("Please login first: login <username> <password>")
            return False
        return True

    # ----- handlers -----
    def _cmd_help(self, args):
        print(HELP_TEXT)

    def _cmd_login(self, args):
        parts = args.split()
        if len(parts) != 2:
            print("Usage: login <username> <password>")
            return
        if self.session_id:
            print(f"Already logged in as {self.client.username}. Use logout first.")
            return
        session_id = self.proxy.login(parts[0], parts[1])
        info = self.proxy.session_info(session_id)
        self.session_id = session_id
        self.client.attach(session_id, info["username"], info["client_id"])
        print(f"Login successful. User: {info['username']}, client: {info['client_id']}")

    def _cmd_logout(self, args):
        if not self._require_login():
            return
        self.proxy.logout(self.session_id)
        self.session_id = None
        self.client.detach()
        print("Logged out.")

    def _cmd_create(self, args):
        parts = args.split()
        if len(parts) != 2:
            print(f"Usage: create <filename> <permission> (one of: {', '.join(LEVELS)})")
            return
        if not self._require_login():
            return
        name, permission = parts
        message = self.proxy.create_file(self.session_id, name, permission)
        self.client.invalidate(name)
        print(message)

    def _cmd_read(self, args):
        name = args.strip()
        if not name or len(name.split()) != 1:
            print("Usage: read <filename>")
            return
        if not self._require_login():
            return
        print(self.client.read_file(name))

    def _cmd_write(self, args):
        parsed = _parse_write_args(args)
        if parsed is None:
            print('Usage: write <filename> "<content>"')
            return
        if not self._require_login():
            return
        name, content = parsed
        message = self.proxy.write_file(self.session_id, name, content)
        self.client.update_cache(name, content)
        print(message)

    def _cmd_delete(self, args):
        name = args.strip()
        if not name or len(name.split()) != 1:
            print("Usage: delete <filename>")
            return
        if not self._require_login():
            return
        message = self.proxy.delete_file(self.session_id, name)
        self.client.invalidate(name)
        print(message)

    def _cmd_search(self, args):
        keyword = args.strip()
        if not keyword:
            print("Usage: search <keyword>")
            return
        if not self._require_login():
            return
        cache_matches = self.client.search_cache(keyword)
        storage_matches = self.proxy.search_files(self.session_id, keyword)
        print("Local cache matches:")
        if cache_matches:
            for name in cache_matches:
                print(f"  {name}")
        else:
            print("  (none)")
        print("Storage server matches:")
        if storage_matches:
            for item in storage_matches:
                print(f"  {item['name']} (owner: {item['owner']}, permission: {item['permission']})")
        else:
            print("  (none)")

    def _cmd_ls(self, args):
        target = args.strip() or None
        if target and len(target.split()) != 1:
            print("Usage: ls [username]")
            return
        if not self._require_login():
            return
        rows = self.proxy.list_files(self.session_id, target)
        owner = target or self.client.username
        if not rows:
            print(f"No files found for {owner}.")
            return
        print(f"Files of {owner}:")
        for row in rows:
            replicas = ", ".join(f"{sid}={st}" for sid, st in sorted(row["replicas"].items()))
            print(
                f"  {row['name']:<20} permission={row['permission']:<9} "
                f"size={row['size']}B  replicas: {replicas}"
            )

    def _cmd_clear_cache(self, args):
        self.client.clear_cache()
        print("Cache cleared.")

    def _cmd_integrity(self, args):
        for line in self.proxy.integrity_check():
            print(line)

    def _cmd_status(self, args):
        status = self.proxy.system_status()
        print("Active clients:")
        if status["clients"]:
            for s in status["clients"]:
                print(f"  {s['client_id']}: {s['username']} (since {s['login_time']})")
        else:
            print("  (none)")
        print("Storage servers:")
        for sid, state in sorted(status["servers"].items()):
            print(f"  {sid}: {state}")
        print("File distribution:")
        if status["files"]:
            for item in status["files"]:
                locations = ", ".join(item["locations"]) or "none"
                print(f"  {item['file_id']}: {locations}")
        else:
            print("  (no files)")

    def _cmd_config(self, args):
        cfg = self.proxy.system_config
        print("System configuration:")
        print(f"  Storage servers: {len(cfg['storage_servers'])} ({', '.join(cfg['storage_servers'])})")
        print(f"  Maximum clients: {cfg['max_clients']}")
        print(f"  Cache capacity limit: {cfg['cache_size']} files")
        print(f"  Operation timeout: {cfg['operation_timeout']} seconds")
        print(f"  Maximum file size: {cfg['max_file_size_kb']} KB")
        print(f"  Total disk limit: {cfg['total_disk_limit_mb']} MB")

    def _cmd_init(self, args):
        self.proxy.init_system()
        print("System initialized.")

    def _cmd_cleanup(self, args):
        self.proxy.cleanup_system()
        self.client.clear_cache()
        print("System cleaned up.")

    def _cmd_exit(self, args):
        return False


def main():
    shell = Shell()
    shell.run(sys.stdin)


if __name__ == "__main__":
    main()
