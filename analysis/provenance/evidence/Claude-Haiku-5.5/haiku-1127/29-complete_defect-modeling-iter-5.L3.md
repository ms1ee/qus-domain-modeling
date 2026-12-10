[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (50 == 435)
[Executed code during this test]
  path_planner.GridMap.__init__(map_size, cell_size)
  rider.Rider.__init__(rider_id)
  config.get_config()
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  reads _active_config: Optional[SystemConfig] = None
  reads _global_dict: dict = {}
  reads Point = Tuple[int, int]
  reads EVENT_SPAWN = "spawn"
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b31 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.78; directly, below, above, target, movement, special
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.77; pick, assign, idle, state, order, rider
  §2.4 b27 "Based on an 8x8 grid system with 100x100 unit cells."
      <- GridMap.__init__  0.69; 100, cell, unit, grid
  §2.2 b11 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.69; identifier, position, unique, speed, attribut, current
  §2.1 b5 "Grid Map: An 8x8 grid representing an 800x800 coordinate system. Each 100x100 unit is a grid cell."
      <- GridMap  0.64; 100, cell, unit, 800, coordinate, map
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
  message: assert 100 == 10
[Executed code during this test]
  path_planner.GridMap.__init__(map_size, cell_size)
  rider.Rider.__init__(rider_id)
  config.get_config()
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  reads _active_config: Optional[SystemConfig] = None
  reads _global_dict: dict = {}
  reads Point = Tuple[int, int]
  reads EVENT_SPAWN = "spawn"
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b31 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.78; directly, below, above, target, movement, special
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.77; pick, assign, idle, state, order, rider
  §2.4 b27 "Based on an 8x8 grid system with 100x100 unit cells."
      <- GridMap.__init__  0.69; 100, cell, unit, grid
  §2.2 b11 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.69; identifier, position, unique, speed, attribut, current
  §2.1 b5 "Grid Map: An 8x8 grid representing an 800x800 coordinate system. Each 100x100 unit is a grid cell."
      <- GridMap  0.64; 100, cell, unit, 800, coordinate, map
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
  message: assert 50 == 20
[Executed code during this test]
  rider.Rider.move()
  order_model.Order.__init__(res_pos, cus_pos)
  path_planner.GridMap.__init__(map_size, cell_size)
  config.get_config()
  globalvar._init()
  globalvar.get_value(key, default)
  reads _active_config: Optional[SystemConfig] = None
  reads _global_dict: dict = {}
  reads _ORDER_IDS = itertools.count(1)
  reads logger = logging.getLogger(__name__)
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b25 "Record order completion time and delivery efficiency data."
      <- Order  0.94; efficiency, record, completion, delivery, time, order
  §2.4 b31 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.78; directly, below, above, target, movement, special
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.77; pick, assign, idle, state, order, rider
  §2.2 b15 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider.move  0.74; complet, transition, delivery, idle, state, order
  §2.3 b24 "Order completion handling:"
      <- Order.__init__  0.70; completion, order
  §2.4 b27 "Based on an 8x8 grid system with 100x100 unit cells."
      <- GridMap.__init__  0.69; 100, cell, unit, grid
  §2.2 b11 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.69; identifier, position, unique, speed, attribut, current
  §2.6 b44 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order  0.67; taken, distance, start, assign, time, restaurant
[Possible conflict] b14 ['0', '1'] vs b15 ['0', '2'] (shared: idle, logic, order, state, transition)

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.2 b14 0.50, §2.4 b31 0.45, §2.4 b30 0.45, §2.2 b11 0.44, §2.2 b12 0.43, §2.2 b15 0.43, §2.4 b27 0.43, §2.2 b16 0.43
