[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (50 == 435)
[Executed code during this test]
  rider.Rider.__init__(rider_id)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  order.OrderManager.__init__()
  path_planner.Grid.__init__(width, height, cell_size)
  reads _global_dict = {}
  reads CELL_HALF = CELL_SIZE // 2
  reads CELL_SIZE = 100
  reads GRID_CELLS = 8
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.77; pick, assign, idle, state, order, rider
  §2.2 b18 "Support for horizontal and vertical movement, with handling for special location cases."
      <- Rider  0.74; horizontal, vertical, movement, special, case, rider
  §2.2 b11 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.69; identifier, position, unique, speed, attribut, current
  §2.4 b30 "Special case handling:"
      <- Rider.__init__  0.61; case, special, path
  §2.2 b15 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.61; delivery, deliver, idle, state, order, rider
  §2.2 b16 "Rider movement algorithm implementation:"
      <- Rider  0.60; movement, rider
  §2.2 b12 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.57; pick, deliver, assign, idle, special, case
  §2.4 b27 "Based on an 8x8 grid system with 100x100 unit cells."
      <- Rider  0.56; cell, unit, path, grid
[Possible conflict] b14 ['0', '1'] vs b15 ['0', '2'] (shared: idle, logic, order, state, transition)
[Possible conflict] b14 ['0', '1'] vs b12 ['0', '1', '2'] (shared: assign, idle, order, pick, state)
[Possible conflict] b15 ['0', '2'] vs b12 ['0', '1', '2'] (shared: deliver, idle, order, state)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 50 == 10
[Executed code during this test]
  rider.Rider.__init__(rider_id)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  order.OrderManager.__init__()
  path_planner.Grid.__init__(width, height, cell_size)
  reads _global_dict = {}
  reads CELL_HALF = CELL_SIZE // 2
  reads CELL_SIZE = 100
  reads GRID_CELLS = 8
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.77; pick, assign, idle, state, order, rider
  §2.2 b18 "Support for horizontal and vertical movement, with handling for special location cases."
      <- Rider  0.74; horizontal, vertical, movement, special, case, rider
  §2.2 b11 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.69; identifier, position, unique, speed, attribut, current
  §2.4 b30 "Special case handling:"
      <- Rider.__init__  0.61; case, special, path
  §2.2 b15 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.61; delivery, deliver, idle, state, order, rider
  §2.2 b16 "Rider movement algorithm implementation:"
      <- Rider  0.60; movement, rider
  §2.2 b12 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.57; pick, deliver, assign, idle, special, case
  §2.4 b27 "Based on an 8x8 grid system with 100x100 unit cells."
      <- Rider  0.56; cell, unit, path, grid
[Possible conflict] b14 ['0', '1'] vs b15 ['0', '2'] (shared: idle, logic, order, state, transition)
[Possible conflict] b14 ['0', '1'] vs b12 ['0', '1', '2'] (shared: assign, idle, order, pick, state)
[Possible conflict] b15 ['0', '2'] vs b12 ['0', '1', '2'] (shared: deliver, idle, order, state)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 50 == 20
[Executed code during this test]
  rider.Rider.move()
  path_planner.straight_line_case(a, b)
  rider.Rider._set_target(point)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  reads _global_dict = {}
  reads STATUS_PENDING = "pending"
  reads CELL_HALF = CELL_SIZE // 2
  reads CELL_SIZE = 100
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b24 "Order completion handling:"
      <- Rider.move  0.94; completion, handl, order
  §2.2 b16 "Rider movement algorithm implementation:"
      <- PathPlanner  0.93; movement, algorithm, rider
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.77; pick, assign, idle, state, order, rider
  §2.4 b31 "Movement strategy for when a rider is directly above or below the target."
      <- straight_line_case  0.75; directly, below, above, target, movement, special
  §2.2 b18 "Support for horizontal and vertical movement, with handling for special location cases."
      <- Rider  0.74; horizontal, vertical, movement, special, case, rider
  §2.4 b30 "Special case handling:"
      <- Rider._set_target  0.72; case, special, path, plann
  §2.4 b33 "Mechanisms to avoid path conflicts and deadlocks."
      <- PathPlanner  0.69; conflict, avoid, deadlock, path, plann
  §2.2 b11 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.69; identifier, position, unique, speed, attribut, current

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.2 b14 0.50, §2.4 b31 0.45, §2.4 b30 0.45, §2.2 b11 0.44, §2.2 b12 0.43, §2.2 b15 0.43, §2.4 b27 0.43, §2.2 b16 0.43
