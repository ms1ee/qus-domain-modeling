[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (400 == 435)
[Executed code during this test]
  rider.Rider.__init__(rider_id, x, y, speed)
  rider.Rider._record(event, order_id)
  system.init_system(config)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  reads _global_dict = {}
  reads STATE_IDLE = 0
  reads STATE_NAMES = { STATE_IDLE: "idle", STATE_PICKING_UP: "picking up", STATE_DELIVERING: "delivering", }
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b15 "Rider state transition logic:"
      <- Rider  0.64; transition, state, rider
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.62; case, special, path
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.48; transition, assign, state, order, rider
  §2.3 b32 "Record order completion time and delivery efficiency data."
      <- Rider._record  0.40; record, time, order
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider  0.39; transition, delivery, state, order, rider
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- STATE_NAMES  0.35; deliver, pick, state
  §2.4 b34 "Based on a 10x10 grid system with 100x100 unit cells."
      <- init_system  0.33; 100, cell
  §2.2 b14 "Status Management: `state` (1=idle, 2=picking up, 3=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider.__init__  0.32; special, case, idle, state, order, rider
[Possible conflict] b16 ['0', '1'] vs b18 ['1', '2'] (shared: logic, order, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b17 ['1', '2'] (shared: logic, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b14 ['1', '2', '3'] (shared: assign, idle, order, pick, state)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 20 == 10
[Executed code during this test]
  rider.Rider.__init__(rider_id, x, y, speed)
  rider.Rider._record(event, order_id)
  system.init_system(config)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  reads _global_dict = {}
  reads STATE_IDLE = 0
  reads STATE_NAMES = { STATE_IDLE: "idle", STATE_PICKING_UP: "picking up", STATE_DELIVERING: "delivering", }
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b15 "Rider state transition logic:"
      <- Rider  0.64; transition, state, rider
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.62; case, special, path
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.48; transition, assign, state, order, rider
  §2.3 b32 "Record order completion time and delivery efficiency data."
      <- Rider._record  0.40; record, time, order
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider  0.39; transition, delivery, state, order, rider
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- STATE_NAMES  0.35; deliver, pick, state
  §2.4 b34 "Based on a 10x10 grid system with 100x100 unit cells."
      <- init_system  0.33; 100, cell
  §2.2 b14 "Status Management: `state` (1=idle, 2=picking up, 3=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider.__init__  0.32; special, case, idle, state, order, rider
[Possible conflict] b16 ['0', '1'] vs b18 ['1', '2'] (shared: logic, order, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b17 ['1', '2'] (shared: logic, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b14 ['1', '2', '3'] (shared: assign, idle, order, pick, state)

[Failing test] 4.2  test_rider_state_transition.py::test_rider_state_transition
  message: assert not [Order(id=1, res=(150, 150), cus=(250, 250), status=completed, rider=1)]
[Executed code during this test]
  rider.Rider._replan()
  rider.Rider._accept_next()
  rider.Rider._arrive()
  globalvar._init()
  globalvar.get_value(key, default)
  order_model.Order.__init__(res_pos, cus_pos, order_id)
  reads _global_dict = {}
  reads STATUS_ASSIGNED = "assigned"
  reads STATUS_PENDING = "pending"
  reads _id_counter = itertools.count(1)
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Order  0.76; complet, delivery, deliver, pick, order, rider
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner  0.69; directly, below, above, target, special, case
  §2.2 b15 "Rider state transition logic:"
      <- Rider  0.64; transition, state, rider
  §2.4 b37 "Special case handling:"
      <- Rider._replan  0.62; case, special, path
  §2.3 b24 "Automatic Coordinate Transformation: Converts input coordinates to the top-left corner of the corresponding grid cell."
      <- Order  0.60; corner, top, convert, left, cell, coordinat
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider._accept_next  0.57; pick, assign, state, order, rider
  §2.4 b40 "Mechanisms to avoid path conflicts and deadlocks."
      <- PathPlanner  0.57; conflict, deadlock, special, case, path
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- Rider._arrive  0.56; arriv, deliver, pick, state
[Possible conflict] b18 ['1', '2'] vs b16 ['0', '1'] (shared: logic, order, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b17 ['1', '2'] (shared: logic, pick, state, transition)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 0 == 20
[Executed code during this test]
  rider.Rider._replan()
  rider.Rider._accept_next()
  globalvar._init()
  globalvar.get_value(key, default)
  order_model.Order.__init__(res_pos, cus_pos, order_id)
  order_model.Order.assign_to(rider_id)
  reads _global_dict = {}
  reads STATUS_ASSIGNED = "assigned"
  reads STATUS_PENDING = "pending"
  reads _id_counter = itertools.count(1)
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Order  0.76; complet, delivery, deliver, pick, order, rider
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner  0.69; directly, below, above, target, special, case
  §2.2 b15 "Rider state transition logic:"
      <- Rider  0.64; transition, state, rider
  §2.4 b37 "Special case handling:"
      <- Rider._replan  0.62; case, special, path
  §2.3 b24 "Automatic Coordinate Transformation: Converts input coordinates to the top-left corner of the corresponding grid cell."
      <- Order  0.60; corner, top, convert, left, cell, coordinat
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider._accept_next  0.57; pick, assign, state, order, rider
  §2.4 b40 "Mechanisms to avoid path conflicts and deadlocks."
      <- PathPlanner  0.57; conflict, deadlock, special, case, path
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- Order  0.56; deliver, pick, coordinat, restaurant, rider
[Possible conflict] b18 ['1', '2'] vs b16 ['0', '1'] (shared: logic, order, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b17 ['1', '2'] (shared: logic, pick, state, transition)

[Failing test] 8.1  test_order_completion.py::test_order_completion
  message: assert not [Order(id=1, res=(150, 150), cus=(250, 250), status=completed, rider=1)]
[Executed code during this test]
  rider.Rider._replan()
  rider.Rider._accept_next()
  rider.Rider._arrive()
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  reads _global_dict = {}
  reads STATUS_ASSIGNED = "assigned"
  reads STATUS_PENDING = "pending"
  reads _id_counter = itertools.count(1)
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Order  0.76; complet, delivery, deliver, pick, order, rider
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner  0.69; directly, below, above, target, special, case
  §2.2 b15 "Rider state transition logic:"
      <- Rider  0.64; transition, state, rider
  §2.4 b37 "Special case handling:"
      <- Rider._replan  0.62; case, special, path
  §2.3 b24 "Automatic Coordinate Transformation: Converts input coordinates to the top-left corner of the corresponding grid cell."
      <- Order  0.60; corner, top, convert, left, cell, coordinat
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider._accept_next  0.57; pick, assign, state, order, rider
  §2.4 b40 "Mechanisms to avoid path conflicts and deadlocks."
      <- PathPlanner  0.57; conflict, deadlock, special, case, path
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- Rider._arrive  0.56; arriv, deliver, pick, state
[Possible conflict] b18 ['1', '2'] vs b16 ['0', '1'] (shared: logic, order, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b17 ['1', '2'] (shared: logic, pick, state, transition)

[Across 5 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.4 b37 0.59, §2.2 b18 0.59, §2.2 b16 0.58, §2.2 b15 0.54, §2.2 b17 0.53, §2.3 b30 0.52, §2.2 b14 0.51, §2.2 b21 0.50
