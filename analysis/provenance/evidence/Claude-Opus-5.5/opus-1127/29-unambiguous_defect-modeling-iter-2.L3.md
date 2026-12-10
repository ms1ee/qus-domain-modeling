[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (400 == 435)
[Executed code during this test]
  rider.Rider.__init__(rider_id, x, y, speed)
  system.init_system(config)
  rider.Rider._record(event, order_id)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  reads _global_dict = None
  reads DEFAULT_SPEED = 100
  reads SPAWN_POINTS = [ (400, 400), (0, 0), (800, 800), (0, 800), (800, 0), (400, 0), (0, 400), (800, 400), (400, 800), (200, 600), ]
  reads STATE_NAMES = {0: "idle", 1: "picking up", 2: "delivering"}
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.51; case, special
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider.__init__  0.49; complet, idle, state, order, rider
  §2.1 b2 "System Funds: a sufficient initial amount (to support rider recruitment and operational costs)"
      <- init_system  0.43; cost, initial, fund, recruitment, parameter, rider
  §2.1 b10 "Recruitment Cost: a fixed cost per rider (deducted from system funds)."
      <- init_system  0.43; cost, fund, recruitment, rider
  §2.2 b20 "Pathfinding based on the grid coordinate system (prioritizing movement along streets)."
      <- Rider  0.42; along, street, grid, rider
  §2.2 b17 "Picking Up (1) → Delivering (2): When near the restaurant."
      <- STATE_NAMES  0.41; deliver, pick, state
  §2.3 b32 "Record order completion time and delivery efficiency data."
      <- Rider._record  0.39; record, time, order
  §2.3 b30 "Handle completed orders in the rider's order list appropriately."
      <- Rider.__init__  0.34; complet, order, rider
[Possible conflict] b18 ['0', '2'] vs b17 ['1', '2'] (shared: deliver, logic, state, transition)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 100 == 10
[Executed code during this test]
  rider.Rider.__init__(rider_id, x, y, speed)
  system.init_system(config)
  rider.Rider._record(event, order_id)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  reads _global_dict = None
  reads DEFAULT_SPEED = 100
  reads SPAWN_POINTS = [ (400, 400), (0, 0), (800, 800), (0, 800), (800, 0), (400, 0), (0, 400), (800, 400), (400, 800), (200, 600), ]
  reads STATE_NAMES = {0: "idle", 1: "picking up", 2: "delivering"}
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.51; case, special
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider.__init__  0.49; complet, idle, state, order, rider
  §2.1 b2 "System Funds: a sufficient initial amount (to support rider recruitment and operational costs)"
      <- init_system  0.43; cost, initial, fund, recruitment, parameter, rider
  §2.1 b10 "Recruitment Cost: a fixed cost per rider (deducted from system funds)."
      <- init_system  0.43; cost, fund, recruitment, rider
  §2.2 b20 "Pathfinding based on the grid coordinate system (prioritizing movement along streets)."
      <- Rider  0.42; along, street, grid, rider
  §2.2 b17 "Picking Up (1) → Delivering (2): When near the restaurant."
      <- STATE_NAMES  0.41; deliver, pick, state
  §2.3 b32 "Record order completion time and delivery efficiency data."
      <- Rider._record  0.39; record, time, order
  §2.3 b30 "Handle completed orders in the rider's order list appropriately."
      <- Rider.__init__  0.34; complet, order, rider
[Possible conflict] b18 ['0', '2'] vs b17 ['1', '2'] (shared: deliver, logic, state, transition)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 0 == 20
[Executed code during this test]
  order_model.Order.__init__(res_pos, cus_pos, start_time)
  path_planner.PathPlanner.is_special_case(start, end)
  rider.Rider.move()
  rider.Rider._accept(order)
  globalvar._init()
  globalvar.get_value(key, default)
  reads _global_dict = None
  reads DEFAULT_SPEED = 100
  reads SPAWN_POINTS = [ (400, 400), (0, 0), (800, 800), (0, 800), (800, 0), (400, 0), (0, 400), (800, 400), (400, 800), (200, 600), ]
  reads STATE_NAMES = {0: "idle", 1: "picking up", 2: "delivering"}
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b29 "Order completion handling:"
      <- Order.__init__  0.68; completion, order
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner.is_special_case  0.63; directly, below, above, target, special, case
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider.move  0.63; delivery, deliver, idle, state, order, rider
  §2.4 b37 "Special case handling:"
      <- Rider._accept  0.62; case, special, path
  §2.6 b52 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order  0.61; taken, distance, start, assign, time, restaurant
  §2.3 b32 "Record order completion time and delivery efficiency data."
      <- Order.__init__  0.58; efficiency, completion, time, order
  §2.2 b17 "Picking Up (1) → Delivering (2): When near the restaurant."
      <- Rider.move  0.57; pick, deliver, restaurant, state, rider
  §2.2 b16 "Idle (0) → Picking Up (1): At an appropriate time after an order is assigned."
      <- Rider._accept  0.53; pick, assign, time, state, order, rider
[Possible conflict] b18 ['0', '2'] vs b17 ['1', '2'] (shared: deliver, logic, state, transition)
[Possible conflict] b18 ['0', '2'] vs b16 ['0', '1'] (shared: idle, logic, order, state, transition)
[Possible conflict] b17 ['1', '2'] vs b16 ['0', '1'] (shared: logic, pick, state, transition)

[Across 5 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.2 b18 0.44, §2.4 b37 0.44, §2.2 b16 0.41, §2.2 b17 0.39, §2.2 b14 0.39, §2.2 b15 0.37, §2.3 b32 0.37, §2.6 b51 0.37
