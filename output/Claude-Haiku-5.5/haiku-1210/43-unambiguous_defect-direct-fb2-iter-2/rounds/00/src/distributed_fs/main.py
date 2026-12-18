"""Command-line entry point: python src/distributed_fs/main.py

Commands are read line by line from stdin until 'exit' or end of input.
"""
import os
import re
import sys
import time

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs.client import Client  # noqa: E402
from distributed_fs.errors import FSError  # noqa: E402
from distributed_fs.proxy import Proxy  # noqa: E402

HELP_TEXT = """Commands:
  login <username> <password>        Log in (default: user1/password123, user2/password234, user3/password345)
  logout                             Log out
  create <filename> <permission>     Create a file (full, writable, readonly, private)
  read <filename>                    Read a file
  write <filename> "<content>"       Write text content to a file
  delete <filename>                  Delete a file
  search <keyword>                   Search local cache and storage servers
  ls                                 List your files and their distribution
  clear-cache                        Clear the local cache
  integrity                          Check and repair replica integrity
  status                             Show clients, storage servers and file distribution
  config                             Show system configuration
  init                               Initialize the system directory structure
  cleanup                            Delete all user data (keeps config/)
  help                               Show this help
  exit                               Exit the system"""


def _unescape(text):
    escapes = {"n": "\n", "t": "\t", '"': '"', "\\": "\\"}
    return re.sub(r"\\(.)", lambda m: escapes.get(m.group(1), "\\" + m.group(1)), text, flags=re.S)


class Shell:
    """Interactive command dispatcher bound to one client process."""

    def __init__(self):
        self.proxy = Proxy()
        self.client = Client(self.proxy)
        self.handlers = {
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
            "help": self._cmd_help,
        }

    # ----------------------------------------------------------- driver
    def run(self, lines):
        try:
            for raw in lines:
                line = raw.strip()
                if not line:
                    continue
                if line.lower() in ("exit", "quit"):
                    print("Goodbye.", flush=True)
                    break
                output = self.execute(line)
                if output:
                    print(output, flush=True)
        finally:
            self.shutdown()

    def execute(self, line):
        match = re.match(r"^(\S+)\s*(.*)$", line, re.S)
        if not match:
            return "Invalid command."
        command = match.group(1).lower()
        args = match.group(2).strip()
        handler = self.handlers.get(command)
        if handler is None:
            return f"Unknown command: {command}. Type 'help' for usage."
        try:
            return handler(args)
        except FSError as exc:
            return str(exc)
        except OSError as exc:
            return f"System error: {exc}"
        except Exception as exc:  # keep the shell alive on unexpected errors
            return f"Error: {exc}"

    def shutdown(self):
        if self.client.session_id:
            try:
                self.proxy.logout(self.client.session_id)
            except FSError:
                pass
        self.client.close()

    # ----------------------------------------------------------- helpers
    def _require_login(self):
        if not self.client.session_id:
            raise FSError("Please login first.")
        return self.client.session_id

    # ----------------------------------------------------------- handlers
    def _cmd_login(self, args):
        parts = args.split()
        if len(parts) != 2:
            return "Usage: login <username> <password>"
        if self.client.session_id:
            return f"Already logged in as {self.client.username}. Please logout first."
        username, password = parts
        session_id = self.proxy.login(username, password)
        self.client.attach(session_id, username)
        return f"Login successful. Welcome, {username}!"

    def _cmd_logout(self, args):
        session_id = self._require_login()
        self.proxy.logout(session_id)
        self.client.detach()
        return "Logged out successfully."

    def _cmd_create(self, args):
        self._require_login()
        parts = args.split()
        if len(parts) != 2:
            return "Usage: create <filename> <permission>"
        return self.client.create_file(parts[0], parts[1])

    def _cmd_read(self, args):
        self._require_login()
        parts = args.split()
        if len(parts) != 1:
            return "Usage: read <filename>"
        content = self.client.read_file(parts[0])
        return content if content else "(empty file)"

    def _cmd_write(self, args):
        self._require_login()
        match = re.match(r'^(\S+)\s+"(.*)"$', args, re.S)
        if not match:
            return 'Usage: write <filename> "<content>"'
        return self.client.write_file(match.group(1), _unescape(match.group(2)))

    def _cmd_delete(self, args):
        self._require_login()
        parts = args.split()
        if len(parts) != 1:
            return "Usage: delete <filename>"
        return self.client.delete_file(parts[0])

    def _cmd_search(self, args):
        self._require_login()
        keyword = args.strip()
        if not keyword:
            return "Usage: search <keyword>"
        lines = ["Local cache matches:"]
        cached = self.client.search_cache(keyword)
        lines.extend(f"  {name}" for name in cached) if cached else lines.append("  (none)")
        rows = self.proxy.search_files(self.client.session_id, keyword)
        lines.append("Storage server matches:")
        if not rows:
            lines.append("  (none)")
        for row in rows:
            locations = ", ".join(row["locations"]) if row["locations"] else "none"
            lines.append(f"  {row['name']} owner={row['owner']} permission={row['permission']} "
                         f"locations={locations}")
        return "\n".join(lines)

    def _cmd_ls(self, args):
        session_id = self._require_login()
        rows = self.proxy.list_files(session_id)
        if not rows:
            return "No files found."
        lines = []
        for row in rows:
            replicas = ", ".join(f"{s}={v}" for s, v in row["replicas"].items())
            lines.append(f"{row['name']}  permission={row['permission']}  "
                         f"size={row['size']} bytes  replicas=[{replicas}]")
        return "\n".join(lines)

    def _cmd_clear_cache(self, args):
        return self.client.clear_cache()

    def _cmd_integrity(self, args):
        session_id = self._require_login()
        rows = self.proxy.integrity_check(session_id)
        if not rows:
            return "No files to check."
        lines = []
        for row in rows:
            replicas = ", ".join(f"{s}={v}" for s, v in row["replicas"].items())
            lines.append(f"{row['key']}: {row['result']} [{replicas}]")
        return "\n".join(lines)

    def _cmd_status(self, args):
        data = self.proxy.system_status()
        lines = ["Active clients:"]
        if data["clients"]:
            for client in data["clients"]:
                since = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(client.get("login_time", 0)))
                lines.append(f"  {client.get('client_id')}  user={client.get('username')}  "
                             f"session={client.get('session_id')}  since={since}")
        else:
            lines.append("  (none)")
        lines.append("Storage servers:")
        for name, state in data["servers"].items():
            lines.append(f"  {name}: {state}")
        lines.append("File distribution:")
        if data["files"]:
            for item in data["files"]:
                placement = ", ".join(f"{s}({v})" for s, v in item["replicas"].items())
                lines.append(f"  {item['name']} (owner={item['owner']}): {placement}")
        else:
            lines.append("  (no files)")
        return "\n".join(lines)

    def _cmd_config(self, args):
        cfg = self.proxy.get_config()
        return "\n".join([
            f"Storage server count: {len(cfg['storage_servers'])}",
            f"Maximum client count: {cfg['max_clients']}",
            f"Cache capacity limit: {cfg['cache_size']} files",
            f"Operation timeout threshold: {cfg['operation_timeout']} seconds",
            f"Replicas per file: {cfg['replicas']}",
            f"Maximum file size: {cfg['max_file_size']} bytes",
        ])

    def _cmd_init(self, args):
        return self.proxy.init_system()

    def _cmd_cleanup(self, args):
        if self.client.session_id:
            try:
                self.proxy.logout(self.client.session_id)
            except FSError:
                pass
            self.client.detach()
        return self.proxy.cleanup_system()

    def _cmd_help(self, args):
        return HELP_TEXT


def main():
    shell = Shell()
    shell.run(sys.stdin)


if __name__ == "__main__":
    main()
