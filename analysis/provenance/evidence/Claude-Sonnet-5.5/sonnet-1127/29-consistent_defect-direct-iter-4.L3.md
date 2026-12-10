[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (400 == 435)
[Executed code during this test]
  rider.Rider.__init__(rider_id)
  system.init_system()
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  rider.Rider._log(event, order_id)
  reads _state = {}
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider  0.56; delivery, deliver, pick, state, rider
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.51; case, special
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.49; pick, idle, state, rider
  §2.1 b2 "System Funds: 1000 (to support rider recruitment and operational costs)"
      <- init_system  0.37; 1000, fund, parameter, initialize, rider
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- Rider  0.36; deliver, pick, state, rider
  §2.1 b4 "Rider ID Counter: 0 (to ensure unique rider IDs)"
      <- init_system  0.35; counter, parameter, initialize, rider
  §2.1 b1 "Automatically initialize core parameters on system startup:"
      <- init_system  0.34; parameter, initialize
  §2.6 b51 "`status`: Provides a snapshot of the simulation's current state, including system funds and the status (idle, picking up, delivering) and order list for all riders."
      <- Rider  0.33; deliver, pick, idle, state, rider
[Possible conflict] b18 ['1', '2'] vs b16 ['0', '1'] (shared: logic, order, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b17 ['1', '2'] (shared: logic, pick, state, transition)
[Possible conflict] b2 ['1000'] vs b4 ['0'] (shared: automatically, core, initializ, initialize, parameter)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 20 == 10
[Executed code during this test]
  rider.Rider.__init__(rider_id)
  system.init_system()
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  rider.Rider._log(event, order_id)
  reads _state = {}
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider  0.56; delivery, deliver, pick, state, rider
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.51; case, special
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.49; pick, idle, state, rider
  §2.1 b2 "System Funds: 1000 (to support rider recruitment and operational costs)"
      <- init_system  0.37; 1000, fund, parameter, initialize, rider
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- Rider  0.36; deliver, pick, state, rider
  §2.1 b4 "Rider ID Counter: 0 (to ensure unique rider IDs)"
      <- init_system  0.35; counter, parameter, initialize, rider
  §2.1 b1 "Automatically initialize core parameters on system startup:"
      <- init_system  0.34; parameter, initialize
  §2.6 b51 "`status`: Provides a snapshot of the simulation's current state, including system funds and the status (idle, picking up, delivering) and order list for all riders."
      <- Rider  0.33; deliver, pick, idle, state, rider
[Possible conflict] b18 ['1', '2'] vs b16 ['0', '1'] (shared: logic, order, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b17 ['1', '2'] (shared: logic, pick, state, transition)
[Possible conflict] b2 ['1000'] vs b4 ['0'] (shared: automatically, core, initializ, initialize, parameter)

[Failing test] 4.2  test_rider_state_transition.py::test_rider_state_transition
  message: assert not [<order_model.Order object at 0x711c0f006fb0>]
[Executed code during this test]
  rider.Rider.__init__(rider_id)
  rider.Rider.move()
  globalvar._init()
  globalvar.get_value(key, default)
  order_model.Order.__init__(res_pos, cus_pos)
  rider.Rider._accept_next()
  reads _state = {}
  reads _ids = itertools.count(1)
  reads PENDING = ("pending", "assigned")
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider  0.56; delivery, deliver, pick, state, rider
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.51; case, special
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.49; pick, idle, state, rider
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- Rider.move  0.42; arriv, deliver, state
  §2.5 b43 "Rider count and detailed information for each rider."
      <- _ids  0.38; count
  §2.5 b41 "Status monitoring features:"
      <- Rider.move  0.34; statu
  §2.6 b51 "`status`: Provides a snapshot of the simulation's current state, including system funds and the status (idle, picking up, delivering) and order list for all riders."
      <- Rider  0.33; deliver, pick, idle, state, rider
  §2.2 b15 "Rider state transition logic:"
      <- Rider.__init__  0.32; state, rider
[Possible conflict] b18 ['1', '2'] vs b16 ['0', '1'] (shared: logic, order, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b17 ['1', '2'] (shared: logic, pick, state, transition)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 0 == 20
[Executed code during this test]
  rider.Rider.__init__(rider_id)
  rider.Rider.move()
  globalvar._init()
  globalvar.get_value(key, default)
  order_model.Order.__init__(res_pos, cus_pos)
  rider.Rider._accept_next()
  reads _state = {}
  reads _ids = itertools.count(1)
  reads PENDING = ("pending", "assigned")
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider  0.56; delivery, deliver, pick, state, rider
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.51; case, special
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.49; pick, idle, state, rider
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- Rider.move  0.42; arriv, deliver, state
  §2.5 b43 "Rider count and detailed information for each rider."
      <- _ids  0.38; count
  §2.5 b41 "Status monitoring features:"
      <- Rider.move  0.34; statu
  §2.6 b51 "`status`: Provides a snapshot of the simulation's current state, including system funds and the status (idle, picking up, delivering) and order list for all riders."
      <- Rider  0.33; deliver, pick, idle, state, rider
  §2.2 b15 "Rider state transition logic:"
      <- Rider.__init__  0.32; state, rider
[Possible conflict] b18 ['1', '2'] vs b16 ['0', '1'] (shared: logic, order, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b17 ['1', '2'] (shared: logic, pick, state, transition)

[Failing test] 8.1  test_order_completion.py::test_order_completion
  message: assert not [<order_model.Order object at 0x7b7e2da75ea0>]
[Executed code during this test]
  rider.Rider.__init__(rider_id)
  rider.Rider.move()
  order_model.Order.assign_to(rider_id)
  system.init_system()
  globalvar._init()
  globalvar.get_value(key, default)
  reads _state = {}
  reads _ids = itertools.count(1)
  reads PENDING = ("pending", "assigned")
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider  0.56; delivery, deliver, pick, state, rider
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.51; case, special
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.49; pick, idle, state, rider
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- Rider.move  0.42; arriv, deliver, state
  §2.5 b44 "Display of each rider's location, status, and number of assigned orders."
      <- Order.assign_to  0.41; assign, statu, order, rider
  §2.5 b43 "Rider count and detailed information for each rider."
      <- _ids  0.38; count
  §2.1 b2 "System Funds: 1000 (to support rider recruitment and operational costs)"
      <- init_system  0.37; 1000, fund, parameter, initialize, rider
  §2.1 b4 "Rider ID Counter: 0 (to ensure unique rider IDs)"
      <- init_system  0.35; counter, parameter, initialize, rider
[Possible conflict] b18 ['1', '2'] vs b16 ['0', '1'] (shared: logic, order, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b17 ['1', '2'] (shared: logic, pick, state, transition)
[Possible conflict] b2 ['1000'] vs b4 ['0'] (shared: automatically, core, initializ, initialize, parameter)

[Across 5 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.2 b18 0.54, §2.4 b37 0.53, §2.2 b16 0.48, §2.2 b17 0.47, §2.3 b32 0.45, §2.6 b51 0.43, §2.2 b15 0.42, §2.2 b14 0.41
