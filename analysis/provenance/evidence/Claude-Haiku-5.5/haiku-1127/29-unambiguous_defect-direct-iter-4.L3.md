[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (100 == 435)
[Executed code during this test]
  system.SystemManager.funds()
  rider.Rider.__init__(rider_id)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  path_planner.all_intersections()
  reads INITIAL_FUNDS = 5000
  reads _global_dict = {}
  reads logger = logging.getLogger(__name__)
  reads CELL_SIZE = 100
[PRD items linked to the executed code]  (strength; shared terms)
  §2.5 b42 "Display of the current system fund balance."
      <- SystemManager.funds  0.71; balance, current, fund
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.68; identifier, position, unique, attribut, current, speed
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.63; delivery, deliver, idle, state, order, rider
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider  0.61; movement, rider
  §2.2 b14 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.56; pick, deliver, assign, idle, special, case
  §2.2 b16 "Idle (0) → Picking Up (1): At an appropriate time after an order is assigned."
      <- Rider  0.54; pick, assign, idle, state, order, rider
  §2.5 b44 "Display of each rider's location, status, and number of assigned orders."
      <- Rider  0.54; number, assign, order, rider
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.51; case, special
[Possible conflict] b18 ['0', '2'] vs b14 ['0', '1', '2'] (shared: deliver, idle, order, state)
[Possible conflict] b18 ['0', '2'] vs b16 ['0', '1'] (shared: idle, logic, order, state, transition)
[Possible conflict] b14 ['0', '1', '2'] vs b16 ['0', '1'] (shared: assign, idle, order, pick, state)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 60 == 10
[Executed code during this test]
  system.SystemManager.funds()
  rider.Rider.__init__(rider_id)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  path_planner.all_intersections()
  reads INITIAL_FUNDS = 5000
  reads _global_dict = {}
  reads logger = logging.getLogger(__name__)
  reads CELL_SIZE = 100
[PRD items linked to the executed code]  (strength; shared terms)
  §2.5 b42 "Display of the current system fund balance."
      <- SystemManager.funds  0.71; balance, current, fund
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.68; identifier, position, unique, attribut, current, speed
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.63; delivery, deliver, idle, state, order, rider
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider  0.61; movement, rider
  §2.2 b14 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.56; pick, deliver, assign, idle, special, case
  §2.2 b16 "Idle (0) → Picking Up (1): At an appropriate time after an order is assigned."
      <- Rider  0.54; pick, assign, idle, state, order, rider
  §2.5 b44 "Display of each rider's location, status, and number of assigned orders."
      <- Rider  0.54; number, assign, order, rider
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.51; case, special
[Possible conflict] b18 ['0', '2'] vs b14 ['0', '1', '2'] (shared: deliver, idle, order, state)
[Possible conflict] b18 ['0', '2'] vs b16 ['0', '1'] (shared: idle, logic, order, state, transition)
[Possible conflict] b14 ['0', '1', '2'] vs b16 ['0', '1'] (shared: assign, idle, order, pick, state)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 100 == 0
[Executed code during this test]
  rider.Rider.move()
  globalvar._init()
  globalvar.get_value(key, default)
  order_model.Order.__init__(res_pos, cus_pos)
  order_model._current_tick()
  path_planner.PathPlanner._bfs(source, target)
  reads INITIAL_FUNDS = 5000
  reads _global_dict = {}
  reads logger = logging.getLogger(__name__)
  reads _ORDER_IDS = itertools.count(1)
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b16 "Idle (0) → Picking Up (1): At an appropriate time after an order is assigned."
      <- Rider.move  0.73; transition, pick, assign, idle, time, state
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.68; identifier, position, unique, attribut, current, speed
  §2.2 b17 "Picking Up (1) → Delivering (2): When near the restaurant."
      <- Rider.move  0.65; transition, pick, deliver, restaurant, state, rider
  §2.2 b15 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.63; delivery, deliver, idle, state, order, rider
  §2.2 b14 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider.move  0.61; pick, deliver, assign, idle, special, case
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider  0.61; movement, rider
  §2.6 b52 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order  0.58; distance, start, assign, time, restaurant, customer
[Possible conflict] b16 ['0', '1'] vs b17 ['1', '2'] (shared: logic, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b18 ['0', '2'] (shared: idle, logic, order, state, transition)
[Possible conflict] b16 ['0', '1'] vs b14 ['0', '1', '2'] (shared: assign, idle, order, pick, state)

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.4 b38 0.52, §2.2 b13 0.51, §2.2 b18 0.51, §2.4 b37 0.50, §2.2 b19 0.50, §2.2 b16 0.49, §2.2 b14 0.48, §2.2 b20 0.45
