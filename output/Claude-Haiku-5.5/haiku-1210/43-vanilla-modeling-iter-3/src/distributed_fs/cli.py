"""Command-line interface: reads commands from stdin line by line."""
import shlex
import sys

from distributed_fs.client import Client
from distributed_fs.config import ensure_layout
from distributed_fs.errors import FSError
from distributed_fs.proxy import Proxy

HELP_TEXT = """Commands:
  login <username> <password>
  logout
  create <filename> <full|writable|readonly|private>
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


class CommandInterpreter:
    def __init__(self, proxy, client):
        self.proxy = proxy
        self.client = client
        self.commands = {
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

    def run(self, lines):
        try:
            for raw in lines:
                if not self.execute(raw):
                    break
        finally:
            self.shutdown()

    def execute(self, raw):
        """Execute one command line. Returns False when the session should end."""
        line = raw.strip()
        if not line:
            return True
        if line.lower() == "exit":
            return False
        try:
            args = shlex.split(line)
        except ValueError:
            print("Invalid command: unmatched quotation mark.")
            return True
        if not args:
            return True
        command = args[0].lower()
        params = args[1:]
        handler = self.commands.get(command)
        if handler is None:
            print(f"Unknown command: {command}. Type 'help' for usage.")
            return True
        try:
            handler(params)
        except FSError as exc:
            print(str(exc))
        except Exception as exc:  # keep the interactive loop alive
            print(f"Error: {exc}")
        sys.stdout.flush()
        return True

    def shutdown(self):
        if self.client.session_id is not None:
            try:
                self.client.logout()
            except FSError:
                pass

    def _need_login(self):
        if self.client.session_id is None:
            raise FSError("Not logged in. Please login first.")

    def cmd_help(self, params):
        print(HELP_TEXT)

    def cmd_login(self, params):
        if len(params) != 2:
            print("Usage: login <username> <password>")
            return
        self.client.login(params[0], params[1])
        print("Login successful.")

    def cmd_logout(self, params):
        if self.client.session_id is None:
            print("Not logged in.")
            return
        self.client.logout()
        print("Logout successful.")

    def cmd_create(self, params):
        if len(params) != 2:
            print("Usage: create <filename> <permission>")
            return
        self._need_login()
        self.client.create_file(params[0], params[1])
        print("File created successfully.")

    def cmd_read(self, params):
        if len(params) != 1:
            print("Usage: read <filename>")
            return
        self._need_login()
        name = params[0]
        content = self.client.read_file(name)
        print(f"--- Content of {name} ---")
        print(content)

    def cmd_write(self, params):
        if len(params) < 2:
            print('Usage: write <filename> "<content>"')
            return
        self._need_login()
        content = " ".join(params[1:])
        self.client.write_file(params[0], content)
        print("File written successfully.")

    def cmd_delete(self, params):
        if len(params) != 1:
            print("Usage: delete <filename>")
            return
        self._need_login()
        self.client.delete_file(params[0])
        print("File deleted successfully.")

    def cmd_search(self, params):
        if len(params) != 1:
            print("Usage: search <keyword>")
            return
        self._need_login()
        keyword = params[0]
        result = self.client.search(keyword)
        print(f"Search results for '{keyword}':")
        print("  Local cache: " + (", ".join(result["cache"]) if result["cache"] else "none"))
        print("  Storage servers:")
        if not result["servers"]:
            print("    none")
        for item in result["servers"]:
            locations = ",".join(item["locations"]) or "none"
            print(f"    {item['key']}  owner={item['owner']} "
                  f"permission={item['permission']} locations={locations}")

    def cmd_ls(self, params):
        if len(params) > 1:
            print("Usage: ls [username]")
            return
        self._need_login()
        owner = params[0] if params else self.client.username
        files = self.client.list_files(owner)
        print(f"Files of {owner}:")
        if not files:
            print("  (no files)")
        for item in files:
            replicas = ",".join(item["locations"]) or "none"
            print(f"  {item['name']:<20} permission={item['permission']} "
                  f"size={item['size']} replicas={replicas} status={item['distribution']}")

    def cmd_clear_cache(self, params):
        self.client.clear_cache()
        print("Cache cleared.")

    def cmd_integrity(self, params):
        report = self.proxy.integrity_check()
        if not report:
            print("No files to check.")
            return
        print("Integrity report:")
        for item in report:
            replicas = ", ".join(f"{srv}={state}" for srv, state in item["replicas"].items())
            print(f"  {item['file']}: {item['status']} [{replicas}]")

    def cmd_status(self, params):
        info = self.proxy.status()
        print(f"Active Sessions: {info['active_sessions']} / {info['max_clients']}")
        print("Storage Servers:")
        for srv in info["servers"]:
            print(f"  {srv['id']}: {srv['status']} ({srv['files']} files)")
        print("File Distribution:")
        if not info["files"]:
            print("  (no files)")
        for item in info["files"]:
            locations = ",".join(item["locations"]) or "none"
            print(f"  {item['key']}  owner={item['owner']} "
                  f"permission={item['permission']} locations={locations}")

    def cmd_config(self, params):
        cfg = self.proxy.system_config
        print("System Configuration:")
        print(f"  Storage servers: {len(cfg['storage_servers'])} "
              f"({', '.join(cfg['storage_servers'])})")
        print(f"  Max clients: {cfg['max_clients']}")
        print(f"  Cache capacity limit: {cfg['cache_size']} files")
        print(f"  Operation timeout: {int(cfg['operation_timeout'])} seconds")

    def cmd_init(self, params):
        ensure_layout()
        print("System initialized.")

    def cmd_cleanup(self, params):
        self.proxy.cleanup()
        self.client.forget_session()
        print("System cleaned up.")


def main():
    proxy = Proxy()
    client = Client(proxy)
    interpreter = CommandInterpreter(proxy, client)
    interpreter.run(sys.stdin)
    return 0
