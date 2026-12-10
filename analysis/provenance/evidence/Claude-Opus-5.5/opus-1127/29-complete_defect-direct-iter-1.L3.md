[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (400 == 435)
[Executed code during this test]
  rider.Rider.__init__(rider_id, x, y, speed)
  config.get_config()
  config.load_config(path)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  reads DEFAULTS = { "initial_funds": 300, "rider_cost": 300, "recruit_threshold": 300, "rider_speed": 100, "spawn_x": 400, "spawn_y": 400, "base_fee": 30, "fee_per_100": 5, "map_size": 800, "cell_size": 100, "state_file": "dispatch_state.json", }
  reads DEFAULT_CONFIG_FILE = "config.json"
  reads logger = logging.getLogger(__name__)
  reads _global_dict = {}
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.77; pick, assign, idle, state, order, rider
  §2.2 b11 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.69; identifier, position, unique, speed, attribut, current
  §2.4 b31 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner  0.67; directly, below, above, target, special, case
  §2.4 b30 "Special case handling:"
      <- Rider.__init__  0.61; case, special, path
  §2.2 b15 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.61; delivery, deliver, idle, state, order, rider
  §2.4 b29 "Supports right-angle turns and straight-line movement."
      <- PathPlanner  0.60; turn, angle, right, line, path, grid
  §2.2 b18 "Support for horizontal and vertical movement, with handling for special location cases."
      <- PathPlanner  0.60; vertical, horizontal, case, special
  §2.2 b12 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.57; pick, deliver, assign, idle, special, case
[Possible conflict] b14 ['0', '1'] vs b15 ['0', '2'] (shared: idle, logic, order, state, transition)
[Possible conflict] b14 ['0', '1'] vs b12 ['0', '1', '2'] (shared: assign, idle, order, pick, state)
[Possible conflict] b15 ['0', '2'] vs b12 ['0', '1', '2'] (shared: deliver, idle, order, state)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 100 == 10
[Executed code during this test]
  rider.Rider.__init__(rider_id, x, y, speed)
  config.get_config()
  config.load_config(path)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  reads DEFAULTS = { "initial_funds": 300, "rider_cost": 300, "recruit_threshold": 300, "rider_speed": 100, "spawn_x": 400, "spawn_y": 400, "base_fee": 30, "fee_per_100": 5, "map_size": 800, "cell_size": 100, "state_file": "dispatch_state.json", }
  reads DEFAULT_CONFIG_FILE = "config.json"
  reads logger = logging.getLogger(__name__)
  reads _global_dict = {}
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.77; pick, assign, idle, state, order, rider
  §2.2 b11 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.69; identifier, position, unique, speed, attribut, current
  §2.4 b31 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner  0.67; directly, below, above, target, special, case
  §2.4 b30 "Special case handling:"
      <- Rider.__init__  0.61; case, special, path
  §2.2 b15 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.61; delivery, deliver, idle, state, order, rider
  §2.4 b29 "Supports right-angle turns and straight-line movement."
      <- PathPlanner  0.60; turn, angle, right, line, path, grid
  §2.2 b18 "Support for horizontal and vertical movement, with handling for special location cases."
      <- PathPlanner  0.60; vertical, horizontal, case, special
  §2.2 b12 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.57; pick, deliver, assign, idle, special, case
[Possible conflict] b14 ['0', '1'] vs b15 ['0', '2'] (shared: idle, logic, order, state, transition)
[Possible conflict] b14 ['0', '1'] vs b12 ['0', '1', '2'] (shared: assign, idle, order, pick, state)
[Possible conflict] b15 ['0', '2'] vs b12 ['0', '1', '2'] (shared: deliver, idle, order, state)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 100 == 20
[Executed code during this test]
  path_planner.PathPlanner.plan_path(start, target)
  rider.Rider.move()
  config.get_config()
  globalvar._init()
  globalvar.get_value(key, default)
  order_model.Order.__init__(res_pos, cus_pos)
  reads DEFAULTS = { "initial_funds": 300, "rider_cost": 300, "recruit_threshold": 300, "rider_speed": 100, "spawn_x": 400, "spawn_y": 400, "base_fee": 30, "fee_per_100": 5, "map_size": 800, "cell_size": 100, "state_file": "dispatch_state.json", }
  reads _global_dict = {}
  reads STATUS_PENDING = "pending"
  reads STATUS_PICKING_UP = "picking_up"
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b31 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner.plan_path  0.81; directly, below, above, target, strategy, special
  §2.4 b30 "Special case handling:"
      <- Rider.move  0.78; case, special, path, handl
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.77; pick, assign, idle, state, order, rider
  §2.2 b11 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.69; identifier, position, unique, speed, attribut, current
  §2.2 b13 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
  §2.2 b18 "Support for horizontal and vertical movement, with handling for special location cases."
      <- PathPlanner.plan_path  0.62; vertical, horizontal, special, case, rider
  §2.2 b15 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.61; delivery, deliver, idle, state, order, rider
  §2.4 b29 "Supports right-angle turns and straight-line movement."
      <- PathPlanner  0.60; turn, angle, right, line, path, grid
[Possible conflict] b14 ['0', '1'] vs b15 ['0', '2'] (shared: idle, logic, order, state, transition)

[Across 5 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.2 b14 0.46, §2.4 b30 0.45, §2.2 b15 0.44, §2.2 b13 0.40, §2.2 b12 0.35, §2.4 b27 0.34, §2.6 b43 0.34, §2.2 b16 0.33
