[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (400 == 435)
[Executed code during this test]
  rider.Rider.__init__(rider_id, x, y, speed)
  rider.Rider.__repr__()
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  rider.Rider._log(event, order_id)
  reads _global_dict = {}
  reads IDLE = 0
  reads STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}
  reads DEFAULT_FUNDS = 1000
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b30 "Keep completed orders in the rider's order list as delivery history."
      <- Rider  0.64; history, complet, delivery, order, rider
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.51; case, special
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- STATE_NAMES  0.46; pick, idle, state
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider  0.45; complet, delivery, order, rider
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- STATE_NAMES  0.35; deliver, pick, state
  §2.2 b14 "Status Management: `state` (1=idle, 2=picking up, 3=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider.__init__  0.32; special, case, idle, state, order, rider
  §2.2 b15 "Rider state transition logic:"
      <- Rider.__repr__  0.32; state, rider
  §2.6 b51 "`status`: Provides a snapshot of the simulation's current state, including system funds and the status (idle, picking up, delivering) and order list for all riders."
      <- STATE_NAMES  0.31; deliver, pick, idle, state
[Possible conflict] b16 ['0', '1'] vs b18 ['1', '2'] (shared: logic, order, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b17 ['1', '2'] (shared: logic, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b14 ['1', '2', '3'] (shared: assign, idle, order, pick, state)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 20 == 10
[Executed code during this test]
  rider.Rider.__init__(rider_id, x, y, speed)
  rider.Rider.__repr__()
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  rider.Rider._log(event, order_id)
  reads _global_dict = {}
  reads IDLE = 0
  reads STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}
  reads DEFAULT_FUNDS = 1000
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b30 "Keep completed orders in the rider's order list as delivery history."
      <- Rider  0.64; history, complet, delivery, order, rider
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.51; case, special
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- STATE_NAMES  0.46; pick, idle, state
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider  0.45; complet, delivery, order, rider
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- STATE_NAMES  0.35; deliver, pick, state
  §2.2 b14 "Status Management: `state` (1=idle, 2=picking up, 3=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider.__init__  0.32; special, case, idle, state, order, rider
  §2.2 b15 "Rider state transition logic:"
      <- Rider.__repr__  0.32; state, rider
  §2.6 b51 "`status`: Provides a snapshot of the simulation's current state, including system funds and the status (idle, picking up, delivering) and order list for all riders."
      <- STATE_NAMES  0.31; deliver, pick, idle, state
[Possible conflict] b16 ['0', '1'] vs b18 ['1', '2'] (shared: logic, order, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b17 ['1', '2'] (shared: logic, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b14 ['1', '2', '3'] (shared: assign, idle, order, pick, state)

[Failing test] 4.2  test_rider_state_transition.py::test_rider_state_transition
  message: assert not [Order(id=1, (100, 100)->(200, 200), completed)]
[Executed code during this test]
  rider.Rider.move()
  path_planner.PathPlanner.plan(start, target)
  globalvar._init()
  globalvar.get_value(key, default)
  order_model.Order.__init__(res_pos, cus_pos)
  order_model.Order.__repr__()
  reads _global_dict = {}
  reads _id_counter = itertools.count(1)
  reads CELL_SIZE = 100
  reads MAP_SIZE = 800
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider.move  0.87; transition, pick, assign, idle, state, order
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider.move  0.74; complet, transition, deliver, pick, state, order
  §2.4 b37 "Special case handling:"
      <- Rider.move  0.67; case, special, handl
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- Rider.move  0.65; arriv, transition, deliver, pick, state, rider
  §2.2 b15 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
  §2.3 b30 "Keep completed orders in the rider's order list as delivery history."
      <- Rider  0.64; history, complet, delivery, order, rider
  §2.2 b21 "Support for horizontal and vertical movement, with handling for special location cases."
      <- PathPlanner.plan  0.62; vertical, horizontal, case, special
  §2.2 b14 "Status Management: `state` (1=idle, 2=picking up, 3=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider.move  0.60; deliver, pick, special, case, assign, idle
[Possible conflict] b16 ['0', '1'] vs b18 ['1', '2'] (shared: logic, order, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b17 ['1', '2'] (shared: logic, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b14 ['1', '2', '3'] (shared: assign, idle, order, pick, state)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 0 == 20
[Executed code during this test]
  rider.Rider.move()
  path_planner.PathPlanner.plan(start, target)
  globalvar._init()
  globalvar.get_value(key, default)
  order_model.Order.__init__(res_pos, cus_pos)
  path_planner.PathPlanner.clamp(value)
  reads _global_dict = {}
  reads _id_counter = itertools.count(1)
  reads CELL_SIZE = 100
  reads MAP_SIZE = 800
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider.move  0.87; transition, pick, assign, idle, state, order
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider.move  0.74; complet, transition, deliver, pick, state, order
  §2.4 b37 "Special case handling:"
      <- Rider.move  0.67; case, special, handl
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- Rider.move  0.65; arriv, transition, deliver, pick, state, rider
  §2.2 b15 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
  §2.3 b30 "Keep completed orders in the rider's order list as delivery history."
      <- Rider  0.64; history, complet, delivery, order, rider
  §2.2 b21 "Support for horizontal and vertical movement, with handling for special location cases."
      <- PathPlanner.plan  0.62; vertical, horizontal, case, special
  §2.2 b14 "Status Management: `state` (1=idle, 2=picking up, 3=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider.move  0.60; deliver, pick, special, case, assign, idle
[Possible conflict] b16 ['0', '1'] vs b18 ['1', '2'] (shared: logic, order, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b17 ['1', '2'] (shared: logic, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b14 ['1', '2', '3'] (shared: assign, idle, order, pick, state)

[Failing test] 8.1  test_order_completion.py::test_order_completion
  message: assert not [Order(id=1, (100, 100)->(200, 200), completed)]
[Executed code during this test]
  rider.Rider.move()
  path_planner.PathPlanner.plan(start, target)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  order_model.Order.__init__(res_pos, cus_pos)
  reads _global_dict = {}
  reads _id_counter = itertools.count(1)
  reads CELL_SIZE = 100
  reads MAP_SIZE = 800
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider.move  0.87; transition, pick, assign, idle, state, order
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider.move  0.74; complet, transition, deliver, pick, state, order
  §2.4 b37 "Special case handling:"
      <- Rider.move  0.67; case, special, handl
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- Rider.move  0.65; arriv, transition, deliver, pick, state, rider
  §2.2 b15 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
  §2.3 b30 "Keep completed orders in the rider's order list as delivery history."
      <- Rider  0.64; history, complet, delivery, order, rider
  §2.2 b21 "Support for horizontal and vertical movement, with handling for special location cases."
      <- PathPlanner.plan  0.62; vertical, horizontal, case, special
  §2.2 b14 "Status Management: `state` (1=idle, 2=picking up, 3=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider.move  0.60; deliver, pick, special, case, assign, idle
[Possible conflict] b16 ['0', '1'] vs b18 ['1', '2'] (shared: logic, order, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b17 ['1', '2'] (shared: logic, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b14 ['1', '2', '3'] (shared: assign, idle, order, pick, state)

[Across 5 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.4 b37 0.59, §2.2 b18 0.59, §2.2 b16 0.58, §2.2 b15 0.54, §2.2 b17 0.53, §2.3 b30 0.52, §2.2 b14 0.51, §2.2 b21 0.50
