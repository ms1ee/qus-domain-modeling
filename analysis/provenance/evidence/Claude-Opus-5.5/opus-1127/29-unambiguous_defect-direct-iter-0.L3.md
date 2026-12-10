[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (400 == 435)
[Executed code during this test]
  rider.Rider.__init__(rider_id, x, y, speed)
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  path_planner.PathPlanner.clamp(value)
  path_planner.PathPlanner.is_on_road(x, y)
  path_planner.PathPlanner.snap_to_road(x, y)
  reads _global_dict = None
  reads IDLE = 0
  reads logger = logging.getLogger(__name__)
  reads CONFIG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.90; complet, delivery, transition, deliver, idle, state
  §2.2 b15 "Rider state transition logic:"
      <- Rider  0.64; transition, state, rider
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.62; case, special, path
  §2.2 b16 "Idle (0) → Picking Up (1): At an appropriate time after an order is assigned."
      <- Rider  0.61; transition, pick, assign, idle, state, order
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider  0.61; movement, rider
  §2.2 b20 "Pathfinding based on the grid coordinate system (prioritizing movement along streets)."
      <- Rider  0.54; along, street, movement, grid, rider
  §2.2 b17 "Picking Up (1) → Delivering (2): When near the restaurant."
      <- Rider  0.51; transition, pick, deliver, state, rider
  §2.4 b40 "Mechanisms to avoid path conflicts and deadlocks."
      <- Rider  0.46; avoid, deadlock, path
[Possible conflict] b18 ['0', '2'] vs b16 ['0', '1'] (shared: idle, logic, order, state, transition)
[Possible conflict] b18 ['0', '2'] vs b17 ['1', '2'] (shared: deliver, logic, state, transition)
[Possible conflict] b16 ['0', '1'] vs b17 ['1', '2'] (shared: logic, pick, state, transition)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 100 == 10
[Executed code during this test]
  rider.Rider.__init__(rider_id, x, y, speed)
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  path_planner.PathPlanner.clamp(value)
  path_planner.PathPlanner.is_on_road(x, y)
  path_planner.PathPlanner.snap_to_road(x, y)
  reads _global_dict = None
  reads IDLE = 0
  reads logger = logging.getLogger(__name__)
  reads CONFIG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.90; complet, delivery, transition, deliver, idle, state
  §2.2 b15 "Rider state transition logic:"
      <- Rider  0.64; transition, state, rider
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.62; case, special, path
  §2.2 b16 "Idle (0) → Picking Up (1): At an appropriate time after an order is assigned."
      <- Rider  0.61; transition, pick, assign, idle, state, order
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider  0.61; movement, rider
  §2.2 b20 "Pathfinding based on the grid coordinate system (prioritizing movement along streets)."
      <- Rider  0.54; along, street, movement, grid, rider
  §2.2 b17 "Picking Up (1) → Delivering (2): When near the restaurant."
      <- Rider  0.51; transition, pick, deliver, state, rider
  §2.4 b40 "Mechanisms to avoid path conflicts and deadlocks."
      <- Rider  0.46; avoid, deadlock, path
[Possible conflict] b18 ['0', '2'] vs b16 ['0', '1'] (shared: idle, logic, order, state, transition)
[Possible conflict] b18 ['0', '2'] vs b17 ['1', '2'] (shared: deliver, logic, state, transition)
[Possible conflict] b16 ['0', '1'] vs b17 ['1', '2'] (shared: logic, pick, state, transition)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 100 == 20
[Executed code during this test]
  path_planner.PathPlanner.is_special_case(start, center)
  order_model.Order.__init__(res_pos, cus_pos)
  rider.Rider._plan(center)
  globalvar._init()
  globalvar.current_time()
  globalvar.get_value(key, default)
  reads _global_dict = None
  reads DELIVERING = 2
  reads IDLE = 0
  reads PICKING_UP = 1
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.90; complet, delivery, transition, deliver, idle, state
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner.is_special_case  0.66; directly, below, above, target, special, case
  §2.2 b15 "Rider state transition logic:"
      <- Rider  0.64; transition, state, rider
  §2.6 b52 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order.__init__  0.63; taken, distance, start, assign, time, restaurant
  §2.4 b37 "Special case handling:"
      <- Rider._plan  0.62; case, special, path
  §2.2 b16 "Idle (0) → Picking Up (1): At an appropriate time after an order is assigned."
      <- Rider  0.61; transition, pick, assign, idle, state, order
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider  0.61; movement, rider
  §2.2 b20 "Pathfinding based on the grid coordinate system (prioritizing movement along streets)."
      <- Rider  0.54; along, street, movement, grid, rider
[Possible conflict] b18 ['0', '2'] vs b16 ['0', '1'] (shared: idle, logic, order, state, transition)

[Across 5 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.2 b18 0.49, §2.4 b37 0.47, §2.2 b16 0.44, §2.2 b14 0.42, §2.2 b13 0.41, §2.2 b15 0.40, §2.6 b51 0.40, §2.2 b17 0.39
