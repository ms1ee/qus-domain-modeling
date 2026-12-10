[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (0 == 435)
[Executed code during this test]
  rider.Rider.__init__(rider_id)
  system.init_system()
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  rider.Rider._log(event, order_id)
  reads _state = {}
  reads INITIAL_FUNDS = 10000
  reads RECRUIT_COST = 500
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.62; case, special, path
  §2.5 b44 "Display of each rider's location, status, and number of assigned orders."
      <- Rider  0.41; assign, statu, order, rider
  §2.2 b14 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.37; assign, special, case, state, statu, order
  §2.1 b2 "System Funds: a sufficient initial amount (to support rider recruitment and operational costs)"
      <- init_system  0.35; cost, initial, fund, initialize, rider
  §2.5 b41 "Status monitoring features:"
      <- Rider  0.34; statu
  §2.2 b15 "Rider state transition logic:"
      <- init_system  0.32; state, rider
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.32; delivery, state, order, rider
  §2.1 b10 "Recruitment Cost: a fixed cost per rider (deducted from system funds)."
      <- init_system  0.31; cost, fund, rider
[Possible conflict] b14 ['0', '1', '2'] vs b18 ['0', '2'] (shared: deliver, idle, order, state)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 50 == 10
[Executed code during this test]
  rider.Rider.__init__(rider_id)
  system.init_system()
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  rider.Rider._log(event, order_id)
  reads _state = {}
  reads INITIAL_FUNDS = 10000
  reads RECRUIT_COST = 500
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.62; case, special, path
  §2.5 b44 "Display of each rider's location, status, and number of assigned orders."
      <- Rider  0.41; assign, statu, order, rider
  §2.2 b14 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.37; assign, special, case, state, statu, order
  §2.1 b2 "System Funds: a sufficient initial amount (to support rider recruitment and operational costs)"
      <- init_system  0.35; cost, initial, fund, initialize, rider
  §2.5 b41 "Status monitoring features:"
      <- Rider  0.34; statu
  §2.2 b15 "Rider state transition logic:"
      <- init_system  0.32; state, rider
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.32; delivery, state, order, rider
  §2.1 b10 "Recruitment Cost: a fixed cost per rider (deducted from system funds)."
      <- init_system  0.31; cost, fund, rider
[Possible conflict] b14 ['0', '1', '2'] vs b18 ['0', '2'] (shared: deliver, idle, order, state)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 0 == 20
[Executed code during this test]
  path_planner.PathPlanner.plan(start, end, speed)
  order_model.Order.__init__(res_pos, cus_pos)
  rider.Rider.__init__(rider_id)
  order_model.to_center(v)
  rider.Rider.move()
  globalvar._init()
  reads _state = {}
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b32 "Record order completion time and delivery efficiency data."
      <- Order  0.72; record, delivery, completion, time, order
  §2.4 b36 "Supports right-angle turns and straight-line movement."
      <- PathPlanner.plan  0.71; straight, turn, angle, right, line, path
  §2.3 b29 "Order completion handling:"
      <- Order.__init__  0.68; completion, order
  §2.6 b52 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order  0.63; taken, distance, start, assign, time, restaurant
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.62; case, special, path
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner.plan  0.59; directly, above, below, target, path
  §2.4 b34 "Based on an 8x8 grid system with 100x100 unit cells."
      <- to_center  0.51; 100, cell, grid
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider.move  0.43; deliver, idle, state, order

[Across 5 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.4 b37 0.44, §2.2 b14 0.37, §2.2 b18 0.36, §2.5 b44 0.35, §2.5 b41 0.34, §2.3 b32 0.34, §2.2 b15 0.33, §2.2 b16 0.33
