[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (400 == 435)
[Executed code during this test]
  rider.Rider.__init__(rider_id, x, y, speed)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  path_planner.PathPlanner.__init__(cell_size, map_size)
  rider.Rider.__repr__()
  reads _global_dict = None
  reads CELL_SIZE = 100
  reads MAP_SIZE = 800
  reads DEFAULT_SPEED = 20
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b15 "Rider state transition logic:"
      <- Rider  0.64; transition, state, rider
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.62; case, special, path
  §2.1 b10 "Recruitment Cost: 500 per rider (deducted from system funds)."
      <- DEFAULT_CONFIG  0.61; 500, cost, fund, recruitment, rider
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider  0.60; movement, rider
  §2.1 b2 "System Funds: 1000 (to support rider recruitment and operational costs)"
      <- DEFAULT_CONFIG  0.52; 1000, cost, fund, recruitment, rider
  §2.4 b36 "Supports right-angle turns and straight-line movement."
      <- PathPlanner  0.52; turn, angle, right, path, plann
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- STATE_NAMES  0.49; pick, idle, state, rider
  §2.3 b30 "Keep completed orders in the rider's order list as delivery history."
      <- Rider  0.45; history, delivery, order, rider
[Possible conflict] b10 ['500'] vs b2 ['1000'] (shared: cost, fund, initializ, recruitment, resource)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 20 == 10
[Executed code during this test]
  rider.Rider.__init__(rider_id, x, y, speed)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  path_planner.PathPlanner.__init__(cell_size, map_size)
  rider.Rider.__repr__()
  reads _global_dict = None
  reads CELL_SIZE = 100
  reads MAP_SIZE = 800
  reads DEFAULT_SPEED = 20
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b15 "Rider state transition logic:"
      <- Rider  0.64; transition, state, rider
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.62; case, special, path
  §2.1 b10 "Recruitment Cost: 500 per rider (deducted from system funds)."
      <- DEFAULT_CONFIG  0.61; 500, cost, fund, recruitment, rider
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider  0.60; movement, rider
  §2.1 b2 "System Funds: 1000 (to support rider recruitment and operational costs)"
      <- DEFAULT_CONFIG  0.52; 1000, cost, fund, recruitment, rider
  §2.4 b36 "Supports right-angle turns and straight-line movement."
      <- PathPlanner  0.52; turn, angle, right, path, plann
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- STATE_NAMES  0.49; pick, idle, state, rider
  §2.3 b30 "Keep completed orders in the rider's order list as delivery history."
      <- Rider  0.45; history, delivery, order, rider
[Possible conflict] b10 ['500'] vs b2 ['1000'] (shared: cost, fund, initializ, recruitment, resource)

[Failing test] 4.2  test_rider_state_transition.py::test_rider_state_transition
  message: assert not [Order(id=1, res=(150, 150), cus=(250, 250), status=completed, rider=1)]
[Executed code during this test]
  path_planner.PathPlanner.is_special_case(sx, sy, tx, ty)
  rider.Rider._plan_to(target)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  order_model.Order.__init__(res_pos, cus_pos)
  reads _global_dict = None
  reads _GRID = GridMap()
  reads _PLANNER = PathPlanner()
  reads CELL_SIZE = 100
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b29 "Order completion handling:"
      <- Order  0.94; completion, handl, order
  §2.3 b32 "Record order completion time and delivery efficiency data."
      <- Order  0.76; record, completion, delivery, time, handl, order
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Order  0.74; complet, delivery, deliver, pick, order
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner.is_special_case  0.66; directly, below, above, target, special, case
  §2.2 b15 "Rider state transition logic:"
      <- Rider  0.64; transition, state, rider
  §2.4 b37 "Special case handling:"
      <- Rider._plan_to  0.62; case, special, path
  §2.6 b52 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order  0.61; taken, start, distance, time, assign, customer
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider  0.60; movement, rider

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 40 == 20
[Executed code during this test]
  path_planner.PathPlanner.is_special_case(sx, sy, tx, ty)
  rider.Rider._plan_to(target)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  order_model.Order.__init__(res_pos, cus_pos)
  reads _global_dict = None
  reads _GRID = GridMap()
  reads _PLANNER = PathPlanner()
  reads CELL_SIZE = 100
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b29 "Order completion handling:"
      <- Order  0.94; completion, handl, order
  §2.3 b32 "Record order completion time and delivery efficiency data."
      <- Order  0.76; record, completion, delivery, time, handl, order
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Order  0.74; complet, delivery, deliver, pick, order
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner.is_special_case  0.66; directly, below, above, target, special, case
  §2.2 b15 "Rider state transition logic:"
      <- Rider  0.64; transition, state, rider
  §2.4 b37 "Special case handling:"
      <- Rider._plan_to  0.62; case, special, path
  §2.6 b52 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order  0.61; taken, start, distance, time, assign, customer
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider  0.60; movement, rider

[Failing test] 8.1  test_order_completion.py::test_order_completion
  message: assert not [Order(id=1, res=(150, 150), cus=(250, 250), status=completed, rider=1)]
[Executed code during this test]
  path_planner.PathPlanner.is_special_case(sx, sy, tx, ty)
  rider.Rider._plan_to(target)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  order_model.Order.__init__(res_pos, cus_pos)
  reads _global_dict = None
  reads _GRID = GridMap()
  reads _PLANNER = PathPlanner()
  reads CELL_SIZE = 100
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b29 "Order completion handling:"
      <- Order  0.94; completion, handl, order
  §2.3 b32 "Record order completion time and delivery efficiency data."
      <- Order  0.76; record, completion, delivery, time, handl, order
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Order  0.74; complet, delivery, deliver, pick, order
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner.is_special_case  0.66; directly, below, above, target, special, case
  §2.2 b15 "Rider state transition logic:"
      <- Rider  0.64; transition, state, rider
  §2.4 b37 "Special case handling:"
      <- Rider._plan_to  0.62; case, special, path
  §2.6 b52 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order  0.61; taken, start, distance, time, assign, customer
  §2.1 b10 "Recruitment Cost: 500 per rider (deducted from system funds)."
      <- DEFAULT_CONFIG  0.61; 500, cost, fund, recruitment, rider

[Across 5 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.3 b29 0.60, §2.4 b37 0.59, §2.2 b16 0.59, §2.2 b18 0.59, §2.2 b17 0.55, §2.2 b15 0.55, §2.4 b38 0.55, §2.3 b32 0.52
