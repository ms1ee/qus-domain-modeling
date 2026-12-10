[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (0 == 435)
[Executed code during this test]
  system.init_system()
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  rider.Rider.__init__(rider_id)
  rider.Rider._log(event, order_id)
  reads _state = {}
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b30 "Special case handling:"
      <- Rider  0.61; case, special, path
  §2.4 b27 "Based on an 8x8 grid system with 100x100 unit cells."
      <- init_system  0.52; 100, cell, grid
  §2.3 b25 "Record order completion time and delivery efficiency data."
      <- Rider  0.41; record, delivery, order
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.39; assign, state, order, rider
  §2.2 b12 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.38; assign, special, case, state, statu, order
  §2.1 b3 "Rider ID Counter: 0 (to ensure unique rider IDs)"
      <- init_system  0.36; counter, parameter, initialize, rider
  §2.1 b5 "Grid Map: An 8x8 grid representing an 800x800 coordinate system. Each 100x100 unit is a grid cell."
      <- init_system  0.36; 100, cell, parameter, initialize, grid
  §2.5 b34 "Status monitoring features:"
      <- Rider  0.35; statu
[Possible conflict] b27 ['100', '8'] vs b5 ['100', '8', '800'] (shared: cell, grid, unit)
[Possible conflict] b14 ['0', '1'] vs b12 ['0', '1', '2'] (shared: assign, idle, order, pick, state)
[Possible conflict] b3 ['0'] vs b5 ['100', '8', '800'] (shared: automatically, core, initializ, initialize, parameter)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 50 == 10
[Executed code during this test]
  system.init_system()
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  rider.Rider.__init__(rider_id)
  rider.Rider._log(event, order_id)
  reads _state = {}
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b30 "Special case handling:"
      <- Rider  0.61; case, special, path
  §2.4 b27 "Based on an 8x8 grid system with 100x100 unit cells."
      <- init_system  0.52; 100, cell, grid
  §2.3 b25 "Record order completion time and delivery efficiency data."
      <- Rider  0.41; record, delivery, order
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.39; assign, state, order, rider
  §2.2 b12 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.38; assign, special, case, state, statu, order
  §2.1 b3 "Rider ID Counter: 0 (to ensure unique rider IDs)"
      <- init_system  0.36; counter, parameter, initialize, rider
  §2.1 b5 "Grid Map: An 8x8 grid representing an 800x800 coordinate system. Each 100x100 unit is a grid cell."
      <- init_system  0.36; 100, cell, parameter, initialize, grid
  §2.5 b34 "Status monitoring features:"
      <- Rider  0.35; statu
[Possible conflict] b27 ['100', '8'] vs b5 ['100', '8', '800'] (shared: cell, grid, unit)
[Possible conflict] b14 ['0', '1'] vs b12 ['0', '1', '2'] (shared: assign, idle, order, pick, state)
[Possible conflict] b3 ['0'] vs b5 ['100', '8', '800'] (shared: automatically, core, initializ, initialize, parameter)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 0 == 20
[Executed code during this test]
  rider.Rider.move()
  order_model.to_center(v)
  rider.Rider._step_toward(tx, ty)
  globalvar._init()
  globalvar.get_value(key, default)
  order_model.Order.__init__(res_pos, cus_pos)
  reads _state = {}
  reads _counter = itertools.count(1)
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b25 "Record order completion time and delivery efficiency data."
      <- Order  0.73; record, completion, delivery, time, order
  §2.3 b24 "Order completion handling:"
      <- Rider.move  0.70; completion, order
  §2.6 b44 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order  0.65; taken, distance, start, assign, time, restaurant
  §2.4 b30 "Special case handling:"
      <- Rider  0.61; case, special, path
  §2.4 b27 "Based on an 8x8 grid system with 100x100 unit cells."
      <- to_center  0.52; 100, cell, grid
  §2.2 b15 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider.move  0.50; complet, deliver, state, order
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.39; assign, state, order, rider
  §2.2 b18 "Support for horizontal and vertical movement, with handling for special location cases."
      <- Rider._step_toward  0.38; vertical, horizontal
[Possible conflict] b15 ['0', '2'] vs b14 ['0', '1'] (shared: idle, logic, order, state, transition)

[Across 5 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.4 b30 0.45, §2.2 b14 0.38, §2.3 b25 0.38, §2.2 b15 0.36, §2.2 b12 0.36, §2.4 b27 0.34, §2.5 b35 0.34, §2.2 b13 0.33
