[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (400 == 435)
[Executed code during this test]
  globalvar._ensure()
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  grid_map.GridMap.__init__(width, height, cell_size)
  order.OrderManager.__init__(system, planner)
  reads _global_dict = None
  reads STATE_NAMES = { RiderState.IDLE: "idle", RiderState.PICKING_UP: "picking up", RiderState.DELIVERING: "delivering", }
  reads logger = logging.getLogger(__name__)
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b29 "Order completion handling:"
      <- OrderManager  0.94; completion, handl, order
  §2.4 b37 "Special case handling:"
      <- PathPlanner  0.62; case, special, path
  §2.5 b42 "Display of the current system fund balance."
      <- SystemManager  0.56; current, fund, display
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner  0.53; directly, below, above, special, case, path
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- STATE_NAMES  0.49; pick, idle, state, rider
  §2.3 b25 "Intelligent order assignment algorithm:"
      <- OrderManager  0.44; assignment, order
  §2.4 b34 "Based on a 10x10 grid system with 100x100 unit cells."
      <- GridMap  0.43; 100, cell, grid
  §2.1 b10 "Recruitment Cost: 500 per rider (deducted from system funds)."
      <- SystemManager  0.42; cost, fund, recruitment, rider

[Failing test] 4.2  test_rider_state_transition.py::test_rider_state_transition
  message: assert not [Order(id=1, res=(150, 150), cus=(250, 250), status=completed, rider=1)]
[Executed code during this test]
  rider.Rider.move()
  path_planner.PathPlanner.is_vertical_special(start, end)
  globalvar._ensure()
  globalvar._init()
  globalvar.get_value(key, default)
  order_model.Order.__init__(res_pos, cus_pos, start_time, order_id)
  reads _global_dict = None
  reads STATE_NAMES = { RiderState.IDLE: "idle", RiderState.PICKING_UP: "picking up", RiderState.DELIVERING: "delivering", }
  reads _planner = PathPlanner()
  reads logger = logging.getLogger(__name__)
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b29 "Order completion handling:"
      <- Order  0.94; completion, handl, order
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider.move  0.90; complet, transition, delivery, deliver, pick, state
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider.move  0.87; transition, pick, assign, idle, state, order
  §2.4 b37 "Special case handling:"
      <- Rider.move  0.67; case, special, handl
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner.is_vertical_special  0.66; directly, below, above, target, special, case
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
  path_planner.PathPlanner.is_vertical_special(start, end)
  globalvar._ensure()
  globalvar._init()
  globalvar.get_value(key, default)
  order_model.Order.__init__(res_pos, cus_pos, start_time, order_id)
  reads _global_dict = None
  reads STATE_NAMES = { RiderState.IDLE: "idle", RiderState.PICKING_UP: "picking up", RiderState.DELIVERING: "delivering", }
  reads _planner = PathPlanner()
  reads logger = logging.getLogger(__name__)
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b29 "Order completion handling:"
      <- Order  0.94; completion, handl, order
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider.move  0.90; complet, transition, delivery, deliver, pick, state
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider.move  0.87; transition, pick, assign, idle, state, order
  §2.4 b37 "Special case handling:"
      <- Rider.move  0.67; case, special, handl
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner.is_vertical_special  0.66; directly, below, above, target, special, case
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- Rider.move  0.65; arriv, transition, deliver, pick, state, rider
  §2.2 b15 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
  §2.6 b52 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order  0.61; taken, start, distance, time, assign, customer
[Possible conflict] b18 ['1', '2'] vs b16 ['0', '1'] (shared: logic, order, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b17 ['1', '2'] (shared: logic, pick, state, transition)

[Failing test] 8.1  test_order_completion.py::test_order_completion
  message: assert not [Order(id=1, res=(150, 150), cus=(250, 250), status=completed, rider=1)]
[Executed code during this test]
  rider.Rider.move()
  path_planner.PathPlanner.is_vertical_special(start, end)
  globalvar._ensure()
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  reads _global_dict = None
  reads STATE_NAMES = { RiderState.IDLE: "idle", RiderState.PICKING_UP: "picking up", RiderState.DELIVERING: "delivering", }
  reads _planner = PathPlanner()
  reads logger = logging.getLogger(__name__)
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b29 "Order completion handling:"
      <- Order  0.94; completion, handl, order
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider.move  0.90; complet, transition, delivery, deliver, pick, state
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider.move  0.87; transition, pick, assign, idle, state, order
  §2.4 b37 "Special case handling:"
      <- Rider.move  0.67; case, special, handl
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner.is_vertical_special  0.66; directly, below, above, target, special, case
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
