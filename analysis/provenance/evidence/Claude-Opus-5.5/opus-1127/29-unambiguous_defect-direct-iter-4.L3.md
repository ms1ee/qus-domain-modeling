[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (200 == 435)
[Executed code during this test]
  rider.Rider.__init__(rider_id, x, y, speed)
  config.load_config(path)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  path_planner.PathPlanner.clamp(value)
  reads DEFAULT_CONFIG = { "initial_funds": 10000, "rider_cost": 1000, "rider_speed": 50, "max_riders": 10, "order_revenue": 15, "state_file": "dispatch_state.json", "max_log_entries": 1000, }
  reads DEFAULT_CONFIG_PATH = os.path.join(BASE_DIR, "config.json")
  reads logger = logging.getLogger(__name__)
  reads _global_dict = {}
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.71; delivery, transition, deliver, idle, state, order
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.68; identifier, position, unique, attribut, current, speed
  §2.2 b15 "Rider state transition logic:"
      <- Rider  0.64; transition, state, rider
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.62; case, special, path
  §2.2 b16 "Idle (0) → Picking Up (1): At an appropriate time after an order is assigned."
      <- Rider  0.61; transition, pick, assign, idle, state, order
  §2.2 b14 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.56; pick, deliver, assign, idle, special, case
  §2.2 b17 "Picking Up (1) → Delivering (2): When near the restaurant."
      <- Rider  0.51; transition, pick, deliver, state, rider
  §2.6 b51 "`status`: Provides a snapshot of the simulation's current state, including system funds and the status (idle, picking up, delivering) and order list for all riders."
      <- Rider  0.46; current, pick, deliver, idle, state, order
[Possible conflict] b18 ['0', '2'] vs b16 ['0', '1'] (shared: idle, logic, order, state, transition)
[Possible conflict] b18 ['0', '2'] vs b14 ['0', '1', '2'] (shared: deliver, idle, order, state)
[Possible conflict] b18 ['0', '2'] vs b17 ['1', '2'] (shared: deliver, logic, state, transition)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 50 == 10
[Executed code during this test]
  rider.Rider.__init__(rider_id, x, y, speed)
  config.load_config(path)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  path_planner.PathPlanner.clamp(value)
  reads DEFAULT_CONFIG = { "initial_funds": 10000, "rider_cost": 1000, "rider_speed": 50, "max_riders": 10, "order_revenue": 15, "state_file": "dispatch_state.json", "max_log_entries": 1000, }
  reads DEFAULT_CONFIG_PATH = os.path.join(BASE_DIR, "config.json")
  reads logger = logging.getLogger(__name__)
  reads _global_dict = {}
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.71; delivery, transition, deliver, idle, state, order
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.68; identifier, position, unique, attribut, current, speed
  §2.2 b15 "Rider state transition logic:"
      <- Rider  0.64; transition, state, rider
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.62; case, special, path
  §2.2 b16 "Idle (0) → Picking Up (1): At an appropriate time after an order is assigned."
      <- Rider  0.61; transition, pick, assign, idle, state, order
  §2.2 b14 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.56; pick, deliver, assign, idle, special, case
  §2.2 b17 "Picking Up (1) → Delivering (2): When near the restaurant."
      <- Rider  0.51; transition, pick, deliver, state, rider
  §2.6 b51 "`status`: Provides a snapshot of the simulation's current state, including system funds and the status (idle, picking up, delivering) and order list for all riders."
      <- Rider  0.46; current, pick, deliver, idle, state, order
[Possible conflict] b18 ['0', '2'] vs b16 ['0', '1'] (shared: idle, logic, order, state, transition)
[Possible conflict] b18 ['0', '2'] vs b14 ['0', '1', '2'] (shared: deliver, idle, order, state)
[Possible conflict] b18 ['0', '2'] vs b17 ['1', '2'] (shared: deliver, logic, state, transition)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 50 == 20
[Executed code during this test]
  path_planner.PathPlanner.is_detour(start, waypoints)
  rider.Rider._accept(order)
  rider.Rider._plan_to(target)
  rider.Rider.move()
  globalvar._init()
  globalvar.get_value(key, default)
  reads _global_dict = {}
  reads DEFAULT_SPEED = 50
  reads SPAWN_POINTS = [ (400, 400), (200, 200), (600, 600), (200, 600), (600, 200), (400, 0), (0, 400), (800, 400), (400, 800), (0, 0), ]
  reads STATE_DELIVERING = 2
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.71; delivery, transition, deliver, idle, state, order
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.68; identifier, position, unique, attribut, current, speed
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner.is_detour  0.67; directly, below, above, target, special, case
  §2.2 b16 "Idle (0) → Picking Up (1): At an appropriate time after an order is assigned."
      <- Rider._accept  0.66; pick, assign, idle, time, state, order
  §2.2 b15 "Rider state transition logic:"
      <- Rider  0.64; transition, state, rider
  §2.4 b37 "Special case handling:"
      <- Rider._plan_to  0.62; case, special, path
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider.move  0.61; movement, rider
  §2.2 b17 "Picking Up (1) → Delivering (2): When near the restaurant."
      <- Rider.move  0.57; pick, deliver, restaurant, state, rider
[Possible conflict] b18 ['0', '2'] vs b16 ['0', '1'] (shared: idle, logic, order, state, transition)
[Possible conflict] b18 ['0', '2'] vs b17 ['1', '2'] (shared: deliver, logic, state, transition)
[Possible conflict] b16 ['0', '1'] vs b17 ['1', '2'] (shared: logic, pick, state, transition)

[Across 5 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.2 b18 0.49, §2.4 b37 0.47, §2.2 b16 0.44, §2.2 b14 0.42, §2.2 b13 0.41, §2.2 b15 0.40, §2.6 b51 0.40, §2.2 b17 0.39
