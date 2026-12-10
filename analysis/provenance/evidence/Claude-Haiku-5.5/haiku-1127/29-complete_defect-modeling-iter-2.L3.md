[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (50 == 435)
[Executed code during this test]
  globalvar._init()
  globalvar.get_value(key)
  globalvar.set_value(key, value)
  location.cell_center(index)
  order.OrderManager.__init__()
  path_planner.default_planner()
  reads _global_dict: Dict[str, Any] = {}
  reads _DEFAULT_PLANNER: Optional[PathPlanner] = None
  reads IDLE = 0
  reads Point = Tuple[int, int]
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.77; pick, assign, idle, state, order, rider
  §2.3 b24 "Order completion handling:"
      <- OrderManager  0.70; completion, order
  §2.2 b11 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.69; identifier, position, unique, speed, attribut, current
  §2.2 b12 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.62; pick, deliver, assign, idle, special, case
  §2.2 b15 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.61; delivery, deliver, idle, state, order, rider
  §2.2 b16 "Rider movement algorithm implementation:"
      <- Rider  0.60; movement, rider
  §2.1 b4 "System Running State: True (to control the main execution loop)"
      <- _init  0.59; runn, control, main, loop, state
  §2.3 b25 "Record order completion time and delivery efficiency data."
      <- Rider  0.55; record, delivery, time, order
[Possible conflict] b14 ['0', '1'] vs b12 ['0', '1', '2'] (shared: assign, idle, order, pick, state)
[Possible conflict] b14 ['0', '1'] vs b15 ['0', '2'] (shared: idle, logic, order, state, transition)
[Possible conflict] b12 ['0', '1', '2'] vs b15 ['0', '2'] (shared: deliver, idle, order, state)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 25 == 10
[Executed code during this test]
  globalvar._init()
  globalvar.get_value(key)
  globalvar.set_value(key, value)
  location.cell_center(index)
  order.OrderManager.__init__()
  path_planner.default_planner()
  reads _global_dict: Dict[str, Any] = {}
  reads _DEFAULT_PLANNER: Optional[PathPlanner] = None
  reads IDLE = 0
  reads Point = Tuple[int, int]
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.77; pick, assign, idle, state, order, rider
  §2.3 b24 "Order completion handling:"
      <- OrderManager  0.70; completion, order
  §2.2 b11 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.69; identifier, position, unique, speed, attribut, current
  §2.2 b12 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.62; pick, deliver, assign, idle, special, case
  §2.2 b15 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.61; delivery, deliver, idle, state, order, rider
  §2.2 b16 "Rider movement algorithm implementation:"
      <- Rider  0.60; movement, rider
  §2.1 b4 "System Running State: True (to control the main execution loop)"
      <- _init  0.59; runn, control, main, loop, state
  §2.3 b25 "Record order completion time and delivery efficiency data."
      <- Rider  0.55; record, delivery, time, order
[Possible conflict] b14 ['0', '1'] vs b12 ['0', '1', '2'] (shared: assign, idle, order, pick, state)
[Possible conflict] b14 ['0', '1'] vs b15 ['0', '2'] (shared: idle, logic, order, state, transition)
[Possible conflict] b12 ['0', '1', '2'] vs b15 ['0', '2'] (shared: deliver, idle, order, state)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 0 == 20
[Executed code during this test]
  order_model.Order.__init__(res_pos, cus_pos, start_time)
  rider.Rider.move()
  globalvar._init()
  globalvar.get_value(key)
  location.Location.center()
  location.Location.from_node(col, row)
  reads _global_dict: Dict[str, Any] = {}
  reads STATUS_PENDING = "pending"
  reads STATUS_PICKING_UP = "picking_up"
  reads _ORDER_IDS = itertools.count(1)
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.77; pick, assign, idle, state, order, rider
  §2.6 b44 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order  0.71; taken, distance, start, assign, time, location
  §2.3 b24 "Order completion handling:"
      <- Order.__init__  0.70; completion, order
  §2.2 b11 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.69; identifier, position, unique, speed, attribut, current
  §2.4 b30 "Special case handling:"
      <- Rider.move  0.67; case, special, handl
  §2.2 b13 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
  §2.2 b15 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Order  0.63; complet, delivery, deliver, order, rider
  §2.2 b12 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.62; pick, deliver, assign, idle, special, case
[Possible conflict] b14 ['0', '1'] vs b15 ['0', '2'] (shared: idle, logic, order, state, transition)
[Possible conflict] b14 ['0', '1'] vs b12 ['0', '1', '2'] (shared: assign, idle, order, pick, state)
[Possible conflict] b15 ['0', '2'] vs b12 ['0', '1', '2'] (shared: deliver, idle, order, state)

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.2 b14 0.50, §2.4 b31 0.45, §2.4 b30 0.45, §2.2 b11 0.44, §2.2 b12 0.43, §2.2 b15 0.43, §2.4 b27 0.43, §2.2 b16 0.43
