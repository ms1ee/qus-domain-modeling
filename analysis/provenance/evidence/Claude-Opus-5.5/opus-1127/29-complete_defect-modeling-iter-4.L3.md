[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (400 == 435)
[Executed code during this test]
  rider.Rider.__init__(rider_id, x, y, speed)
  config.Configuration.__init__(file_path)
  config.Configuration.load()
  globalvar._ensure()
  globalvar._init()
  globalvar.get_value(key, default)
  reads DEFAULT_CONFIG = { "initial_funds": 300, "recruitment_threshold": 300, "rider_cost": 300, "order_fee": 100, "rider_speed": 100, "spawn_x": 400, "spawn_y": 400, "map_size": 800, "cell_size": 100, "state_file": "dispatch_state.json", "log_...
  reads DEFAULT_CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")
  reads logger = logging.getLogger(__name__)
  reads _global_dict = None
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b30 "Special case handling:"
      <- Rider.__init__  0.61; case, special, path
  §2.2 b15 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider.__init__  0.50; complet, idle, state, order, rider
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- RiderState  0.48; pick, idle, state, rider
  §2.3 b21 "Intelligent order assignment algorithm:"
      <- OrderManager  0.46; assignment, order
  §2.3 b24 "Order completion handling:"
      <- OrderManager  0.44; handl, order
  §2.5 b35 "Display of the current system fund balance."
      <- SystemManager  0.43; current, fund
  §2.3 b19 "Order creation and coordinate transformation:"
      <- OrderManager  0.43; creation, order
  §2.4 b27 "Based on an 8x8 grid system with 100x100 unit cells."
      <- CELL_SIZE  0.40; 100, cell
[Possible conflict] b15 ['0', '2'] vs b14 ['0', '1'] (shared: idle, logic, order, state, transition)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 100 == 10
[Executed code during this test]
  rider.Rider.__init__(rider_id, x, y, speed)
  config.Configuration.__init__(file_path)
  config.Configuration.load()
  globalvar._ensure()
  globalvar._init()
  globalvar.get_value(key, default)
  reads DEFAULT_CONFIG = { "initial_funds": 300, "recruitment_threshold": 300, "rider_cost": 300, "order_fee": 100, "rider_speed": 100, "spawn_x": 400, "spawn_y": 400, "map_size": 800, "cell_size": 100, "state_file": "dispatch_state.json", "log_...
  reads DEFAULT_CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")
  reads logger = logging.getLogger(__name__)
  reads _global_dict = None
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b30 "Special case handling:"
      <- Rider.__init__  0.61; case, special, path
  §2.2 b15 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider.__init__  0.50; complet, idle, state, order, rider
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- RiderState  0.48; pick, idle, state, rider
  §2.3 b21 "Intelligent order assignment algorithm:"
      <- OrderManager  0.46; assignment, order
  §2.3 b24 "Order completion handling:"
      <- OrderManager  0.44; handl, order
  §2.5 b35 "Display of the current system fund balance."
      <- SystemManager  0.43; current, fund
  §2.3 b19 "Order creation and coordinate transformation:"
      <- OrderManager  0.43; creation, order
  §2.4 b27 "Based on an 8x8 grid system with 100x100 unit cells."
      <- CELL_SIZE  0.40; 100, cell
[Possible conflict] b15 ['0', '2'] vs b14 ['0', '1'] (shared: idle, logic, order, state, transition)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 0 == 20
[Executed code during this test]
  path_planner.PathPlanner.plan(start, end, speed)
  rider.Rider.move()
  rider.Rider._plan_to(target)
  globalvar._ensure()
  globalvar._init()
  globalvar.get_value(key, default)
  reads _global_dict = None
  reads ORDER_ASSIGNED = "assigned"
  reads ORDER_COMPLETED = "completed"
  reads ORDER_PENDING = "pending"
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b31 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner.plan  0.78; directly, below, above, target, strategy, special
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider.move  0.77; pick, assign, idle, state, order, rider
  §2.3 b24 "Order completion handling:"
      <- Rider.move  0.70; completion, order
  §2.6 b44 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order  0.69; taken, distance, start, assign, time, location
  §2.2 b15 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider.move  0.66; complet, deliver, idle, state, order, rider
  §2.2 b12 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider.move  0.62; pick, deliver, assign, idle, special, case
  §2.4 b30 "Special case handling:"
      <- Rider._plan_to  0.61; case, special, path
  §2.3 b25 "Record order completion time and delivery efficiency data."
      <- Order  0.55; completion, delivery, time, order
[Possible conflict] b14 ['0', '1'] vs b15 ['0', '2'] (shared: idle, logic, order, state, transition)
[Possible conflict] b14 ['0', '1'] vs b12 ['0', '1', '2'] (shared: assign, idle, order, pick, state)
[Possible conflict] b15 ['0', '2'] vs b12 ['0', '1', '2'] (shared: deliver, idle, order, state)

[Across 5 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.4 b30 0.45, §2.3 b24 0.43, §2.2 b13 0.42, §2.4 b27 0.41, §2.2 b14 0.41, §2.2 b15 0.39, §2.5 b35 0.39, §2.4 b31 0.38
