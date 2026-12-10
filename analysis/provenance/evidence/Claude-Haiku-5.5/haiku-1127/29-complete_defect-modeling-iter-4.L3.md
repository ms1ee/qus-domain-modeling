[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (400 == 435)
[Executed code during this test]
  rider.Rider.__init__(rider_id)
  config.SystemConfig.load(path)
  config.SystemConfig.validate()
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  reads DEFAULT_CONFIG_PATH = "dispatch_config.json"
  reads logger = logging.getLogger(__name__)
  reads _store: Dict[str, Any] = {}
  reads CELL_SIZE = 100
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.87; pick, logic, assign, idle, state, order
  §2.4 b27 "Based on an 8x8 grid system with 100x100 unit cells."
      <- SystemConfig  0.75; 100, cell, unit, path, grid
  §2.4 b31 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.75; directly, below, above, target, movement, special
  §2.2 b15 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.69; delivery, logic, deliver, idle, state, order
  §2.2 b11 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.66; identifier, unique, speed, attribut, current, coordinat
  §2.2 b13 "Rider state transition logic:"
      <- Rider  0.64; logic, state, rider
  §2.4 b30 "Special case handling:"
      <- Rider.__init__  0.61; case, special, path
  §2.2 b16 "Rider movement algorithm implementation:"
      <- Rider  0.60; movement, rider
[Possible conflict] b14 ['0', '1'] vs b15 ['0', '2'] (shared: idle, logic, order, state, transition)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 50 == 10
[Executed code during this test]
  rider.Rider.__init__(rider_id)
  config.SystemConfig.load(path)
  config.SystemConfig.validate()
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  reads DEFAULT_CONFIG_PATH = "dispatch_config.json"
  reads logger = logging.getLogger(__name__)
  reads _store: Dict[str, Any] = {}
  reads CELL_SIZE = 100
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.87; pick, logic, assign, idle, state, order
  §2.4 b27 "Based on an 8x8 grid system with 100x100 unit cells."
      <- SystemConfig  0.75; 100, cell, unit, path, grid
  §2.4 b31 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.75; directly, below, above, target, movement, special
  §2.2 b15 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.69; delivery, logic, deliver, idle, state, order
  §2.2 b11 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.66; identifier, unique, speed, attribut, current, coordinat
  §2.2 b13 "Rider state transition logic:"
      <- Rider  0.64; logic, state, rider
  §2.4 b30 "Special case handling:"
      <- Rider.__init__  0.61; case, special, path
  §2.2 b16 "Rider movement algorithm implementation:"
      <- Rider  0.60; movement, rider
[Possible conflict] b14 ['0', '1'] vs b15 ['0', '2'] (shared: idle, logic, order, state, transition)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 100 == 20
[Executed code during this test]
  order_model.Order.__init__(res_pos, cus_pos)
  rider.Rider.move()
  rider.Rider._plan_to(target, order)
  globalvar._init()
  globalvar.get_value(key, default)
  grid.GridMap.contains(x, y)
  reads _store: Dict[str, Any] = {}
  reads CELL_SIZE = 100
  reads MAP_SIZE = 800
  reads Point = Tuple[int, int]
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.87; pick, logic, assign, idle, state, order
  §2.4 b31 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.75; directly, below, above, target, movement, special
  §2.6 b44 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order  0.71; taken, distance, start, assign, time, location
  §2.3 b24 "Order completion handling:"
      <- Order.__init__  0.70; completion, order
  §2.2 b15 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.69; delivery, logic, deliver, idle, state, order
  §2.2 b11 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.66; identifier, unique, speed, attribut, current, coordinat
  §2.2 b13 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
  §2.4 b30 "Special case handling:"
      <- Rider._plan_to  0.61; case, special, path
[Possible conflict] b14 ['0', '1'] vs b15 ['0', '2'] (shared: idle, logic, order, state, transition)

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.2 b14 0.50, §2.4 b31 0.45, §2.4 b30 0.45, §2.2 b11 0.44, §2.2 b12 0.43, §2.2 b15 0.43, §2.4 b27 0.43, §2.2 b16 0.43
