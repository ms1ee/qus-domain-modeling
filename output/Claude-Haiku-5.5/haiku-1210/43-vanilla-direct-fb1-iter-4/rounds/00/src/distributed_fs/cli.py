"""Command-line shell reading commands from stdin."""
import shlex
import sys

from distributed_fs.client import Client
from distributed_fs.errors import FSError, NotLoggedIn
from distributed_fs.proxy import Proxy

HELP_TEXT = """Commands:
  login <username> <password>        Log in as a user
  logout                             Log out
  create <filename> <permission>     Create a file (full|writable|readonly|private)
  read <filename>                    Read a file
  write <filename> "<content>"       Write text content to a file
  delete <filename>                  Delete a file
  search <keyword>                   Search local cache and storage servers
  ls [username]                      List files of a user with replica status
  clear-cache                        Clear the local cache
  integrity                          Check replica integrity and repair when possible
  status                             Show sessions, storage servers and file distribution
  config                             Show system configuration
  init                               Initialize system directories
  cleanup                            Delete all user data (config is kept)
  help                               Show this help
  exit                               Log out (if needed) and exit"""


class Shell:
    def __init__(self, proxy=None):
        self.proxy = proxy or Proxy()
        self.client = Client(self.proxy)
        self.running = True

    # ------------------------------------------------------------- dispatch
    def execute(self, line):
        line = line.strip()
        if not line:
            return
        try:
            tokens = shlex.split(line)
        except ValueError as exc:
            print(f"Invalid command syntax: {exc}")
            return
        if not tokens:
            return
        command, args = tokens[0].lower(), tokens[1:]
        handler = getattr(self, "cmd_" + command.replace("-", "_"), None)
        if handler is None:
            print(f"Unknown command: {command}. Type 'help' for usage.")
            return
        try:
            handler(args)
        except FSError as exc:
            print(str(exc))
        except OSError as exc:
            print(f"Error: {exc}")

    def run(self, stream):
        while self.running:
            line = stream.readline()
            if line == "":
                break
            self.execute(line)

    def shutdown(self):
        if self.client.session_id is not None:
            self.client.logout()

    def _require_login(self):
        if self.client.session_id is None:
            raise NotLoggedIn()
        return self.client.session_id

    # ------------------------------------------------------------- commands
    def cmd_help(self, args):
        print(HELP_TEXT)

    def cmd_login(self, args):
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return
        if self.client.session_id is not None:
            print(f"Already logged in as {self.client.username}. Please logout first.")
            return
        _, message = self.client.login(args[0], args[1])
        print(message)

    def cmd_logout(self, args):
        if self.client.session_id is None:
            print("Not logged in.")
            return
        self.client.logout()
        print("Logged out.")

    def cmd_exit(self, args):
        self.shutdown()
        self.running = False
        print("Goodbye.")

    def cmd_create(self, args):
        if len(args) != 2:
            print("Usage: create <filename> <permission>")
            return
        session_id = self._require_login()
        self.proxy.create_file(session_id, args[0], args[1])
        print("File created successfully.")

    def cmd_read(self, args):
        if len(args) != 1:
            print("Usage: read <filename>")
            return
        session_id = self._require_login()
        name = args[0]
        self.proxy.check_access(session_id, name, "read")
        content = self.client.read_file(name)
        print(f"--- Content of {name} ---")
        print(content)

    def cmd_write(self, args):
        if len(args) < 2:
            print('Usage: write <filename> "<content>"')
            return
        session_id = self._require_login()
        name = args[0]
        content = " ".join(args[1:])
        self.proxy.write_file(session_id, name, content)
        self.client.update_cache(name, content)
        print("File written successfully.")

    def cmd_delete(self, args):
        if len(args) != 1:
            print("Usage: delete <filename>")
            return
        session_id = self._require_login()
        self.proxy.delete_file(session_id, args[0])
        self.client.invalidate(args[0])
        print("File deleted successfully.")

    def cmd_search(self, args):
        if len(args) != 1:
            print("Usage: search <keyword>")
            return
        session_id = self._require_login()
        keyword = args[0]
        cached = self.client.search_cache(keyword)
        results = self.proxy.search(session_id, keyword)
        print("Local cache matches:")
        if cached:
            for name in cached:
                print(f"  {name}")
        else:
            print("  (none)")
        print("Storage matches:")
        if results:
            for item in results:
                servers = ", ".join(item["servers"]) or "none"
                print(f"  {item['name']} owner={item['owner']} servers={servers}")
        else:
            print("  (none)")

    def cmd_ls(self, args):
        if len(args) > 1:
            print("Usage: ls [username]")
            return
        session_id = self._require_login()
        owner = args[0] if args else None
        rows = self.proxy.list_files(session_id, owner)
        if not rows:
            print("No files found.")
            return
        print(f"Files of {owner or self.client.username}:")
        for row in rows:
            servers = ", ".join(row["servers"]) or "none"
            print(
                f"  {row['name']:<20} owner={row['owner']:<8} permission={row['permission']:<9} "
                f"size={row['size']:<7} replicas={servers}"
            )

    def cmd_clear_cache(self, args):
        self.client.clear_cache()
        print("Cache cleared.")

    def cmd_integrity(self, args):
        lines = self.proxy.integrity_check()
        if not lines:
            print("No files to check.")
            return
        print("Integrity check results:")
        for line in lines:
            print(f"  {line}")

    def cmd_status(self, args):
        status = self.proxy.status()
        active = status["active_sessions"]
        print(f"Active Sessions: {len(active)} / {status['max_clients']}")
        for session in active:
            print(f"  {session['client_id']} user={session['username']} status={session['status']}")
        if self.client.session_id is not None:
            print(f"Current client: {self.client.client_id} user={self.client.username}")
        print("Storage Servers:")
        for server, state in status["servers"].items():
            print(f"  {server}: {state}")
        print("File Distribution:")
        if not status["files"]:
            print("  (no files)")
        for file_id, servers in status["files"].items():
            print(f"  {file_id}: {', '.join(servers) or 'none'}")

    def cmd_config(self, args):
        cfg = self.proxy.get_config()
        print("System Configuration:")
        print(f"  Storage servers: {cfg['storage_servers']}")
        print(f"  Maximum clients: {cfg['max_clients']}")
        print(f"  Cache capacity limit: {cfg['cache_size']} files")
        print(f"  Operation timeout threshold: {cfg['operation_timeout']} seconds")

    def cmd_init(self, args):
        self.proxy.initialize()
        print("System initialized.")

    def cmd_cleanup(self, args):
        self.proxy.cleanup()
        print("System cleaned up.")


def run(stdin=None):
    shell = Shell()
    stream = stdin or sys.stdin
    try:
        shell.run(stream)
    except KeyboardInterrupt:
        pass
    finally:
        shell.shutdown()
