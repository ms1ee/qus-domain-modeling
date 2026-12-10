[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (400 == 435)
[Executed code during this test]
  rider.Rider.__init__(rider_id, x, y, speed)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  rider.Rider.__repr__()
  rider.Rider._record(event, order_id)
  reads _store: Dict[str, Any] = {}
  reads DEFAULT_SPEED = 20
  reads STATE_IDLE = 0
  reads STATE_NAMES = { STATE_IDLE: "idle", STATE_PICKING_UP: "picking up", STATE_DELIVERING: "delivering", }
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider  0.82; complet, delivery, deliver, pick, state, order
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.76; pick, assign, idle, state, order, rider
  §2.2 b14 "Status Management: `state` (1=idle, 2=picking up, 3=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.72; flag, deliver, pick, special, case, assign
  §2.3 b30 "Keep completed orders in the rider's order list as delivery history."
      <- Rider  0.64; history, complet, delivery, order, rider
  §2.6 b51 "`status`: Provides a snapshot of the simulation's current state, including system funds and the status (idle, picking up, delivering) and order list for all riders."
      <- Rider  0.62; simul, current, deliver, pick, idle, state
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.62; case, special, path
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider.__init__  0.60; movement, rider
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed` (fixed at 20 units/tick)."
      <- Rider  0.57; identifier, unique, attribut, tick, speed, current
[Possible conflict] b18 ['1', '2'] vs b16 ['0', '1'] (shared: logic, order, pick, state, transition)
[Possible conflict] b18 ['1', '2'] vs b14 ['1', '2', '3'] (shared: deliver, order, pick, state)
[Possible conflict] b16 ['0', '1'] vs b14 ['1', '2', '3'] (shared: assign, idle, order, pick, state)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 20 == 10
[Executed code during this test]
  rider.Rider.__init__(rider_id, x, y, speed)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  rider.Rider.__repr__()
  rider.Rider._record(event, order_id)
  reads _store: Dict[str, Any] = {}
  reads DEFAULT_SPEED = 20
  reads STATE_IDLE = 0
  reads STATE_NAMES = { STATE_IDLE: "idle", STATE_PICKING_UP: "picking up", STATE_DELIVERING: "delivering", }
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider  0.82; complet, delivery, deliver, pick, state, order
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.76; pick, assign, idle, state, order, rider
  §2.2 b14 "Status Management: `state` (1=idle, 2=picking up, 3=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.72; flag, deliver, pick, special, case, assign
  §2.3 b30 "Keep completed orders in the rider's order list as delivery history."
      <- Rider  0.64; history, complet, delivery, order, rider
  §2.6 b51 "`status`: Provides a snapshot of the simulation's current state, including system funds and the status (idle, picking up, delivering) and order list for all riders."
      <- Rider  0.62; simul, current, deliver, pick, idle, state
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.62; case, special, path
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider.__init__  0.60; movement, rider
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed` (fixed at 20 units/tick)."
      <- Rider  0.57; identifier, unique, attribut, tick, speed, current
[Possible conflict] b18 ['1', '2'] vs b16 ['0', '1'] (shared: logic, order, pick, state, transition)
[Possible conflict] b18 ['1', '2'] vs b14 ['1', '2', '3'] (shared: deliver, order, pick, state)
[Possible conflict] b16 ['0', '1'] vs b14 ['1', '2', '3'] (shared: assign, idle, order, pick, state)

[Failing test] 4.2  test_rider_state_transition.py::test_rider_state_transition
  message: assert 0 == 1
[Executed code during this test]
  rider.Rider.move()
  rider.Rider.__init__(rider_id, x, y, speed)
  globalvar._init()
  globalvar.get_value(key, default)
  order_model.Order.__init__(res_pos, cus_pos)
  path_planner.cell_center(value)
  reads _store: Dict[str, Any] = {}
  reads STATUS_PENDING = "pending"
  reads CELL_SIZE = 100
  reads GRID_CELLS = MAP_SIZE // CELL_SIZE
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider  0.82; complet, delivery, deliver, pick, state, order
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.76; pick, assign, idle, state, order, rider
  §2.2 b14 "Status Management: `state` (1=idle, 2=picking up, 3=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.72; flag, deliver, pick, special, case, assign
  §2.2 b15 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
  §2.3 b30 "Keep completed orders in the rider's order list as delivery history."
      <- Rider  0.64; history, complet, delivery, order, rider
  §2.5 b44 "Display of each rider's location, status, and number of assigned orders."
      <- Order  0.63; number, assign, statu, order, rider
  §2.6 b51 "`status`: Provides a snapshot of the simulation's current state, including system funds and the status (idle, picking up, delivering) and order list for all riders."
      <- Rider  0.62; simul, current, deliver, pick, idle, state
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.62; case, special, path
[Possible conflict] b18 ['1', '2'] vs b16 ['0', '1'] (shared: logic, order, pick, state, transition)
[Possible conflict] b18 ['1', '2'] vs b14 ['1', '2', '3'] (shared: deliver, order, pick, state)
[Possible conflict] b16 ['0', '1'] vs b14 ['1', '2', '3'] (shared: assign, idle, order, pick, state)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 0 == 20
[Executed code during this test]
  rider.Rider.move()
  rider.Rider.__init__(rider_id, x, y, speed)
  globalvar._init()
  globalvar.get_value(key, default)
  order_model.Order.__init__(res_pos, cus_pos)
  path_planner.cell_center(value)
  reads _store: Dict[str, Any] = {}
  reads STATUS_PENDING = "pending"
  reads CELL_SIZE = 100
  reads GRID_CELLS = MAP_SIZE // CELL_SIZE
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider  0.82; complet, delivery, deliver, pick, state, order
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.76; pick, assign, idle, state, order, rider
  §2.2 b14 "Status Management: `state` (1=idle, 2=picking up, 3=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.72; flag, deliver, pick, special, case, assign
  §2.2 b15 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
  §2.3 b30 "Keep completed orders in the rider's order list as delivery history."
      <- Rider  0.64; history, complet, delivery, order, rider
  §2.5 b44 "Display of each rider's location, status, and number of assigned orders."
      <- Order  0.63; number, assign, statu, order, rider
  §2.6 b51 "`status`: Provides a snapshot of the simulation's current state, including system funds and the status (idle, picking up, delivering) and order list for all riders."
      <- Rider  0.62; simul, current, deliver, pick, idle, state
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.62; case, special, path
[Possible conflict] b18 ['1', '2'] vs b16 ['0', '1'] (shared: logic, order, pick, state, transition)
[Possible conflict] b18 ['1', '2'] vs b14 ['1', '2', '3'] (shared: deliver, order, pick, state)
[Possible conflict] b16 ['0', '1'] vs b14 ['1', '2', '3'] (shared: assign, idle, order, pick, state)

[Failing test] 6.3a  test_rider_history.py::test_rider_history
  message: AssertionError: assert 1 >= 4
[Executed code during this test]
  rider.Rider.move()
  rider.Rider.__init__(rider_id, x, y, speed)
  globalvar._init()
  globalvar.get_value(key, default)
  order_model.Order.__init__(res_pos, cus_pos)
  path_planner.cell_center(value)
  reads _store: Dict[str, Any] = {}
  reads STATUS_PENDING = "pending"
  reads CELL_SIZE = 100
  reads GRID_CELLS = MAP_SIZE // CELL_SIZE
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider  0.82; complet, delivery, deliver, pick, state, order
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.76; pick, assign, idle, state, order, rider
  §2.2 b14 "Status Management: `state` (1=idle, 2=picking up, 3=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.72; flag, deliver, pick, special, case, assign
  §2.2 b15 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
  §2.3 b30 "Keep completed orders in the rider's order list as delivery history."
      <- Rider  0.64; history, complet, delivery, order, rider
  §2.5 b44 "Display of each rider's location, status, and number of assigned orders."
      <- Order  0.63; number, assign, statu, order, rider
  §2.6 b51 "`status`: Provides a snapshot of the simulation's current state, including system funds and the status (idle, picking up, delivering) and order list for all riders."
      <- Rider  0.62; simul, current, deliver, pick, idle, state
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.62; case, special, path
[Possible conflict] b18 ['1', '2'] vs b16 ['0', '1'] (shared: logic, order, pick, state, transition)
[Possible conflict] b18 ['1', '2'] vs b14 ['1', '2', '3'] (shared: deliver, order, pick, state)
[Possible conflict] b16 ['0', '1'] vs b14 ['1', '2', '3'] (shared: assign, idle, order, pick, state)

[Failing test] 6.3b  test_rider_history.py::test_rider_history
  message: AssertionError: assert 1 >= 4
[Executed code during this test]
  rider.Rider.move()
  rider.Rider.__init__(rider_id, x, y, speed)
  globalvar._init()
  globalvar.get_value(key, default)
  order_model.Order.__init__(res_pos, cus_pos)
  path_planner.cell_center(value)
  reads _store: Dict[str, Any] = {}
  reads STATUS_PENDING = "pending"
  reads CELL_SIZE = 100
  reads GRID_CELLS = MAP_SIZE // CELL_SIZE
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider  0.82; complet, delivery, deliver, pick, state, order
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.76; pick, assign, idle, state, order, rider
  §2.2 b14 "Status Management: `state` (1=idle, 2=picking up, 3=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.72; flag, deliver, pick, special, case, assign
  §2.2 b15 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
  §2.3 b30 "Keep completed orders in the rider's order list as delivery history."
      <- Rider  0.64; history, complet, delivery, order, rider
  §2.5 b44 "Display of each rider's location, status, and number of assigned orders."
      <- Order  0.63; number, assign, statu, order, rider
  §2.6 b51 "`status`: Provides a snapshot of the simulation's current state, including system funds and the status (idle, picking up, delivering) and order list for all riders."
      <- Rider  0.62; simul, current, deliver, pick, idle, state
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.62; case, special, path
[Possible conflict] b18 ['1', '2'] vs b16 ['0', '1'] (shared: logic, order, pick, state, transition)
[Possible conflict] b18 ['1', '2'] vs b14 ['1', '2', '3'] (shared: deliver, order, pick, state)
[Possible conflict] b16 ['0', '1'] vs b14 ['1', '2', '3'] (shared: assign, idle, order, pick, state)

[Failing test] 8.1  test_order_completion.py::test_order_completion
  message: assert not [Order(id=1, status=completed, rider_id=1)]
[Executed code during this test]
  rider.Rider.move()
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  order_model.Order.__init__(res_pos, cus_pos)
  order_model.Order.__repr__()
  reads _store: Dict[str, Any] = {}
  reads STATUS_ASSIGNED = "assigned"
  reads STATUS_COMPLETED = "completed"
  reads STATUS_DELIVERING = "delivering"
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider  0.82; complet, delivery, deliver, pick, state, order
  §2.4 b37 "Special case handling:"
      <- PathPlanner  0.78; case, special, path, handl
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.76; pick, assign, idle, state, order, rider
  §2.2 b14 "Status Management: `state` (1=idle, 2=picking up, 3=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.72; flag, deliver, pick, special, case, assign
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner  0.70; directly, below, above, target, special, case
  §2.2 b15 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
  §2.3 b30 "Keep completed orders in the rider's order list as delivery history."
      <- Rider  0.64; history, complet, delivery, order, rider
  §2.5 b44 "Display of each rider's location, status, and number of assigned orders."
      <- Order  0.63; number, assign, statu, order, rider
[Possible conflict] b18 ['1', '2'] vs b16 ['0', '1'] (shared: logic, order, pick, state, transition)
[Possible conflict] b18 ['1', '2'] vs b14 ['1', '2', '3'] (shared: deliver, order, pick, state)
[Possible conflict] b16 ['0', '1'] vs b14 ['1', '2', '3'] (shared: assign, idle, order, pick, state)

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.2 b16 0.73, §2.2 b18 0.73, §2.2 b14 0.66, §2.4 b37 0.66, §2.4 b38 0.66, §2.2 b17 0.64, §2.2 b19 0.64, §2.2 b13 0.63
