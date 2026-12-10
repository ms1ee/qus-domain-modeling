[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (400 == 435)
[Executed code during this test]
  rider.Rider.__init__(rider_id)
  rider.Rider._record(event, order)
  system.init_system()
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  reads _state = {}
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.51; case, special
  §2.3 b32 "Record order completion time and delivery efficiency data."
      <- Rider._record  0.40; record, time, order
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider.__init__  0.38; idle, state, order, rider
  §2.1 b2 "System Funds: 1000 (to support rider recruitment and operational costs)"
      <- init_system  0.37; 1000, fund, parameter, core, rider
  §2.1 b4 "Rider ID Counter: 0 (to ensure unique rider IDs)"
      <- init_system  0.35; counter, parameter, core, rider
  §2.1 b1 "Automatically initialize core parameters on system startup:"
      <- init_system  0.33; parameter, core
  §2.4 b34 "Based on a 10x10 grid system with 100x100 unit cells."
      <- init_system  0.33; 100, cell
  §2.2 b14 "Status Management: `state` (1=idle, 2=picking up, 3=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider.__init__  0.32; special, case, idle, state, order, rider
[Possible conflict] b16 ['0', '1'] vs b14 ['1', '2', '3'] (shared: assign, idle, order, pick, state)
[Possible conflict] b2 ['1000'] vs b4 ['0'] (shared: automatically, core, initializ, initialize, parameter)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 20 == 10
[Executed code during this test]
  rider.Rider.__init__(rider_id)
  rider.Rider._record(event, order)
  system.init_system()
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  reads _state = {}
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.51; case, special
  §2.3 b32 "Record order completion time and delivery efficiency data."
      <- Rider._record  0.40; record, time, order
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider.__init__  0.38; idle, state, order, rider
  §2.1 b2 "System Funds: 1000 (to support rider recruitment and operational costs)"
      <- init_system  0.37; 1000, fund, parameter, core, rider
  §2.1 b4 "Rider ID Counter: 0 (to ensure unique rider IDs)"
      <- init_system  0.35; counter, parameter, core, rider
  §2.1 b1 "Automatically initialize core parameters on system startup:"
      <- init_system  0.33; parameter, core
  §2.4 b34 "Based on a 10x10 grid system with 100x100 unit cells."
      <- init_system  0.33; 100, cell
  §2.2 b14 "Status Management: `state` (1=idle, 2=picking up, 3=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider.__init__  0.32; special, case, idle, state, order, rider
[Possible conflict] b16 ['0', '1'] vs b14 ['1', '2', '3'] (shared: assign, idle, order, pick, state)
[Possible conflict] b2 ['1000'] vs b4 ['0'] (shared: automatically, core, initializ, initialize, parameter)

[Failing test] 4.2  test_rider_state_transition.py::test_rider_state_transition
  message: assert not [<order_model.Order object at 0x7e3341da9630>]
[Executed code during this test]
  rider.Rider.move()
  order_model.to_grid(v)
  globalvar._init()
  globalvar.get_value(key, default)
  order_model.Order.__init__(res_pos, cus_pos)
  rider.Rider.__init__(rider_id)
  reads _state = {}
  reads _ids = itertools.count(1)
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b29 "Order completion handling:"
      <- Rider.move  0.68; completion, order
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider.move  0.64; complet, deliver, pick, state, order
  §2.3 b24 "Automatic Coordinate Transformation: Converts input coordinates to the top-left corner of the corresponding grid cell."
      <- to_grid  0.58; corner, top, convert, left, cell, coordinate
  §2.6 b52 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order  0.56; taken, start, distance, time, customer, restaurant
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- Rider.move  0.56; arriv, deliver, pick, state
  §2.3 b32 "Record order completion time and delivery efficiency data."
      <- Rider.move  0.56; record, completion, time, order
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider.move  0.55; pick, idle, state, order
  §2.3 b30 "Keep completed orders in the rider's order list as delivery history."
      <- Order  0.53; complet, completion, delivery, order, rider
[Possible conflict] b18 ['1', '2'] vs b16 ['0', '1'] (shared: logic, order, pick, state, transition)
[Possible conflict] b17 ['1', '2'] vs b16 ['0', '1'] (shared: logic, pick, state, transition)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 0 == 20
[Executed code during this test]
  rider.Rider.move()
  order_model.to_grid(v)
  globalvar._init()
  globalvar.get_value(key, default)
  order_model.Order.__init__(res_pos, cus_pos)
  rider.Rider.__init__(rider_id)
  reads _state = {}
  reads _ids = itertools.count(1)
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b29 "Order completion handling:"
      <- Rider.move  0.68; completion, order
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider.move  0.64; complet, deliver, pick, state, order
  §2.3 b24 "Automatic Coordinate Transformation: Converts input coordinates to the top-left corner of the corresponding grid cell."
      <- to_grid  0.58; corner, top, convert, left, cell, coordinate
  §2.6 b52 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order  0.56; taken, start, distance, time, customer, restaurant
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- Rider.move  0.56; arriv, deliver, pick, state
  §2.3 b32 "Record order completion time and delivery efficiency data."
      <- Rider.move  0.56; record, completion, time, order
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider.move  0.55; pick, idle, state, order
  §2.3 b30 "Keep completed orders in the rider's order list as delivery history."
      <- Order  0.53; complet, completion, delivery, order, rider
[Possible conflict] b18 ['1', '2'] vs b16 ['0', '1'] (shared: logic, order, pick, state, transition)
[Possible conflict] b17 ['1', '2'] vs b16 ['0', '1'] (shared: logic, pick, state, transition)

[Failing test] 8.1  test_order_completion.py::test_order_completion
  message: assert not [<order_model.Order object at 0x7dbd0c62dea0>]
[Executed code during this test]
  rider.Rider.move()
  order_model.to_grid(v)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  order_model.Order.__init__(res_pos, cus_pos)
  reads _state = {}
  reads _ids = itertools.count(1)
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b29 "Order completion handling:"
      <- Rider.move  0.68; completion, order
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider.move  0.64; complet, deliver, pick, state, order
  §2.3 b24 "Automatic Coordinate Transformation: Converts input coordinates to the top-left corner of the corresponding grid cell."
      <- to_grid  0.58; corner, top, convert, left, cell, coordinate
  §2.6 b52 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order  0.56; taken, start, distance, time, customer, restaurant
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- Rider.move  0.56; arriv, deliver, pick, state
  §2.3 b32 "Record order completion time and delivery efficiency data."
      <- Rider.move  0.56; record, completion, time, order
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider.move  0.55; pick, idle, state, order
  §2.3 b30 "Keep completed orders in the rider's order list as delivery history."
      <- Order  0.53; complet, completion, delivery, order, rider
[Possible conflict] b18 ['1', '2'] vs b16 ['0', '1'] (shared: logic, order, pick, state, transition)
[Possible conflict] b17 ['1', '2'] vs b16 ['0', '1'] (shared: logic, pick, state, transition)

[Across 5 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.2 b16 0.55, §2.4 b37 0.55, §2.2 b18 0.55, §2.3 b32 0.54, §2.3 b29 0.50, §2.2 b14 0.49, §2.3 b30 0.46, §2.6 b51 0.46
