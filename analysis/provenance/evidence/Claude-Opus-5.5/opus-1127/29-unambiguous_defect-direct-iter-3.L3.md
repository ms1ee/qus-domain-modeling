[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (400 == 435)
[Executed code during this test]
  rider.Rider.__init__(rider_id, x, y, speed)
  config.get_config_value(key)
  config.load_config(path)
  globalvar._ensure()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  reads DEFAULT_CONFIG = { "initial_funds": 10000, "rider_cost": 1000, "rider_speed": 50, "rider_start_x": 400, "rider_start_y": 400, "max_riders": 20, "map_size": 800, "cell_size": 100, }
  reads DEFAULT_CONFIG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dispatch_config.json")
  reads logger = logging.getLogger("dispatch.config")
  reads _global_dict = None
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.82; complet, delivery, deliver, idle, state, order
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.62; case, special, path
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider  0.61; movement, rider
  §2.6 b51 "`status`: Provides a snapshot of the simulation's current state, including system funds and the status (idle, picking up, delivering) and order list for all riders."
      <- Rider  0.58; simul, current, pick, deliver, idle, state
  §2.2 b14 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.56; pick, deliver, assign, idle, special, case
  §2.2 b16 "Idle (0) → Picking Up (1): At an appropriate time after an order is assigned."
      <- Rider  0.54; pick, assign, idle, state, order, rider
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.53; unique, attribut, current, speed, coordinat, rider
  §2.2 b17 "Picking Up (1) → Delivering (2): When near the restaurant."
      <- Rider  0.43; deliver, pick, state, rider
[Possible conflict] b18 ['0', '2'] vs b14 ['0', '1', '2'] (shared: deliver, idle, order, state)
[Possible conflict] b18 ['0', '2'] vs b16 ['0', '1'] (shared: idle, logic, order, state, transition)
[Possible conflict] b18 ['0', '2'] vs b17 ['1', '2'] (shared: deliver, logic, state, transition)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 50 == 10
[Executed code during this test]
  rider.Rider.__init__(rider_id, x, y, speed)
  config.get_config_value(key)
  config.load_config(path)
  globalvar._ensure()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  reads DEFAULT_CONFIG = { "initial_funds": 10000, "rider_cost": 1000, "rider_speed": 50, "rider_start_x": 400, "rider_start_y": 400, "max_riders": 20, "map_size": 800, "cell_size": 100, }
  reads DEFAULT_CONFIG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dispatch_config.json")
  reads logger = logging.getLogger("dispatch.config")
  reads _global_dict = None
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.82; complet, delivery, deliver, idle, state, order
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.62; case, special, path
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider  0.61; movement, rider
  §2.6 b51 "`status`: Provides a snapshot of the simulation's current state, including system funds and the status (idle, picking up, delivering) and order list for all riders."
      <- Rider  0.58; simul, current, pick, deliver, idle, state
  §2.2 b14 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.56; pick, deliver, assign, idle, special, case
  §2.2 b16 "Idle (0) → Picking Up (1): At an appropriate time after an order is assigned."
      <- Rider  0.54; pick, assign, idle, state, order, rider
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.53; unique, attribut, current, speed, coordinat, rider
  §2.2 b17 "Picking Up (1) → Delivering (2): When near the restaurant."
      <- Rider  0.43; deliver, pick, state, rider
[Possible conflict] b18 ['0', '2'] vs b14 ['0', '1', '2'] (shared: deliver, idle, order, state)
[Possible conflict] b18 ['0', '2'] vs b16 ['0', '1'] (shared: idle, logic, order, state, transition)
[Possible conflict] b18 ['0', '2'] vs b17 ['1', '2'] (shared: deliver, logic, state, transition)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 100 == 20
[Executed code during this test]
  rider.Rider.move()
  path_planner.PathPlanner.plan_with_info(start, target)
  config.get_config_value(key)
  globalvar._ensure()
  globalvar._init()
  globalvar.get_value(key, default)
  reads DEFAULT_CONFIG = { "initial_funds": 10000, "rider_cost": 1000, "rider_speed": 50, "rider_start_x": 400, "rider_start_y": 400, "max_riders": 20, "map_size": 800, "cell_size": 100, }
  reads _global_dict = None
  reads logger = logging.getLogger("dispatch.order")
  reads CELL = 100
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.82; complet, delivery, deliver, idle, state, order
  §2.4 b37 "Special case handling:"
      <- Rider.move  0.78; case, special, path, handl
  §2.2 b16 "Idle (0) → Picking Up (1): At an appropriate time after an order is assigned."
      <- Rider.move  0.73; transition, pick, assign, idle, time, state
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner.plan_with_info  0.66; directly, below, above, target, special, case
  §2.2 b15 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
  §2.2 b14 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider.move  0.61; pick, deliver, assign, idle, special, case
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider  0.61; movement, rider
  §2.6 b51 "`status`: Provides a snapshot of the simulation's current state, including system funds and the status (idle, picking up, delivering) and order list for all riders."
      <- Rider  0.58; simul, current, pick, deliver, idle, state
[Possible conflict] b18 ['0', '2'] vs b16 ['0', '1'] (shared: idle, logic, order, state, transition)
[Possible conflict] b18 ['0', '2'] vs b14 ['0', '1', '2'] (shared: deliver, idle, order, state)
[Possible conflict] b16 ['0', '1'] vs b14 ['0', '1', '2'] (shared: assign, idle, order, pick, state)

[Across 5 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.2 b18 0.49, §2.4 b37 0.47, §2.2 b16 0.44, §2.2 b14 0.42, §2.2 b13 0.41, §2.2 b15 0.40, §2.6 b51 0.40, §2.2 b17 0.39
