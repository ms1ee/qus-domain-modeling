import os

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir))
BENCHMARK_DIR = os.path.join(ROOT_DIR, "benchmark")
OUTDIR_BASE = os.path.join(ROOT_DIR, "output")

## Models: name -> (provider, model id)
MODELS = {
    "Claude-Opus-5.5": ("anthropic", "claude-opus-5-5"),
    "Claude-Sonnet-5.5": ("anthropic", "claude-sonnet-5-5"),
    "Claude-Haiku-5.5": ("anthropic", "claude-haiku-5-5"),
}

## Claude 5.5: no temperature (400), adaptive thinking. Effort fixed to medium for all models
## (Sonnet 5.5 default is high)
EFFORT = "medium"
MAX_TOKENS = 128000

## Benchmarks: PRDBench task id -> info. PRD file: benchmark/<id>/<prd>_PRD.md
## packages: third-party packages the generated code may use (default: standard library only)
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
    "4": {
        "name": "Satellite Store Business Planning and Forecasting System",
        "packages": ["pandas", "matplotlib"],
        "interface": """Provided data file: src/data/template.csv (already present, do not write it)

Package src/store_forecasting_tool/, imported from the task root as src.store_forecasting_tool
(src/ is not on sys.path, so imports inside the package must also work that way, e.g. relative imports)
src.store_forecasting_tool.core.project_models
  Project(name, city, area, business_circle_type, longitude, latitude, categories, avg_item_price,
          daily_customers, conversion_rate, ingredient_cost_ratio, packaging_cost_ratio,
          monthly_rent, monthly_labor_cost, monthly_marketing_cost, commission_rate,
          platform_fee_rate, initial_investment)    # keyword arguments; categories: dict[category name, ratio]
                                                      # city, area (the region), business_circle_type: str
src.store_forecasting_tool.analysis.prediction_engine
  predict_daily_orders(project) -> dict
src.store_forecasting_tool.analysis.cost_analyzer
  analyze_costs_and_profits(project, prediction_results) -> dict
    keys: "predicted_daily_orders", "avg_item_price", "gross_profit_margin", "net_profit", "payback_period_months"
    no value is None (also when the store never pays back)
  perform_sensitivity_analysis(project, analysis_results) -> dict
    keys: "suggestions" (list[str]), "sensitivity_analysis" (list of (factor name, float) pairs)
src.store_forecasting_tool.cli.report_generator
  EVALUATION_DIR                                   # pathlib.Path of <task root>/evaluation/ (the sibling of src/)
  generate_md_report(project, analysis_results) -> str   # path of the written .md file
    analysis_results: the analyze_costs_and_profits dict, with or without the perform_sensitivity_analysis keys merged in
    writes the break-even chart to EVALUATION_DIR / f"{project.name}_break_even_chart.png"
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
    "7": {
        "name": "Command Line Board Game Battle and Data Statistics System",
        "interface": """Top-level packages under src/ (tests put src/ on sys.path):
data.database
  DatabaseManager(db_path)                        # db_path may be ":memory:"
    close()
    create_game_record(game_type, player1_id, player2_id, start_time) -> game_id
                                                  # game_type: "gomoku" | "xiangqi"; start_time: Unix timestamp
    finish_game(game_id, winner_id, end_time, total_moves, move_sequence)
data.analytics
  AnalyticsCenter(db_manager)
    get_activity_ranking(days) -> list[(player name, battle count)]
    get_win_rate(player_id, game_type=None) -> float
game.player
  Player(player_id, name)                         # attributes: player_id, name
  PlayerManager(db_manager)
    create_player(name) -> Player | None
game.gomoku
  GomokuGame(player1, player2, db_manager, config_manager)   # constructing a game does not start it or read input
    board.place_piece(row, col, piece)            # 0-based row, col
    _parse_position(text) -> (row, col) | None
    _is_valid_move(row, col) -> bool
    _check_win(row, col) -> bool                  # for the piece at (row, col)
game.xiangqi
  XiangqiGame(player1, player2, db_manager, config_manager)  # constructing a game does not start it or read input
    board.grid: 10 rows x 9 columns, grid[row][col], None = empty
      row 0 = Black's back rank, row 9 = Red's back rank
    board.place_piece(row, col, piece)            # piece None clears the cell
      piece codes: uppercase = Red, lowercase = Black
        K king, A advisor, E elephant, H horse, R chariot, C cannon, P soldier
    _is_valid_move(from_row, from_col, to_row, to_col) -> bool
utils.config
  ConfigManager()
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
    "12": {
        "name": "Retail Brand High-Value Store Operations Analytics",
        "packages": ["pandas", "numpy"],
        "interface": """Top-level modules under src/:
data_generator
  DataGenerator()
    generate_all_data(num_stores, num_sales) -> (store_df, sales_df, warehouse_df)   # simulated tables as pandas DataFrames
data_processor
  DataProcessor()
    load_data(store_df, sales_df, warehouse_df)
    data_integration() -> DataFrame                 # joined and filtered rows of the loaded tables, with all their columns
    calculate_rfm_metrics(df) -> DataFrame          # df columns: store_id, trans_date, amount; one row per store: store_id, recency, frequency, monetary
      recency is counted up to the current date (datetime.now())
      a store's month count: (last trans_date - first trans_date).days / 30, at least 1
    time_series_decomposition(df) -> DataFrame      # df columns: store_id, trans_date, amount; one row per store: store_id, trend, seasonal, residual (numbers)
    generate_value_tags(rfm_df, decomp_df) -> DataFrame   # inputs: outputs of the two methods above; one row per store with value_tag
    rfm_segmentation(rfm_df) -> DataFrame           # adds columns R_score, F_score, M_score (1-3, 3 = best tier) and segment
      for the segment, a dimension counts as high only at score 3
      segment values: "High-Value Customer", "Important Retention Customer", "Important Development Customer", "Important Recovery Customer",
                      "General Value Customer", "General Retained Customer", "General Development Customer", "General New Customer"
    process_all() -> DataFrame                      # whole pipeline on the loaded data; one row per transaction
      columns: the joined table columns (incl. amount, git_repo), trans_date as datetime64, recency, frequency, monetary, segment, value_tag, detail_link
      detail_link: trans_date written as YYYY-MM-DD
      generate_all_data(10, 100) must give a non-empty process_all() result
display
  DataDisplay()
    load_processed_data(df)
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
    "21": {
        "name": "Cheng Qingdao District 1 Lottery System",
        "interface": """Packages under src/ (the tests put src/ on sys.path):
modules.lottery_engine
  LotteryEngine()
    execute_lottery(employees, prizes) -> dict[prize name, list[employee]]   # runs the draw without user input
      employee: dict with keys "name", "employee_id", "score" (participation points), "tenure" (months)
      prize: dict with keys "name", "quantity", "weight_rule" ("equal" | "score" | "tenure"), "allow_duplicate" (bool)
modules.result_display
  ResultDisplay()
    set_results(results)                          # results: as returned by execute_lottery
    display_fairness_report(employees)            # prints the fairness report in English; employees: the full list
    generate_report_content(employees) -> str     # text of the TXT file
    save_report(employees) -> str                 # saves the TXT file; returns its path
utils.file_utils
  FileUtils()
""",
    },
    "23": {
        "name": "PyCombinator Programming Language Interpreter",
        "interface": """Package src/ (imported as src.<module> from the directory above src/):
src.buffer
  Buffer
src.reader
  tokenize(s: str) -> list                        # numeral tokens as Python numbers, every other token as str
  next_token(src: Buffer)
  read(s: str) -> Expr                            # tokenize, then parse one expression
  Errors raise SyntaxError:
    "'X' is not a token"                          # X: the offending character
    "'X' is not a numeral"                        # X: the malformed numeral text
    "Incomplete expression"                       # input ends before the expression is complete
src.expr
  Expr.eval(env) -> Value
  Literal(value)                                  # attr: value (the number that was read, as a Python number)
  Name(string)                                    # attr: string; eval returns None if string is not in env
  CallExpr(operator, operands)                    # operator: Expr, operands: list[Expr]
  LambdaExpr(parameters, body)                    # parameters: list[str], body: Expr
  Number(value)                                   # numeric Value; attr: value; str(Number) is the number
  global_env: dict[str, Value]                    # built-in function names -> values; callers use global_env.copy()
  Calling a function with arguments of the wrong type raises TypeError containing "Invalid arguments".
src.repl
  REPL()                                          # attr: prompt; constructing it does not start the loop
""",
    },
    "43": {
        "name": "Simplified Distributed File System",
        "interface": """Run: python src/distributed_fs/main.py from the task root (as a script, not with -m)
  Commands are read line by line from stdin until exit or end of input; works without a prior init command.
System directories (config/, clients/, servers/, logs/, temp/) are under src/, whatever the working directory.
Default users in the user configuration: user1 / password123, user2 / password234, user3 / password345
A file name in a command refers to the current user's file of that name, or else to another user's file of that name.
Operation queue files stay in temp/ after the operation completes.

Package src/distributed_fs/:
  its modules import each other so that both running main.py as a script and
  "import distributed_fs.<module>" with src/ on sys.path work
proxy
  Proxy()
    system_config: dict                           # key "cache_size"
    read_file(session_id, file_name) -> str       # file content
client
  Client(proxy)                                   # at construction uses only proxy.system_config
    attrs: session_id, username, cache_dir, cache_size
    cache_queue                                   # cached file names, oldest first (deque or list)
    read_file(file_name)                          # on a cache miss the content comes from proxy.read_file(session_id, file_name); cached as cache_dir/<file_name>
                                                  # on a cache miss, proxy.read_file is the only proxy method it calls
""",
    },
    "47": {
        "name": "Library Management System",
        "packages": ["matplotlib"],
        "interface": """Database: SQLite (Python sqlite3) is the default database mode; no MySQL server is available.
  Importing utils.database creates the PRD tables (user, book, user_book) if they are missing.
User-facing messages are in English.

Top-level packages under src/ (the working directory is the parent of src/):
config.settings
  FILE_PATHS: dict                                # key "log_dir"
config.database_mode
  db_mode_manager
    select_database_mode(prefer_sqlite=True)
    switch_to_sqlite()
utils.database
  db_manager
    db_path: str                                  # SQLite database file
    execute_query(sql, params=()) -> list[dict]   # "?" placeholders; dict keys: column names
    execute_update(sql, params=())
    test_connection() -> bool                     # opens a new connection to the current db_path
utils.encrypt
  encryptor.md5_hash(text) -> str
utils.validators
  validator
    validate_student_id(value) -> (bool valid, str error)
    validate_password(value) -> (bool valid, str error)
    validate_date(value) -> (bool valid, str error)
utils.logger
  log_operation(operation, user, content)
  log_system_event(event, content)
  log_error(operation, content)
utils.chart_generator
  chart_generator
Service methods do not check administrator permissions; the menus check them before calling.
services.auth_service
  auth_service                                    # attr: current_user (logged-in user, None if logged out)
    logout()
services.user_service
  UserService(); user_service: UserService
    register_user(student_id, name, password, tel=None) -> (bool success, str message)
    get_user_by_id(student_id) -> user | None
    get_all_users() -> list[user]
services.book_service
  BookService(); book_service: BookService
    add_book(book_name, book_id, auth, category=None, publisher=None, publish_time=None, num_storage=0) -> (bool success, str message)
    get_book_by_id(book_id) -> book | None
    delete_book(book_id) -> (bool success, str message)   # no prompt; the menu asks for confirmation before calling it
services.borrow_service
  BorrowService(); borrow_service: BorrowService
    borrow_book(student_id, book_id) -> (bool success, str message)
""",
    },
    "48": {
        "name": "Maze Problem Project",
        "packages": ["numpy"],
        "interface": """Modules under src/ (the tests put src/ on sys.path):
  maze_generator.py, path_finder.py, maze_validator.py
  algorithms/ (package): dfs_generator.py, prim_generator.py, dfs_solver.py, bfs_solver.py, astar_solver.py
  utils/ (package): data_manager.py, performance.py

maze_generator
  MazeGenerator()
    generate(algorithm, size, ...) -> dict   # algorithm: "dfs" | "prim"
      keys: maze_matrix, start_point, end_point
    remove_walls(maze_matrix, wall_count) -> numpy.ndarray
path_finder
  PathFinder()
    solve(algorithm, maze_matrix, start_point, end_point) -> dict   # algorithm: "dfs" | "bfs" | "astar"
      keys: found_solution (bool), path, explored_nodes_count, path_length
maze_validator
  MazeValidator()
    validate(maze_matrix, start_point=None, end_point=None) -> dict   # key: valid (bool)
utils.performance
  PerformanceAnalyzer()
    compare_algorithms(maze_matrix, start_point, end_point, algorithms, iterations) -> dict
      key "recommendations": list[str]
""",
    },
    "25": {
        "name": "Markov Chains in Infectious Disease Dynamics Models with Brownian Motion",
        "packages": ["numpy", "scipy", "pandas", "openpyxl", "matplotlib"],
        "interface": """Packages and modules under src/ (the tests put src/ on sys.path):
models.si_model
  SIModel(config=None)                            # config keys: N, beta, r, S0, I0, days, dt
    run_simulation() -> dict                      # keys "S", "I": numpy arrays, one value per day from day 0 to day `days`
models.sir_model
  SIRModel(config=None)                           # config keys: N, beta, gamma, S0, I0, R0, days, dt (R0: initial recovered count)
    run_simulation() -> dict                      # keys "S", "I", "R": numpy arrays as above
  Parameter errors are reported by raising ValueError with the message (in the constructor or in run_simulation).
models.seir_model
  SEIRModel(config=None)                          # config=None: the PRD's SEIR parameters, N=10000, S0=N-1, E0=0, I0=1, R0=0
    N                                             # attr: total population
    run_simulation() -> dict                      # keys "S", "E", "I", "R", "time": numpy arrays as above; "R0_basic": float (basic reproduction number)
models.isolation_seir_model
  IsolationSEIRModel(config)                      # config keys: N, beta, sigma, gamma, q, deltaI, gammaI, lambda_val, deltaH, alpha,
                                                  #   S0, E0, I0, Sq0, Eq0, H0, R0, days, dt
                                                  # lambda_val, deltaH, alpha: per-day rates of the other transitions of the
                                                  #   seven-state model; a rate of 0 disables that transition
    solve_ode()                                   # sets the attrs S, E, I, Sq, Eq, H, R: numpy arrays, one value per day
models.spatial_brownian_model
  Individual(x, y, state)                         # x, y: float coordinates; state: "S" | "E" | "I" | "R"
    attrs: x, y, state, is_isolated (bool, initially False), isolation_time (days spent in the current isolation)
    move(sigma, grid_size)                        # one Brownian motion step (one day); an isolated individual does not move
    update_state(sigma_rate, gamma, v1, v2, isolation_duration, dt)   # one time step of state progression and isolation;
                                                  #   sigma_rate: E -> I rate; isolation_time grows by dt per call while isolated
  SpatialBrownianModel(config)                    # config keys: grid_size, num_individuals, sigma, beta, sigma_rate, gamma,
                                                  #   v1, v2, isolation_duration, days, dt, initial_infected
                                                  #   (other parameters take the PRD's values; extra keys may be given)
    attrs: every config value under the same name; individuals: list[Individual]
    calculate_distance(ind1, ind2) -> float
    transmission_step()                           # one infection step over self.individuals using self.beta: infected susceptibles
                                                  #   become "E"; no movement or other state changes
data_processing
  DataProcessor()
    load_raw_data(path) -> bool                   # returns False (raw_data stays None) if the file cannot be loaded
    raw_data: pandas.DataFrame | None             # the loaded table; the key fields as columns "date", "cumulative_confirmed",
                                                  #   "cumulative_deaths", "cumulative_recovered"
""",
    },
}
