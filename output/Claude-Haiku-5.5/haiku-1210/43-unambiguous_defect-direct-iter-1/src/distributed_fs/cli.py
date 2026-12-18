"""Command line interface: reads commands line by line from stdin."""
import shlex
import sys

from distributed_fs.client import Client
from distributed_fs.errors import FSError
from distributed_fs.proxy import Proxy
from distributed_fs.settings import cleanup_user_data, ensure_default_configs, ensure_directories

HELP_TEXT = """Commands:
  login <username> <password>        Log in to the system
  logout                             Log out of the current session
  create <filename> <permission>     Create a file (full, writable, readonly, private)
  read <filename>                    Read a file (shows file details)
  write <filename> "<content>"       Write text content to a file
  delete <filename>                  Delete a file
  search <keyword>                   Search local cache and storage servers
  ls [username]                      List files and their distribution status
  clear-cache                        Clear the local cache
  integrity                          Check data integrity and repair replicas
  status                             Show active clients, storage servers and file distribution
  config                             Show system configuration
  init                               Initialize system directories and configuration
  cleanup                            Delete user data (configuration is preserved)
  help                               Show this help
  logout / exit                      Log out / exit the system"""


class CLI:
    def __init__(self, proxy=None):
        self.proxy = proxy if proxy is not None else Proxy()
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

    # ------------------------------------------------------------------ core
    def _require_login(self):
        if self.client.session_id is None:
            raise FSError("Please login first.")

    def run(self, stream):
        interactive = hasattr(stream, "isatty") and stream.isatty()
        while True:
            if interactive:
                print("dfs> ", end="", flush=True)
            line = stream.readline()
            if not line:
                break
            line = line.strip()
            if not line:
                continue
            try:
                if not self.dispatch(line):
                    break
            except FSError as error:
                print(error)
            except Exception as error:  # keep the session alive on unexpected errors
                print("Error: {}".format(error))

    def dispatch(self, line):
        """Execute one command line. Returns False when the program should exit."""
        try:
            tokens = shlex.split(line)
        except ValueError:
            print("Invalid command syntax (check quotes).")
            return True
        if not tokens:
            return True
        command = tokens[0].lower()
        args = tokens[1:]
        if command in ("exit", "quit"):
            self.shutdown()
            print("Goodbye.")
            return False
        handler = self.commands.get(command)
        if handler is None:
            print("Unknown command: {}. Type 'help' for available commands.".format(command))
            return True
        handler(args)
        return True

    def shutdown(self):
        if self.client.session_id is not None:
            self.client.logout()

    # -------------------------------------------------------------- handlers
    def _cmd_help(self, args):
        print(HELP_TEXT)

    def _cmd_login(self, args):
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return
        if self.client.session_id is not None:
            print("Already logged in as {}. Please logout first.".format(self.client.username))
            return
        print(self.client.login(args[0], args[1]))

    def _cmd_logout(self, args):
        if self.client.session_id is None:
            print("Not logged in.")
            return
        print(self.client.logout())

    def _cmd_create(self, args):
        self._require_login()
        if len(args) != 2:
            print("Usage: create <filename> <permission>")
            return
        print(self.client.create_file(args[0], args[1].lower()))

    def _cmd_read(self, args):
        self._require_login()
        if len(args) != 1:
            print("Usage: read <filename>")
            return
        content = self.client.read_file(args[0])
        info = self.proxy.file_info(self.client.session_id, args[0])
        source = "cache" if self.client.last_read_hit else "storage"
        print("--- {} | owner: {} | permission: {} | size: {} bytes | source: {} ---".format(
            info["file"], info["owner"], info["permission"], info["size"], source))
        print(content)

    def _cmd_write(self, args):
        self._require_login()
        if not args:
            print('Usage: write <filename> "<content>"')
            return
        content = " ".join(args[1:])
        print(self.client.write_file(args[0], content))

    def _cmd_delete(self, args):
        self._require_login()
        if len(args) != 1:
            print("Usage: delete <filename>")
            return
        print(self.client.delete_file(args[0]))

    def _cmd_search(self, args):
        self._require_login()
        if len(args) != 1:
            print("Usage: search <keyword>")
            return
        results = self.client.search(args[0])
        if not results:
            print("No matching files found.")
            return
        for item in results:
            print("{} | owner={} | location={}".format(item["file"], item["owner"], item["location"]))

    def _cmd_ls(self, args):
        self._require_login()
        owner = args[0] if args else None
        files = self.proxy.list_files(self.client.session_id, owner)
        if not files:
            print("No files found.")
            return
        replica_count = int(self.proxy.system_config.get("replica_count", 2))
        print("{:<24} {:<12} {:<10} {:>8}  {}".format("FILE", "OWNER", "PERMISSION", "SIZE", "DISTRIBUTION"))
        for item in files:
            servers = item["servers"]
            distribution = "{}/{} ({})".format(len(servers), replica_count,
                                              ", ".join(servers) if servers else "none")
            print("{:<24} {:<12} {:<10} {:>8}  {}".format(
                item["file"], item["owner"], item["permission"], item["size"], distribution))

    def _cmd_clear_cache(self, args):
        print(self.client.clear_cache())

    def _cmd_integrity(self, args):
        results = self.proxy.integrity(self.client.session_id)
        if not results:
            print("No files to check.")
            return
        for item in results:
            replicas = ", ".join("{}={}".format(s, state) for s, state in sorted(item["replicas"].items()))
            print("{}: {} [{}]".format(item["identifier"], item["status"], replicas))

    def _cmd_status(self, args):
        status = self.proxy.status()
        clients = status["clients"]
        print("Active clients: {}/{}".format(len(clients), status["max_clients"]))
        for client in clients:
            print("  client {} | user={} | session={} | cache={}".format(
                client["client_id"], client["username"], str(client["session_id"])[:8],
                client["cache_dir"]))
        print("Storage servers:")
        for name, info in status["servers"].items():
            print("  {}: {} (files: {})".format(name, info["status"], info["files"]))
        print("File distribution:")
        if not status["files"]:
            print("  (no files)")
        for ident, servers in status["files"].items():
            print("  {}: {}".format(ident, ", ".join(servers) if servers else "none"))

    def _cmd_config(self, args):
        config = self.proxy.get_config()
        print("Storage servers: {} ({})".format(
            config["storage_server_count"], ", ".join(self.proxy.storage.servers)))
        print("Maximum clients: {}".format(config["max_clients"]))
        print("Cache capacity limit: {} files".format(config["cache_size"]))
        print("Operation timeout: {} seconds".format(config["operation_timeout"]))

    def _cmd_init(self, args):
        ensure_directories()
        ensure_default_configs()
        print("System initialized.")

    def _cmd_cleanup(self, args):
        cleanup_user_data()
        print("System data cleaned up. Configuration files were preserved.")


def main():
    ensure_directories()
    ensure_default_configs()
    cli = CLI()
    try:
        cli.run(sys.stdin)
    except KeyboardInterrupt:
        print()
    finally:
        cli.shutdown()
    return 0
