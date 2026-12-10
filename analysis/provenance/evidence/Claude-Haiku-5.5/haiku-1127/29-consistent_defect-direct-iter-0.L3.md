[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (400 == 435)
[Executed code during this test]
  rider.Rider.__init__(rider_id, x, y, speed)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  rider.Rider._record(event, order_id)
  rider.Rider._tick()
  reads DEFAULT_CONFIG = { "initial_funds": 1000, # starting system funds "recruit_min_funds": 300, # funds required before recruiting "recruit_cost": 500, # cost deducted per recruited rider "rider_speed": 20, # units per tick for newly created...
  reads _store = {}
  reads DEFAULT_SPEED = 20
  reads IDLE = 0
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider  0.82; complet, delivery, deliver, pick, state, order
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.76; pick, assign, idle, state, order, rider
  §2.2 b14 "Status Management: `state` (1=idle, 2=picking up, 3=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.72; flag, deliver, pick, special, case, assign
  §2.1 b10 "Recruitment Cost: 500 per rider (deducted from system funds)."
      <- DEFAULT_CONFIG  0.67; 500, deduct, cost, fund, rider
  §2.3 b30 "Keep completed orders in the rider's order list as delivery history."
      <- Rider  0.64; history, complet, delivery, order, rider
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider.__init__  0.60; movement, rider
  §2.5 b44 "Display of each rider's location, status, and number of assigned orders."
      <- Rider  0.56; assign, location, statu, order, rider
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed` (fixed at 20 units/tick)."
      <- Rider  0.52; identifier, unique, attribut, tick, speed, current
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
  rider.Rider._record(event, order_id)
  rider.Rider._tick()
  reads DEFAULT_CONFIG = { "initial_funds": 1000, # starting system funds "recruit_min_funds": 300, # funds required before recruiting "recruit_cost": 500, # cost deducted per recruited rider "rider_speed": 20, # units per tick for newly created...
  reads _store = {}
  reads DEFAULT_SPEED = 20
  reads IDLE = 0
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider  0.82; complet, delivery, deliver, pick, state, order
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.76; pick, assign, idle, state, order, rider
  §2.2 b14 "Status Management: `state` (1=idle, 2=picking up, 3=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.72; flag, deliver, pick, special, case, assign
  §2.1 b10 "Recruitment Cost: 500 per rider (deducted from system funds)."
      <- DEFAULT_CONFIG  0.67; 500, deduct, cost, fund, rider
  §2.3 b30 "Keep completed orders in the rider's order list as delivery history."
      <- Rider  0.64; history, complet, delivery, order, rider
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider.__init__  0.60; movement, rider
  §2.5 b44 "Display of each rider's location, status, and number of assigned orders."
      <- Rider  0.56; assign, location, statu, order, rider
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed` (fixed at 20 units/tick)."
      <- Rider  0.52; identifier, unique, attribut, tick, speed, current
[Possible conflict] b18 ['1', '2'] vs b16 ['0', '1'] (shared: logic, order, pick, state, transition)
[Possible conflict] b18 ['1', '2'] vs b14 ['1', '2', '3'] (shared: deliver, order, pick, state)
[Possible conflict] b16 ['0', '1'] vs b14 ['1', '2', '3'] (shared: assign, idle, order, pick, state)

[Failing test] 4.2  test_rider_state_transition.py::test_rider_state_transition
  message: assert 0 == 1
[Executed code during this test]
  rider.Rider.move()
  order_model.Order.__init__(res_pos, cus_pos)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  order_model._next_order_id()
  reads DEFAULT_CONFIG = { "initial_funds": 1000, # starting system funds "recruit_min_funds": 300, # funds required before recruiting "recruit_cost": 500, # cost deducted per recruited rider "rider_speed": 20, # units per tick for newly created...
  reads _store = {}
  reads STATUS_PENDING = "pending"
  reads CELL_SIZE = 100
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider.move  0.87; transition, pick, assign, idle, state, order
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider  0.82; complet, delivery, deliver, pick, state, order
  §2.3 b32 "Record order completion time and delivery efficiency data."
      <- Order  0.74; efficiency, completion, delivery, time, order
  §2.2 b14 "Status Management: `state` (1=idle, 2=picking up, 3=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.72; flag, deliver, pick, special, case, assign
  §2.3 b29 "Order completion handling:"
      <- Order.__init__  0.68; completion, order
  §2.1 b10 "Recruitment Cost: 500 per rider (deducted from system funds)."
      <- DEFAULT_CONFIG  0.67; 500, deduct, cost, fund, rider
  §2.2 b15 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
  §2.3 b30 "Keep completed orders in the rider's order list as delivery history."
      <- Rider  0.64; history, complet, delivery, order, rider
[Possible conflict] b16 ['0', '1'] vs b18 ['1', '2'] (shared: logic, order, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b14 ['1', '2', '3'] (shared: assign, idle, order, pick, state)
[Possible conflict] b18 ['1', '2'] vs b14 ['1', '2', '3'] (shared: deliver, order, pick, state)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 0 == 20
[Executed code during this test]
  rider.Rider.move()
  order_model.Order.__init__(res_pos, cus_pos)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  order_model._next_order_id()
  reads DEFAULT_CONFIG = { "initial_funds": 1000, # starting system funds "recruit_min_funds": 300, # funds required before recruiting "recruit_cost": 500, # cost deducted per recruited rider "rider_speed": 20, # units per tick for newly created...
  reads _store = {}
  reads STATUS_PENDING = "pending"
  reads CELL_SIZE = 100
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider.move  0.87; transition, pick, assign, idle, state, order
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider  0.82; complet, delivery, deliver, pick, state, order
  §2.3 b32 "Record order completion time and delivery efficiency data."
      <- Order  0.74; efficiency, completion, delivery, time, order
  §2.2 b14 "Status Management: `state` (1=idle, 2=picking up, 3=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.72; flag, deliver, pick, special, case, assign
  §2.3 b29 "Order completion handling:"
      <- Order.__init__  0.68; completion, order
  §2.1 b10 "Recruitment Cost: 500 per rider (deducted from system funds)."
      <- DEFAULT_CONFIG  0.67; 500, deduct, cost, fund, rider
  §2.2 b15 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
  §2.3 b30 "Keep completed orders in the rider's order list as delivery history."
      <- Rider  0.64; history, complet, delivery, order, rider
[Possible conflict] b16 ['0', '1'] vs b18 ['1', '2'] (shared: logic, order, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b14 ['1', '2', '3'] (shared: assign, idle, order, pick, state)
[Possible conflict] b18 ['1', '2'] vs b14 ['1', '2', '3'] (shared: deliver, order, pick, state)

[Failing test] 6.3a  test_rider_history.py::test_rider_history
  message: AssertionError: assert 1 >= 4
[Executed code during this test]
  rider.Rider.move()
  order_model.Order.__init__(res_pos, cus_pos)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  order_model._next_order_id()
  reads DEFAULT_CONFIG = { "initial_funds": 1000, # starting system funds "recruit_min_funds": 300, # funds required before recruiting "recruit_cost": 500, # cost deducted per recruited rider "rider_speed": 20, # units per tick for newly created...
  reads _store = {}
  reads STATUS_PENDING = "pending"
  reads CELL_SIZE = 100
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider.move  0.87; transition, pick, assign, idle, state, order
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider  0.82; complet, delivery, deliver, pick, state, order
  §2.3 b32 "Record order completion time and delivery efficiency data."
      <- Order  0.74; efficiency, completion, delivery, time, order
  §2.2 b14 "Status Management: `state` (1=idle, 2=picking up, 3=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.72; flag, deliver, pick, special, case, assign
  §2.3 b29 "Order completion handling:"
      <- Order.__init__  0.68; completion, order
  §2.1 b10 "Recruitment Cost: 500 per rider (deducted from system funds)."
      <- DEFAULT_CONFIG  0.67; 500, deduct, cost, fund, rider
  §2.2 b15 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
  §2.3 b30 "Keep completed orders in the rider's order list as delivery history."
      <- Rider  0.64; history, complet, delivery, order, rider
[Possible conflict] b16 ['0', '1'] vs b18 ['1', '2'] (shared: logic, order, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b14 ['1', '2', '3'] (shared: assign, idle, order, pick, state)
[Possible conflict] b18 ['1', '2'] vs b14 ['1', '2', '3'] (shared: deliver, order, pick, state)

[Failing test] 6.3b  test_rider_history.py::test_rider_history
  message: AssertionError: assert 1 >= 4
[Executed code during this test]
  rider.Rider.move()
  order_model.Order.__init__(res_pos, cus_pos)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  order_model._next_order_id()
  reads DEFAULT_CONFIG = { "initial_funds": 1000, # starting system funds "recruit_min_funds": 300, # funds required before recruiting "recruit_cost": 500, # cost deducted per recruited rider "rider_speed": 20, # units per tick for newly created...
  reads _store = {}
  reads STATUS_PENDING = "pending"
  reads CELL_SIZE = 100
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider.move  0.87; transition, pick, assign, idle, state, order
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider  0.82; complet, delivery, deliver, pick, state, order
  §2.3 b32 "Record order completion time and delivery efficiency data."
      <- Order  0.74; efficiency, completion, delivery, time, order
  §2.2 b14 "Status Management: `state` (1=idle, 2=picking up, 3=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.72; flag, deliver, pick, special, case, assign
  §2.3 b29 "Order completion handling:"
      <- Order.__init__  0.68; completion, order
  §2.1 b10 "Recruitment Cost: 500 per rider (deducted from system funds)."
      <- DEFAULT_CONFIG  0.67; 500, deduct, cost, fund, rider
  §2.2 b15 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
  §2.3 b30 "Keep completed orders in the rider's order list as delivery history."
      <- Rider  0.64; history, complet, delivery, order, rider
[Possible conflict] b16 ['0', '1'] vs b18 ['1', '2'] (shared: logic, order, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b14 ['1', '2', '3'] (shared: assign, idle, order, pick, state)
[Possible conflict] b18 ['1', '2'] vs b14 ['1', '2', '3'] (shared: deliver, order, pick, state)

[Failing test] 8.1  test_order_completion.py::test_order_completion
  message: assert not [<order_model.Order object at 0x7d8cc7d8dbd0>]
[Executed code during this test]
  order_model.Order.complete(tick)
  rider.Rider.move()
  rider.Rider._on_arrival(order, tick)
  path_planner.PathPlanner.next_axis(x, y, tx, ty)
  globalvar._init()
  globalvar.get_value(key, default)
  reads DEFAULT_CONFIG = { "initial_funds": 1000, # starting system funds "recruit_min_funds": 300, # funds required before recruiting "recruit_cost": 500, # cost deducted per recruited rider "rider_speed": 20, # units per tick for newly created...
  reads _store = {}
  reads STATUS_ASSIGNED = "assigned"
  reads STATUS_COMPLETED = "completed"
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b32 "Record order completion time and delivery efficiency data."
      <- Order.complete  0.94; efficiency, record, completion, delivery, time, order
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider.move  0.87; transition, pick, assign, idle, state, order
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider  0.82; complet, delivery, deliver, pick, state, order
  §2.2 b14 "Status Management: `state` (1=idle, 2=picking up, 3=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.72; flag, deliver, pick, special, case, assign
  §2.3 b29 "Order completion handling:"
      <- Order.complete  0.68; completion, order
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- Rider._on_arrival  0.67; arriv, deliver, pick, state, restaurant
  §2.1 b10 "Recruitment Cost: 500 per rider (deducted from system funds)."
      <- DEFAULT_CONFIG  0.67; 500, deduct, cost, fund, rider
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner.next_axis  0.66; directly, below, above, target, special, case
[Possible conflict] b16 ['0', '1'] vs b18 ['1', '2'] (shared: logic, order, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b14 ['1', '2', '3'] (shared: assign, idle, order, pick, state)
[Possible conflict] b16 ['0', '1'] vs b17 ['1', '2'] (shared: logic, pick, state, transition)

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.2 b16 0.73, §2.2 b18 0.73, §2.2 b14 0.66, §2.4 b37 0.66, §2.4 b38 0.66, §2.2 b17 0.64, §2.2 b19 0.64, §2.2 b13 0.63
