[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (400 == 435)
[Executed code during this test]
  rider.Rider.__init__(rider_id, x, y, speed)
  system.init_system(cfg)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  order_model.reset_order_ids(start)
  reads _global_dict = {}
  reads CELL_SIZE = 100
  reads MAP_SIZE = 800
  reads DEFAULT_SPEED = 50
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.62; case, special, path
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider  0.61; movement, rider
  §2.2 b21 "Support for horizontal and vertical movement, with handling for special location cases."
      <- Rider  0.57; vertical, movement, special, case, rider
  §2.4 b36 "Supports right-angle turns and straight-line movement."
      <- PathPlanner  0.57; turn, angle, right, pathfind, path, plann
  §2.4 b33 "Grid-based pathfinding algorithm:"
      <- PathPlanner  0.49; pathfind, path, plann
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider.__init__  0.49; complet, idle, state, order, rider
  §2.1 b2 "System Funds: a sufficient initial amount (to support rider recruitment and operational costs)"
      <- init_system  0.43; cost, initial, fund, recruitment, parameter, rider
  §2.2 b17 "Picking Up (1) → Delivering (2): When near the restaurant."
      <- RiderState  0.43; deliver, pick, state, rider
[Possible conflict] b18 ['0', '2'] vs b17 ['1', '2'] (shared: deliver, logic, state, transition)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 50 == 10
[Executed code during this test]
  rider.Rider.__init__(rider_id, x, y, speed)
  system.init_system(cfg)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  order_model.reset_order_ids(start)
  reads _global_dict = {}
  reads CELL_SIZE = 100
  reads MAP_SIZE = 800
  reads DEFAULT_SPEED = 50
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.62; case, special, path
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider  0.61; movement, rider
  §2.2 b21 "Support for horizontal and vertical movement, with handling for special location cases."
      <- Rider  0.57; vertical, movement, special, case, rider
  §2.4 b36 "Supports right-angle turns and straight-line movement."
      <- PathPlanner  0.57; turn, angle, right, pathfind, path, plann
  §2.4 b33 "Grid-based pathfinding algorithm:"
      <- PathPlanner  0.49; pathfind, path, plann
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider.__init__  0.49; complet, idle, state, order, rider
  §2.1 b2 "System Funds: a sufficient initial amount (to support rider recruitment and operational costs)"
      <- init_system  0.43; cost, initial, fund, recruitment, parameter, rider
  §2.2 b17 "Picking Up (1) → Delivering (2): When near the restaurant."
      <- RiderState  0.43; deliver, pick, state, rider
[Possible conflict] b18 ['0', '2'] vs b17 ['1', '2'] (shared: deliver, logic, state, transition)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 100 == 20
[Executed code during this test]
  rider.Rider.move()
  rider.Rider.__init__(rider_id, x, y, speed)
  globalvar._init()
  globalvar.get_value(key, default)
  order_model.Order.__init__(res_pos, cus_pos)
  order_model.Order._validate_pos(pos, label)
  reads _global_dict = {}
  reads CELL_SIZE = 100
  reads MAP_SIZE = 800
  reads DEFAULT_SPEED = 50
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b29 "Order completion handling:"
      <- Order  0.94; completion, handl, order
  §2.2 b15 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.62; case, special, path
  §2.6 b52 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order  0.61; taken, distance, start, assign, time, restaurant
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider  0.61; movement, rider
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Order  0.59; complet, delivery, deliver, order
  §2.2 b21 "Support for horizontal and vertical movement, with handling for special location cases."
      <- Rider  0.57; vertical, movement, special, case, rider
  §2.3 b32 "Record order completion time and delivery efficiency data."
      <- Order  0.57; delivery, completion, time, handl, order

[Across 5 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.2 b18 0.44, §2.4 b37 0.44, §2.2 b16 0.41, §2.2 b17 0.39, §2.2 b14 0.39, §2.2 b15 0.37, §2.3 b32 0.37, §2.6 b51 0.37
