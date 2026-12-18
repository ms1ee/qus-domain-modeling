"""Command-line interface: reads commands from stdin line by line."""
import shlex
import sys

from distributed_fs.client import Client
from distributed_fs.errors import DFSError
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


def _require_login(client):
    if not client.session_id:
        raise DFSError("Not logged in. Use: login <username> <password>")


def _usage(text):
    raise DFSError(f"Usage: {text}")


def cmd_login(proxy, client, args):
    if len(args) != 2:
        _usage("login <username> <password>")
    if client.session_id:
        raise DFSError(f"Already logged in as {client.username}. Please logout first.")
    client.login(args[0], args[1])
    print(f"Login successful. Welcome, {client.username}.")


def cmd_logout(proxy, client, args):
    _require_login(client)
    client.logout()
    print("Logged out successfully.")


def cmd_create(proxy, client, args):
    if len(args) != 2:
        _usage("create <filename> <permission>")
    _require_login(client)
    client.create_file(args[0], args[1])
    print("File created successfully.")


def cmd_read(proxy, client, args):
    if len(args) != 1:
        _usage("read <filename>")
    _require_login(client)
    content = client.read_file(args[0])
    print(content)


def cmd_write(proxy, client, args):
    if len(args) < 2:
        _usage('write <filename> "<content>"')
    _require_login(client)
    content = " ".join(args[1:])
    client.write_file(args[0], content)
    print("File written successfully.")


def cmd_delete(proxy, client, args):
    if len(args) != 1:
        _usage("delete <filename>")
    _require_login(client)
    client.delete_file(args[0])
    print("File deleted successfully.")


def cmd_search(proxy, client, args):
    if len(args) < 1:
        _usage("search <keyword>")
    _require_login(client)
    result = client.search(" ".join(args))
    if not result["cache"] and not result["servers"]:
        print("No matching files found.")
        return
    for name in result["cache"]:
        print(f"[cache] {name}")
    for item in result["servers"]:
        print(f"[server] {item['owner']}/{item['name']}")


def cmd_ls(proxy, client, args):
    _require_login(client)
    owner = args[0] if args else client.username
    files = client.list_files(owner)
    if not files:
        print("No files found.")
        return
    for f in files:
        replicas = ", ".join(f"{s}={state}" for s, state in f["replicas"].items())
        print(f"{f['owner']}/{f['name']}  permission={f['permission']}  replicas: {replicas}")


def cmd_clear_cache(proxy, client, args):
    client.clear_cache()
    print("Cache cleared.")


def cmd_integrity(proxy, client, args):
    reports = proxy.integrity_check()
    if not reports:
        print("No files found.")
        return
    for r in reports:
        replicas = ", ".join(f"{s}={state}" for s, state in r["replicas"].items())
        print(f"{r['owner']}/{r['name']}: {replicas} -> {r['status']}")
    print(f"Integrity check finished: {len(reports)} file(s) checked.")


def cmd_status(proxy, client, args):
    st = proxy.status()
    clients = st["active_clients"]
    print(f"Active clients: {len(clients)} / {proxy.system_config.get('max_clients')}")
    for c in clients:
        print(f"  client_id={c.get('client_id')} user={c.get('username')} "
              f"session={str(c.get('session_id'))[:8]}")
    print("Storage servers:")
    for name, state in st["servers"].items():
        print(f"  {name}: {state}")
    print("File distribution:")
    for name, files in st["distribution"].items():
        if files is None:
            print(f"  {name}: offline")
        elif files:
            print(f"  {name}: {len(files)} file(s): {', '.join(files)}")
        else:
            print(f"  {name}: 0 file(s)")


def cmd_config(proxy, client, args):
    cfg = proxy.config_info()
    print(f"Storage servers: {cfg['storage_server_count']}")
    print(f"Maximum clients: {cfg.get('max_clients')}")
    print(f"Cache capacity limit: {cfg.get('cache_size')} file(s)")
    print(f"Operation timeout: {cfg.get('operation_timeout')} second(s)")


def cmd_init(proxy, client, args):
    proxy.init_system()
    print("System initialized.")


def cmd_cleanup(proxy, client, args):
    if client.session_id:
        client.logout()
    proxy.cleanup_system()
    client.clear_cache()
    print("System cleaned up.")


def cmd_help(proxy, client, args):
    print(HELP_TEXT)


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
}


def execute(proxy, client, line):
    """Execute one command line. Returns False when the session should end."""
    try:
        tokens = shlex.split(line)
    except ValueError:
        print("Error: unbalanced quotes in command.")
        return True
    if not tokens:
        return True
    cmd, args = tokens[0].lower(), tokens[1:]
    if cmd == "exit":
        return False
    handler = COMMANDS.get(cmd)
    if handler is None:
        print(f"Unknown command: {cmd}. Type 'help' for usage.")
        return True
    try:
        handler(proxy, client, args)
    except DFSError as exc:
        print(str(exc))
    except OSError as exc:
        print(f"Error: {exc}")
    return True


def run():
    proxy = Proxy()
    client = Client(proxy)
    try:
        for raw in sys.stdin:
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            if not execute(proxy, client, line):
                break
    finally:
        client.close()
    return 0
