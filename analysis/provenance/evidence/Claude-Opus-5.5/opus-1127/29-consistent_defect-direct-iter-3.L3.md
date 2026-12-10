[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (400 == 435)
[Executed code during this test]
  rider.Rider.__init__(rider_id, x, y, speed)
  system.init_system()
  rider.Rider._record(event, order_id)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  reads _global_dict = {}
  reads DEFAULT_SPEED = 20
  reads DEFAULT_START = (400, 400)
  reads STATE_IDLE = 0
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b15 "Rider state transition logic:"
      <- Rider  0.64; transition, state, rider
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.62; case, special, path
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider  0.55; transition, delivery, deliver, state, order, rider
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.48; transition, assign, state, order, rider
  §2.5 b42 "Display of the current system fund balance."
      <- init_system  0.41; current, fund
  §2.3 b32 "Record order completion time and delivery efficiency data."
      <- Rider._record  0.40; record, time, order
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- STATE_NAMES  0.35; deliver, pick, state
  §2.1 b10 "Recruitment Cost: 500 per rider (deducted from system funds)."
      <- RECRUIT_COST  0.34; 500, cost
[Possible conflict] b18 ['1', '2'] vs b16 ['0', '1'] (shared: logic, order, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b17 ['1', '2'] (shared: logic, pick, state, transition)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 20 == 10
[Executed code during this test]
  rider.Rider.__init__(rider_id, x, y, speed)
  system.init_system()
  rider.Rider._record(event, order_id)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  reads _global_dict = {}
  reads DEFAULT_SPEED = 20
  reads DEFAULT_START = (400, 400)
  reads STATE_IDLE = 0
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b15 "Rider state transition logic:"
      <- Rider  0.64; transition, state, rider
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.62; case, special, path
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider  0.55; transition, delivery, deliver, state, order, rider
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.48; transition, assign, state, order, rider
  §2.5 b42 "Display of the current system fund balance."
      <- init_system  0.41; current, fund
  §2.3 b32 "Record order completion time and delivery efficiency data."
      <- Rider._record  0.40; record, time, order
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- STATE_NAMES  0.35; deliver, pick, state
  §2.1 b10 "Recruitment Cost: 500 per rider (deducted from system funds)."
      <- RECRUIT_COST  0.34; 500, cost
[Possible conflict] b18 ['1', '2'] vs b16 ['0', '1'] (shared: logic, order, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b17 ['1', '2'] (shared: logic, pick, state, transition)

[Failing test] 4.2  test_rider_state_transition.py::test_rider_state_transition
  message: assert not [Order(id=1, res=(150, 150), cus=(250, 250), status=completed, rider=1)]
[Executed code during this test]
  rider.Rider._plan(target)
  rider.Rider._handle_arrival()
  globalvar._init()
  globalvar.get_value(key, default)
  order_model.Order.__init__(res_pos, cus_pos)
  order_model.Order.__repr__()
  reads _global_dict = {}
  reads STATUS_PENDING = "pending"
  reads CELL_SIZE = 100
  reads MAP_SIZE = 800
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Order  0.76; complet, delivery, deliver, pick, order, rider
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner  0.69; directly, below, above, target, special, case
  §2.2 b15 "Rider state transition logic:"
      <- Rider  0.64; transition, state, rider
  §2.2 b21 "Support for horizontal and vertical movement, with handling for special location cases."
      <- PathPlanner  0.64; vertical, horizontal, special, case, rider
  §2.4 b37 "Special case handling:"
      <- Rider._plan  0.62; case, special, path
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- Rider._handle_arrival  0.56; arriv, deliver, pick, state
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider._handle_arrival  0.55; pick, idle, state, order
  §2.2 b14 "Status Management: `state` (1=idle, 2=picking up, 3=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider._handle_arrival  0.52; deliver, pick, special, case, idle, state
[Possible conflict] b18 ['1', '2'] vs b16 ['0', '1'] (shared: logic, order, pick, state, transition)
[Possible conflict] b18 ['1', '2'] vs b14 ['1', '2', '3'] (shared: deliver, order, pick, state)
[Possible conflict] b17 ['1', '2'] vs b16 ['0', '1'] (shared: logic, pick, state, transition)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 0 == 20
[Executed code during this test]
  rider.Rider._plan(target)
  path_planner.PathPlanner.plan_path(start, end)
  globalvar._init()
  globalvar.get_value(key, default)
  order_model.Order.__init__(res_pos, cus_pos)
  order_model._pos_tuple(pos)
  reads _global_dict = {}
  reads STATUS_PENDING = "pending"
  reads CELL_SIZE = 100
  reads DEFAULT_SPEED = 20
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Order  0.76; complet, delivery, deliver, pick, order, rider
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner  0.69; directly, below, above, target, special, case
  §2.2 b15 "Rider state transition logic:"
      <- Rider  0.64; transition, state, rider
  §2.2 b21 "Support for horizontal and vertical movement, with handling for special location cases."
      <- PathPlanner  0.64; vertical, horizontal, special, case, rider
  §2.4 b37 "Special case handling:"
      <- Rider._plan  0.62; case, special, path
  §2.5 b43 "Rider count and detailed information for each rider."
      <- Order  0.52; count, statu, rider
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Order  0.49; pick, assign, order, rider
  §2.4 b35 "Prioritizes paths along streets (where x or y coordinates align with grid lines)."
      <- PathPlanner.plan_path  0.46; align, along, street, path
[Possible conflict] b18 ['1', '2'] vs b16 ['0', '1'] (shared: logic, order, pick, state, transition)

[Failing test] 8.1  test_order_completion.py::test_order_completion
  message: assert not [Order(id=1, res=(150, 150), cus=(250, 250), status=completed, rider=1)]
[Executed code during this test]
  rider.Rider._plan(target)
  rider.Rider._handle_arrival()
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  order_model.Order.__init__(res_pos, cus_pos)
  reads _global_dict = {}
  reads STATUS_ASSIGNED = "assigned"
  reads STATUS_PENDING = "pending"
  reads CELL_SIZE = 100
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Order  0.76; complet, delivery, deliver, pick, order, rider
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner  0.69; directly, below, above, target, special, case
  §2.2 b15 "Rider state transition logic:"
      <- Rider  0.64; transition, state, rider
  §2.2 b21 "Support for horizontal and vertical movement, with handling for special location cases."
      <- PathPlanner  0.64; vertical, horizontal, special, case, rider
  §2.4 b37 "Special case handling:"
      <- Rider._plan  0.62; case, special, path
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- Rider._handle_arrival  0.56; arriv, deliver, pick, state
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider._handle_arrival  0.55; pick, idle, state, order
  §2.2 b14 "Status Management: `state` (1=idle, 2=picking up, 3=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider._handle_arrival  0.52; deliver, pick, special, case, idle, state
[Possible conflict] b18 ['1', '2'] vs b16 ['0', '1'] (shared: logic, order, pick, state, transition)
[Possible conflict] b18 ['1', '2'] vs b14 ['1', '2', '3'] (shared: deliver, order, pick, state)
[Possible conflict] b17 ['1', '2'] vs b16 ['0', '1'] (shared: logic, pick, state, transition)

[Across 5 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.4 b37 0.59, §2.2 b18 0.59, §2.2 b16 0.58, §2.2 b15 0.54, §2.2 b17 0.53, §2.3 b30 0.52, §2.2 b14 0.51, §2.2 b21 0.50
