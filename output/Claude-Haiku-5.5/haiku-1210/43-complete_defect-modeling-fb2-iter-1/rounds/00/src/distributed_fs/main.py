"""Command line entry point: reads commands from stdin until exit or end of input.

Run as: python src/distributed_fs/main.py
"""

import os
import shlex
import sys

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs.client import Client  # noqa: E402
from distributed_fs.common import DFSError, PERMISSION_LEVELS  # noqa: E402
from distributed_fs.proxy import Proxy  # noqa: E402

HELP_TEXT = """Commands:
  login <username> <password>        Log in as a user
  logout                             Log out
  create <filename> <permission>     Create a file (full, writable, readonly, private)
  read <filename>                    Read a file
  write <filename> "<content>"       Write content to a file
  delete <filename>                  Delete a file
  search <keyword>                   Search local cache and storage servers
  ls [username]                      List files of a user and their distribution
  clear-cache                        Clear the local cache
  integrity                          Check and repair replica integrity
  status                             Show clients, storage servers and file distribution
  config                             Show system configuration
  init                               Initialize the directory structure
  cleanup                            Delete user data (configuration is kept)
  help                               Show this help
  exit                               Exit the system"""


def _usage(text):
    print(f"Usage: {text}")


def cmd_login(args, proxy, client):
    if len(args) != 2:
        return _usage("login <username> <password>")
    if client.session_id:
        print(f"Already logged in as {client.username}. Logout first.")
        return
    client.login(args[0], args[1])
    print(f"Login successful. Welcome, {client.username}!")


def cmd_logout(args, proxy, client):
    if not client.session_id:
        print("Not logged in.")
        return
    client.logout()
    print("Logged out.")


def cmd_create(args, proxy, client):
    if len(args) != 2:
        return _usage("create <filename> <permission>")
    if args[1] not in PERMISSION_LEVELS:
        print("Invalid permission level. Use full, writable, readonly or private.")
        return
    client.create_file(args[0], args[1])
    print("File created successfully.")


def cmd_read(args, proxy, client):
    if len(args) != 1:
        return _usage("read <filename>")
    print(client.read_file(args[0]))


def cmd_write(args, proxy, client):
    if len(args) < 2:
        return _usage('write <filename> "<content>"')
    client.write_file(args[0], " ".join(args[1:]))
    print("File written successfully.")


def cmd_delete(args, proxy, client):
    if len(args) != 1:
        return _usage("delete <filename>")
    client.delete_file(args[0])
    print("File deleted successfully.")


def cmd_search(args, proxy, client):
    if len(args) != 1:
        return _usage("search <keyword>")
    local, remote = client.search(args[0])
    print("Local cache matches: " + (", ".join(local) if local else "(none)"))
    if not remote:
        print("Storage server matches: (none)")
        return
    print("Storage server matches:")
    for item in remote:
        access = "accessible" if item["accessible"] else "no access"
        locations = ", ".join(item["locations"]) if item["locations"] else "none"
        print(f"  {item['file_name']} (owner={item['owner']}, locations={locations}, {access})")


def cmd_ls(args, proxy, client):
    if len(args) > 1:
        return _usage("ls [username]")
    owner = args[0] if args else None
    files = client.list_files(owner)
    target = owner or client.username
    if not files:
        print(f"No files found for {target}.")
        return
    print(f"Files of {target}:")
    for item in files:
        dist = ", ".join(f"{s}={st}" for s, st in item["distribution"].items())
        print(f"  {item['file_name']} (size={item['size']} bytes, permission={item['permission']}): {dist}")


def cmd_clear_cache(args, proxy, client):
    client.clear_cache()
    print("Cache cleared.")


def cmd_integrity(args, proxy, client):
    for line in proxy.integrity_check():
        print(line)


def cmd_status(args, proxy, client):
    status = proxy.status()
    active = status["active_clients"]
    print(f"This client: {client.client_id}" + (f" (user={client.username})" if client.session_id else " (not logged in)"))
    print(f"Active clients ({len(active)}/{status['max_clients']}):")
    for rec in active:
        print(f"  {rec['client_id']} user={rec['username']} since={rec['login_time']}")
    print("Storage servers:")
    for name, info in status["servers"].items():
        print(f"  {name}: {info['status']}, {info['files']} file(s)")
    print(f"Total files: {status['total_files']}")
    stats = client.cache_stats()
    print(f"Local cache: {stats['entries']}/{stats['capacity']} entries, "
          f"hits={stats['hits']}, misses={stats['misses']}, hit rate={stats['hit_rate']:.1f}%")


def cmd_config(args, proxy, client):
    cfg = proxy.config_info()
    print(f"Storage server count: {len(cfg['storage_servers'])}")
    print(f"Maximum client count: {cfg['max_clients']}")
    print(f"Cache capacity limit: {cfg['cache_size']} files")
    print(f"Operation timeout threshold: {cfg['operation_timeout']} seconds")
    print(f"Maximum file size: {cfg['max_file_size']} bytes")


def cmd_init(args, proxy, client):
    proxy.init_system()
    print("System initialized.")


def cmd_cleanup(args, proxy, client):
    proxy.cleanup_system()
    client.clear_cache()
    print("System cleaned up.")


def cmd_help(args, proxy, client):
    print(HELP_TEXT)


def cmd_exit(args, proxy, client):
    return False


COMMANDS = {
    "login": cmd_login,
    "logout": cmd_logout,
    "create": cmd_create,
    "read": cmd_read,
    "write": cmd_write,
    "delete": cmd_delete,
    "search": cmd_search,
    "ls": cmd_ls,
    "clear-cache": cmd_clear_cache,
    "integrity": cmd_integrity,
    "status": cmd_status,
    "config": cmd_config,
    "init": cmd_init,
    "cleanup": cmd_cleanup,
    "help": cmd_help,
    "exit": cmd_exit,
}


def dispatch(line, proxy, client):
    """Execute one command line. Returns False when the program should exit."""
    try:
        tokens = shlex.split(line)
    except ValueError as exc:
        print(f"Error: invalid command syntax ({exc})")
        return True
    if not tokens:
        return True
    command = tokens[0].lower()
    handler = COMMANDS.get(command)
    if handler is None:
        print(f"Unknown command: {command}. Type 'help' for the command list.")
        return True
    try:
        result = handler(tokens[1:], proxy, client)
    except DFSError as exc:
        print(str(exc))
        return True
    except OSError as exc:
        print(f"Error: {exc}")
        return True
    return result is not False


def main():
    proxy = Proxy()
    client = Client(proxy)
    print("Distributed File System ready. Type 'help' for commands.")
    try:
        while True:
            sys.stdout.write("dfs> ")
            sys.stdout.flush()
            line = sys.stdin.readline()
            if line == "":
                break
            if not dispatch(line.strip(), proxy, client):
                break
    except KeyboardInterrupt:
        pass
    finally:
        try:
            client.close()
        except OSError:
            pass


if __name__ == "__main__":
    main()
