[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (0 == 435)
[Executed code during this test]
  rider.Rider.__init__(rider_id)
  system.init_system()
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  path_planner.PathPlanner.__init__(grid_size, cell_size)
  reads _global_dict = {}
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b30 "Special case handling:"
      <- Rider.__init__  0.61; case, special, path
  §2.4 b27 "Based on an 8x8 grid system with 100x100 unit cells."
      <- init_system  0.52; 100, cell, grid
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.39; assign, state, order, rider
  §2.4 b29 "Supports right-angle turns and straight-line movement."
      <- PathPlanner  0.37; angle, right, path, grid
  §2.2 b12 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.33; assign, special, case, state, order, rider
  §2.1 b5 "Grid Map: An 8x8 grid representing an 800x800 coordinate system. Each 100x100 unit is a grid cell."
      <- init_system  0.33; 100, cell, initialize, grid
  §2.4 b26 "Grid-based pathfinding algorithm:"
      <- PathPlanner  0.33; path, grid
  §2.2 b13 "Rider state transition logic:"
      <- init_system  0.32; state, rider
[Possible conflict] b27 ['100', '8'] vs b5 ['100', '8', '800'] (shared: cell, grid, unit)
[Possible conflict] b14 ['0', '1'] vs b12 ['0', '1', '2'] (shared: assign, idle, order, pick, state)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 100 == 10
[Executed code during this test]
  rider.Rider.__init__(rider_id)
  system.init_system()
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  path_planner.PathPlanner.__init__(grid_size, cell_size)
  reads _global_dict = {}
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b30 "Special case handling:"
      <- Rider.__init__  0.61; case, special, path
  §2.4 b27 "Based on an 8x8 grid system with 100x100 unit cells."
      <- init_system  0.52; 100, cell, grid
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.39; assign, state, order, rider
  §2.4 b29 "Supports right-angle turns and straight-line movement."
      <- PathPlanner  0.37; angle, right, path, grid
  §2.2 b12 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.33; assign, special, case, state, order, rider
  §2.1 b5 "Grid Map: An 8x8 grid representing an 800x800 coordinate system. Each 100x100 unit is a grid cell."
      <- init_system  0.33; 100, cell, initialize, grid
  §2.4 b26 "Grid-based pathfinding algorithm:"
      <- PathPlanner  0.33; path, grid
  §2.2 b13 "Rider state transition logic:"
      <- init_system  0.32; state, rider
[Possible conflict] b27 ['100', '8'] vs b5 ['100', '8', '800'] (shared: cell, grid, unit)
[Possible conflict] b14 ['0', '1'] vs b12 ['0', '1', '2'] (shared: assign, idle, order, pick, state)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 0 == 20
[Executed code during this test]
  rider.Rider.move()
  rider.Rider.__init__(rider_id)
  path_planner.PathPlanner.__init__(grid_size, cell_size)
  globalvar._init()
  globalvar.get_value(key, default)
  order_model.Order.__init__(res_pos, cus_pos)
  reads _global_dict = {}
  reads _counter = [0]
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b24 "Order completion handling:"
      <- Rider.move  0.70; completion, order
  §2.6 b44 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order  0.65; taken, distance, start, assign, time, restaurant
  §2.4 b30 "Special case handling:"
      <- Rider.__init__  0.61; case, special, path
  §2.3 b25 "Record order completion time and delivery efficiency data."
      <- Order  0.55; completion, delivery, time, order
  §2.4 b27 "Based on an 8x8 grid system with 100x100 unit cells."
      <- PathPlanner.__init__  0.52; 100, cell, grid
  §2.2 b15 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider.move  0.50; complet, deliver, state, order
  §2.6 b43 "`status`: Provides a snapshot of the simulation's current state, including system funds and the status (idle, picking up, delivering) and order list for all riders."
      <- Rider.move  0.42; fund, pick, deliver, state, statu, order
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.39; assign, state, order, rider
[Possible conflict] b15 ['0', '2'] vs b14 ['0', '1'] (shared: idle, logic, order, state, transition)

[Across 5 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.4 b30 0.45, §2.2 b14 0.38, §2.3 b25 0.38, §2.2 b15 0.36, §2.2 b12 0.36, §2.4 b27 0.34, §2.5 b35 0.34, §2.2 b13 0.33
