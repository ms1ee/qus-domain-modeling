[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (400 == 435)
[Executed code during this test]
  rider.Rider.__init__(rider_id, speed, position)
  config.default_config()
  config.load_config(path)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  reads DEFAULT_CONFIG = { "initial_funds": 300, "recruit_threshold": 300, "hire_cost": 300, "max_riders": 20, "rider_speed": DEFAULT_RIDER_SPEED, "hub_position": list(HUB_POSITION), "delivery_fee": 100, "fuel_cost_per_100_units": 5, "state_file...
  reads LOGGER = logging.getLogger("dispatch")
  reads _global_dict: dict = {}
  reads STATE_IDLE = 0
[PRD items linked to the executed code]  (strength; shared terms)
  §2.5 b35 "Display of the current system fund balance."
      <- SystemManager  0.86; balance, current, fund, display
  §2.4 b31 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.78; directly, below, above, target, movement, special
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.77; pick, assign, idle, state, order, rider
  §2.4 b27 "Based on an 8x8 grid system with 100x100 unit cells."
      <- PathPlanner  0.75; 100, cell, unit, path, grid
  §2.4 b30 "Special case handling:"
      <- Rider  0.61; case, special, path
  §2.2 b15 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.61; delivery, deliver, idle, state, order, rider
  §2.2 b16 "Rider movement algorithm implementation:"
      <- Rider.__init__  0.60; movement, rider
  §2.2 b12 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.57; pick, deliver, assign, idle, special, case
[Possible conflict] b14 ['0', '1'] vs b15 ['0', '2'] (shared: idle, logic, order, state, transition)
[Possible conflict] b14 ['0', '1'] vs b12 ['0', '1', '2'] (shared: assign, idle, order, pick, state)
[Possible conflict] b15 ['0', '2'] vs b12 ['0', '1', '2'] (shared: deliver, idle, order, state)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 100 == 10
[Executed code during this test]
  rider.Rider.__init__(rider_id, speed, position)
  config.default_config()
  config.load_config(path)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  reads DEFAULT_CONFIG = { "initial_funds": 300, "recruit_threshold": 300, "hire_cost": 300, "max_riders": 20, "rider_speed": DEFAULT_RIDER_SPEED, "hub_position": list(HUB_POSITION), "delivery_fee": 100, "fuel_cost_per_100_units": 5, "state_file...
  reads LOGGER = logging.getLogger("dispatch")
  reads _global_dict: dict = {}
  reads STATE_IDLE = 0
[PRD items linked to the executed code]  (strength; shared terms)
  §2.5 b35 "Display of the current system fund balance."
      <- SystemManager  0.86; balance, current, fund, display
  §2.4 b31 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.78; directly, below, above, target, movement, special
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.77; pick, assign, idle, state, order, rider
  §2.4 b27 "Based on an 8x8 grid system with 100x100 unit cells."
      <- PathPlanner  0.75; 100, cell, unit, path, grid
  §2.4 b30 "Special case handling:"
      <- Rider  0.61; case, special, path
  §2.2 b15 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.61; delivery, deliver, idle, state, order, rider
  §2.2 b16 "Rider movement algorithm implementation:"
      <- Rider.__init__  0.60; movement, rider
  §2.2 b12 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.57; pick, deliver, assign, idle, special, case
[Possible conflict] b14 ['0', '1'] vs b15 ['0', '2'] (shared: idle, logic, order, state, transition)
[Possible conflict] b14 ['0', '1'] vs b12 ['0', '1', '2'] (shared: assign, idle, order, pick, state)
[Possible conflict] b15 ['0', '2'] vs b12 ['0', '1', '2'] (shared: deliver, idle, order, state)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 50 == 20
[Executed code during this test]
  rider.Rider.move()
  order_model.Order.__init__(res_pos, cus_pos)
  globalvar._init()
  globalvar.get_value(key, default)
  order_model.Order.mark_picking_up()
  order_model.grid_cell_of(point)
  reads _global_dict: dict = {}
  reads _ORDER_ID_COUNTER = itertools.count(1)
  reads LOGGER = logging.getLogger("dispatch.rider")
  reads STATE_DELIVERING = 2
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider.move  0.87; transition, pick, assign, idle, state, order
  §2.4 b31 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.78; directly, below, above, target, movement, special
  §2.4 b27 "Based on an 8x8 grid system with 100x100 unit cells."
      <- PathPlanner  0.75; 100, cell, unit, path, grid
  §2.3 b24 "Order completion handling:"
      <- Order.__init__  0.70; completion, order
  §2.2 b15 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider.move  0.69; transition, delivery, deliver, idle, state, order
  §2.4 b30 "Special case handling:"
      <- Rider.move  0.67; case, special, handl
  §2.6 b44 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order  0.65; taken, distance, start, assign, time, restaurant
  §2.2 b13 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
[Possible conflict] b14 ['0', '1'] vs b15 ['0', '2'] (shared: idle, logic, order, state, transition)

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.2 b14 0.50, §2.4 b31 0.45, §2.4 b30 0.45, §2.2 b11 0.44, §2.2 b12 0.43, §2.2 b15 0.43, §2.4 b27 0.43, §2.2 b16 0.43
