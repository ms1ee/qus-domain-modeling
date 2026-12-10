[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (400 == 435)
[Executed code during this test]
  rider.Rider.__init__(rider_id, x, y, speed)
  system.init_system(config)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  path_planner.PathPlanner.__init__(cell_size)
  reads _global_dict = None
  reads DEFAULT_SPEED = 20
  reads IDLE = 0
  reads START_X = 400
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.62; case, special, path
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider  0.60; movement, rider
  §2.4 b36 "Supports right-angle turns and straight-line movement."
      <- PathPlanner  0.48; turn, angle, right, path
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- STATE_NAMES  0.46; pick, idle, state
  §2.1 b10 "Recruitment Cost: 500 per rider (deducted from system funds)."
      <- RECRUITMENT_COST  0.46; 500, cost, recruitment
  §2.1 b2 "System Funds: 1000 (to support rider recruitment and operational costs)"
      <- init_system  0.43; cost, fund, recruitment, parameter, rider
  §2.3 b32 "Record order completion time and delivery efficiency data."
      <- Rider  0.41; record, delivery, order
  §2.2 b21 "Support for horizontal and vertical movement, with handling for special location cases."
      <- Rider  0.38; movement, case, special, rider
[Possible conflict] b10 ['500'] vs b2 ['1000'] (shared: cost, fund, initializ, recruitment, resource)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 20 == 10
[Executed code during this test]
  rider.Rider.__init__(rider_id, x, y, speed)
  system.init_system(config)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  path_planner.PathPlanner.__init__(cell_size)
  reads _global_dict = None
  reads DEFAULT_SPEED = 20
  reads IDLE = 0
  reads START_X = 400
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.62; case, special, path
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider  0.60; movement, rider
  §2.4 b36 "Supports right-angle turns and straight-line movement."
      <- PathPlanner  0.48; turn, angle, right, path
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- STATE_NAMES  0.46; pick, idle, state
  §2.1 b10 "Recruitment Cost: 500 per rider (deducted from system funds)."
      <- RECRUITMENT_COST  0.46; 500, cost, recruitment
  §2.1 b2 "System Funds: 1000 (to support rider recruitment and operational costs)"
      <- init_system  0.43; cost, fund, recruitment, parameter, rider
  §2.3 b32 "Record order completion time and delivery efficiency data."
      <- Rider  0.41; record, delivery, order
  §2.2 b21 "Support for horizontal and vertical movement, with handling for special location cases."
      <- Rider  0.38; movement, case, special, rider
[Possible conflict] b10 ['500'] vs b2 ['1000'] (shared: cost, fund, initializ, recruitment, resource)

[Failing test] 4.2  test_rider_state_transition.py::test_rider_state_transition
  message: assert not [Order(id=1, [100, 100, 200, 200], status=completed)]
[Executed code during this test]
  rider.Rider.move()
  path_planner.PathPlanner.plan(start, end)
  rider.Rider._advance_towards(tx, ty, budget)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  reads _global_dict = None
  reads DEFAULT_SPEED = 20
  reads DELIVERING = 2
  reads IDLE = 0
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b29 "Order completion handling:"
      <- Order  0.94; completion, handl, order
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider.move  0.74; complet, transition, deliver, pick, state, order
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner.plan  0.73; directly, above, below, target, strategy, path
  §2.4 b37 "Special case handling:"
      <- Rider._advance_towards  0.73; case, special, path, plann
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider.move  0.68; transition, pick, idle, state, order, rider
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- Rider.move  0.65; arriv, transition, deliver, pick, state, rider
  §2.2 b15 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
  §2.6 b52 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order  0.61; taken, start, distance, time, assign, customer
[Possible conflict] b18 ['1', '2'] vs b16 ['0', '1'] (shared: logic, order, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b17 ['1', '2'] (shared: logic, pick, state, transition)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 0 == 20
[Executed code during this test]
  rider.Rider.move()
  path_planner.PathPlanner.plan(start, end)
  rider.Rider._advance_towards(tx, ty, budget)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  reads _global_dict = None
  reads DEFAULT_SPEED = 20
  reads DELIVERING = 2
  reads IDLE = 0
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b29 "Order completion handling:"
      <- Order  0.94; completion, handl, order
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider.move  0.74; complet, transition, deliver, pick, state, order
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner.plan  0.73; directly, above, below, target, strategy, path
  §2.4 b37 "Special case handling:"
      <- Rider._advance_towards  0.73; case, special, path, plann
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider.move  0.68; transition, pick, idle, state, order, rider
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- Rider.move  0.65; arriv, transition, deliver, pick, state, rider
  §2.2 b15 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
  §2.6 b52 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order  0.61; taken, start, distance, time, assign, customer
[Possible conflict] b18 ['1', '2'] vs b16 ['0', '1'] (shared: logic, order, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b17 ['1', '2'] (shared: logic, pick, state, transition)

[Failing test] 8.1  test_order_completion.py::test_order_completion
  message: assert not [Order(id=1, [100, 100, 200, 200], status=completed)]
[Executed code during this test]
  rider.Rider.move()
  path_planner.PathPlanner.plan(start, end)
  rider.Rider._advance_towards(tx, ty, budget)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  reads _global_dict = None
  reads DEFAULT_SPEED = 20
  reads DELIVERING = 2
  reads IDLE = 0
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b29 "Order completion handling:"
      <- Order  0.94; completion, handl, order
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider.move  0.74; complet, transition, deliver, pick, state, order
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner.plan  0.73; directly, above, below, target, strategy, path
  §2.4 b37 "Special case handling:"
      <- Rider._advance_towards  0.73; case, special, path, plann
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider.move  0.68; transition, pick, idle, state, order, rider
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- Rider.move  0.65; arriv, transition, deliver, pick, state, rider
  §2.2 b15 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
  §2.6 b52 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order  0.61; taken, start, distance, time, assign, customer
[Possible conflict] b18 ['1', '2'] vs b16 ['0', '1'] (shared: logic, order, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b17 ['1', '2'] (shared: logic, pick, state, transition)

[Across 5 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.3 b29 0.60, §2.4 b37 0.59, §2.2 b16 0.59, §2.2 b18 0.59, §2.2 b17 0.55, §2.2 b15 0.55, §2.4 b38 0.55, §2.3 b32 0.52
