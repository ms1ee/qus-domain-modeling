[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (400 == 435)
[Executed code during this test]
  rider.Rider.__init__(rider_id)
  system.init_system(config)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  rider.Rider.__repr__()
  reads _global_dict = None
  reads logger = logging.getLogger(__name__)
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b16 "Idle (0) → Picking Up (1): At an appropriate time after an order is assigned."
      <- Rider  0.66; pick, assign, idle, time, state, order
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.63; delivery, deliver, idle, state, order, rider
  §2.2 b14 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.61; pick, deliver, assign, idle, special, case
  §2.5 b42 "Display of the current system fund balance."
      <- SystemManager  0.57; current, fund, display
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.53; unique, attribut, current, speed, coordinat, rider
  §2.6 b51 "`status`: Provides a snapshot of the simulation's current state, including system funds and the status (idle, picking up, delivering) and order list for all riders."
      <- Rider  0.51; current, pick, deliver, idle, state, statu
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.51; case, special
  §2.1 b2 "System Funds: a sufficient initial amount (to support rider recruitment and operational costs)"
      <- init_system  0.43; cost, initial, fund, recruitment, parameter, rider
[Possible conflict] b16 ['0', '1'] vs b18 ['0', '2'] (shared: idle, logic, order, state, transition)
[Possible conflict] b16 ['0', '1'] vs b14 ['0', '1', '2'] (shared: assign, idle, order, pick, state)
[Possible conflict] b18 ['0', '2'] vs b14 ['0', '1', '2'] (shared: deliver, idle, order, state)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 50 == 10
[Executed code during this test]
  rider.Rider.__init__(rider_id)
  system.init_system(config)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  rider.Rider.__repr__()
  reads _global_dict = None
  reads logger = logging.getLogger(__name__)
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b16 "Idle (0) → Picking Up (1): At an appropriate time after an order is assigned."
      <- Rider  0.66; pick, assign, idle, time, state, order
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.63; delivery, deliver, idle, state, order, rider
  §2.2 b14 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.61; pick, deliver, assign, idle, special, case
  §2.5 b42 "Display of the current system fund balance."
      <- SystemManager  0.57; current, fund, display
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.53; unique, attribut, current, speed, coordinat, rider
  §2.6 b51 "`status`: Provides a snapshot of the simulation's current state, including system funds and the status (idle, picking up, delivering) and order list for all riders."
      <- Rider  0.51; current, pick, deliver, idle, state, statu
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.51; case, special
  §2.1 b2 "System Funds: a sufficient initial amount (to support rider recruitment and operational costs)"
      <- init_system  0.43; cost, initial, fund, recruitment, parameter, rider
[Possible conflict] b16 ['0', '1'] vs b18 ['0', '2'] (shared: idle, logic, order, state, transition)
[Possible conflict] b16 ['0', '1'] vs b14 ['0', '1', '2'] (shared: assign, idle, order, pick, state)
[Possible conflict] b18 ['0', '2'] vs b14 ['0', '1', '2'] (shared: deliver, idle, order, state)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 100 == 20
[Executed code during this test]
  rider.Rider.move()
  path_planner.PathPlanner.is_special_case(start, target)
  order_model.Order.__init__(res_pos, cus_pos)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  reads _global_dict = None
  reads CELL_SIZE = 100
  reads MAP_SIZE = 800
  reads STATUS_PENDING = "pending"
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b29 "Order completion handling:"
      <- Order  0.94; completion, handl, order
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider.move  0.73; complet, transition, deliver, idle, state, order
  §2.4 b37 "Special case handling:"
      <- Rider.move  0.67; case, special, handl
  §2.2 b16 "Idle (0) → Picking Up (1): At an appropriate time after an order is assigned."
      <- Rider  0.66; pick, assign, idle, time, state, order
  §2.2 b15 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner.is_special_case  0.63; directly, below, above, target, special, case
  §2.6 b52 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order.__init__  0.63; taken, distance, start, assign, time, restaurant
  §2.2 b14 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.61; pick, deliver, assign, idle, special, case
[Possible conflict] b18 ['0', '2'] vs b16 ['0', '1'] (shared: idle, logic, order, state, transition)
[Possible conflict] b18 ['0', '2'] vs b14 ['0', '1', '2'] (shared: deliver, idle, order, state)
[Possible conflict] b16 ['0', '1'] vs b14 ['0', '1', '2'] (shared: assign, idle, order, pick, state)

[Across 5 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.2 b18 0.44, §2.4 b37 0.44, §2.2 b16 0.41, §2.2 b17 0.39, §2.2 b14 0.39, §2.2 b15 0.37, §2.3 b32 0.37, §2.6 b51 0.37
