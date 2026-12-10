[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (0 == 435)
[Executed code during this test]
  rider.Rider.__init__(rider_id, x, y, speed, planner)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  grid.Grid.__init__(map_size, cell_size)
  grid.GridCell.__init__(grid_x, grid_y)
  reads _global_dict: Dict[str, Any] = {}
  reads CELL_SIZE = 100
  reads MAP_SIZE = 800
  reads DEFAULT_LOAD_PENALTY = 100
[PRD items linked to the executed code]  (strength; shared terms)
  §2.5 b35 "Display of the current system fund balance."
      <- SystemManager  0.86; balance, current, fund, display
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.77; pick, assign, idle, state, order, rider
  §2.4 b31 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner  0.70; directly, above, below, target, movement, path
  §2.2 b11 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.66; identifier, unique, speed, attribut, current, coordinat
  §2.2 b12 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.62; pick, deliver, assign, idle, special, case
  §2.4 b30 "Special case handling:"
      <- Rider.__init__  0.61; case, special, path
  §2.2 b15 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.61; delivery, deliver, idle, state, order, rider
  §2.2 b16 "Rider movement algorithm implementation:"
      <- Rider.__init__  0.60; movement, rider
[Possible conflict] b14 ['0', '1'] vs b12 ['0', '1', '2'] (shared: assign, idle, order, pick, state)
[Possible conflict] b14 ['0', '1'] vs b15 ['0', '2'] (shared: idle, logic, order, state, transition)
[Possible conflict] b12 ['0', '1', '2'] vs b15 ['0', '2'] (shared: deliver, idle, order, state)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 50 == 10
[Executed code during this test]
  rider.Rider.__init__(rider_id, x, y, speed, planner)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  grid.Grid.__init__(map_size, cell_size)
  grid.GridCell.__init__(grid_x, grid_y)
  reads _global_dict: Dict[str, Any] = {}
  reads CELL_SIZE = 100
  reads MAP_SIZE = 800
  reads DEFAULT_LOAD_PENALTY = 100
[PRD items linked to the executed code]  (strength; shared terms)
  §2.5 b35 "Display of the current system fund balance."
      <- SystemManager  0.86; balance, current, fund, display
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.77; pick, assign, idle, state, order, rider
  §2.4 b31 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner  0.70; directly, above, below, target, movement, path
  §2.2 b11 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.66; identifier, unique, speed, attribut, current, coordinat
  §2.2 b12 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.62; pick, deliver, assign, idle, special, case
  §2.4 b30 "Special case handling:"
      <- Rider.__init__  0.61; case, special, path
  §2.2 b15 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.61; delivery, deliver, idle, state, order, rider
  §2.2 b16 "Rider movement algorithm implementation:"
      <- Rider.__init__  0.60; movement, rider
[Possible conflict] b14 ['0', '1'] vs b12 ['0', '1', '2'] (shared: assign, idle, order, pick, state)
[Possible conflict] b14 ['0', '1'] vs b15 ['0', '2'] (shared: idle, logic, order, state, transition)
[Possible conflict] b12 ['0', '1', '2'] vs b15 ['0', '2'] (shared: deliver, idle, order, state)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 0 == 20
[Executed code during this test]
  path_planner.PathPlanner.plan(start, goal, speed)
  order_model.Order.__init__(res_pos, cus_pos, start_time)
  rider.Rider.move()
  globalvar._init()
  globalvar.get_value(key, default)
  grid.Grid.__init__(map_size, cell_size)
  reads _global_dict: Dict[str, Any] = {}
  reads CELL_SIZE = 100
  reads GRID_DIMENSION = MAP_SIZE // CELL_SIZE
  reads MAP_SIZE = 800
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b31 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner.plan  0.78; directly, below, above, target, movement, special
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.77; pick, assign, idle, state, order, rider
  §2.2 b18 "Support for horizontal and vertical movement, with handling for special location cases."
      <- PathPlanner.plan  0.74; horizontal, vertical, movement, special, case, rider
  §2.3 b24 "Order completion handling:"
      <- Order.__init__  0.70; completion, order
  §2.6 b44 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order  0.70; taken, distance, start, assign, time, restaurant
  §2.2 b11 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.66; identifier, unique, speed, attribut, current, coordinat
  §2.2 b13 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
  §2.2 b12 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.62; pick, deliver, assign, idle, special, case
[Possible conflict] b14 ['0', '1'] vs b12 ['0', '1', '2'] (shared: assign, idle, order, pick, state)

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.2 b14 0.50, §2.4 b31 0.45, §2.4 b30 0.45, §2.2 b11 0.44, §2.2 b12 0.43, §2.2 b15 0.43, §2.4 b27 0.43, §2.2 b16 0.43
