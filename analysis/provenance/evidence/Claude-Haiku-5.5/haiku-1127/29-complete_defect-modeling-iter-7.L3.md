[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (0 == 435)
[Executed code during this test]
  rider.Rider.__init__(rider_id)
  config.load_config(path)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  path_planner.PathPlanner.__init__(prefer_streets)
  reads CONFIG = dict(DEFAULT_CONFIG)
  reads DEFAULT_CONFIG = { "map_size": 800, # overall coordinate range (0..map_size) "cell_size": 100, # size of one grid cell in units "initial_funds": 300, # funds at system start (spawns one rider) "recruit_threshold": 300, # funds needed to ...
  reads _DEFAULT_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")
  reads logger = logging.getLogger("dispatch")
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.77; pick, assign, idle, state, order, rider
  §2.4 b31 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.75; directly, below, above, target, movement, special
  §2.4 b27 "Based on an 8x8 grid system with 100x100 unit cells."
      <- DEFAULT_CONFIG  0.69; 100, cell, unit, grid
  §2.2 b11 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.69; identifier, position, unique, speed, attribut, current
  §2.1 b5 "Grid Map: An 8x8 grid representing an 800x800 coordinate system. Each 100x100 unit is a grid cell."
      <- DEFAULT_CONFIG  0.64; 100, cell, unit, 800, coordinate, map
  §2.2 b12 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.62; pick, deliver, assign, idle, special, case
  §2.4 b30 "Special case handling:"
      <- Rider.__init__  0.61; case, special, path
  §2.2 b15 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.61; delivery, deliver, idle, state, order, rider
[Possible conflict] b14 ['0', '1'] vs b12 ['0', '1', '2'] (shared: assign, idle, order, pick, state)
[Possible conflict] b14 ['0', '1'] vs b15 ['0', '2'] (shared: idle, logic, order, state, transition)
[Possible conflict] b27 ['100', '8'] vs b5 ['100', '8', '800'] (shared: cell, grid, unit)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 50 == 10
[Executed code during this test]
  rider.Rider.__init__(rider_id)
  config.load_config(path)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  path_planner.PathPlanner.__init__(prefer_streets)
  reads CONFIG = dict(DEFAULT_CONFIG)
  reads DEFAULT_CONFIG = { "map_size": 800, # overall coordinate range (0..map_size) "cell_size": 100, # size of one grid cell in units "initial_funds": 300, # funds at system start (spawns one rider) "recruit_threshold": 300, # funds needed to ...
  reads _DEFAULT_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")
  reads logger = logging.getLogger("dispatch")
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.77; pick, assign, idle, state, order, rider
  §2.4 b31 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.75; directly, below, above, target, movement, special
  §2.4 b27 "Based on an 8x8 grid system with 100x100 unit cells."
      <- DEFAULT_CONFIG  0.69; 100, cell, unit, grid
  §2.2 b11 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.69; identifier, position, unique, speed, attribut, current
  §2.1 b5 "Grid Map: An 8x8 grid representing an 800x800 coordinate system. Each 100x100 unit is a grid cell."
      <- DEFAULT_CONFIG  0.64; 100, cell, unit, 800, coordinate, map
  §2.2 b12 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.62; pick, deliver, assign, idle, special, case
  §2.4 b30 "Special case handling:"
      <- Rider.__init__  0.61; case, special, path
  §2.2 b15 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.61; delivery, deliver, idle, state, order, rider
[Possible conflict] b14 ['0', '1'] vs b12 ['0', '1', '2'] (shared: assign, idle, order, pick, state)
[Possible conflict] b14 ['0', '1'] vs b15 ['0', '2'] (shared: idle, logic, order, state, transition)
[Possible conflict] b27 ['100', '8'] vs b5 ['100', '8', '800'] (shared: cell, grid, unit)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 0 == 20
[Executed code during this test]
  path_planner.PathPlanner.plan(start, goal, speed)
  rider.Rider.move()
  globalvar._init()
  globalvar.get_value(key, default)
  order_model.Order.__init__(res_pos, cus_pos)
  order_model._parse_point(point, label)
  reads _global_dict = {}
  reads _ID_SEQUENCE = itertools.count(1)
  reads logger = logging.getLogger("dispatch")
  reads DELIVERING = 2
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b24 "Order completion handling:"
      <- Order  0.94; completion, handl, order
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.77; pick, assign, idle, state, order, rider
  §2.4 b31 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.75; directly, below, above, target, movement, special
  §2.4 b30 "Special case handling:"
      <- PathPlanner.plan  0.72; case, special, path, plann
  §2.2 b11 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.69; identifier, position, unique, speed, attribut, current
  §2.6 b44 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order  0.65; taken, distance, start, assign, time, restaurant
  §2.2 b13 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
  §2.2 b15 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Order  0.63; complet, delivery, deliver, order, rider
[Possible conflict] b14 ['0', '1'] vs b15 ['0', '2'] (shared: idle, logic, order, state, transition)

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.2 b14 0.50, §2.4 b31 0.45, §2.4 b30 0.45, §2.2 b11 0.44, §2.2 b12 0.43, §2.2 b15 0.43, §2.4 b27 0.43, §2.2 b16 0.43
