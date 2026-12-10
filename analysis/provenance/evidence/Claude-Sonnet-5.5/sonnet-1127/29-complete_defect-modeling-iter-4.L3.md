[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (0 == 435)
[Executed code during this test]
  rider.Rider.__init__(rider_id, speed)
  system.init_system()
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  rider.Rider._log(event, order_id)
  reads _global_dict = {}
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b30 "Special case handling:"
      <- Rider.__init__  0.61; case, special, path
  §2.5 b35 "Display of the current system fund balance."
      <- SystemManager  0.58; current, fund, display
  §2.3 b25 "Record order completion time and delivery efficiency data."
      <- Rider  0.41; record, delivery, order
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider.__init__  0.37; idle, state, order, rider
  §2.5 b34 "Status monitoring features:"
      <- Rider  0.35; statu
  §2.5 b38 "An ASCII character map display (8x8 grid)."
      <- SystemManager  0.34; map, display, grid
  §2.4 b26 "Grid-based pathfinding algorithm:"
      <- SystemManager  0.33; path, grid
  §2.2 b13 "Rider state transition logic:"
      <- init_system  0.32; state, rider

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 50 == 10
[Executed code during this test]
  rider.Rider.__init__(rider_id, speed)
  system.init_system()
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  rider.Rider._log(event, order_id)
  reads _global_dict = {}
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b30 "Special case handling:"
      <- Rider.__init__  0.61; case, special, path
  §2.5 b35 "Display of the current system fund balance."
      <- SystemManager  0.58; current, fund, display
  §2.3 b25 "Record order completion time and delivery efficiency data."
      <- Rider  0.41; record, delivery, order
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider.__init__  0.37; idle, state, order, rider
  §2.5 b34 "Status monitoring features:"
      <- Rider  0.35; statu
  §2.5 b38 "An ASCII character map display (8x8 grid)."
      <- SystemManager  0.34; map, display, grid
  §2.4 b26 "Grid-based pathfinding algorithm:"
      <- SystemManager  0.33; path, grid
  §2.2 b13 "Rider state transition logic:"
      <- init_system  0.32; state, rider

[Failing test] 4.1  test_order_assignment.py::test_find_best_rider_for_order
  message: AttributeError: 'NoneType' object has no attribute 'rider_id'
[Executed code during this test]
  rider.Rider.__init__(rider_id, speed)
  path_planner.to_center(v)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  order.find_best_rider_for_order(order)
  reads _global_dict = {}
  reads _counter = itertools.count(1)
  reads CELL = 100
  reads MAP_SIZE = 800
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b25 "Record order completion time and delivery efficiency data."
      <- Order  0.73; record, completion, delivery, time, order
  §2.3 b24 "Order completion handling:"
      <- Order  0.70; completion, order
  §2.4 b30 "Special case handling:"
      <- Rider.__init__  0.61; case, special, path
  §2.6 b44 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order  0.57; taken, distance, start, time, restaurant, customer
  §2.1 b5 "Grid Map: An 8x8 grid representing an 800x800 coordinate system. Each 100x100 unit is a grid cell."
      <- to_center  0.43; cell, 800, coordinate, map, grid
  §2.4 b27 "Based on an 8x8 grid system with 100x100 unit cells."
      <- CELL  0.40; 100, cell
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider.__init__  0.37; idle, state, order, rider
  §2.5 b36 "Rider count and detailed information for each rider."
      <- _counter  0.37; count
[Possible conflict] b5 ['100', '8', '800'] vs b27 ['100', '8'] (shared: cell, grid, unit)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 0 == 20
[Executed code during this test]
  rider.Rider.move()
  rider.Rider.__init__(rider_id, speed)
  globalvar._init()
  globalvar.get_value(key, default)
  order_model.Order.__init__(res_pos, cus_pos)
  path_planner.PathPlanner.horizontal_first(pos)
  reads _global_dict = {}
  reads _counter = itertools.count(1)
  reads CELL = 100
  reads MAP_SIZE = 800
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider.move  0.84; transition, pick, assign, idle, state, order
  §2.3 b25 "Record order completion time and delivery efficiency data."
      <- Order  0.73; record, completion, delivery, time, order
  §2.2 b15 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider.move  0.71; complet, transition, deliver, idle, state, order
  §2.3 b24 "Order completion handling:"
      <- Rider.move  0.70; completion, order
  §2.4 b30 "Special case handling:"
      <- Rider.__init__  0.61; case, special, path
  §2.6 b44 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order  0.57; taken, distance, start, time, restaurant, customer
  §2.2 b13 "Rider state transition logic:"
      <- Rider.move  0.55; transition, state
  §2.2 b12 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider.move  0.47; pick, deliver, assign, idle, state, statu
[Possible conflict] b14 ['0', '1'] vs b15 ['0', '2'] (shared: idle, logic, order, state, transition)
[Possible conflict] b14 ['0', '1'] vs b12 ['0', '1', '2'] (shared: assign, idle, order, pick, state)
[Possible conflict] b15 ['0', '2'] vs b12 ['0', '1', '2'] (shared: deliver, idle, order, state)

[Across 5 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.4 b30 0.45, §2.2 b14 0.38, §2.3 b25 0.38, §2.2 b15 0.36, §2.2 b12 0.36, §2.4 b27 0.34, §2.5 b35 0.34, §2.2 b13 0.33
