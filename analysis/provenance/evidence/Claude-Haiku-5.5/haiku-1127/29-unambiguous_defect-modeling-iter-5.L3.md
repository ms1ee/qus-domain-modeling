[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (700 == 435)
[Executed code during this test]
  rider.Rider.__init__(rider_id, speed)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  order.OrderManager.__init__()
  path_planner.Grid.__init__(width, height, cell_size)
  reads _global_dict = {}
  reads CELL_SIZE = 100
  reads GRID_SIZE = 8
  reads DEFAULT_SPEED = 60
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b16 "Idle (0) → Picking Up (1): At an appropriate time after an order is assigned."
      <- Rider  0.73; transition, pick, assign, idle, time, state
  §2.5 b42 "Display of the current system fund balance."
      <- SystemManager  0.71; balance, current, fund
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.71; delivery, transition, deliver, idle, state, order
  §2.2 b15 "Rider state transition logic:"
      <- Rider  0.64; transition, state, rider
  §2.1 b10 "Recruitment Cost: a fixed cost per rider (deducted from system funds)."
      <- SystemManager  0.62; deduct, cost, fund, recruitment, rider, management
  §2.2 b14 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.61; pick, deliver, assign, idle, special, case
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider.__init__  0.61; movement, rider
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.57; identifier, unique, attribut, current, speed, rider
[Possible conflict] b16 ['0', '1'] vs b18 ['0', '2'] (shared: idle, logic, order, state, transition)
[Possible conflict] b16 ['0', '1'] vs b14 ['0', '1', '2'] (shared: assign, idle, order, pick, state)
[Possible conflict] b18 ['0', '2'] vs b14 ['0', '1', '2'] (shared: deliver, idle, order, state)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 60 == 10
[Executed code during this test]
  rider.Rider.__init__(rider_id, speed)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  order.OrderManager.__init__()
  path_planner.Grid.__init__(width, height, cell_size)
  reads _global_dict = {}
  reads CELL_SIZE = 100
  reads GRID_SIZE = 8
  reads DEFAULT_SPEED = 60
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b16 "Idle (0) → Picking Up (1): At an appropriate time after an order is assigned."
      <- Rider  0.73; transition, pick, assign, idle, time, state
  §2.5 b42 "Display of the current system fund balance."
      <- SystemManager  0.71; balance, current, fund
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.71; delivery, transition, deliver, idle, state, order
  §2.2 b15 "Rider state transition logic:"
      <- Rider  0.64; transition, state, rider
  §2.1 b10 "Recruitment Cost: a fixed cost per rider (deducted from system funds)."
      <- SystemManager  0.62; deduct, cost, fund, recruitment, rider, management
  §2.2 b14 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.61; pick, deliver, assign, idle, special, case
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider.__init__  0.61; movement, rider
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.57; identifier, unique, attribut, current, speed, rider
[Possible conflict] b16 ['0', '1'] vs b18 ['0', '2'] (shared: idle, logic, order, state, transition)
[Possible conflict] b16 ['0', '1'] vs b14 ['0', '1', '2'] (shared: assign, idle, order, pick, state)
[Possible conflict] b18 ['0', '2'] vs b14 ['0', '1', '2'] (shared: deliver, idle, order, state)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 100 == 0
[Executed code during this test]
  order_model.Order.__init__(res_pos, cus_pos, start_time)
  path_planner.PathPlanner.plan(start, end, speed)
  rider.Rider.__init__(rider_id, speed)
  globalvar._init()
  globalvar.get_value(key, default)
  order_model.Order.customer_pos()
  reads _global_dict = {}
  reads STATUS_CREATED = "created"
  reads _PLANNER = PathPlanner()
  reads _order_ids = itertools.count(1)
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b16 "Idle (0) → Picking Up (1): At an appropriate time after an order is assigned."
      <- Rider  0.73; transition, pick, assign, idle, time, state
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.71; delivery, transition, deliver, idle, state, order
  §2.3 b29 "Order completion handling:"
      <- Order.__init__  0.68; completion, order
  §2.6 b52 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order  0.65; taken, distance, start, assign, time, restaurant
  §2.2 b15 "Rider state transition logic:"
      <- Rider  0.64; transition, state, rider
  §2.4 b36 "Supports right-angle turns and straight-line movement."
      <- PathPlanner.plan  0.63; straight, turn, angle, right, path
  §2.2 b14 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.61; pick, deliver, assign, idle, special, case
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider.__init__  0.61; movement, rider
[Possible conflict] b16 ['0', '1'] vs b18 ['0', '2'] (shared: idle, logic, order, state, transition)
[Possible conflict] b16 ['0', '1'] vs b14 ['0', '1', '2'] (shared: assign, idle, order, pick, state)
[Possible conflict] b18 ['0', '2'] vs b14 ['0', '1', '2'] (shared: deliver, idle, order, state)

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.2 b18 0.44, §2.4 b37 0.43, §2.2 b13 0.43, §2.2 b19 0.43, §2.2 b14 0.42, §2.2 b16 0.42, §2.2 b17 0.39, §2.5 b42 0.39
