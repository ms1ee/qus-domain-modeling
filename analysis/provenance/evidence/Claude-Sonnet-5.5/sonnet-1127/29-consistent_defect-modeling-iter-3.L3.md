[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (400 == 435)
[Executed code during this test]
  rider.Rider.__init__(rider_id)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  gridmap.GridMap.__init__()
  order_model.reset_counter()
  reads _state = {}
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.76; pick, assign, idle, state, order, rider
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider  0.62; delivery, deliver, pick, state, order, rider
  §2.4 b34 "Based on a 10x10 grid system with 100x100 unit cells."
      <- GridMap  0.61; 100, cell, unit, path, grid
  §2.2 b14 "Status Management: `state` (1=idle, 2=picking up, 3=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.60; deliver, pick, special, case, assign, idle
  §2.5 b42 "Display of the current system fund balance."
      <- SystemManager  0.56; current, fund, display
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.51; case, special
  §2.3 b30 "Keep completed orders in the rider's order list as delivery history."
      <- Rider  0.45; history, delivery, order, rider
  §2.5 b44 "Display of each rider's location, status, and number of assigned orders."
      <- Rider  0.41; assign, statu, order, rider
[Possible conflict] b16 ['0', '1'] vs b18 ['1', '2'] (shared: logic, order, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b14 ['1', '2', '3'] (shared: assign, idle, order, pick, state)
[Possible conflict] b18 ['1', '2'] vs b14 ['1', '2', '3'] (shared: deliver, order, pick, state)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 20 == 10
[Executed code during this test]
  rider.Rider.__init__(rider_id)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  gridmap.GridMap.__init__()
  order_model.reset_counter()
  reads _state = {}
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.76; pick, assign, idle, state, order, rider
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider  0.62; delivery, deliver, pick, state, order, rider
  §2.4 b34 "Based on a 10x10 grid system with 100x100 unit cells."
      <- GridMap  0.61; 100, cell, unit, path, grid
  §2.2 b14 "Status Management: `state` (1=idle, 2=picking up, 3=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.60; deliver, pick, special, case, assign, idle
  §2.5 b42 "Display of the current system fund balance."
      <- SystemManager  0.56; current, fund, display
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.51; case, special
  §2.3 b30 "Keep completed orders in the rider's order list as delivery history."
      <- Rider  0.45; history, delivery, order, rider
  §2.5 b44 "Display of each rider's location, status, and number of assigned orders."
      <- Rider  0.41; assign, statu, order, rider
[Possible conflict] b16 ['0', '1'] vs b18 ['1', '2'] (shared: logic, order, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b14 ['1', '2', '3'] (shared: assign, idle, order, pick, state)
[Possible conflict] b18 ['1', '2'] vs b14 ['1', '2', '3'] (shared: deliver, order, pick, state)

[Failing test] 4.2  test_rider_state_transition.py::test_rider_state_transition
  message: assert not [<order_model.Order object at 0x7b29b1a77eb0>]
[Executed code during this test]
  pathplanner.PathPlanner.plan(start, end)
  globalvar._init()
  globalvar.get_value(key, default)
  gridmap.GridMap.clamp(v)
  gridmap.GridMap.to_cell_corner(x, y)
  order_model.Order.__init__(res_pos, cus_pos)
  reads _state = {}
  reads _counter = itertools.count(1)
  reads _grid = GridMap()
  reads _planner = PathPlanner()
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.76; pick, assign, idle, state, order, rider
  §2.3 b32 "Record order completion time and delivery efficiency data."
      <- Order  0.71; record, completion, delivery, time, order
  §2.3 b29 "Order completion handling:"
      <- Order  0.68; completion, order
  §2.6 b52 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order  0.63; taken, start, distance, time, assign, customer
  §2.2 b21 "Support for horizontal and vertical movement, with handling for special location cases."
      <- PathPlanner.plan  0.62; vertical, horizontal, case, special
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider  0.62; delivery, deliver, pick, state, order, rider
  §2.4 b37 "Special case handling:"
      <- PathPlanner  0.62; case, special, path
  §2.4 b34 "Based on a 10x10 grid system with 100x100 unit cells."
      <- GridMap  0.61; 100, cell, unit, path, grid
[Possible conflict] b16 ['0', '1'] vs b18 ['1', '2'] (shared: logic, order, pick, state, transition)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 0 == 20
[Executed code during this test]
  pathplanner.PathPlanner.plan(start, end)
  globalvar._init()
  globalvar.get_value(key, default)
  gridmap.GridMap.clamp(v)
  gridmap.GridMap.to_cell_corner(x, y)
  order_model.Order.__init__(res_pos, cus_pos)
  reads _state = {}
  reads _counter = itertools.count(1)
  reads _grid = GridMap()
  reads _planner = PathPlanner()
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.76; pick, assign, idle, state, order, rider
  §2.3 b32 "Record order completion time and delivery efficiency data."
      <- Order  0.71; record, completion, delivery, time, order
  §2.3 b29 "Order completion handling:"
      <- Order  0.68; completion, order
  §2.6 b52 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order  0.63; taken, start, distance, time, assign, customer
  §2.2 b21 "Support for horizontal and vertical movement, with handling for special location cases."
      <- PathPlanner.plan  0.62; vertical, horizontal, case, special
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider  0.62; delivery, deliver, pick, state, order, rider
  §2.4 b37 "Special case handling:"
      <- PathPlanner  0.62; case, special, path
  §2.4 b34 "Based on a 10x10 grid system with 100x100 unit cells."
      <- GridMap  0.61; 100, cell, unit, path, grid
[Possible conflict] b16 ['0', '1'] vs b18 ['1', '2'] (shared: logic, order, pick, state, transition)

[Failing test] 8.1  test_order_completion.py::test_order_completion
  message: assert not [<order_model.Order object at 0x794c09bf20e0>]
[Executed code during this test]
  pathplanner.PathPlanner.plan(start, end)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  gridmap.GridMap.__init__()
  gridmap.GridMap.clamp(v)
  reads _state = {}
  reads _counter = itertools.count(1)
  reads _grid = GridMap()
  reads _planner = PathPlanner()
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.76; pick, assign, idle, state, order, rider
  §2.3 b32 "Record order completion time and delivery efficiency data."
      <- Order  0.71; record, completion, delivery, time, order
  §2.3 b29 "Order completion handling:"
      <- Order  0.68; completion, order
  §2.6 b52 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order  0.63; taken, start, distance, time, assign, customer
  §2.2 b21 "Support for horizontal and vertical movement, with handling for special location cases."
      <- PathPlanner.plan  0.62; vertical, horizontal, case, special
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider  0.62; delivery, deliver, pick, state, order, rider
  §2.4 b37 "Special case handling:"
      <- PathPlanner  0.62; case, special, path
  §2.4 b34 "Based on a 10x10 grid system with 100x100 unit cells."
      <- GridMap  0.61; 100, cell, unit, path, grid
[Possible conflict] b16 ['0', '1'] vs b18 ['1', '2'] (shared: logic, order, pick, state, transition)

[Across 5 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.2 b16 0.55, §2.4 b37 0.55, §2.2 b18 0.55, §2.3 b32 0.54, §2.3 b29 0.50, §2.2 b14 0.49, §2.3 b30 0.46, §2.6 b51 0.46
