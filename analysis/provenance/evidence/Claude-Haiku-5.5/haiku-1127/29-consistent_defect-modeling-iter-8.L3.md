[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (400 == 435)
[Executed code during this test]
  rider.Rider.__init__(rider_id, speed)
  globalvar._init()
  globalvar.current_tick()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  rider.Rider._log_event(event, order_id)
  reads _global_dict = {}
  reads DEFAULT_RIDER_SPEED = 20
  reads IDLE = 0
  reads SPAWN_X = 400
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.74; directly, below, above, target, movement, special
  §2.2 b15 "Rider state transition logic:"
      <- Rider  0.64; transition, state, rider
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider.__init__  0.60; movement, rider
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.51; case, special
  §2.1 b10 "Recruitment Cost: 500 per rider (deducted from system funds)."
      <- DEFAULT_CONFIG  0.49; 500, cost, fund, rider
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.48; transition, assign, state, order, rider
  §2.2 b20 "Pathfinding based on the grid coordinate system (prioritizing movement along streets)."
      <- Rider  0.45; along, street, movement, rider
  §2.1 b2 "System Funds: 1000 (to support rider recruitment and operational costs)"
      <- DEFAULT_CONFIG  0.42; 1000, cost, fund, rider
[Possible conflict] b10 ['500'] vs b2 ['1000'] (shared: cost, fund, initializ, recruitment, resource)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 20 == 10
[Executed code during this test]
  rider.Rider.__init__(rider_id, speed)
  globalvar._init()
  globalvar.current_tick()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  rider.Rider._log_event(event, order_id)
  reads _global_dict = {}
  reads DEFAULT_RIDER_SPEED = 20
  reads IDLE = 0
  reads SPAWN_X = 400
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.74; directly, below, above, target, movement, special
  §2.2 b15 "Rider state transition logic:"
      <- Rider  0.64; transition, state, rider
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider.__init__  0.60; movement, rider
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.51; case, special
  §2.1 b10 "Recruitment Cost: 500 per rider (deducted from system funds)."
      <- DEFAULT_CONFIG  0.49; 500, cost, fund, rider
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.48; transition, assign, state, order, rider
  §2.2 b20 "Pathfinding based on the grid coordinate system (prioritizing movement along streets)."
      <- Rider  0.45; along, street, movement, rider
  §2.1 b2 "System Funds: 1000 (to support rider recruitment and operational costs)"
      <- DEFAULT_CONFIG  0.42; 1000, cost, fund, rider
[Possible conflict] b10 ['500'] vs b2 ['1000'] (shared: cost, fund, initializ, recruitment, resource)

[Failing test] 4.2  test_rider_state_transition.py::test_rider_state_transition
  message: assert not [<order_model.Order object at 0x7e8ea12715d0>]
[Executed code during this test]
  rider.Rider.move()
  rider.Rider._handle_arrival(order)
  path_planner.PathPlanner.next_position(x, y, tx, ty, speed)
  order_model.Order.complete(tick)
  globalvar._init()
  globalvar.current_tick()
  reads _global_dict = {}
  reads STATUS_COMPLETED = "completed"
  reads STATUS_PENDING = "pending"
  reads DEFAULT_RIDER_SPEED = 20
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider.move  0.87; transition, pick, assign, idle, state, order
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- Rider._handle_arrival  0.77; arriv, transition, deliver, pick, state, restaurant
  §2.4 b36 "Supports right-angle turns and straight-line movement."
      <- PathPlanner.next_position  0.77; straight, turn, angle, right, movement, line
  §2.2 b21 "Support for horizontal and vertical movement, with handling for special location cases."
      <- PathPlanner.next_position  0.76; horizontal, vertical, movement, special, case, rider
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.74; directly, below, above, target, movement, special
  §2.3 b32 "Record order completion time and delivery efficiency data."
      <- Order.complete  0.71; record, completion, delivery, time, order
  §2.3 b29 "Order completion handling:"
      <- Order.complete  0.68; completion, order
  §2.2 b15 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
[Possible conflict] b16 ['0', '1'] vs b17 ['1', '2'] (shared: logic, pick, state, transition)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 0 == 20
[Executed code during this test]
  rider.Rider.move()
  rider.Rider._handle_arrival(order)
  path_planner.PathPlanner.next_position(x, y, tx, ty, speed)
  order_model.Order.__init__(res_pos, cus_pos)
  globalvar._init()
  globalvar.current_tick()
  reads _global_dict = {}
  reads STATUS_PENDING = "pending"
  reads DEFAULT_RIDER_SPEED = 20
  reads DELIVERING = 2
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider.move  0.87; transition, pick, assign, idle, state, order
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- Rider._handle_arrival  0.77; arriv, transition, deliver, pick, state, restaurant
  §2.4 b36 "Supports right-angle turns and straight-line movement."
      <- PathPlanner.next_position  0.77; straight, turn, angle, right, movement, line
  §2.2 b21 "Support for horizontal and vertical movement, with handling for special location cases."
      <- PathPlanner.next_position  0.76; horizontal, vertical, movement, special, case, rider
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.74; directly, below, above, target, movement, special
  §2.3 b29 "Order completion handling:"
      <- Order.__init__  0.68; completion, order
  §2.2 b15 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
  §2.4 b37 "Special case handling:"
      <- Rider.move  0.62; case, special, path
[Possible conflict] b16 ['0', '1'] vs b17 ['1', '2'] (shared: logic, pick, state, transition)

[Failing test] 8.1  test_order_completion.py::test_order_completion
  message: assert not [<order_model.Order object at 0x77efef5e5e40>]
[Executed code during this test]
  rider.Rider.move()
  rider.Rider._handle_arrival(order)
  path_planner.PathPlanner.next_position(x, y, tx, ty, speed)
  order_model.Order.complete(tick)
  globalvar._init()
  globalvar.current_tick()
  reads _global_dict = {}
  reads STATUS_ASSIGNED = "assigned"
  reads STATUS_COMPLETED = "completed"
  reads STATUS_PENDING = "pending"
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider.move  0.87; transition, pick, assign, idle, state, order
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- Rider._handle_arrival  0.77; arriv, transition, deliver, pick, state, restaurant
  §2.4 b36 "Supports right-angle turns and straight-line movement."
      <- PathPlanner.next_position  0.77; straight, turn, angle, right, movement, line
  §2.2 b21 "Support for horizontal and vertical movement, with handling for special location cases."
      <- PathPlanner.next_position  0.76; horizontal, vertical, movement, special, case, rider
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.74; directly, below, above, target, movement, special
  §2.3 b32 "Record order completion time and delivery efficiency data."
      <- Order.complete  0.71; record, completion, delivery, time, order
  §2.3 b29 "Order completion handling:"
      <- Order.complete  0.68; completion, order
  §2.2 b15 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
[Possible conflict] b16 ['0', '1'] vs b17 ['1', '2'] (shared: logic, pick, state, transition)

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.2 b16 0.73, §2.2 b18 0.70, §2.2 b15 0.64, §2.4 b37 0.64, §2.2 b14 0.62, §2.2 b19 0.62, §2.3 b29 0.62, §2.4 b38 0.62
