[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (400 == 435)
[Executed code during this test]
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  path_planner.GridMap.__init__(map_size, cell_size)
  path_planner.PathPlanner.__init__(grid_map)
  rider.Rider.__init__(rider_id, x, y, speed)
  reads _store: Dict[str, Any] = {}
  reads DEFAULT_RIDER_SPEED = 20
  reads SPAWN_X = 400
  reads SPAWN_Y = 400
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider  0.90; complet, transition, delivery, deliver, pick, state
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.87; transition, pick, assign, idle, state, order
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- Rider  0.69; transition, deliver, pick, coordinat, state, restaurant
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.68; directly, below, above, target, special, case
  §2.3 b30 "Keep completed orders in the rider's order list as delivery history."
      <- Rider  0.68; history, complet, delivery, handl, order, rider
  §2.4 b37 "Special case handling:"
      <- Rider  0.67; case, special, handl
  §2.2 b15 "Rider state transition logic:"
      <- Rider  0.64; transition, state, rider
  §2.4 b34 "Based on a 10x10 grid system with 100x100 unit cells."
      <- PathPlanner  0.61; 10, cell, unit, path, grid
[Possible conflict] b18 ['1', '2'] vs b16 ['0', '1'] (shared: logic, order, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b17 ['1', '2'] (shared: logic, pick, state, transition)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 20 == 10
[Executed code during this test]
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  path_planner.GridMap.__init__(map_size, cell_size)
  path_planner.PathPlanner.__init__(grid_map)
  rider.Rider.__init__(rider_id, x, y, speed)
  reads _store: Dict[str, Any] = {}
  reads DEFAULT_RIDER_SPEED = 20
  reads SPAWN_X = 400
  reads SPAWN_Y = 400
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider  0.90; complet, transition, delivery, deliver, pick, state
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.87; transition, pick, assign, idle, state, order
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- Rider  0.69; transition, deliver, pick, coordinat, state, restaurant
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.68; directly, below, above, target, special, case
  §2.3 b30 "Keep completed orders in the rider's order list as delivery history."
      <- Rider  0.68; history, complet, delivery, handl, order, rider
  §2.4 b37 "Special case handling:"
      <- Rider  0.67; case, special, handl
  §2.2 b15 "Rider state transition logic:"
      <- Rider  0.64; transition, state, rider
  §2.4 b34 "Based on a 10x10 grid system with 100x100 unit cells."
      <- PathPlanner  0.61; 10, cell, unit, path, grid
[Possible conflict] b18 ['1', '2'] vs b16 ['0', '1'] (shared: logic, order, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b17 ['1', '2'] (shared: logic, pick, state, transition)

[Failing test] 4.2  test_rider_state_transition.py::test_rider_state_transition
  message: assert 0 == 1
[Executed code during this test]
  rider.Rider.move()
  order_model.Order.__init__(res_pos, cus_pos, start_time)
  globalvar._init()
  globalvar.get_value(key, default)
  path_planner.GridMap.__init__(map_size, cell_size)
  path_planner.PathPlanner.__init__(grid_map)
  reads _store: Dict[str, Any] = {}
  reads Point = Tuple[int, int]
  reads _ORDER_IDS = itertools.count(1)
  reads DEFAULT_RIDER_SPEED = 20
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider  0.90; complet, transition, delivery, deliver, pick, state
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider.move  0.87; transition, pick, assign, idle, state, order
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- Rider  0.69; transition, deliver, pick, coordinat, state, restaurant
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.68; directly, below, above, target, special, case
  §2.3 b30 "Keep completed orders in the rider's order list as delivery history."
      <- Rider  0.68; history, complet, delivery, handl, order, rider
  §2.3 b29 "Order completion handling:"
      <- Order.__init__  0.68; completion, order
  §2.4 b37 "Special case handling:"
      <- Rider  0.67; case, special, handl
  §2.3 b22 "Order creation and coordinate transformation:"
      <- Order  0.66; creation, coordinate, order
[Possible conflict] b18 ['1', '2'] vs b16 ['0', '1'] (shared: logic, order, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b17 ['1', '2'] (shared: logic, pick, state, transition)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 0 == 20
[Executed code during this test]
  rider.Rider.move()
  order_model.Order.__init__(res_pos, cus_pos, start_time)
  globalvar._init()
  globalvar.get_value(key, default)
  path_planner.GridMap.__init__(map_size, cell_size)
  path_planner.PathPlanner.__init__(grid_map)
  reads _store: Dict[str, Any] = {}
  reads Point = Tuple[int, int]
  reads _ORDER_IDS = itertools.count(1)
  reads DEFAULT_RIDER_SPEED = 20
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider  0.90; complet, transition, delivery, deliver, pick, state
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider.move  0.87; transition, pick, assign, idle, state, order
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- Rider  0.69; transition, deliver, pick, coordinat, state, restaurant
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.68; directly, below, above, target, special, case
  §2.3 b30 "Keep completed orders in the rider's order list as delivery history."
      <- Rider  0.68; history, complet, delivery, handl, order, rider
  §2.3 b29 "Order completion handling:"
      <- Order.__init__  0.68; completion, order
  §2.4 b37 "Special case handling:"
      <- Rider  0.67; case, special, handl
  §2.3 b22 "Order creation and coordinate transformation:"
      <- Order  0.66; creation, coordinate, order
[Possible conflict] b18 ['1', '2'] vs b16 ['0', '1'] (shared: logic, order, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b17 ['1', '2'] (shared: logic, pick, state, transition)

[Failing test] 6.3a  test_rider_history.py::test_rider_history
  message: AssertionError: assert 1 >= 4
[Executed code during this test]
  rider.Rider.move()
  order_model.Order.__init__(res_pos, cus_pos, start_time)
  globalvar._init()
  globalvar.get_value(key, default)
  path_planner.GridMap.__init__(map_size, cell_size)
  path_planner.PathPlanner.__init__(grid_map)
  reads _store: Dict[str, Any] = {}
  reads Point = Tuple[int, int]
  reads _ORDER_IDS = itertools.count(1)
  reads DEFAULT_RIDER_SPEED = 20
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider  0.90; complet, transition, delivery, deliver, pick, state
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider.move  0.87; transition, pick, assign, idle, state, order
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- Rider  0.69; transition, deliver, pick, coordinat, state, restaurant
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.68; directly, below, above, target, special, case
  §2.3 b30 "Keep completed orders in the rider's order list as delivery history."
      <- Rider  0.68; history, complet, delivery, handl, order, rider
  §2.3 b29 "Order completion handling:"
      <- Order.__init__  0.68; completion, order
  §2.4 b37 "Special case handling:"
      <- Rider  0.67; case, special, handl
  §2.3 b22 "Order creation and coordinate transformation:"
      <- Order  0.66; creation, coordinate, order
[Possible conflict] b18 ['1', '2'] vs b16 ['0', '1'] (shared: logic, order, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b17 ['1', '2'] (shared: logic, pick, state, transition)

[Failing test] 6.3b  test_rider_history.py::test_rider_history
  message: AssertionError: assert 1 >= 4
[Executed code during this test]
  rider.Rider.move()
  order_model.Order.__init__(res_pos, cus_pos, start_time)
  globalvar._init()
  globalvar.get_value(key, default)
  path_planner.GridMap.__init__(map_size, cell_size)
  path_planner.PathPlanner.__init__(grid_map)
  reads _store: Dict[str, Any] = {}
  reads Point = Tuple[int, int]
  reads _ORDER_IDS = itertools.count(1)
  reads DEFAULT_RIDER_SPEED = 20
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider  0.90; complet, transition, delivery, deliver, pick, state
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider.move  0.87; transition, pick, assign, idle, state, order
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- Rider  0.69; transition, deliver, pick, coordinat, state, restaurant
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.68; directly, below, above, target, special, case
  §2.3 b30 "Keep completed orders in the rider's order list as delivery history."
      <- Rider  0.68; history, complet, delivery, handl, order, rider
  §2.3 b29 "Order completion handling:"
      <- Order.__init__  0.68; completion, order
  §2.4 b37 "Special case handling:"
      <- Rider  0.67; case, special, handl
  §2.3 b22 "Order creation and coordinate transformation:"
      <- Order  0.66; creation, coordinate, order
[Possible conflict] b18 ['1', '2'] vs b16 ['0', '1'] (shared: logic, order, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b17 ['1', '2'] (shared: logic, pick, state, transition)

[Failing test] 8.1  test_order_completion.py::test_order_completion
  message: assert not [Order(id=1, status=completed, rider=1)]
[Executed code during this test]
  order_model.Order.complete(completion_time)
  rider.Rider.move()
  path_planner.PathPlanner.plan(start, goal, occupied)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  reads _store: Dict[str, Any] = {}
  reads Point = Tuple[int, int]
  reads VALID_STATUSES = ("pending", "assigned", "picking_up", "delivering", "completed")
  reads _ORDER_IDS = itertools.count(1)
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b32 "Record order completion time and delivery efficiency data."
      <- Order.complete  0.94; efficiency, record, completion, delivery, time, order
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider  0.90; complet, transition, delivery, deliver, pick, state
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider.move  0.87; transition, pick, assign, idle, state, order
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- Rider  0.69; transition, deliver, pick, coordinat, state, restaurant
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner.plan  0.69; directly, below, above, target, special, case
  §2.3 b30 "Keep completed orders in the rider's order list as delivery history."
      <- Rider  0.68; history, complet, delivery, handl, order, rider
  §2.3 b29 "Order completion handling:"
      <- Order.complete  0.68; completion, order
  §2.4 b37 "Special case handling:"
      <- Rider  0.67; case, special, handl
[Possible conflict] b18 ['1', '2'] vs b16 ['0', '1'] (shared: logic, order, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b17 ['1', '2'] (shared: logic, pick, state, transition)

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.2 b16 0.73, §2.2 b18 0.70, §2.2 b15 0.64, §2.4 b37 0.64, §2.2 b14 0.62, §2.2 b19 0.62, §2.3 b29 0.62, §2.4 b38 0.62
