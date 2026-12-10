[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (400 == 435)
[Executed code during this test]
  rider.Rider.__init__(rider_id)
  globalvar._ensure()
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  rider.Rider.__repr__()
  reads _global_dict = None
  reads DEFAULT_SPEED = 20
  reads DEFAULT_START = (400, 400)
  reads STATE_IDLE = 0
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.76; pick, assign, idle, state, order, rider
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider  0.62; delivery, deliver, pick, state, order, rider
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed` (fixed at 20 units/tick)."
      <- Rider  0.61; identifier, position, unique, attribut, tick, speed
  §2.2 b14 "Status Management: `state` (1=idle, 2=picking up, 3=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.56; deliver, pick, special, case, assign, idle
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.51; case, special
  §2.1 b10 "Recruitment Cost: 500 per rider (deducted from system funds)."
      <- DEFAULT_CONFIG  0.49; 500, cost, fund, rider
  §2.6 b51 "`status`: Provides a snapshot of the simulation's current state, including system funds and the status (idle, picking up, delivering) and order list for all riders."
      <- Rider  0.45; current, deliver, pick, idle, state, order
  §2.3 b30 "Keep completed orders in the rider's order list as delivery history."
      <- Rider  0.45; history, delivery, order, rider
[Possible conflict] b16 ['0', '1'] vs b18 ['1', '2'] (shared: logic, order, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b14 ['1', '2', '3'] (shared: assign, idle, order, pick, state)
[Possible conflict] b18 ['1', '2'] vs b14 ['1', '2', '3'] (shared: deliver, order, pick, state)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 20 == 10
[Executed code during this test]
  rider.Rider.__init__(rider_id)
  globalvar._ensure()
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  rider.Rider.__repr__()
  reads _global_dict = None
  reads DEFAULT_SPEED = 20
  reads DEFAULT_START = (400, 400)
  reads STATE_IDLE = 0
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.76; pick, assign, idle, state, order, rider
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider  0.62; delivery, deliver, pick, state, order, rider
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed` (fixed at 20 units/tick)."
      <- Rider  0.61; identifier, position, unique, attribut, tick, speed
  §2.2 b14 "Status Management: `state` (1=idle, 2=picking up, 3=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.56; deliver, pick, special, case, assign, idle
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.51; case, special
  §2.1 b10 "Recruitment Cost: 500 per rider (deducted from system funds)."
      <- DEFAULT_CONFIG  0.49; 500, cost, fund, rider
  §2.6 b51 "`status`: Provides a snapshot of the simulation's current state, including system funds and the status (idle, picking up, delivering) and order list for all riders."
      <- Rider  0.45; current, deliver, pick, idle, state, order
  §2.3 b30 "Keep completed orders in the rider's order list as delivery history."
      <- Rider  0.45; history, delivery, order, rider
[Possible conflict] b16 ['0', '1'] vs b18 ['1', '2'] (shared: logic, order, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b14 ['1', '2', '3'] (shared: assign, idle, order, pick, state)
[Possible conflict] b18 ['1', '2'] vs b14 ['1', '2', '3'] (shared: deliver, order, pick, state)

[Failing test] 4.2  test_rider_state_transition.py::test_rider_state_transition
  message: assert not [Order(id=1, res=(150, 150), cus=(250, 250), status=completed, rider=1)]
[Executed code during this test]
  rider.Rider.move()
  path_planner.PathPlanner.plan_route(start, target)
  path_planner.PathPlanner.is_vertical_special(start, target)
  globalvar._ensure()
  globalvar._init()
  globalvar.get_value(key, default)
  reads _global_dict = None
  reads GRID_COUNT = MAP_SIZE // GRID_SIZE
  reads GRID_SIZE = 100
  reads MAP_SIZE = 800
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b37 "Special case handling:"
      <- Rider.move  0.89; special, case, path, plann, handl
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- Rider.move  0.77; arriv, transition, deliver, pick, state, restaurant
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.76; pick, assign, idle, state, order, rider
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider.move  0.74; complet, transition, deliver, pick, state, order
  §2.2 b15 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed` (fixed at 20 units/tick)."
      <- Rider  0.61; identifier, position, unique, attribut, tick, speed
  §2.2 b19 "Rider movement algorithm implementation:"
      <- PathPlanner.plan_route  0.60; movement, rider
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner.is_vertical_special  0.59; directly, below, above, target, special
[Possible conflict] b17 ['1', '2'] vs b16 ['0', '1'] (shared: logic, pick, state, transition)
[Possible conflict] b17 ['1', '2'] vs b13 ['20'] (shared: coordinat)
[Possible conflict] b16 ['0', '1'] vs b18 ['1', '2'] (shared: logic, order, pick, state, transition)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 0 == 20
[Executed code during this test]
  rider.Rider.move()
  path_planner.PathPlanner.plan_route(start, target)
  path_planner.PathPlanner.is_vertical_special(start, target)
  globalvar._ensure()
  globalvar._init()
  globalvar.get_value(key, default)
  reads _global_dict = None
  reads GRID_COUNT = MAP_SIZE // GRID_SIZE
  reads GRID_SIZE = 100
  reads MAP_SIZE = 800
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b37 "Special case handling:"
      <- Rider.move  0.89; special, case, path, plann, handl
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- Rider.move  0.77; arriv, transition, deliver, pick, state, restaurant
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.76; pick, assign, idle, state, order, rider
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider.move  0.74; complet, transition, deliver, pick, state, order
  §2.2 b15 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed` (fixed at 20 units/tick)."
      <- Rider  0.61; identifier, position, unique, attribut, tick, speed
  §2.2 b19 "Rider movement algorithm implementation:"
      <- PathPlanner.plan_route  0.60; movement, rider
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner.is_vertical_special  0.59; directly, below, above, target, special
[Possible conflict] b17 ['1', '2'] vs b16 ['0', '1'] (shared: logic, pick, state, transition)
[Possible conflict] b17 ['1', '2'] vs b13 ['20'] (shared: coordinat)
[Possible conflict] b16 ['0', '1'] vs b18 ['1', '2'] (shared: logic, order, pick, state, transition)

[Failing test] 8.1  test_order_completion.py::test_order_completion
  message: assert not [Order(id=1, res=(150, 150), cus=(250, 250), status=completed, rider=1)]
[Executed code during this test]
  rider.Rider.move()
  path_planner.PathPlanner.plan_route(start, target)
  path_planner.PathPlanner.is_vertical_special(start, target)
  globalvar._ensure()
  globalvar._init()
  globalvar.get_value(key, default)
  reads _global_dict = None
  reads GRID_COUNT = MAP_SIZE // GRID_SIZE
  reads GRID_SIZE = 100
  reads MAP_SIZE = 800
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b37 "Special case handling:"
      <- Rider.move  0.89; special, case, path, plann, handl
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- Rider.move  0.77; arriv, transition, deliver, pick, state, restaurant
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.76; pick, assign, idle, state, order, rider
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider.move  0.74; complet, transition, deliver, pick, state, order
  §2.2 b15 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed` (fixed at 20 units/tick)."
      <- Rider  0.61; identifier, position, unique, attribut, tick, speed
  §2.2 b19 "Rider movement algorithm implementation:"
      <- PathPlanner.plan_route  0.60; movement, rider
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner.is_vertical_special  0.59; directly, below, above, target, special
[Possible conflict] b17 ['1', '2'] vs b16 ['0', '1'] (shared: logic, pick, state, transition)
[Possible conflict] b17 ['1', '2'] vs b13 ['20'] (shared: coordinat)
[Possible conflict] b16 ['0', '1'] vs b18 ['1', '2'] (shared: logic, order, pick, state, transition)

[Across 5 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.4 b37 0.59, §2.2 b18 0.59, §2.2 b16 0.58, §2.2 b15 0.54, §2.2 b17 0.53, §2.3 b30 0.52, §2.2 b14 0.51, §2.2 b21 0.50
