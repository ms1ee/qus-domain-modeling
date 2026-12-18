"""Command-line interface reading commands from stdin."""
import shlex
import sys

from distributed_fs.client import Client
from distributed_fs.errors import FSError
from distributed_fs.proxy import Proxy

HELP_TEXT = """Commands:
  login <username> <password>          Log in to the system
  logout                               Log out
  create <filename> <permission>       Create a file (full|writable|readonly|private)
  read <filename>                      Read a file
  write <filename> "<content>"         Write text content to a file
  delete <filename>                    Delete a file
  search <keyword>                     Search local cache and storage servers
  ls [username]                        List files of a user and their distribution
  clear-cache                          Clear the local cache
  integrity                            Check data integrity of all files
  status                               Show clients, storage servers and file distribution
  config                               Show system configuration
  init                                 Initialize the system directories
  cleanup                              Delete user data (keeps config/)
  help                                 Show this help
  exit                                 Exit the system"""


class Shell:
    def __init__(self):
        self.proxy = Proxy()
        self.client = Client(self.proxy)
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

    def execute(self, line):
        """Run one command line. Returns False when the session should end."""
        try:
            tokens = shlex.split(line)
        except ValueError as exc:
            print(f"Error: invalid command syntax ({exc}).")
            return True
        if not tokens:
            return True
        name, args = tokens[0].lower(), tokens[1:]
        if name in ("exit", "quit"):
            return False
        handler = self.commands.get(name)
        if handler is None:
            print(f"Unknown command: {name}. Type 'help' for usage.")
            return True
        try:
            handler(args)
        except FSError as exc:
            print(exc.message)
        except OSError as exc:
            print(f"Error: {exc}")
        return True

    def shutdown(self):
        if self.client.session_id:
            try:
                self.client.logout()
            except FSError:
                pass

    @staticmethod
    def _usage(text):
        print(f"Usage: {text}")

    # ------------------------------------------------------------ commands
    def cmd_help(self, args):
        print(HELP_TEXT)

    def cmd_login(self, args):
        if len(args) != 2:
            return self._usage("login <username> <password>")
        if self.client.session_id:
            print(f"Already logged in as {self.client.username}. Logout first.")
            return
        self.client.login(args[0], args[1])
        print(f"Login successful. Welcome, {args[0]}!")

    def cmd_logout(self, args):
        self.client.logout()
        print("Logout successful.")

    def cmd_create(self, args):
        if len(args) != 2:
            return self._usage("create <filename> <permission>")
        self.client.create_file(args[0], args[1])
        print("File created successfully.")

    def cmd_read(self, args):
        if len(args) != 1:
            return self._usage("read <filename>")
        print(self.client.read_file(args[0]))

    def cmd_write(self, args):
        if len(args) < 2:
            return self._usage('write <filename> "<content>"')
        content = " ".join(args[1:]).replace("\\n", "\n")
        self.client.write_file(args[0], content)
        print("File written successfully.")

    def cmd_delete(self, args):
        if len(args) != 1:
            return self._usage("delete <filename>")
        self.client.delete_file(args[0])
        print("File deleted successfully.")

    def cmd_search(self, args):
        if len(args) != 1:
            return self._usage("search <keyword>")
        local, remote = self.client.search(args[0])
        print("Local cache matches:")
        if not local:
            print("  (none)")
        for name in local:
            print(f"  {name}")
        print("Storage matches:")
        if not remote:
            print("  (none)")
        for item in remote:
            print(f"  {item['name']:<20} owner={item['owner']:<8} "
                  f"permission={item['permission']:<9} servers={', '.join(item['locations'])}")

    def cmd_ls(self, args):
        if len(args) > 1:
            return self._usage("ls [username]")
        files = self.client.list_files(args[0] if args else None)
        if not files:
            print("No files found.")
            return
        for item in files:
            print(f"{item['name']:<20} owner={item['owner']:<8} "
                  f"permission={item['permission']:<9} servers={', '.join(item['locations'])}")

    def cmd_clear_cache(self, args):
        self.client.clear_cache()
        print("Cache cleared.")

    def cmd_integrity(self, args):
        report = self.proxy.integrity_check()
        if not report:
            print("No files to check.")
            return
        for item in report:
            replicas = ", ".join(f"{s}={v}" for s, v in sorted(item["replicas"].items()))
            print(f"{item['file_id']}: {item['consistency']} [{replicas}]")

    def cmd_status(self, args):
        st = self.proxy.status()
        print("Active clients:")
        if not st["active_clients"]:
            print("  (none)")
        for c in st["active_clients"]:
            print(f"  {c['client_id']}  user={c['username']}  since={c['login_time']}")
        print("Storage servers:")
        for name, info in st["servers"].items():
            print(f"  {name}: {info['health']} ({info['file_count']} files)")
        print("File distribution:")
        if not st["files"]:
            print("  (no files)")
        for f in st["files"]:
            print(f"  {f['file_id']} [{f['permission']}] -> {', '.join(f['locations'])}")

    def cmd_config(self, args):
        cfg = self.proxy.config_info()
        print(f"Storage server count: {cfg['storage_server_count']}")
        print(f"Maximum clients: {cfg['max_clients']}")
        print(f"Cache capacity limit: {cfg['cache_size']} files")
        print(f"Operation timeout: {cfg['operation_timeout']} seconds")

    def cmd_init(self, args):
        self.proxy.init_system()
        print("System initialized successfully.")

    def cmd_cleanup(self, args):
        self.proxy.cleanup()
        print("System data cleaned up.")


def run():
    shell = Shell()
    interactive = sys.stdin.isatty()
    try:
        while True:
            if interactive:
                sys.stdout.write("dfs> ")
                sys.stdout.flush()
            line = sys.stdin.readline()
            if line == "":
                break
            line = line.strip()
            if not line:
                continue
            if not shell.execute(line):
                break
    except KeyboardInterrupt:
        pass
    finally:
        shell.shutdown()
    return 0
