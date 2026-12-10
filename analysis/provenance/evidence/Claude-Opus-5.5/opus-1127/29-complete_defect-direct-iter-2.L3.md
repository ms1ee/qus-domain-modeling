[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (400 == 435)
[Executed code during this test]
  rider.Rider.__init__(rider_id, x, y, speed)
  rider.Rider._record(event, order_id)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  order_model.Order.reset_counter(value)
  reads _global_dict = {}
  reads STATE_IDLE = 0
  reads STATE_NAMES = {STATE_IDLE: "idle", STATE_PICKING_UP: "picking up", STATE_DELIVERING: "delivering"}
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b30 "Special case handling:"
      <- Rider.__init__  0.61; case, special, path
  §2.2 b16 "Rider movement algorithm implementation:"
      <- Rider  0.60; movement, rider
  §2.2 b15 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Order  0.60; complet, delivery, deliver, order
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Order  0.49; pick, assign, order
  §2.5 b36 "Rider count and detailed information for each rider."
      <- Rider.__init__  0.45; count, rider
  §2.3 b25 "Record order completion time and delivery efficiency data."
      <- Rider._record  0.39; record, time, order
  §2.2 b13 "Rider state transition logic:"
      <- Rider._record  0.32; state, rider
  §2.2 b12 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider.__init__  0.32; idle, special, case, state, order, rider
[Possible conflict] b15 ['0', '2'] vs b14 ['0', '1'] (shared: idle, logic, order, state, transition)
[Possible conflict] b15 ['0', '2'] vs b12 ['0', '1', '2'] (shared: deliver, idle, order, state)
[Possible conflict] b14 ['0', '1'] vs b12 ['0', '1', '2'] (shared: assign, idle, order, pick, state)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 50 == 10
[Executed code during this test]
  rider.Rider.__init__(rider_id, x, y, speed)
  rider.Rider._record(event, order_id)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  order_model.Order.reset_counter(value)
  reads _global_dict = {}
  reads STATE_IDLE = 0
  reads STATE_NAMES = {STATE_IDLE: "idle", STATE_PICKING_UP: "picking up", STATE_DELIVERING: "delivering"}
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b30 "Special case handling:"
      <- Rider.__init__  0.61; case, special, path
  §2.2 b16 "Rider movement algorithm implementation:"
      <- Rider  0.60; movement, rider
  §2.2 b15 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Order  0.60; complet, delivery, deliver, order
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Order  0.49; pick, assign, order
  §2.5 b36 "Rider count and detailed information for each rider."
      <- Rider.__init__  0.45; count, rider
  §2.3 b25 "Record order completion time and delivery efficiency data."
      <- Rider._record  0.39; record, time, order
  §2.2 b13 "Rider state transition logic:"
      <- Rider._record  0.32; state, rider
  §2.2 b12 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider.__init__  0.32; idle, special, case, state, order, rider
[Possible conflict] b15 ['0', '2'] vs b14 ['0', '1'] (shared: idle, logic, order, state, transition)
[Possible conflict] b15 ['0', '2'] vs b12 ['0', '1', '2'] (shared: deliver, idle, order, state)
[Possible conflict] b14 ['0', '1'] vs b12 ['0', '1', '2'] (shared: assign, idle, order, pick, state)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 0 == 20
[Executed code during this test]
  path_planner.PathPlanner.plan(start, target)
  rider.Rider.move()
  globalvar._init()
  globalvar.get_value(key, default)
  order_model.Order.__init__(res_pos, cus_pos)
  order_model._validate_pos(pos, name)
  reads _global_dict = {}
  reads STATE_DELIVERING = 2
  reads STATE_IDLE = 0
  reads STATE_NAMES = {STATE_IDLE: "idle", STATE_PICKING_UP: "picking up", STATE_DELIVERING: "delivering"}
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b31 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner.plan  0.70; directly, below, above, target, special, case
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider.move  0.68; transition, pick, idle, state, order, rider
  §2.2 b13 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
  §2.4 b30 "Special case handling:"
      <- Rider.move  0.61; case, special, path
  §2.2 b16 "Rider movement algorithm implementation:"
      <- Rider  0.60; movement, rider
  §2.2 b15 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Order  0.60; complet, delivery, deliver, order
  §2.2 b12 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider.move  0.54; pick, deliver, idle, special, case, state
  §2.6 b43 "`status`: Provides a snapshot of the simulation's current state, including system funds and the status (idle, picking up, delivering) and order list for all riders."
      <- Rider.move  0.52; pick, current, deliver, idle, state, statu
[Possible conflict] b14 ['0', '1'] vs b15 ['0', '2'] (shared: idle, logic, order, state, transition)
[Possible conflict] b14 ['0', '1'] vs b12 ['0', '1', '2'] (shared: assign, idle, order, pick, state)
[Possible conflict] b15 ['0', '2'] vs b12 ['0', '1', '2'] (shared: deliver, idle, order, state)

[Across 5 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.2 b14 0.46, §2.4 b30 0.45, §2.2 b15 0.44, §2.2 b13 0.40, §2.2 b12 0.35, §2.4 b27 0.34, §2.6 b43 0.34, §2.2 b16 0.33
