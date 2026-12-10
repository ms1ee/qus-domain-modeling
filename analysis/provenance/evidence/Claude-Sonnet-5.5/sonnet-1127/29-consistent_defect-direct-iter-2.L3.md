[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (400 == 435)
[Executed code during this test]
  rider.Rider.__init__(rider_id)
  rider.Rider._record(event, order_id)
  system.init_system()
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  reads _global_dict = {}
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider  0.56; delivery, deliver, pick, state, rider
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.51; case, special
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.49; pick, idle, state, rider
  §2.3 b32 "Record order completion time and delivery efficiency data."
      <- Rider._record  0.40; record, time, order
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- Rider  0.36; deliver, pick, state, rider
  §2.6 b51 "`status`: Provides a snapshot of the simulation's current state, including system funds and the status (idle, picking up, delivering) and order list for all riders."
      <- Rider  0.33; deliver, pick, idle, state, rider
  §2.2 b15 "Rider state transition logic:"
      <- init_system  0.32; state, rider
  §2.2 b14 "Status Management: `state` (1=idle, 2=picking up, 3=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.31; deliver, pick, idle, state, rider
[Possible conflict] b18 ['1', '2'] vs b16 ['0', '1'] (shared: logic, order, pick, state, transition)
[Possible conflict] b18 ['1', '2'] vs b14 ['1', '2', '3'] (shared: deliver, order, pick, state)
[Possible conflict] b16 ['0', '1'] vs b17 ['1', '2'] (shared: logic, pick, state, transition)

[Failing test] 4.2  test_rider_state_transition.py::test_rider_state_transition
  message: assert not [<order_model.Order object at 0x745e6a39e590>]
[Executed code during this test]
  order_model.to_grid(v)
  rider.Rider._take_next()
  rider.Rider.__init__(rider_id)
  rider.Rider.move()
  rider.Rider._record(event, order_id)
  globalvar._init()
  reads _global_dict = {}
  reads _counter = itertools.count(1)
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b24 "Automatic Coordinate Transformation: Converts input coordinates to the top-left corner of the corresponding grid cell."
      <- to_grid  0.58; corner, top, convert, left, cell, coordinate
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider  0.56; delivery, deliver, pick, state, rider
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider._take_next  0.55; pick, assign, state, order
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.51; case, special
  §2.4 b34 "Based on a 10x10 grid system with 100x100 unit cells."
      <- to_grid  0.43; 100, cell, grid
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- Rider.move  0.42; arriv, deliver, state
  §2.3 b32 "Record order completion time and delivery efficiency data."
      <- Rider._record  0.40; record, time, order
  §2.2 b21 "Support for horizontal and vertical movement, with handling for special location cases."
      <- PathPlanner  0.39; vertical, horizontal
[Possible conflict] b18 ['1', '2'] vs b16 ['0', '1'] (shared: logic, order, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b17 ['1', '2'] (shared: logic, pick, state, transition)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 0 == 20
[Executed code during this test]
  order_model.to_grid(v)
  rider.Rider._take_next()
  rider.Rider.__init__(rider_id)
  rider.Rider.move()
  rider.Rider._record(event, order_id)
  globalvar._init()
  reads _global_dict = {}
  reads _counter = itertools.count(1)
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b24 "Automatic Coordinate Transformation: Converts input coordinates to the top-left corner of the corresponding grid cell."
      <- to_grid  0.58; corner, top, convert, left, cell, coordinate
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider  0.56; delivery, deliver, pick, state, rider
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider._take_next  0.55; pick, assign, state, order
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.51; case, special
  §2.4 b34 "Based on a 10x10 grid system with 100x100 unit cells."
      <- to_grid  0.43; 100, cell, grid
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- Rider.move  0.42; arriv, deliver, state
  §2.3 b32 "Record order completion time and delivery efficiency data."
      <- Rider._record  0.40; record, time, order
  §2.2 b21 "Support for horizontal and vertical movement, with handling for special location cases."
      <- PathPlanner  0.39; vertical, horizontal
[Possible conflict] b18 ['1', '2'] vs b16 ['0', '1'] (shared: logic, order, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b17 ['1', '2'] (shared: logic, pick, state, transition)

[Failing test] 8.1  test_order_completion.py::test_order_completion
  message: assert not [<order_model.Order object at 0x7a169b659e40>]
[Executed code during this test]
  order_model.to_grid(v)
  rider.Rider._take_next()
  rider.Rider.__init__(rider_id)
  rider.Rider.move()
  order_model.Order.assign_to(rider_id)
  rider.Rider._record(event, order_id)
  reads _global_dict = {}
  reads _counter = itertools.count(1)
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b24 "Automatic Coordinate Transformation: Converts input coordinates to the top-left corner of the corresponding grid cell."
      <- to_grid  0.58; corner, top, convert, left, cell, coordinate
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider  0.56; delivery, deliver, pick, state, rider
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider._take_next  0.55; pick, assign, state, order
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.51; case, special
  §2.4 b34 "Based on a 10x10 grid system with 100x100 unit cells."
      <- to_grid  0.43; 100, cell, grid
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- Rider.move  0.42; arriv, deliver, state
  §2.5 b44 "Display of each rider's location, status, and number of assigned orders."
      <- Order.assign_to  0.41; assign, statu, order, rider
  §2.3 b32 "Record order completion time and delivery efficiency data."
      <- Rider._record  0.40; record, time, order
[Possible conflict] b18 ['1', '2'] vs b16 ['0', '1'] (shared: logic, order, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b17 ['1', '2'] (shared: logic, pick, state, transition)

[Across 5 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.2 b18 0.54, §2.4 b37 0.53, §2.2 b16 0.48, §2.2 b17 0.47, §2.3 b32 0.45, §2.6 b51 0.43, §2.2 b15 0.42, §2.2 b14 0.41
