[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (400 == 435)
[Executed code during this test]
  rider.Rider.__init__(rider_id)
  globalvar._init()
  globalvar.get_value(key, default)
  grid_map.GridMap.__init__(map_size, cell_size)
  path_planner.PathPlanner.__init__(grid_map)
  rider.Rider._record(event, order_id)
  reads _global_dict: dict = {}
  reads CELL_SIZE = 100
  reads MAP_SIZE = 800
  reads IDLE = 0
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.87; transition, pick, assign, idle, state, order
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider  0.70; transition, delivery, deliver, pick, state, order
  §2.2 b15 "Rider state transition logic:"
      <- Rider  0.64; transition, state, rider
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.62; case, special, path
  §2.1 b10 "Recruitment Cost: 500 per rider (deducted from system funds)."
      <- _init  0.61; 500, cost, fund, recruitment, rider
  §2.2 b19 "Rider movement algorithm implementation:"
      <- RIDER_SPEED  0.60; movement, rider
  §2.2 b14 "Status Management: `state` (1=idle, 2=picking up, 3=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.60; deliver, pick, special, case, assign, idle
  §2.1 b2 "System Funds: 1000 (to support rider recruitment and operational costs)"
      <- _init  0.57; 1000, cost, fund, recruitment, parameter, rider
[Possible conflict] b16 ['0', '1'] vs b18 ['1', '2'] (shared: logic, order, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b14 ['1', '2', '3'] (shared: assign, idle, order, pick, state)
[Possible conflict] b18 ['1', '2'] vs b14 ['1', '2', '3'] (shared: deliver, order, pick, state)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 20 == 10
[Executed code during this test]
  rider.Rider.__init__(rider_id)
  globalvar._init()
  globalvar.get_value(key, default)
  grid_map.GridMap.__init__(map_size, cell_size)
  path_planner.PathPlanner.__init__(grid_map)
  rider.Rider._record(event, order_id)
  reads _global_dict: dict = {}
  reads CELL_SIZE = 100
  reads MAP_SIZE = 800
  reads IDLE = 0
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.87; transition, pick, assign, idle, state, order
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider  0.70; transition, delivery, deliver, pick, state, order
  §2.2 b15 "Rider state transition logic:"
      <- Rider  0.64; transition, state, rider
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.62; case, special, path
  §2.1 b10 "Recruitment Cost: 500 per rider (deducted from system funds)."
      <- _init  0.61; 500, cost, fund, recruitment, rider
  §2.2 b19 "Rider movement algorithm implementation:"
      <- RIDER_SPEED  0.60; movement, rider
  §2.2 b14 "Status Management: `state` (1=idle, 2=picking up, 3=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.60; deliver, pick, special, case, assign, idle
  §2.1 b2 "System Funds: 1000 (to support rider recruitment and operational costs)"
      <- _init  0.57; 1000, cost, fund, recruitment, parameter, rider
[Possible conflict] b16 ['0', '1'] vs b18 ['1', '2'] (shared: logic, order, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b14 ['1', '2', '3'] (shared: assign, idle, order, pick, state)
[Possible conflict] b18 ['1', '2'] vs b14 ['1', '2', '3'] (shared: deliver, order, pick, state)

[Failing test] 4.2  test_rider_state_transition.py::test_rider_state_transition
  message: assert 0 == 1
[Executed code during this test]
  order_model.Order.__init__(res_pos, cus_pos, start_time)
  rider.Rider.move()
  rider.Rider.__init__(rider_id)
  globalvar._init()
  globalvar.get_value(key, default)
  grid_map.GridMap.snap_coordinate(value)
  reads _global_dict: dict = {}
  reads Point = Tuple[int, int]
  reads ORDER_PENDING = "pending"
  reads _GRID = GridMap()
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.87; transition, pick, assign, idle, state, order
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider  0.70; transition, delivery, deliver, pick, state, order
  §2.3 b29 "Order completion handling:"
      <- Order.__init__  0.68; completion, order
  §2.2 b15 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
  §2.6 b52 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order.__init__  0.63; taken, start, distance, time, assign, customer
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.62; case, special, path
  §2.1 b10 "Recruitment Cost: 500 per rider (deducted from system funds)."
      <- _init  0.61; 500, cost, fund, recruitment, rider
  §2.2 b19 "Rider movement algorithm implementation:"
      <- RIDER_SPEED  0.60; movement, rider
[Possible conflict] b16 ['0', '1'] vs b18 ['1', '2'] (shared: logic, order, pick, state, transition)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 0 == 20
[Executed code during this test]
  order_model.Order.__init__(res_pos, cus_pos, start_time)
  rider.Rider.move()
  rider.Rider.__init__(rider_id)
  globalvar._init()
  globalvar.get_value(key, default)
  grid_map.GridMap.snap_coordinate(value)
  reads _global_dict: dict = {}
  reads Point = Tuple[int, int]
  reads ORDER_PENDING = "pending"
  reads _GRID = GridMap()
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.87; transition, pick, assign, idle, state, order
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider  0.70; transition, delivery, deliver, pick, state, order
  §2.3 b29 "Order completion handling:"
      <- Order.__init__  0.68; completion, order
  §2.2 b15 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
  §2.6 b52 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order.__init__  0.63; taken, start, distance, time, assign, customer
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.62; case, special, path
  §2.1 b10 "Recruitment Cost: 500 per rider (deducted from system funds)."
      <- _init  0.61; 500, cost, fund, recruitment, rider
  §2.2 b19 "Rider movement algorithm implementation:"
      <- RIDER_SPEED  0.60; movement, rider
[Possible conflict] b16 ['0', '1'] vs b18 ['1', '2'] (shared: logic, order, pick, state, transition)

[Failing test] 6.3a  test_rider_history.py::test_rider_history
  message: AssertionError: assert 1 >= 4
[Executed code during this test]
  order_model.Order.__init__(res_pos, cus_pos, start_time)
  rider.Rider.move()
  rider.Rider.__init__(rider_id)
  globalvar._init()
  globalvar.get_value(key, default)
  grid_map.GridMap.snap_coordinate(value)
  reads _global_dict: dict = {}
  reads Point = Tuple[int, int]
  reads ORDER_PENDING = "pending"
  reads _GRID = GridMap()
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.87; transition, pick, assign, idle, state, order
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider  0.70; transition, delivery, deliver, pick, state, order
  §2.3 b29 "Order completion handling:"
      <- Order.__init__  0.68; completion, order
  §2.2 b15 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
  §2.6 b52 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order.__init__  0.63; taken, start, distance, time, assign, customer
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.62; case, special, path
  §2.1 b10 "Recruitment Cost: 500 per rider (deducted from system funds)."
      <- _init  0.61; 500, cost, fund, recruitment, rider
  §2.2 b19 "Rider movement algorithm implementation:"
      <- RIDER_SPEED  0.60; movement, rider
[Possible conflict] b16 ['0', '1'] vs b18 ['1', '2'] (shared: logic, order, pick, state, transition)

[Failing test] 6.3b  test_rider_history.py::test_rider_history
  message: AssertionError: assert 1 >= 4
[Executed code during this test]
  order_model.Order.__init__(res_pos, cus_pos, start_time)
  rider.Rider.move()
  rider.Rider.__init__(rider_id)
  globalvar._init()
  globalvar.get_value(key, default)
  grid_map.GridMap.snap_coordinate(value)
  reads _global_dict: dict = {}
  reads Point = Tuple[int, int]
  reads ORDER_PENDING = "pending"
  reads _GRID = GridMap()
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.87; transition, pick, assign, idle, state, order
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider  0.70; transition, delivery, deliver, pick, state, order
  §2.3 b29 "Order completion handling:"
      <- Order.__init__  0.68; completion, order
  §2.2 b15 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
  §2.6 b52 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order.__init__  0.63; taken, start, distance, time, assign, customer
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.62; case, special, path
  §2.1 b10 "Recruitment Cost: 500 per rider (deducted from system funds)."
      <- _init  0.61; 500, cost, fund, recruitment, rider
  §2.2 b19 "Rider movement algorithm implementation:"
      <- RIDER_SPEED  0.60; movement, rider
[Possible conflict] b16 ['0', '1'] vs b18 ['1', '2'] (shared: logic, order, pick, state, transition)

[Failing test] 8.1  test_order_completion.py::test_order_completion
  message: assert not [Order(id=1, restaurant=(100, 100), customer=(200, 200), status=completed)]
[Executed code during this test]
  rider.Rider._check_arrival()
  order_model.Order.complete(completion_time)
  path_planner.PathPlanner.is_straight(a, b)
  rider.Rider.move()
  order_model.Order.__init__(res_pos, cus_pos, start_time)
  rider.Rider._start_order(order)
  reads _global_dict: dict = {}
  reads CELL_SIZE = 100
  reads MAP_SIZE = 800
  reads Point = Tuple[int, int]
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.87; transition, pick, assign, idle, state, order
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- Rider._check_arrival  0.75; arriv, transition, deliver, pick, state, restaurant
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider._check_arrival  0.72; complet, transition, deliver, pick, state, order
  §2.3 b29 "Order completion handling:"
      <- Order.complete  0.68; completion, order
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner.is_straight  0.66; directly, below, above, target, special, case
  §2.2 b15 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
  §2.6 b52 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order.__init__  0.63; taken, start, distance, time, assign, customer
  §2.4 b37 "Special case handling:"
      <- Rider._start_order  0.62; case, special, path
[Possible conflict] b16 ['0', '1'] vs b17 ['1', '2'] (shared: logic, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b18 ['1', '2'] (shared: logic, order, pick, state, transition)

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.2 b16 0.73, §2.2 b18 0.70, §2.2 b15 0.64, §2.4 b37 0.64, §2.2 b14 0.62, §2.2 b19 0.62, §2.3 b29 0.62, §2.4 b38 0.62
