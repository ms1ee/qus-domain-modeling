"""Command line interface reading commands from stdin."""
import shlex
import sys

from distributed_fs.client import Client
from distributed_fs.errors import FSError
from distributed_fs.proxy import Proxy

HELP_TEXT = """Commands:
  login <username> <password>          log in as a user
  logout                               log out
  create <filename> <permission>       create a file (full|writable|readonly|private)
  read <filename>                      read a file
  write <filename> "<content>"         write text content to a file
  delete <filename>                    delete a file
  search <keyword>                     search visible files by name
  ls [username]                        list a user's files and their locations
  clear-cache                          clear the local cache
  integrity                            check and repair replica consistency
  status                               show clients, storage servers and distribution
  config                               show system configuration
  init                                 create the system directory structure
  cleanup                              delete user data (keeps config/)
  help                                 show this help
  exit                                 exit the program"""


def _tokenize(line):
    try:
        return shlex.split(line), False
    except ValueError:
        return line.split(), True


class Shell:
    def __init__(self):
        self.proxy = Proxy()
        self.client = Client(self.proxy)
        self.commands = {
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
        }

    def run_line(self, line):
        """Execute one command line. Returns False when the program should exit."""
        tokens, fallback = _tokenize(line)
        if not tokens:
            return True
        command = tokens[0].lower()
        args = tokens[1:]
        if command in ("exit", "quit"):
            return False
        if command == "write":
            self._cmd_write(args, fallback)
            return True
        handler = self.commands.get(command)
        if handler is None:
            print(f"Unknown command: {command}. Type 'help' for usage.")
            return True
        handler(args)
        return True

    def shutdown(self):
        self.client.close()

    # ----- handlers -----
    def _cmd_help(self, args):
        print(HELP_TEXT)

    def _cmd_login(self, args):
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return
        self.client.login(args[0], args[1])
        print(f"Login successful. Welcome, {args[0]}.")

    def _cmd_logout(self, args):
        self.client.logout()
        print("Logged out.")

    def _cmd_create(self, args):
        if len(args) != 2:
            print("Usage: create <filename> <full|writable|readonly|private>")
            return
        self.client.create_file(args[0], args[1])
        print("File created successfully.")

    def _cmd_read(self, args):
        if len(args) != 1:
            print("Usage: read <filename>")
            return
        content = self.client.read_file(args[0])
        print(content)

    def _cmd_write(self, args, fallback=False):
        if len(args) < 2:
            print('Usage: write <filename> "<content>"')
            return
        content = " ".join(args[1:])
        if fallback and len(content) >= 2 and content[0] == content[-1] == '"':
            content = content[1:-1]
        self.client.write_file(args[0], content)
        print("File written successfully.")

    def _cmd_delete(self, args):
        if len(args) != 1:
            print("Usage: delete <filename>")
            return
        self.client.delete_file(args[0])
        print("File deleted successfully.")

    def _print_locations(self, item):
        locations = list(item.get("locations", []))
        if item.get("cached"):
            locations.insert(0, "cache")
        return ",".join(locations) if locations else "none"

    def _cmd_search(self, args):
        if len(args) != 1:
            print("Usage: search <keyword>")
            return
        results = self.client.search(args[0])
        if not results:
            print("No matching files found.")
            return
        for item in results:
            print(f"{item['file']}  owner={item['owner']}  permission={item['permission']}  "
                  f"locations={self._print_locations(item)}")

    def _cmd_ls(self, args):
        if len(args) > 1:
            print("Usage: ls [username]")
            return
        target = args[0] if args else None
        files = self.client.list_files(target)
        label = target or self.client.username
        print(f"Files of {label}:")
        if not files:
            print("  (no files)")
            return
        for item in files:
            print(f"  {item['name']}  owner={item['owner']}  permission={item['permission']}  "
                  f"size={item['size']}  locations={self._print_locations(item)}")

    def _cmd_clear_cache(self, args):
        self.client.clear_cache()
        print("Cache cleared.")

    def _cmd_integrity(self, args):
        results = self.proxy.integrity()
        if not results:
            print("No files to check.")
            return
        for item in results:
            replicas = ", ".join(f"{s}={st}" for s, st in sorted(item["replicas"].items()))
            print(f"{item['file']}: {item['status']} [{replicas}]")
        print("Integrity check complete.")

    def _cmd_status(self, args):
        st = self.proxy.status()
        print("Active clients:")
        if not st["clients"]:
            print("  (none)")
        for c in st["clients"]:
            print(f"  user={c.get('username')} client={c.get('client_id')} "
                  f"session={c.get('session_id')} status={c.get('status')} login={c.get('login_time')}")
        print("Storage servers:")
        for server, state in st["servers"].items():
            print(f"  {server}: {state}")
        print("File distribution:")
        if not st["distribution"]:
            print("  (no files)")
        for file_id, info in st["distribution"].items():
            servers = ", ".join(info["servers"]) or "none"
            print(f"  {file_id}: owner={info['owner']} servers={servers}")

    def _cmd_config(self, args):
        cfg = self.proxy.config()
        servers = cfg.get("storage_servers", [])
        print("System configuration:")
        print(f"  Storage servers: {len(servers)} ({', '.join(servers)})")
        print(f"  Maximum clients: {cfg.get('max_clients')}")
        print(f"  Cache capacity: {cfg.get('cache_size')} files")
        print(f"  Operation timeout: {cfg.get('operation_timeout')} seconds")

    def _cmd_init(self, args):
        self.proxy.init()
        print("System initialized.")

    def _cmd_cleanup(self, args):
        self.proxy.cleanup()
        self.client.clear_cache()
        print("System cleaned up.")


def main():
    try:
        shell = Shell()
    except Exception as e:  # startup failure
        print(f"Error: {e}")
        return 1
    interactive = sys.stdin.isatty()
    try:
        while True:
            if interactive:
                print("dfs> ", end="", flush=True)
            line = sys.stdin.readline()
            if not line:
                break
            line = line.strip()
            if not line:
                continue
            try:
                if not shell.run_line(line):
                    break
            except FSError as e:
                print(str(e))
            except Exception as e:
                print(f"Error: {e}")
            sys.stdout.flush()
    finally:
        shell.shutdown()
        sys.stdout.flush()
    return 0
