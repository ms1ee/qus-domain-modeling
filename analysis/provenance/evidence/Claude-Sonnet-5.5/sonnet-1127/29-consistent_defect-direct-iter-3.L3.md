[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (400 == 435)
[Executed code during this test]
  rider.Rider.__init__(rider_id)
  rider.Rider._record(event, order_id)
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
  §2.1 b2 "System Funds: 1000 (to support rider recruitment and operational costs)"
      <- init_system  0.32; 1000, fund, initialize, rider
  §2.2 b15 "Rider state transition logic:"
      <- init_system  0.32; state, rider
  §2.1 b4 "Rider ID Counter: 0 (to ensure unique rider IDs)"
      <- init_system  0.29; counter, initialize, rider
  §2.1 b5 "System Running State: True (to control the main execution loop)"
      <- init_system  0.25; runn, initialize, state
  §2.2 b14 "Status Management: `state` (1=idle, 2=picking up, 3=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider.__init__  0.25; special, case, state, order, rider
  §2.2 b21 "Support for horizontal and vertical movement, with handling for special location cases."
      <- Rider.__init__  0.25; case, special, rider
[Possible conflict] b2 ['1000'] vs b4 ['0'] (shared: automatically, core, initializ, initialize, parameter)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 20 == 10
[Executed code during this test]
  rider.Rider.__init__(rider_id)
  rider.Rider._record(event, order_id)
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
  §2.1 b2 "System Funds: 1000 (to support rider recruitment and operational costs)"
      <- init_system  0.32; 1000, fund, initialize, rider
  §2.2 b15 "Rider state transition logic:"
      <- init_system  0.32; state, rider
  §2.1 b4 "Rider ID Counter: 0 (to ensure unique rider IDs)"
      <- init_system  0.29; counter, initialize, rider
  §2.1 b5 "System Running State: True (to control the main execution loop)"
      <- init_system  0.25; runn, initialize, state
  §2.2 b14 "Status Management: `state` (1=idle, 2=picking up, 3=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider.__init__  0.25; special, case, state, order, rider
  §2.2 b21 "Support for horizontal and vertical movement, with handling for special location cases."
      <- Rider.__init__  0.25; case, special, rider
[Possible conflict] b2 ['1000'] vs b4 ['0'] (shared: automatically, core, initializ, initialize, parameter)

[Failing test] 4.2  test_rider_state_transition.py::test_rider_state_transition
  message: assert not [<order_model.Order object at 0x7e9f50b739a0>]
[Executed code during this test]
  rider.Rider.move()
  order_model.to_grid(v)
  rider.Rider.__init__(rider_id)
  rider._step(x, y, tx, ty, speed)
  globalvar._init()
  globalvar.get_value(key, default)
  reads _state = {}
  reads _counter = itertools.count(1)
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider.move  0.64; complet, deliver, pick, state, order
  §2.3 b24 "Automatic Coordinate Transformation: Converts input coordinates to the top-left corner of the corresponding grid cell."
      <- to_grid  0.58; corner, top, convert, left, cell, coordinate
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- Rider.move  0.56; arriv, deliver, pick, state
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.51; case, special
  §2.4 b34 "Based on a 10x10 grid system with 100x100 unit cells."
      <- to_grid  0.43; 100, cell, grid
  §2.6 b51 "`status`: Provides a snapshot of the simulation's current state, including system funds and the status (idle, picking up, delivering) and order list for all riders."
      <- Rider.move  0.40; current, deliver, pick, state, statu, order
  §2.3 b32 "Record order completion time and delivery efficiency data."
      <- Rider.move  0.40; record, time, order
  §2.2 b21 "Support for horizontal and vertical movement, with handling for special location cases."
      <- _step  0.39; vertical, horizontal

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 0 == 20
[Executed code during this test]
  rider.Rider.move()
  order_model.to_grid(v)
  rider.Rider.__init__(rider_id)
  rider._step(x, y, tx, ty, speed)
  globalvar._init()
  globalvar.get_value(key, default)
  reads _state = {}
  reads _counter = itertools.count(1)
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider.move  0.64; complet, deliver, pick, state, order
  §2.3 b24 "Automatic Coordinate Transformation: Converts input coordinates to the top-left corner of the corresponding grid cell."
      <- to_grid  0.58; corner, top, convert, left, cell, coordinate
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- Rider.move  0.56; arriv, deliver, pick, state
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.51; case, special
  §2.4 b34 "Based on a 10x10 grid system with 100x100 unit cells."
      <- to_grid  0.43; 100, cell, grid
  §2.6 b51 "`status`: Provides a snapshot of the simulation's current state, including system funds and the status (idle, picking up, delivering) and order list for all riders."
      <- Rider.move  0.40; current, deliver, pick, state, statu, order
  §2.3 b32 "Record order completion time and delivery efficiency data."
      <- Rider.move  0.40; record, time, order
  §2.2 b21 "Support for horizontal and vertical movement, with handling for special location cases."
      <- _step  0.39; vertical, horizontal

[Failing test] 8.1  test_order_completion.py::test_order_completion
  message: assert not [<order_model.Order object at 0x7c0f8a936ec0>]
[Executed code during this test]
  rider.Rider.move()
  order_model.to_grid(v)
  rider.Rider.__init__(rider_id)
  rider._step(x, y, tx, ty, speed)
  globalvar._init()
  globalvar.get_value(key, default)
  reads _state = {}
  reads _counter = itertools.count(1)
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider.move  0.64; complet, deliver, pick, state, order
  §2.3 b24 "Automatic Coordinate Transformation: Converts input coordinates to the top-left corner of the corresponding grid cell."
      <- to_grid  0.58; corner, top, convert, left, cell, coordinate
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- Rider.move  0.56; arriv, deliver, pick, state
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.51; case, special
  §2.4 b34 "Based on a 10x10 grid system with 100x100 unit cells."
      <- to_grid  0.43; 100, cell, grid
  §2.6 b51 "`status`: Provides a snapshot of the simulation's current state, including system funds and the status (idle, picking up, delivering) and order list for all riders."
      <- Rider.move  0.40; current, deliver, pick, state, statu, order
  §2.3 b32 "Record order completion time and delivery efficiency data."
      <- Rider.move  0.40; record, time, order
  §2.2 b21 "Support for horizontal and vertical movement, with handling for special location cases."
      <- _step  0.39; vertical, horizontal

[Across 5 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.2 b18 0.54, §2.4 b37 0.53, §2.2 b16 0.48, §2.2 b17 0.47, §2.3 b32 0.45, §2.6 b51 0.43, §2.2 b15 0.42, §2.2 b14 0.41
