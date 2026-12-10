[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (400 == 435)
[Executed code during this test]
  rider.Rider.__init__(rider_id, x, y, speed)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  order_model.Order.reset_counter()
  rider.Rider.__repr__()
  reads _global_dict = {}
  reads DEFAULT_SPEED = 50
  reads DEFAULT_X = 400
  reads DEFAULT_Y = 400
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.70; transition, pick, assign, state, order, rider
  §2.2 b13 "Rider state transition logic:"
      <- Rider  0.64; transition, state, rider
  §2.4 b30 "Special case handling:"
      <- Rider.__init__  0.61; case, special, path
  §2.2 b15 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Order  0.60; complet, delivery, deliver, order
  §2.5 b36 "Rider count and detailed information for each rider."
      <- Rider.__init__  0.45; count, rider
  §2.3 b20 "User Input Format: `[restaurant_x, restaurant_y, customer_x, customer_y]` (range 0-800)."
      <- Order  0.45; 800, restaurant, customer, input, order
  §2.5 b34 "Status monitoring features:"
      <- Order  0.35; statu
  §2.2 b12 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Order  0.34; pick, deliver, assign, statu, order
[Possible conflict] b14 ['0', '1'] vs b15 ['0', '2'] (shared: idle, logic, order, state, transition)
[Possible conflict] b14 ['0', '1'] vs b20 ['0', '800'] (shared: order)
[Possible conflict] b14 ['0', '1'] vs b12 ['0', '1', '2'] (shared: assign, idle, order, pick, state)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 50 == 10
[Executed code during this test]
  rider.Rider.__init__(rider_id, x, y, speed)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  order_model.Order.reset_counter()
  rider.Rider.__repr__()
  reads _global_dict = {}
  reads DEFAULT_SPEED = 50
  reads DEFAULT_X = 400
  reads DEFAULT_Y = 400
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.70; transition, pick, assign, state, order, rider
  §2.2 b13 "Rider state transition logic:"
      <- Rider  0.64; transition, state, rider
  §2.4 b30 "Special case handling:"
      <- Rider.__init__  0.61; case, special, path
  §2.2 b15 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Order  0.60; complet, delivery, deliver, order
  §2.5 b36 "Rider count and detailed information for each rider."
      <- Rider.__init__  0.45; count, rider
  §2.3 b20 "User Input Format: `[restaurant_x, restaurant_y, customer_x, customer_y]` (range 0-800)."
      <- Order  0.45; 800, restaurant, customer, input, order
  §2.5 b34 "Status monitoring features:"
      <- Order  0.35; statu
  §2.2 b12 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Order  0.34; pick, deliver, assign, statu, order
[Possible conflict] b14 ['0', '1'] vs b15 ['0', '2'] (shared: idle, logic, order, state, transition)
[Possible conflict] b14 ['0', '1'] vs b20 ['0', '800'] (shared: order)
[Possible conflict] b14 ['0', '1'] vs b12 ['0', '1', '2'] (shared: assign, idle, order, pick, state)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 0 == 20
[Executed code during this test]
  rider.Rider._plan(target)
  path_planner.PathPlanner.to_grid_center(v)
  path_planner.PathPlanner.find_path(start, end)
  globalvar._init()
  globalvar.get_value(key, default)
  order_model.Order.__init__(res_pos, cus_pos)
  reads _global_dict = {}
  reads CELL_SIZE = 100
  reads MAP_SIZE = 800
  reads DEFAULT_SPEED = 50
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.70; transition, pick, assign, state, order, rider
  §2.2 b13 "Rider state transition logic:"
      <- Rider  0.64; transition, state, rider
  §2.4 b30 "Special case handling:"
      <- Rider._plan  0.61; case, special, path
  §2.2 b15 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Order  0.60; complet, delivery, deliver, order
  §2.4 b26 "Grid-based pathfinding algorithm:"
      <- PathPlanner  0.59; pathfind, path, grid
  §2.4 b27 "Based on an 8x8 grid system with 100x100 unit cells."
      <- PathPlanner.to_grid_center  0.58; 100, cell, path, grid
  §2.1 b5 "Grid Map: An 8x8 grid representing an 800x800 coordinate system. Each 100x100 unit is a grid cell."
      <- PathPlanner.to_grid_center  0.47; 100, cell, 800, coordinate, grid
  §2.4 b31 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner.find_path  0.45; above, directly, below, path
[Possible conflict] b14 ['0', '1'] vs b15 ['0', '2'] (shared: idle, logic, order, state, transition)
[Possible conflict] b27 ['100', '8'] vs b5 ['100', '8', '800'] (shared: cell, grid, unit)

[Across 5 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.2 b14 0.46, §2.4 b30 0.45, §2.2 b15 0.44, §2.2 b13 0.40, §2.2 b12 0.35, §2.4 b27 0.34, §2.6 b43 0.34, §2.2 b16 0.33
