from importlib import import_module
import os

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir))
BENCHMARK_DIR = os.path.join(ROOT_DIR, "benchmark")
OUTDIR_BASE = os.path.join(ROOT_DIR, "output")

## Models: name -> (provider, model id)
MODELS = {
    "Claude-Opus-5.5": ("anthropic", "claude-opus-5-5"),
    "Claude-Sonnet-5.5": ("anthropic", "claude-sonnet-5-5"),
    "Claude-Haiku-5.5": ("anthropic", "claude-haiku-5-5"),
    "Qwen3-Coder-30B": ("lmstudio", "qwen/qwen3-coder-30b"),
    "gpt-oss-20b": ("lmstudio", "openai/gpt-oss-20b"),
}

## Claude 5.5: no temperature (400), adaptive thinking. Effort fixed to medium for all models
## (Sonnet 5.5 default is high)
EFFORT = "medium"
MAX_TOKENS = 128000


def check_project_packages(tasks):
    """Check imports in the same interpreter used to grade generated code."""
    versions = {}
    for task in tasks:
        for package in BENCHMARKS[task].get('packages', []):
            if package in versions:
                continue
            try:
                versions[package] = import_module(package).__version__
            except Exception as exc:
                raise RuntimeError(f'Project {task} needs a working {package} installation. '
                                   f'Install requirements-lmstudio.txt in the experiment environment: {exc}') from exc
    return versions

## Benchmarks: PRDBench task id -> info. PRD file: benchmark/<id>/<prd>_PRD.md
## packages: third-party packages allowed in code prompts (default: standard library only)
## interface: code touchpoints of the scored unit tests that the PRD does not define (code generation only)
BENCHMARKS = {
    "37": {
        "name": "Company Team Building Event Smart Lottery System",
        "interface": """lottery_system.models
  User(name, department)
  Prize(name, quantity, avoid_groups, associated_drawer)    # avoid_groups: list[str], associated_drawer: str | None

lottery_system.services.list_manager.ListManager()
  load_default_list() -> (list[User], list[str] errors)
  load_custom_list(path) -> (list[User], list[str] errors)
  _load_from_path(path) -> (list[User], list[str] errors)
  validate_users(users) -> (list[User] valid_users, list[User] duplicates)
  get_group_info(users) -> dict[department, count]
  A format error message contains "Format Error" and names the line as "Line N".

lottery_system.services.prize_manager.PrizeManager()        # starts with no prizes
  load_default_prizes() -> list[str] errors
  add_prize(name, quantity, avoid_groups=None, associated_drawer=None)
  get_prizes() -> list[Prize]
  reorder_prizes(order: list[int]) -> bool                  # order: 1-based current positions in the new order

lottery_system.services.lottery_manager.LotteryManager(users)
  _get_eligible_pool(prize) -> list[User]
  last_two_draw_results: list[bool]

lottery_system.services.result_manager
  Winner                                                    # attr: user
  ResultManager()
    add_winner(user, prize)
    get_winners_by_prize(prizes) -> dict[prize name, list[Winner]]
    export_to_csv(prizes) -> (bool success, str message)    # success message contains "successfully exported"
""",
    },
    "44": {
        "name": "Beijing Subway Fare Calculation System",
        "interface": """Provided data file: src/subway_data.json (already present, do not write it)
  {"stations": [{"name": str, "lines": [str]}],
   "connections": [{"source": str, "dest": str, "distance": int (meters), "line": str}]}

Top-level modules under src/:
data_loader
  DATA_FILE_PATH                                  # path of src/subway_data.json, valid from any working directory
  load_subway_data(path) -> dict                  # the JSON content of the file
models
  Edge(source, dest, distance, line)              # source/dest: station numbers; attrs: weight (= distance), line
  Graph()                                         # station numbers are assigned by the caller, not by Graph
    set_station_lines(station_name, lines)
    add_edge(edge)
    station_lines: dict[station name, list[str]]
pathfinding
  PathfindingConfig()                             # attrs: mode, max_transfers, preferred_lines (list[str])
  ShortestPath(graph, source, config=None)        # source: station number
    dist_to: dict[station number, distance]
    path_with_edges(target) -> (list[station number], list[Edge])
    get_transfer_count(target) -> int
fare_calculator
  Sum_money(distance) -> int                      # distance in meters
  calculate_estimated_time(distance, transfer_count) -> float   # distance in meters
""",
    },
    "29": {
        "name": "Food Delivery Order Dispatch System",
        "interface": """Top-level modules under src/:
globalvar
  _init()
  set_value(key, value), get_value(key)           # key "riders": list[Rider]
system
  init_system()
rider
  Rider(rider_id)
    An order is assigned to a rider by appending it to rider.orders.
    move()                                        # advance one tick; state transitions and their log entries happen here
    rider.log: list of dict entries with keys "event" and "order_id"
      events: "spawn", "accepted_order", "arrived_at_merchant", "delivered_to_customer"
order_model
  Order(res_pos, cus_pos)                         # attrs: id, status ("completed" after delivery)
    assign_to(rider_id)
order
  find_best_rider_for_order(order) -> Rider
""",
    },
    "6": {
        "name": "Command-Line Data Preprocessing and Analysis Tool",
        "packages": ["pandas", "numpy", "openpyxl"],
        "interface": """Top-level modules under src/:
data_processor
  handle_missing_values_fill(df, column, method) -> DataFrame   # df: pandas.DataFrame, method: str; returns the filled DataFrame
analysis
  detect_outliers_iqr(df, column) -> DataFrame                  # the outlier rows of df
  get_descriptive_stats(df, column) -> dict
    numerical column: keys "mean", "median", "std", "range", "quartiles" (dict with keys "25%", "75%")
    categorical column: keys "counts", "frequencies" (dict[value, number] each), "mode", "unique_count"
""",
    },
    "11": {
        "name": "Local Data Processing and Automated Testing Platform",
        "interface": """Top-level module under src/:
utils
  compare_numbers(a, b)
  filter_data(data, condition) -> list
  create_adder(n) -> callable(x)
  extract_unique(data) -> list
  recursive_replace(data, target, replacement)    # data: a list, a dict (values are processed) or a single value; returns the same kind
  batch_map_replace(data, mapping)                # data: a list, a dict (values are processed) or a single value; returns the same kind
""",
    },
    "18": {
        "name": "Matrix Decomposition Toolkit",
        "packages": ["numpy"],
        "interface": """Packages under src/:
model
  LU.LU_factorization(A) -> (L, U, P)              # P: permutation matrix
  Gram_Schmidt.gram_schmidt(A) -> (Q, R)
  HouseHold.householder_reflection(A) -> (Q, R)    # A = Q @ R
  Givens.givens_rotation(A) -> (Q, R)              # A = Q @ R
  URV.URV_factorization(A) -> (U, R, V)          # A = U @ R @ V.T
utils
  matrixFromFile.load_array(path, model) -> numpy.ndarray    # model: "LU", "QR", "HR", "GR" or "URV"
  auxiliary
    print_array(A)                                # prints only the values of A to stdout
    rank_of_matrix(A) -> int
Matrices are numpy float arrays. Matrix data files may start with "#" comment lines and contain blank lines.
""",
    },
}
