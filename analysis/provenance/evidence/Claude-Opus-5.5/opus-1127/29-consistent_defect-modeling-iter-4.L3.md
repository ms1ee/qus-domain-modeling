[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (400 == 435)
[Executed code during this test]
  rider.Rider.__init__(rider_id, x, y, speed)
  system.init_system(config)
  rider.Rider._record(event, order_id)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  reads _global_dict = {}
  reads DEFAULT_SPEED = 20
  reads DEFAULT_START = (400, 400)
  reads DEFAULT_CONFIG = { "funds": 1000, "recruitment_cost": 500, "recruitment_threshold": 300, "rider_speed": 20, "rider_start": [400, 400], }
[PRD items linked to the executed code]  (strength; shared terms)
  §2.1 b10 "Recruitment Cost: 500 per rider (deducted from system funds)."
      <- DEFAULT_CONFIG  0.61; 500, cost, fund, recruitment, rider
  §2.1 b2 "System Funds: 1000 (to support rider recruitment and operational costs)"
      <- DEFAULT_CONFIG  0.52; 1000, cost, fund, recruitment, rider
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.51; case, special
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- RiderState  0.49; pick, idle, state, rider
  §2.3 b30 "Keep completed orders in the rider's order list as delivery history."
      <- Rider  0.45; history, delivery, order, rider
  §2.5 b42 "Display of the current system fund balance."
      <- init_system  0.41; current, fund
  §2.3 b32 "Record order completion time and delivery efficiency data."
      <- Rider._record  0.40; record, time, order
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- RiderState  0.39; deliver, pick, state, rider
[Possible conflict] b10 ['500'] vs b2 ['1000'] (shared: cost, fund, initializ, recruitment, resource)
[Possible conflict] b16 ['0', '1'] vs b18 ['1', '2'] (shared: logic, order, pick, state, transition)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 20 == 10
[Executed code during this test]
  rider.Rider.__init__(rider_id, x, y, speed)
  system.init_system(config)
  rider.Rider._record(event, order_id)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  reads _global_dict = {}
  reads DEFAULT_SPEED = 20
  reads DEFAULT_START = (400, 400)
  reads DEFAULT_CONFIG = { "funds": 1000, "recruitment_cost": 500, "recruitment_threshold": 300, "rider_speed": 20, "rider_start": [400, 400], }
[PRD items linked to the executed code]  (strength; shared terms)
  §2.1 b10 "Recruitment Cost: 500 per rider (deducted from system funds)."
      <- DEFAULT_CONFIG  0.61; 500, cost, fund, recruitment, rider
  §2.1 b2 "System Funds: 1000 (to support rider recruitment and operational costs)"
      <- DEFAULT_CONFIG  0.52; 1000, cost, fund, recruitment, rider
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.51; case, special
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- RiderState  0.49; pick, idle, state, rider
  §2.3 b30 "Keep completed orders in the rider's order list as delivery history."
      <- Rider  0.45; history, delivery, order, rider
  §2.5 b42 "Display of the current system fund balance."
      <- init_system  0.41; current, fund
  §2.3 b32 "Record order completion time and delivery efficiency data."
      <- Rider._record  0.40; record, time, order
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- RiderState  0.39; deliver, pick, state, rider
[Possible conflict] b10 ['500'] vs b2 ['1000'] (shared: cost, fund, initializ, recruitment, resource)
[Possible conflict] b16 ['0', '1'] vs b18 ['1', '2'] (shared: logic, order, pick, state, transition)

[Failing test] 4.2  test_rider_state_transition.py::test_rider_state_transition
  message: assert not [Order(id=1, res=(100, 100), cus=(200, 200), status=completed)]
[Executed code during this test]
  rider.Rider.move()
  rider.Rider._start_next_order()
  path_planner.PathPlanner.plan_points(start, end)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  reads _global_dict = {}
  reads _grid = GridMap()
  reads DEFAULT_SPEED = 20
  reads DEFAULT_START = (400, 400)
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b29 "Order completion handling:"
      <- Order  0.94; completion, handl, order
  §2.4 b37 "Special case handling:"
      <- Rider.move  0.78; case, special, path, handl
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider._start_next_order  0.76; pick, assign, idle, state, order, rider
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider.move  0.74; complet, transition, deliver, pick, state, order
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner.plan_points  0.66; directly, below, above, target, special, case
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- Rider.move  0.65; arriv, transition, deliver, pick, state, rider
  §2.2 b15 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
  §2.2 b21 "Support for horizontal and vertical movement, with handling for special location cases."
      <- PathPlanner.plan_points  0.64; vertical, horizontal, special, case, rider
[Possible conflict] b16 ['0', '1'] vs b18 ['1', '2'] (shared: logic, order, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b17 ['1', '2'] (shared: logic, pick, state, transition)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 0 == 20
[Executed code during this test]
  rider.Rider.move()
  rider.Rider._start_next_order()
  path_planner.PathPlanner.plan_points(start, end)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  reads _global_dict = {}
  reads _grid = GridMap()
  reads DEFAULT_SPEED = 20
  reads DEFAULT_START = (400, 400)
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b29 "Order completion handling:"
      <- Order  0.94; completion, handl, order
  §2.4 b37 "Special case handling:"
      <- Rider.move  0.78; case, special, path, handl
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider._start_next_order  0.76; pick, assign, idle, state, order, rider
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider.move  0.74; complet, transition, deliver, pick, state, order
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner.plan_points  0.66; directly, below, above, target, special, case
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- Rider.move  0.65; arriv, transition, deliver, pick, state, rider
  §2.2 b15 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
  §2.2 b21 "Support for horizontal and vertical movement, with handling for special location cases."
      <- PathPlanner.plan_points  0.64; vertical, horizontal, special, case, rider
[Possible conflict] b16 ['0', '1'] vs b18 ['1', '2'] (shared: logic, order, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b17 ['1', '2'] (shared: logic, pick, state, transition)

[Failing test] 8.1  test_order_completion.py::test_order_completion
  message: assert not [Order(id=1, res=(100, 100), cus=(200, 200), status=completed)]
[Executed code during this test]
  rider.Rider.move()
  rider.Rider._start_next_order()
  path_planner.PathPlanner.plan_points(start, end)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  reads _global_dict = {}
  reads _grid = GridMap()
  reads DEFAULT_SPEED = 20
  reads DEFAULT_START = (400, 400)
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b29 "Order completion handling:"
      <- Order  0.94; completion, handl, order
  §2.4 b37 "Special case handling:"
      <- Rider.move  0.78; case, special, path, handl
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider._start_next_order  0.76; pick, assign, idle, state, order, rider
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider.move  0.74; complet, transition, deliver, pick, state, order
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner.plan_points  0.66; directly, below, above, target, special, case
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- Rider.move  0.65; arriv, transition, deliver, pick, state, rider
  §2.2 b15 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
  §2.2 b21 "Support for horizontal and vertical movement, with handling for special location cases."
      <- PathPlanner.plan_points  0.64; vertical, horizontal, special, case, rider
[Possible conflict] b16 ['0', '1'] vs b18 ['1', '2'] (shared: logic, order, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b17 ['1', '2'] (shared: logic, pick, state, transition)

[Across 5 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.3 b29 0.60, §2.4 b37 0.59, §2.2 b16 0.59, §2.2 b18 0.59, §2.2 b17 0.55, §2.2 b15 0.55, §2.4 b38 0.55, §2.3 b32 0.52
