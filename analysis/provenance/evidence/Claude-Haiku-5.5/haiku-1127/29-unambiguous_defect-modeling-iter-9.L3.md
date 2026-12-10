[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (100 == 435)
[Executed code during this test]
  rider.Rider.__init__(rider_id)
  config.get_config()
  config.load_config(path)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  reads DEFAULT_CONFIG_FILE = "system_config.json"
  reads logger = logging.getLogger(__name__)
  reads _global_dict: Dict[str, Any] = {}
  reads IDLE = 0
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.71; delivery, transition, deliver, idle, state, order
  §2.2 b17 "Picking Up (1) → Delivering (2): When near the restaurant."
      <- Rider  0.65; transition, pick, deliver, restaurant, state, rider
  §2.2 b15 "Rider state transition logic:"
      <- Rider  0.64; transition, state, rider
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.62; case, special, path
  §2.2 b16 "Idle (0) → Picking Up (1): At an appropriate time after an order is assigned."
      <- Rider  0.61; transition, pick, assign, idle, state, order
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider  0.61; movement, rider
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.57; identifier, unique, attribut, current, speed, rider
  §2.2 b14 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.56; pick, deliver, assign, idle, special, case
[Possible conflict] b18 ['0', '2'] vs b17 ['1', '2'] (shared: deliver, logic, state, transition)
[Possible conflict] b18 ['0', '2'] vs b16 ['0', '1'] (shared: idle, logic, order, state, transition)
[Possible conflict] b18 ['0', '2'] vs b14 ['0', '1', '2'] (shared: deliver, idle, order, state)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 50 == 10
[Executed code during this test]
  rider.Rider.__init__(rider_id)
  config.get_config()
  config.load_config(path)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  reads DEFAULT_CONFIG_FILE = "system_config.json"
  reads logger = logging.getLogger(__name__)
  reads _global_dict: Dict[str, Any] = {}
  reads IDLE = 0
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.71; delivery, transition, deliver, idle, state, order
  §2.2 b17 "Picking Up (1) → Delivering (2): When near the restaurant."
      <- Rider  0.65; transition, pick, deliver, restaurant, state, rider
  §2.2 b15 "Rider state transition logic:"
      <- Rider  0.64; transition, state, rider
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.62; case, special, path
  §2.2 b16 "Idle (0) → Picking Up (1): At an appropriate time after an order is assigned."
      <- Rider  0.61; transition, pick, assign, idle, state, order
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider  0.61; movement, rider
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.57; identifier, unique, attribut, current, speed, rider
  §2.2 b14 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.56; pick, deliver, assign, idle, special, case
[Possible conflict] b18 ['0', '2'] vs b17 ['1', '2'] (shared: deliver, logic, state, transition)
[Possible conflict] b18 ['0', '2'] vs b16 ['0', '1'] (shared: idle, logic, order, state, transition)
[Possible conflict] b18 ['0', '2'] vs b14 ['0', '1', '2'] (shared: deliver, idle, order, state)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 0 == 20
[Executed code during this test]
  rider.Rider.move()
  order_model.to_cell_center(value)
  rider.Rider._update_special_case()
  config.get_config()
  globalvar._init()
  globalvar.get_value(key, default)
  reads _global_dict: Dict[str, Any] = {}
  reads Point = Tuple[int, int]
  reads _DIRECTIONS = ( (LATTICE_STEP, 0), (-LATTICE_STEP, 0), (0, LATTICE_STEP), (0, -LATTICE_STEP), )
  reads logger = logging.getLogger(__name__)
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b29 "Order completion handling:"
      <- Rider.move  0.94; completion, handl, order
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.71; delivery, transition, deliver, idle, state, order
  §2.4 b34 "Based on an 8x8 grid system with 100x100 unit cells."
      <- to_cell_center  0.69; 100, cell, unit, grid
  §2.2 b17 "Picking Up (1) → Delivering (2): When near the restaurant."
      <- Rider  0.65; transition, pick, deliver, restaurant, state, rider
  §2.2 b15 "Rider state transition logic:"
      <- Rider  0.64; transition, state, rider
  §2.6 b52 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order  0.63; taken, distance, start, assign, time, restaurant
  §2.3 b32 "Record order completion time and delivery efficiency data."
      <- Rider.move  0.63; record, delivery, completion, handl, order
  §2.4 b37 "Special case handling:"
      <- Rider._update_special_case  0.62; case, special, path
[Possible conflict] b18 ['0', '2'] vs b17 ['1', '2'] (shared: deliver, logic, state, transition)

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.2 b18 0.44, §2.4 b37 0.43, §2.2 b13 0.43, §2.2 b19 0.43, §2.2 b14 0.42, §2.2 b16 0.42, §2.2 b17 0.39, §2.5 b42 0.39
