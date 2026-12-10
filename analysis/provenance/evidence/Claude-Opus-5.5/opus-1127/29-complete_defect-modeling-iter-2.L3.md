[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (0 == 435)
[Executed code during this test]
  rider.Rider.__init__(rider_id, x, y, speed)
  config.Configuration.__init__(file_path)
  config.Configuration.get(key, default)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  reads DEFAULTS = { "initial_funds": 300, "recruitment_threshold": 300, "recruitment_cost": 300, "order_revenue": 100, "rider_speed": 20, "max_riders": 20, "spawn_x": 0, "spawn_y": 0, "state_file": "dispatch_state.json", }
  reads _global_dict = {}
  reads CELL_SIZE = 100
  reads MAP_SIZE = 800
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b29 "Supports right-angle turns and straight-line movement."
      <- PathPlanner  0.73; straight, angle, right, movement, line, path
  §2.4 b31 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner  0.71; directly, above, below, target, movement, path
  §2.2 b13 "Rider state transition logic:"
      <- Rider  0.64; transition, state, rider
  §2.4 b30 "Special case handling:"
      <- Rider.__init__  0.61; case, special, path
  §2.5 b35 "Display of the current system fund balance."
      <- SystemManager  0.58; current, fund, display
  §2.1 b5 "Grid Map: An 8x8 grid representing an 800x800 coordinate system. Each 100x100 unit is a grid cell."
      <- GridMap  0.53; cell, 800, represent, coordinate, map, grid
  §2.2 b17 "Pathfinding based on the grid coordinate system (prioritizing movement along streets)."
      <- PathPlanner  0.52; along, street, movement, grid
  §2.4 b27 "Based on an 8x8 grid system with 100x100 unit cells."
      <- GridCell  0.52; 100, cell, grid
[Possible conflict] b5 ['100', '8', '800'] vs b27 ['100', '8'] (shared: cell, grid, unit)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 20 == 10
[Executed code during this test]
  rider.Rider.__init__(rider_id, x, y, speed)
  config.Configuration.__init__(file_path)
  config.Configuration.get(key, default)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  reads DEFAULTS = { "initial_funds": 300, "recruitment_threshold": 300, "recruitment_cost": 300, "order_revenue": 100, "rider_speed": 20, "max_riders": 20, "spawn_x": 0, "spawn_y": 0, "state_file": "dispatch_state.json", }
  reads _global_dict = {}
  reads CELL_SIZE = 100
  reads MAP_SIZE = 800
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b29 "Supports right-angle turns and straight-line movement."
      <- PathPlanner  0.73; straight, angle, right, movement, line, path
  §2.4 b31 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner  0.71; directly, above, below, target, movement, path
  §2.2 b13 "Rider state transition logic:"
      <- Rider  0.64; transition, state, rider
  §2.4 b30 "Special case handling:"
      <- Rider.__init__  0.61; case, special, path
  §2.5 b35 "Display of the current system fund balance."
      <- SystemManager  0.58; current, fund, display
  §2.1 b5 "Grid Map: An 8x8 grid representing an 800x800 coordinate system. Each 100x100 unit is a grid cell."
      <- GridMap  0.53; cell, 800, represent, coordinate, map, grid
  §2.2 b17 "Pathfinding based on the grid coordinate system (prioritizing movement along streets)."
      <- PathPlanner  0.52; along, street, movement, grid
  §2.4 b27 "Based on an 8x8 grid system with 100x100 unit cells."
      <- GridCell  0.52; 100, cell, grid
[Possible conflict] b5 ['100', '8', '800'] vs b27 ['100', '8'] (shared: cell, grid, unit)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 40 == 20
[Executed code during this test]
  path_planner.PathPlanner.plan_path_with_flag(start, end)
  order_model.Order.__init__(res_pos, cus_pos)
  rider.Rider._set_path(target)
  rider.Rider.move()
  globalvar._init()
  globalvar.get_value(key, default)
  reads _global_dict = {}
  reads CELL_SIZE = 100
  reads GRID_DIM = 8
  reads MAP_SIZE = 800
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b24 "Order completion handling:"
      <- Order  0.94; completion, handl, order
  §2.4 b31 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner.plan_path_with_flag  0.75; directly, below, above, target, movement, special
  §2.4 b29 "Supports right-angle turns and straight-line movement."
      <- PathPlanner  0.73; straight, angle, right, movement, line, path
  §2.6 b44 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order.__init__  0.65; taken, distance, start, assign, time, restaurant
  §2.2 b13 "Rider state transition logic:"
      <- Rider  0.64; transition, state, rider
  §2.4 b30 "Special case handling:"
      <- Rider._set_path  0.61; case, special, path
  §2.3 b25 "Record order completion time and delivery efficiency data."
      <- Order  0.59; completion, delivery, time, handl, order
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider.move  0.58; pick, idle, state, order, rider

[Across 5 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.4 b30 0.45, §2.3 b24 0.43, §2.2 b13 0.42, §2.4 b27 0.41, §2.2 b14 0.41, §2.2 b15 0.39, §2.5 b35 0.39, §2.4 b31 0.38
