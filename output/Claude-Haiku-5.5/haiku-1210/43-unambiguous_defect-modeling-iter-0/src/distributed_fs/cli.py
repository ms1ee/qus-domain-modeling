"""Command line interface reading commands from stdin."""
import shlex
import sys

from distributed_fs.client import Client
from distributed_fs.errors import ProxyError
from distributed_fs.proxy import Proxy

HELP_TEXT = """Commands:
  login <username> <password>        Log in to the system
  logout                             Log out of the current session
  create <filename> <permission>     Create a file (full | writable | readonly | private)
  read <filename>                    Read a file and show its details
  write <filename> "<content>"       Write text content to a file
  delete <filename>                  Delete a file
  search <keyword>                   Search local cache and storage servers
  ls [username]                      List files of a user and their distribution
  clear-cache                        Clear the local cache
  integrity                          Check integrity and replica consistency
  status                             Show active clients, storage servers and distribution
  config                             Show system configuration
  init                               Create system directory structure
  cleanup                            Delete user data (configuration is kept)
  help                               Show this help
  exit                               Log out (if needed) and exit"""


def _usage(text):
    print(f"Usage: {text}")


def cmd_help(client, proxy, args):
    print(HELP_TEXT)


def cmd_login(client, proxy, args):
    if len(args) != 2:
        return _usage("login <username> <password>")
    if client.is_logged_in():
        print(f"Already logged in as {client.username}. Please logout first.")
        return
    client.login(args[0], args[1])
    print(f"Login successful. Welcome, {client.username}!")


def cmd_logout(client, proxy, args):
    if not client.is_logged_in():
        print("Not logged in.")
        return
    client.logout()
    print("Logged out.")


def cmd_create(client, proxy, args):
    if len(args) != 2:
        return _usage("create <filename> <permission>")
    client.create_file(args[0], args[1])
    print("File created successfully.")


def cmd_read(client, proxy, args):
    if len(args) != 1:
        return _usage("read <filename>")
    content = client.read_file(args[0])
    info = client.file_info(args[0])
    replicas = ", ".join(info["replicas"]) or "none"
    print(f"--- {info['file_name']} | owner: {info['owner']} | permission: {info['permission']} "
          f"| size: {info['size']} bytes | replicas: {replicas} ---")
    print(content)


def cmd_write(client, proxy, args):
    if len(args) < 2:
        return _usage('write <filename> "<content>"')
    client.write_file(args[0], " ".join(args[1:]))
    print("File written successfully.")


def cmd_delete(client, proxy, args):
    if len(args) != 1:
        return _usage("delete <filename>")
    client.delete_file(args[0])
    print("File deleted successfully.")


def cmd_search(client, proxy, args):
    if len(args) != 1:
        return _usage("search <keyword>")
    result = client.search_files(args[0])
    if not result["cache"] and not result["storage"]:
        print("No matching files found.")
        return
    for name in result["cache"]:
        print(f"  {name}  [location: local cache]")
    for item in result["storage"]:
        locations = ", ".join(item["locations"]) or "-"
        print(f"  {item['file_name']}  owner={item['owner']} permission={item['permission']} "
              f"locations={locations}")


def cmd_ls(client, proxy, args):
    if len(args) > 1:
        return _usage("ls [username]")
    owner = args[0] if args else client.username
    rows = client.list_files(owner)
    if not rows:
        print(f"No files visible for {owner}.")
        return
    print(f"Files of {owner}:")
    for row in rows:
        replicas = " ".join(f"{server}={'yes' if ok else 'no'}" for server, ok in row["replicas"].items())
        print(f"  {row['file_name']:<24} permission={row['permission']:<9} "
              f"size={row['size']:<8} replicas: {replicas}")


def cmd_clear_cache(client, proxy, args):
    client.clear_cache()
    print("Cache cleared.")


def cmd_integrity(client, proxy, args):
    results = client.integrity_check()
    if not results:
        print("No files to check.")
        return
    print(f"Integrity check of {len(results)} file(s):")
    for item in results:
        statuses = ", ".join(f"{server}={state}" for server, state in item["statuses"].items())
        print(f"  {item['file_name']} (owner: {item['owner']}): {item['overall']} | {statuses}")


def cmd_status(client, proxy, args):
    info = client.status()
    print("Active clients:")
    if not info["active_clients"]:
        print("  (none)")
    for item in info["active_clients"]:
        print(f"  {item['client_id']} | user: {item['username']} | since: {item['login_time']}")
    print(f"Active client limit: {info['max_clients']}")
    print("Storage servers:")
    for server in info["storage_servers"]:
        print(f"  {server['name']} | {server['status']} | {server['path']} | files: {server['files']}")
    print(f"Total files: {info['total_files']}")


def cmd_config(client, proxy, args):
    info = client.config_info()
    print("System configuration:")
    print(f"  Storage servers:          {info['storage_server_count']} ({', '.join(info['storage_servers'])})")
    print(f"  Maximum clients:          {info['max_clients']}")
    print(f"  Cache capacity (files):   {info['cache_size']}")
    print(f"  Operation timeout (s):    {info['operation_timeout']}")
    print(f"  Maximum file size (bytes): {info['max_file_size']}")


def cmd_init(client, proxy, args):
    client.init_system()
    print("System initialized.")


def cmd_cleanup(client, proxy, args):
    client.cleanup_system()
    print("System cleaned up.")


def cmd_exit(client, proxy, args):
    if client.is_logged_in():
        client.logout()
    print("Goodbye.")
    return False


COMMANDS = {
    "help": cmd_help,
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
    "exit": cmd_exit,
}


def _dispatch(client, proxy, line):
    """Execute one command line. Returns False when the program should stop."""
    try:
        tokens = shlex.split(line)
    except ValueError:
        print("Invalid command syntax: unbalanced quotes.")
        return True
    if not tokens:
        return True
    command = tokens[0].lower()
    handler = COMMANDS.get(command)
    if handler is None:
        print(f"Unknown command: {command}. Type 'help' for a list of commands.")
        return True
    return handler(client, proxy, tokens[1:]) is not False


def main():
    try:
        proxy = Proxy()
    except OSError as exc:
        print(f"Failed to start system: {exc}")
        return 1
    client = Client(proxy)
    interactive = sys.stdin.isatty()
    print("Simplified Distributed File System ready. Type 'help' for a list of commands.")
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
        try:
            keep_running = _dispatch(client, proxy, line)
        except ProxyError as exc:
            print(exc.message)
            keep_running = True
        except OSError as exc:
            print(f"System error: {exc}")
            keep_running = True
        if not keep_running:
            break
    if client.is_logged_in():
        client.logout()
    return 0
