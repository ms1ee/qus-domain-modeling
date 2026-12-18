"""Command line interface: reads commands line by line from stdin."""
import re
import sys

from distributed_fs.client import Client
from distributed_fs.errors import DFSError
from distributed_fs.proxy import Proxy

HELP_TEXT = """Available commands:
  login <username> <password>        Log in to the system
  logout                             Log out
  create <filename> <permission>     Create a file (full|writable|readonly|private)
  read <filename>                    Read a file (cache first)
  write <filename> "<content>"       Write text content to a file
  delete <filename>                  Delete a file
  search <keyword>                   Search cache and storage servers
  ls [username]                      List files and their distribution status
  clear-cache                        Clear the local cache
  integrity                          Check data integrity of all replicas
  status                             Show clients, servers and file distribution
  config                             Show system configuration
  init                               Create the system directory structure
  cleanup                            Delete all user data (keeps config/)
  help                               Show this help
  exit                               Exit the system"""


def _parse_content(raw):
    if len(raw) >= 2 and raw[0] == '"' and raw[-1] == '"':
        body = raw[1:-1]
    else:
        body = raw
    return body.replace('\\"', '"').replace("\\n", "\n")


def _usage(text):
    print(f"Usage: {text}")


def _print_file_list(items, header):
    if not items:
        print("No files found.")
        return
    print(header)
    for item in items:
        replicas = ", ".join(f"{s}={v}" for s, v in sorted(item["replicas"].items()))
        print(f"  {item['file_name']}  owner={item['owner']}  permission={item['permission']}"
              f"  size={item['size']}B  replicas: {replicas}")


def _cmd_login(args, proxy, client):
    parts = args.split()
    if len(parts) != 2:
        _usage("login <username> <password>")
        return True
    client.login(parts[0], parts[1])
    print(f"Login successful. Welcome, {parts[0]}!")
    return True


def _cmd_logout(args, proxy, client):
    client.logout()
    print("Logged out successfully.")
    return True


def _cmd_create(args, proxy, client):
    parts = args.split()
    if len(parts) not in (1, 2):
        _usage("create <filename> <permission>")
        return True
    permission = parts[1] if len(parts) == 2 else "private"
    client.create_file(parts[0], permission)
    print("File created successfully.")
    return True


def _cmd_read(args, proxy, client):
    name = args.strip()
    if not name or len(name.split()) != 1:
        _usage("read <filename>")
        return True
    print(client.read_file(name))
    return True


def _cmd_write(args, proxy, client):
    match = re.match(r"^(\S+)\s+(.*)$", args, re.S)
    if not match:
        _usage('write <filename> "<content>"')
        return True
    name = match.group(1)
    content = _parse_content(match.group(2).strip())
    client.write_file(name, content)
    print("File written successfully.")
    return True


def _cmd_delete(args, proxy, client):
    name = args.strip()
    if not name or len(name.split()) != 1:
        _usage("delete <filename>")
        return True
    client.delete_file(name)
    print("File deleted successfully.")
    return True


def _cmd_search(args, proxy, client):
    keyword = args.strip()
    if not keyword:
        _usage("search <keyword>")
        return True
    results = client.search_files(keyword)
    if not results:
        print("No files found.")
        return True
    for item in results:
        locations = ",".join(item["locations"]) or "-"
        cached = "yes" if item["cached"] else "no"
        print(f"  {item['file_name']}  owner={item['owner']}  permission={item['permission']}"
              f"  servers={locations}  cached={cached}")
    return True


def _cmd_ls(args, proxy, client):
    parts = args.split()
    if len(parts) > 1:
        _usage("ls [username]")
        return True
    target = parts[0] if parts else (client.username or None)
    items = client.list_files(target)
    _print_file_list(items, f"Files of {target}:")
    return True


def _cmd_clear_cache(args, proxy, client):
    client.clear_cache()
    print("Cache cleared.")
    return True


def _cmd_integrity(args, proxy, client):
    for line in client.integrity_check():
        print(line)
    return True


def _cmd_status(args, proxy, client):
    info = proxy.status()
    print(f"Active clients: {len(info['active_clients'])}")
    for s in info["active_clients"]:
        print(f"  {s['client_id']}  user={s['username']}  pid={s['pid']}  since={s['login_time']}")
    print("Storage servers:")
    for name, state in info["servers"].items():
        print(f"  {name}: {state}")
    print("File distribution:")
    for name, count in info["distribution"].items():
        print(f"  {name}: {count} replica(s)")
    print(f"Total files: {info['total_files']}")
    print(f"Disk usage: {info['disk_usage_bytes']} bytes")
    return True


def _cmd_config(args, proxy, client):
    cfg = proxy.get_config()
    servers = cfg["storage_servers"]
    print(f"Storage servers: {len(servers)} ({', '.join(servers)})")
    print(f"Maximum clients: {cfg['max_clients']}")
    print(f"Cache capacity limit: {cfg['cache_size']} file(s)")
    print(f"Operation timeout: {cfg['operation_timeout']} second(s)")
    return True


def _cmd_init(args, proxy, client):
    proxy.init_system()
    print("System initialized.")
    return True


def _cmd_cleanup(args, proxy, client):
    proxy.cleanup()
    print("System cleaned up.")
    return True


def _cmd_exit(args, proxy, client):
    if client.is_logged_in():
        client.logout()
    print("Goodbye.")
    return False


def _cmd_help(args, proxy, client):
    print(HELP_TEXT)
    return True


COMMANDS = {
    "login": _cmd_login,
    "logout": _cmd_logout,
    "create": _cmd_create,
    "read": _cmd_read,
    "write": _cmd_write,
    "delete": _cmd_delete,
    "search": _cmd_search,
    "ls": _cmd_ls,
    "clear-cache": _cmd_clear_cache,
    "integrity": _cmd_integrity,
    "status": _cmd_status,
    "config": _cmd_config,
    "init": _cmd_init,
    "cleanup": _cmd_cleanup,
    "exit": _cmd_exit,
    "help": _cmd_help,
}


def execute(line, proxy, client):
    """Execute one command line. Returns False when the program should exit."""
    parts = line.split(None, 1)
    command = parts[0].lower()
    args = parts[1] if len(parts) > 1 else ""
    handler = COMMANDS.get(command)
    if handler is None:
        print(f"Unknown command: {command}. Type 'help' for available commands.")
        return True
    return handler(args, proxy, client) is not False


def run():
    proxy = Proxy()
    client = Client(proxy)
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
            try:
                keep_running = execute(line, proxy, client)
            except DFSError as exc:
                print(str(exc))
                keep_running = True
            except Exception as exc:  # keep the shell alive on unexpected errors
                print(f"Error: {exc}")
                keep_running = True
            sys.stdout.flush()
            if not keep_running:
                break
    except KeyboardInterrupt:
        pass
    finally:
        if client.is_logged_in():
            try:
                client.logout()
            except Exception:
                pass
    return 0
