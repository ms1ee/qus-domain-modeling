"""Command line interface: reads commands from stdin line by line."""
import sys

from distributed_fs.client import Client
from distributed_fs.errors import FSError
from distributed_fs.proxy import Proxy

HELP_TEXT = """Commands:
  login <username> <password>        Log in (user1/password123, user2/password234, user3/password345)
  logout                             Log out
  create <filename> <permission>     Create a file (full, writable, readonly, private)
  read <filename>                    Read a file
  write <filename> "<content>"       Write text content to a file
  delete <filename>                  Delete a file
  search <keyword>                   Search local cache and storage servers
  ls [username]                      List files of a user and their distribution
  clear-cache                        Clear the local cache
  integrity                          Check data integrity of all files
  status                             Show clients, storage servers and file distribution
  config                             Show system configuration
  init                               Initialize the system directories
  cleanup                            Delete all user data (config is preserved)
  help                               Show this help
  exit                               Exit the system
"""

_ESCAPES = {"n": "\n", "t": "\t", '"': '"', "\\": "\\"}


def _unquote(raw):
    """Strip surrounding double quotes and process \\n, \\t, \\\" and \\\\ escapes."""
    if len(raw) >= 2 and raw[0] == '"' and raw[-1] == '"':
        body = raw[1:-1]
        out = []
        i = 0
        while i < len(body):
            if body[i] == "\\" and i + 1 < len(body) and body[i + 1] in _ESCAPES:
                out.append(_ESCAPES[body[i + 1]])
                i += 2
            else:
                out.append(body[i])
                i += 1
        return "".join(out)
    return raw


def _cmd_help(proxy, client, rest):
    print(HELP_TEXT, end="")


def _cmd_login(proxy, client, rest):
    args = rest.split()
    if len(args) != 2:
        print("Usage: login <username> <password>")
        return
    username, password = args
    client.login(username, password)
    record = proxy.sessions.get(client.session_id)
    client_id = record["client_id"] if record else "-"
    print(f"Login successful. Welcome, {username} ({client_id}).")


def _cmd_logout(proxy, client, rest):
    print(client.logout())


def _cmd_create(proxy, client, rest):
    args = rest.split()
    if len(args) != 2:
        print("Usage: create <filename> <permission>")
        return
    print(client.create_file(args[0], args[1]))


def _cmd_read(proxy, client, rest):
    args = rest.split()
    if len(args) != 1:
        print("Usage: read <filename>")
        return
    name = args[0]
    content = client.read_file(name)
    try:
        info = client.file_info(name)
        print(f"--- {info['file_id']} | owner: {info['owner']} | permission: {info['permission']} "
              f"| size: {info.get('size', 0)} bytes | modified: {info.get('modified', '-')} ---")
    except FSError:
        pass
    print(content)


def _cmd_write(proxy, client, rest):
    parts = rest.split(None, 1)
    if len(parts) < 2:
        print('Usage: write <filename> "<content>"')
        return
    name, raw = parts[0], parts[1].strip()
    print(client.write_file(name, _unquote(raw)))


def _cmd_delete(proxy, client, rest):
    args = rest.split()
    if len(args) != 1:
        print("Usage: delete <filename>")
        return
    print(client.delete_file(args[0]))


def _cmd_search(proxy, client, rest):
    keyword = rest.strip()
    if not keyword:
        print("Usage: search <keyword>")
        return
    result = client.search(keyword)
    if not result["cache"] and not result["storage"]:
        print("No matching files.")
        return
    if result["cache"]:
        print("Local cache matches:")
        for name in result["cache"]:
            print(f"  {name}")
    if result["storage"]:
        print("Storage matches:")
        for item in result["storage"]:
            print(f"  {item['file_id']} (owner: {item['owner']}, permission: {item['permission']}) "
                  f"on: {', '.join(item['locations'])}")


def _cmd_ls(proxy, client, rest):
    args = rest.split()
    owner = args[0] if args else None
    rows = client.list_files(owner)
    if not rows:
        print("No files found.")
        return
    print(f"{'FILE':<32} {'OWNER':<10} {'PERMISSION':<11} {'SIZE':>8}  DISTRIBUTION")
    for row in rows:
        dist = ", ".join(f"{s}:{state}" for s, state in sorted(row["distribution"].items()))
        print(f"{row['file_id']:<32} {row['owner']:<10} {row['permission']:<11} "
              f"{row['size']:>8}  {dist}")


def _cmd_clear_cache(proxy, client, rest):
    print(client.clear_cache())


def _cmd_integrity(proxy, client, rest):
    results = client.integrity()
    if not results:
        print("No files to check.")
        return
    for item in results:
        states = " ".join(f"{s}={st}" for s, st in sorted(item["statuses"].items()))
        extra = f" (repaired: {', '.join(item['repaired'])})" if item["repaired"] else ""
        print(f"{item['file_id']}: {states} -> {item['result']}{extra}")


def _cmd_status(proxy, client, rest):
    status = proxy.system_status()
    print("Active clients:")
    if not status["clients"]:
        print("  (none)")
    for client_info in status["clients"]:
        print(f"  {client_info['client_id']}  user={client_info['username']}  "
              f"pid={client_info['pid']}  login={client_info['login_time']}")
    print("Storage servers:")
    for name, info in status["servers"].items():
        state = "online" if info["available"] else "offline"
        print(f"  {name}: {state}, files={info['files']}")
    print("File distribution:")
    if not status["files"]:
        print("  (no files)")
    for file_id, info in status["files"].items():
        dist = ", ".join(f"{s}={st}" for s, st in sorted(info["distribution"].items()))
        print(f"  {file_id} (owner: {info['owner']}): {dist}")
    if client.session_id:
        print(f"Cache hit rate of this client: {client.cache_hit_rate():.1f}%")


def _cmd_config(proxy, client, rest):
    cfg = proxy.system_config
    servers = cfg["storage_servers"]
    print("System configuration:")
    print(f"  Storage servers: {len(servers)} ({', '.join(servers)})")
    print(f"  Maximum clients: {cfg['max_clients']}")
    print(f"  Cache capacity limit: {cfg['cache_size']} files")
    print(f"  Operation timeout: {cfg['operation_timeout']} seconds")
    print(f"  Maximum file size: {cfg['max_file_size']} bytes")


def _cmd_init(proxy, client, rest):
    print(proxy.init_system())


def _cmd_cleanup(proxy, client, rest):
    client.clear_cache()
    print(proxy.cleanup_system())


COMMANDS = {
    "help": _cmd_help,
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
}


def _dispatch(proxy, client, line):
    """Execute one command line. Returns False when the system should exit."""
    parts = line.split(None, 1)
    command = parts[0].lower()
    rest = parts[1].strip() if len(parts) > 1 else ""
    if command in ("exit", "quit"):
        return False
    handler = COMMANDS.get(command)
    try:
        if handler is None:
            print(f"Unknown command: {command}. Type 'help' for a list of commands.")
        else:
            handler(proxy, client, rest)
    except FSError as exc:
        print(str(exc))
    except Exception as exc:  # keep the shell alive on unexpected errors
        print(f"Error: {exc}")
    return True


def run():
    proxy = Proxy()
    client = Client(proxy)
    print("Distributed file system started. Type 'help' for a list of commands.")
    try:
        while True:
            line = sys.stdin.readline()
            if line == "":
                break
            line = line.strip()
            if not line:
                continue
            if not _dispatch(proxy, client, line):
                break
    except KeyboardInterrupt:
        pass
    finally:
        try:
            client.close()
        except Exception:
            pass
    print("Goodbye.")
    return 0
