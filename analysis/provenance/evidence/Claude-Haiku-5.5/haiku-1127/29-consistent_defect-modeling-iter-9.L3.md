[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (400 == 435)
[Executed code during this test]
  system.SystemManager.__init__(recruit_threshold, recruit_cost, max_ticks_per_order)
  rider.Rider.__init__(rider_id, x, y, speed)
  system.init_system(config_path)
  globalvar._init()
  globalvar.get_value(key)
  globalvar.set_value(key, value)
  reads _global_vars: Dict[str, Any] = {}
  reads DEFAULT_SPEED = 20
  reads EVENT_SPAWN = "spawn"
  reads IDLE = 0
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b29 "Order completion handling:"
      <- SystemManager.__init__  0.68; completion, order
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.62; case, special, path
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider.__init__  0.60; movement, rider
  §2.6 b59 "System state consistency checks."
      <- SystemManager  0.53; consistency, error, state, handl, command
  §2.1 b10 "Recruitment Cost: 500 per rider (deducted from system funds)."
      <- SystemManager.__init__  0.49; deduct, cost, fund, rider
  §2.1 b2 "System Funds: 1000 (to support rider recruitment and operational costs)"
      <- init_system  0.46; 1000, cost, fund, startup, rider
  §2.6 b51 "`status`: Provides a snapshot of the simulation's current state, including system funds and the status (idle, picking up, delivering) and order list for all riders."
      <- SystemManager  0.43; simul, current, fund, state, command, order
  §2.6 b56 "Input validation and error handling:"
      <- SystemManager  0.43; error, handl, command
[Possible conflict] b10 ['500'] vs b2 ['1000'] (shared: cost, fund, initializ, recruitment, resource)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 20 == 10
[Executed code during this test]
  system.SystemManager.__init__(recruit_threshold, recruit_cost, max_ticks_per_order)
  rider.Rider.__init__(rider_id, x, y, speed)
  system.init_system(config_path)
  globalvar._init()
  globalvar.get_value(key)
  globalvar.set_value(key, value)
  reads _global_vars: Dict[str, Any] = {}
  reads DEFAULT_SPEED = 20
  reads EVENT_SPAWN = "spawn"
  reads IDLE = 0
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b29 "Order completion handling:"
      <- SystemManager.__init__  0.68; completion, order
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.62; case, special, path
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider.__init__  0.60; movement, rider
  §2.6 b59 "System state consistency checks."
      <- SystemManager  0.53; consistency, error, state, handl, command
  §2.1 b10 "Recruitment Cost: 500 per rider (deducted from system funds)."
      <- SystemManager.__init__  0.49; deduct, cost, fund, rider
  §2.1 b2 "System Funds: 1000 (to support rider recruitment and operational costs)"
      <- init_system  0.46; 1000, cost, fund, startup, rider
  §2.6 b51 "`status`: Provides a snapshot of the simulation's current state, including system funds and the status (idle, picking up, delivering) and order list for all riders."
      <- SystemManager  0.43; simul, current, fund, state, command, order
  §2.6 b56 "Input validation and error handling:"
      <- SystemManager  0.43; error, handl, command
[Possible conflict] b10 ['500'] vs b2 ['1000'] (shared: cost, fund, initializ, recruitment, resource)

[Failing test] 4.2  test_rider_state_transition.py::test_rider_state_transition
  message: assert 0 == 1
[Executed code during this test]
  rider.Rider.move()
  order_model.Order.__init__(res_pos, cus_pos)
  path_planner.PathPlanner.plan(start, goal)
  grid_map.GridMap.snap(x, y)
  globalvar._init()
  globalvar.get_value(key)
  reads _global_vars: Dict[str, Any] = {}
  reads CELL_SIZE = 100
  reads MAP_SIZE = 800
  reads STATUS_PENDING = "pending"
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider.move  0.68; transition, pick, idle, state, order, rider
  §2.3 b29 "Order completion handling:"
      <- Order.__init__  0.68; completion, order
  §2.2 b15 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
  §2.6 b52 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order.__init__  0.63; taken, start, distance, time, assign, customer
  §2.2 b21 "Support for horizontal and vertical movement, with handling for special location cases."
      <- PathPlanner.plan  0.62; vertical, horizontal, case, special
  §2.4 b37 "Special case handling:"
      <- Rider.move  0.62; case, special, path
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider.move  0.60; movement, rider
  §2.3 b24 "Automatic Coordinate Transformation: Converts input coordinates to the top-left corner of the corresponding grid cell."
      <- GridMap.snap  0.58; corner, top, convert, left, cell, coordinate

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 0 == 20
[Executed code during this test]
  rider.Rider.move()
  order_model.Order.__init__(res_pos, cus_pos)
  path_planner.PathPlanner.plan(start, goal)
  grid_map.GridMap.snap(x, y)
  globalvar._init()
  globalvar.get_value(key)
  reads _global_vars: Dict[str, Any] = {}
  reads CELL_SIZE = 100
  reads MAP_SIZE = 800
  reads STATUS_PENDING = "pending"
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider.move  0.68; transition, pick, idle, state, order, rider
  §2.3 b29 "Order completion handling:"
      <- Order.__init__  0.68; completion, order
  §2.2 b15 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
  §2.6 b52 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order.__init__  0.63; taken, start, distance, time, assign, customer
  §2.2 b21 "Support for horizontal and vertical movement, with handling for special location cases."
      <- PathPlanner.plan  0.62; vertical, horizontal, case, special
  §2.4 b37 "Special case handling:"
      <- Rider.move  0.62; case, special, path
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider.move  0.60; movement, rider
  §2.3 b24 "Automatic Coordinate Transformation: Converts input coordinates to the top-left corner of the corresponding grid cell."
      <- GridMap.snap  0.58; corner, top, convert, left, cell, coordinate

[Failing test] 6.3a  test_rider_history.py::test_rider_history
  message: AssertionError: assert 1 >= 4
[Executed code during this test]
  rider.Rider.move()
  order_model.Order.__init__(res_pos, cus_pos)
  path_planner.PathPlanner.plan(start, goal)
  grid_map.GridMap.snap(x, y)
  globalvar._init()
  globalvar.get_value(key)
  reads _global_vars: Dict[str, Any] = {}
  reads CELL_SIZE = 100
  reads MAP_SIZE = 800
  reads STATUS_PENDING = "pending"
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider.move  0.68; transition, pick, idle, state, order, rider
  §2.3 b29 "Order completion handling:"
      <- Order.__init__  0.68; completion, order
  §2.2 b15 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
  §2.6 b52 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order.__init__  0.63; taken, start, distance, time, assign, customer
  §2.2 b21 "Support for horizontal and vertical movement, with handling for special location cases."
      <- PathPlanner.plan  0.62; vertical, horizontal, case, special
  §2.4 b37 "Special case handling:"
      <- Rider.move  0.62; case, special, path
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider.move  0.60; movement, rider
  §2.3 b24 "Automatic Coordinate Transformation: Converts input coordinates to the top-left corner of the corresponding grid cell."
      <- GridMap.snap  0.58; corner, top, convert, left, cell, coordinate

[Failing test] 6.3b  test_rider_history.py::test_rider_history
  message: AssertionError: assert 1 >= 4
[Executed code during this test]
  rider.Rider.move()
  order_model.Order.__init__(res_pos, cus_pos)
  path_planner.PathPlanner.plan(start, goal)
  grid_map.GridMap.snap(x, y)
  globalvar._init()
  globalvar.get_value(key)
  reads _global_vars: Dict[str, Any] = {}
  reads CELL_SIZE = 100
  reads MAP_SIZE = 800
  reads STATUS_PENDING = "pending"
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider.move  0.68; transition, pick, idle, state, order, rider
  §2.3 b29 "Order completion handling:"
      <- Order.__init__  0.68; completion, order
  §2.2 b15 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
  §2.6 b52 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order.__init__  0.63; taken, start, distance, time, assign, customer
  §2.2 b21 "Support for horizontal and vertical movement, with handling for special location cases."
      <- PathPlanner.plan  0.62; vertical, horizontal, case, special
  §2.4 b37 "Special case handling:"
      <- Rider.move  0.62; case, special, path
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider.move  0.60; movement, rider
  §2.3 b24 "Automatic Coordinate Transformation: Converts input coordinates to the top-left corner of the corresponding grid cell."
      <- GridMap.snap  0.58; corner, top, convert, left, cell, coordinate

[Failing test] 8.1  test_order_completion.py::test_order_completion
  message: assert not [<order_model.Order object at 0x7eed59dd85e0>]
[Executed code during this test]
  rider.Rider.move()
  system.SystemManager.__init__(recruit_threshold, recruit_cost, max_ticks_per_order)
  order_model.Order.__init__(res_pos, cus_pos)
  path_planner.PathPlanner.plan(start, goal)
  grid_map.GridMap.snap(x, y)
  globalvar._init()
  reads _global_vars: Dict[str, Any] = {}
  reads CELL_SIZE = 100
  reads MAP_SIZE = 800
  reads STATUS_ASSIGNED = "assigned"
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider.move  0.68; transition, pick, idle, state, order, rider
  §2.3 b29 "Order completion handling:"
      <- SystemManager.__init__  0.68; completion, order
  §2.2 b15 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
  §2.6 b52 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order.__init__  0.63; taken, start, distance, time, assign, customer
  §2.2 b21 "Support for horizontal and vertical movement, with handling for special location cases."
      <- PathPlanner.plan  0.62; vertical, horizontal, case, special
  §2.4 b37 "Special case handling:"
      <- Rider.move  0.62; case, special, path
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider.move  0.60; movement, rider
  §2.3 b24 "Automatic Coordinate Transformation: Converts input coordinates to the top-left corner of the corresponding grid cell."
      <- GridMap.snap  0.58; corner, top, convert, left, cell, coordinate

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.2 b16 0.73, §2.2 b18 0.70, §2.2 b15 0.64, §2.4 b37 0.64, §2.2 b14 0.62, §2.2 b19 0.62, §2.3 b29 0.62, §2.4 b38 0.62
