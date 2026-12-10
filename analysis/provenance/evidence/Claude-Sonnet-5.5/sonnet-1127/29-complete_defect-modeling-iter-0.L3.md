[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (0 == 435)
[Executed code during this test]
  rider.Rider.__init__(rider_id)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  pathplanner.GridMap.__init__()
  pathplanner.PathPlanner.__init__(grid)
  reads _state = {}
  reads CELL = 100
  reads DIM = 8
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b27 "Based on an 8x8 grid system with 100x100 unit cells."
      <- GridMap  0.75; 100, cell, unit, path, grid
  §2.4 b30 "Special case handling:"
      <- Rider.__init__  0.61; case, special, path
  §2.1 b5 "Grid Map: An 8x8 grid representing an 800x800 coordinate system. Each 100x100 unit is a grid cell."
      <- GridMap  0.46; 100, cell, unit, map, grid
  §2.4 b26 "Grid-based pathfinding algorithm:"
      <- PathPlanner  0.43; path, plann, grid
  §2.3 b25 "Record order completion time and delivery efficiency data."
      <- Rider  0.41; record, delivery, order
  §2.4 b29 "Supports right-angle turns and straight-line movement."
      <- PathPlanner  0.41; angle, right, path, plann, grid
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.39; assign, state, order, rider
  §2.2 b12 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.38; assign, special, case, state, statu, order
[Possible conflict] b27 ['100', '8'] vs b5 ['100', '8', '800'] (shared: cell, grid, unit)
[Possible conflict] b14 ['0', '1'] vs b12 ['0', '1', '2'] (shared: assign, idle, order, pick, state)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 0 == 20
[Executed code during this test]
  rider.Rider.__init__(rider_id)
  globalvar._init()
  globalvar.get_value(key, default)
  order_model.Order.__init__(res_pos, cus_pos)
  pathplanner.GridMap.__init__()
  pathplanner.GridMap.center(v)
  reads _state = {}
  reads _ids = itertools.count(1)
  reads CELL = 100
  reads DIM = 8
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b27 "Based on an 8x8 grid system with 100x100 unit cells."
      <- GridMap  0.75; 100, cell, unit, path, grid
  §2.3 b25 "Record order completion time and delivery efficiency data."
      <- Order  0.73; record, completion, delivery, time, order
  §2.3 b24 "Order completion handling:"
      <- Order  0.70; completion, order
  §2.6 b44 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order  0.65; taken, distance, start, assign, time, restaurant
  §2.4 b30 "Special case handling:"
      <- Rider.__init__  0.61; case, special, path
  §2.1 b5 "Grid Map: An 8x8 grid representing an 800x800 coordinate system. Each 100x100 unit is a grid cell."
      <- GridMap  0.46; 100, cell, unit, map, grid
  §2.4 b26 "Grid-based pathfinding algorithm:"
      <- PathPlanner  0.43; path, plann, grid
  §2.4 b29 "Supports right-angle turns and straight-line movement."
      <- PathPlanner  0.41; angle, right, path, plann, grid
[Possible conflict] b27 ['100', '8'] vs b5 ['100', '8', '800'] (shared: cell, grid, unit)

[Across 5 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.4 b30 0.45, §2.2 b14 0.38, §2.3 b25 0.38, §2.2 b15 0.36, §2.2 b12 0.36, §2.4 b27 0.34, §2.5 b35 0.34, §2.2 b13 0.33
