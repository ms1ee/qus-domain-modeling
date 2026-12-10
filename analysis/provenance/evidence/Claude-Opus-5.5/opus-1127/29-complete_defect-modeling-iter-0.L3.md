[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (400 == 435)
[Executed code during this test]
  rider.Rider.__init__(rider_id, x, y, speed)
  system.init_system(config)
  config.Configuration.__init__(file_path)
  config.Configuration.get(key, default)
  config.Configuration.load()
  globalvar._ensure()
  reads DEFAULTS = { "initial_funds": 300, "recruit_threshold": 300, "recruit_cost": 300, "max_riders": 50, "rider_speed": 50, "rider_start_x": 400, "rider_start_y": 400, "base_fee": 20, "fee_per_100": 5, "map_size": 800, "cell_size": 100, "max_...
  reads DEFAULT_CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")
  reads logger = logging.getLogger(__name__)
  reads _global_dict = None
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b30 "Special case handling:"
      <- Rider.__init__  0.61; case, special, path
  §2.4 b31 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner  0.59; directly, above, below, target, path
  §2.4 b27 "Based on an 8x8 grid system with 100x100 unit cells."
      <- init_system  0.52; 100, cell, grid
  §2.1 b5 "Grid Map: An 8x8 grid representing an 800x800 coordinate system. Each 100x100 unit is a grid cell."
      <- init_system  0.50; 100, cell, 800, map, parameter, grid
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- STATE_NAMES  0.45; pick, idle, state
  §2.2 b15 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider.__init__  0.45; deliver, idle, state, order, rider
  §2.5 b36 "Rider count and detailed information for each rider."
      <- Rider.__init__  0.45; count, rider
  §2.2 b17 "Pathfinding based on the grid coordinate system (prioritizing movement along streets)."
      <- Rider  0.42; along, street, grid, rider
[Possible conflict] b27 ['100', '8'] vs b5 ['100', '8', '800'] (shared: cell, grid, unit)
[Possible conflict] b14 ['0', '1'] vs b15 ['0', '2'] (shared: idle, logic, order, state, transition)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 50 == 10
[Executed code during this test]
  rider.Rider.__init__(rider_id, x, y, speed)
  system.init_system(config)
  config.Configuration.__init__(file_path)
  config.Configuration.get(key, default)
  config.Configuration.load()
  globalvar._ensure()
  reads DEFAULTS = { "initial_funds": 300, "recruit_threshold": 300, "recruit_cost": 300, "max_riders": 50, "rider_speed": 50, "rider_start_x": 400, "rider_start_y": 400, "base_fee": 20, "fee_per_100": 5, "map_size": 800, "cell_size": 100, "max_...
  reads DEFAULT_CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")
  reads logger = logging.getLogger(__name__)
  reads _global_dict = None
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b30 "Special case handling:"
      <- Rider.__init__  0.61; case, special, path
  §2.4 b31 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner  0.59; directly, above, below, target, path
  §2.4 b27 "Based on an 8x8 grid system with 100x100 unit cells."
      <- init_system  0.52; 100, cell, grid
  §2.1 b5 "Grid Map: An 8x8 grid representing an 800x800 coordinate system. Each 100x100 unit is a grid cell."
      <- init_system  0.50; 100, cell, 800, map, parameter, grid
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- STATE_NAMES  0.45; pick, idle, state
  §2.2 b15 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider.__init__  0.45; deliver, idle, state, order, rider
  §2.5 b36 "Rider count and detailed information for each rider."
      <- Rider.__init__  0.45; count, rider
  §2.2 b17 "Pathfinding based on the grid coordinate system (prioritizing movement along streets)."
      <- Rider  0.42; along, street, grid, rider
[Possible conflict] b27 ['100', '8'] vs b5 ['100', '8', '800'] (shared: cell, grid, unit)
[Possible conflict] b14 ['0', '1'] vs b15 ['0', '2'] (shared: idle, logic, order, state, transition)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 50 == 20
[Executed code during this test]
  rider.Rider.move()
  rider.Rider._plan_to(target)
  globalvar._ensure()
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  reads _global_dict = None
  reads CELL_SIZE = 100
  reads MAP_SIZE = 800
  reads STATUS_ASSIGNED = "assigned"
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b24 "Order completion handling:"
      <- Order  0.94; completion, handl, order
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider.move  0.87; transition, pick, assign, idle, state, order
  §2.4 b30 "Special case handling:"
      <- Rider.move  0.78; case, special, path, handl
  §2.2 b15 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider.move  0.74; complet, transition, deliver, idle, state, order
  §2.4 b31 "Movement strategy for when a rider is directly above or below the target."
      <- Rider._plan_to  0.67; directly, above, below, target, special, case
  §2.2 b13 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
  §2.6 b44 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order  0.62; taken, distance, start, assign, time, restaurant
  §2.2 b12 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider.move  0.62; pick, deliver, assign, idle, special, case
[Possible conflict] b14 ['0', '1'] vs b15 ['0', '2'] (shared: idle, logic, order, state, transition)
[Possible conflict] b14 ['0', '1'] vs b12 ['0', '1', '2'] (shared: assign, idle, order, pick, state)
[Possible conflict] b15 ['0', '2'] vs b12 ['0', '1', '2'] (shared: deliver, idle, order, state)

[Across 5 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.4 b30 0.45, §2.3 b24 0.43, §2.2 b13 0.42, §2.4 b27 0.41, §2.2 b14 0.41, §2.2 b15 0.39, §2.5 b35 0.39, §2.4 b31 0.38
