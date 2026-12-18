"""Interactive command interface reading commands line by line from stdin."""
import shlex
import sys

from distributed_fs import settings
from distributed_fs.client import Client
from distributed_fs.errors import FileSystemError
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


class Shell:
    def __init__(self):
        settings.ensure_layout()
        self.proxy = Proxy()
        self.client = Client(self.proxy)
        self.session_id = None
        self.username = None
        self._commands = {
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

    # ------------------------------------------------------------ main loop
    def run(self, stream=None):
        stream = stream or sys.stdin
        interactive = False
        try:
            interactive = stream.isatty()
        except (AttributeError, ValueError):
            pass
        while True:
            if interactive:
                print("> ", end="", flush=True)
            line = stream.readline()
            if line == "":
                break
            line = line.strip()
            if not line:
                continue
            if not self.execute(line):
                break
        self._shutdown()

    def execute(self, line):
        """Run one command. Returns False when the shell should stop."""
        try:
            tokens = shlex.split(line)
        except ValueError:
            print("Invalid command syntax.")
            return True
        if not tokens:
            return True
        command, args = tokens[0].lower(), tokens[1:]
        handler = self._commands.get(command)
        if handler is None:
            print(f"Unknown command: {command}. Type 'help' for usage.")
            return True
        try:
            return handler(args) is not False
        except FileSystemError as exc:
            print(str(exc))
        except Exception as exc:  # keep the shell alive on unexpected errors
            print(f"Error: {exc}")
        return True

    def _require_login(self):
        if self.session_id is None:
            raise FileSystemError("Please login first.")

    def _shutdown(self):
        if self.session_id is not None:
            try:
                self.proxy.logout(self.session_id)
            except FileSystemError:
                pass
            self._clear_identity()

    def _clear_identity(self):
        self.session_id = None
        self.username = None
        self.client.set_session(None, None)

    # ------------------------------------------------------------ commands
    def cmd_help(self, args):
        print(HELP_TEXT)

    def cmd_login(self, args):
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return
        if self.session_id is not None:
            print(f"Already logged in as {self.username}. Please logout first.")
            return
        username, password = args
        session_id = self.proxy.login(username, password)
        self.session_id = session_id
        self.username = username
        self.client.set_session(session_id, username)
        print(f"Login successful. Welcome, {username}.")

    def cmd_logout(self, args):
        self._require_login()
        try:
            self.proxy.logout(self.session_id)
        finally:
            self._clear_identity()
        print("Logged out successfully.")

    def cmd_create(self, args):
        if len(args) != 2:
            print("Usage: create <filename> <permission>")
            return
        self._require_login()
        name, level = args
        self.proxy.create_file(self.session_id, name, level)
        self.client.invalidate(name)
        print("File created successfully.")

    def cmd_read(self, args):
        if len(args) != 1:
            print("Usage: read <filename>")
            return
        self._require_login()
        name = args[0]
        client = self.client
        if client.has_cached(name):
            info = self.proxy.authorize(self.session_id, "read", name)
            if client.version_of(name) != info["version"]:
                client.invalidate(name)
        else:
            info = self.proxy.get_version(self.session_id, name)
        content = client.read_file(name)
        client.remember_version(name, info["version"])
        print(content)

    def cmd_write(self, args):
        if not args:
            print('Usage: write <filename> "<content>"')
            return
        self._require_login()
        name = args[0]
        content = " ".join(args[1:])
        info = self.proxy.write_file(self.session_id, name, content)
        self.client.store(name, content)
        self.client.remember_version(name, info["version"])
        print("File written successfully.")

    def cmd_delete(self, args):
        if len(args) != 1:
            print("Usage: delete <filename>")
            return
        self._require_login()
        name = args[0]
        self.proxy.delete_file(self.session_id, name)
        self.client.invalidate(name)
        print("File deleted successfully.")

    def cmd_search(self, args):
        if len(args) != 1:
            print("Usage: search <keyword>")
            return
        self._require_login()
        keyword = args[0]
        local = self.client.search_cache(keyword)
        remote = self.proxy.search(self.session_id, keyword)
        for name in local:
            print(f"[cache] {name}")
        for item in remote:
            locations = ",".join(item["locations"]) or "none"
            print(f"{item['file_id']} owner={item['owner']} locations={locations} "
                  f"permission={item['permission']}")
        if not local and not remote:
            print("No files found.")

    def cmd_ls(self, args):
        self._require_login()
        username = args[0] if args else self.username
        entries = self.proxy.list_files(self.session_id, username)
        if not entries:
            print(f"No files found for user {username}.")
            return
        for entry in entries:
            replicas = ", ".join(f"{server}={state}" for server, state in entry["replicas"].items())
            print(f"{entry['name']} owner={entry['owner']} size={entry['size']}B "
                  f"permission={entry['permission']} replicas: {replicas}")

    def cmd_clear_cache(self, args):
        self.client.clear_cache()
        print("Cache cleared.")

    def cmd_integrity(self, args):
        results = self.proxy.integrity_check()
        if not results:
            print("No files to check.")
            return
        consistent = 0
        for result in results:
            replicas = ", ".join(f"{server}={state}" for server, state in result["replicas"].items())
            recovered = (f" recovered={','.join(result['recovered'])}" if result["recovered"] else "")
            print(f"{result['file_id']}: replicas [{replicas}] consistency={result['status']}{recovered}")
            if result["status"] == "CONSISTENT":
                consistent += 1
        print(f"Checked {len(results)} file(s): {consistent} consistent.")

    def cmd_status(self, args):
        info = self.proxy.status()
        active = info["active_clients"]
        print(f"Active clients: {len(active)}/{info['max_clients']}")
        for client in active:
            print(f"  {client['client_id']} user={client['username']} "
                  f"session={client['session_id']} login_time={client['login_time']}")
        print("Storage servers:")
        for server, state in info["storage_servers"].items():
            count = info["distribution"].get(server)
            extra = f", files={count}" if count is not None else ""
            print(f"  {server}: {state}{extra}")
        print(f"Total files: {info['file_count']}")
        print(f"Local cache hit rate: {self.client.cache_hit_rate:.0%}")

    def cmd_config(self, args):
        cfg = self.proxy.system_config
        print(f"Storage servers: {cfg['storage_server_count']} ({', '.join(cfg['storage_servers'])})")
        print(f"Max clients: {cfg['max_clients']}")
        print(f"Cache capacity limit: {cfg['cache_size']} files")
        print(f"Operation timeout: {cfg['operation_timeout']} seconds")
        print(f"Max file size: {int(cfg['max_file_size']) // 1024} KB")

    def cmd_init(self, args):
        self.proxy.init_system()
        print("System initialized.")

    def cmd_cleanup(self, args):
        self.proxy.cleanup_system()
        self.client.clear_cache()
        print("System cleaned up.")

    def cmd_exit(self, args):
        self._shutdown()
        print("Goodbye.")
        return False


def main():
    shell = Shell()
    shell.run()
    return 0
