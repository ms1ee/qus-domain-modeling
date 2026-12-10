[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (400 == 435)
[Executed code during this test]
  rider.Rider.__init__(rider_id, x, y, speed)
  config.Configuration.__init__(file_path)
  config.Configuration.as_dict()
  config.Configuration.initial_funds()
  config.Configuration.load()
  globalvar._init()
  reads DEFAULTS = { "initial_funds": 1000, "recruitment_cost": 100, "default_speed": 50, "max_riders": 10, "rider_start_x": 400, "rider_start_y": 400, "delivery_fee": 0, "state_file": "dispatch_state.json", }
  reads DEFAULT_CONFIG_FILE = "config.json"
  reads logger = logging.getLogger(__name__)
  reads _global_dict = {}
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b29 "Order completion handling:"
      <- Order  0.94; completion, handl, order
  §2.2 b15 "Rider state transition logic:"
      <- Rider  0.64; transition, state, rider
  §2.6 b52 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order  0.63; taken, distance, start, assign, time, restaurant
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.62; case, special, path
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Order  0.61; complet, delivery, deliver, order, rider
  §2.3 b32 "Record order completion time and delivery efficiency data."
      <- Order  0.57; delivery, completion, time, handl, order
  §2.5 b42 "Display of the current system fund balance."
      <- SystemManager  0.57; current, fund, display
  §2.2 b17 "Picking Up (1) → Delivering (2): When near the restaurant."
      <- Order  0.50; pick, deliver, restaurant, rider
[Possible conflict] b18 ['0', '2'] vs b17 ['1', '2'] (shared: deliver, logic, state, transition)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 50 == 10
[Executed code during this test]
  rider.Rider.__init__(rider_id, x, y, speed)
  config.Configuration.__init__(file_path)
  config.Configuration.as_dict()
  config.Configuration.initial_funds()
  config.Configuration.load()
  globalvar._init()
  reads DEFAULTS = { "initial_funds": 1000, "recruitment_cost": 100, "default_speed": 50, "max_riders": 10, "rider_start_x": 400, "rider_start_y": 400, "delivery_fee": 0, "state_file": "dispatch_state.json", }
  reads DEFAULT_CONFIG_FILE = "config.json"
  reads logger = logging.getLogger(__name__)
  reads _global_dict = {}
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b29 "Order completion handling:"
      <- Order  0.94; completion, handl, order
  §2.2 b15 "Rider state transition logic:"
      <- Rider  0.64; transition, state, rider
  §2.6 b52 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order  0.63; taken, distance, start, assign, time, restaurant
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.62; case, special, path
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Order  0.61; complet, delivery, deliver, order, rider
  §2.3 b32 "Record order completion time and delivery efficiency data."
      <- Order  0.57; delivery, completion, time, handl, order
  §2.5 b42 "Display of the current system fund balance."
      <- SystemManager  0.57; current, fund, display
  §2.2 b17 "Picking Up (1) → Delivering (2): When near the restaurant."
      <- Order  0.50; pick, deliver, restaurant, rider
[Possible conflict] b18 ['0', '2'] vs b17 ['1', '2'] (shared: deliver, logic, state, transition)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 100 == 20
[Executed code during this test]
  path_planner.PathPlanner.is_special_case(start, target)
  rider.Rider.__init__(rider_id, x, y, speed)
  rider.Rider._accept(order)
  globalvar._init()
  globalvar.get_value(key, default)
  grid_map.clamp(value, low, high)
  reads _global_dict = {}
  reads CELL_SIZE = 100
  reads MAP_SIZE = 800
  reads logger = logging.getLogger(__name__)
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b29 "Order completion handling:"
      <- Order  0.94; completion, handl, order
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner.is_special_case  0.66; directly, below, above, target, special, case
  §2.2 b15 "Rider state transition logic:"
      <- Rider  0.64; transition, state, rider
  §2.6 b52 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order  0.63; taken, distance, start, assign, time, restaurant
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.62; case, special, path
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Order  0.61; complet, delivery, deliver, order, rider
  §2.3 b32 "Record order completion time and delivery efficiency data."
      <- Order  0.57; delivery, completion, time, handl, order
  §2.2 b16 "Idle (0) → Picking Up (1): At an appropriate time after an order is assigned."
      <- Rider._accept  0.53; pick, assign, time, state, order, rider
[Possible conflict] b18 ['0', '2'] vs b16 ['0', '1'] (shared: idle, logic, order, state, transition)

[Across 5 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.2 b18 0.44, §2.4 b37 0.44, §2.2 b16 0.41, §2.2 b17 0.39, §2.2 b14 0.39, §2.2 b15 0.37, §2.3 b32 0.37, §2.6 b51 0.37
