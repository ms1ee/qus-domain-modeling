# Maze Problem Project PRD (Product Requirements Document)

## 1. Requirement Overview

The goal of this project is to develop a Python-based maze generation and solving system, providing a complete solution to maze problems. The system should support various maze generation algorithms (DFS, PRIM) and pathfinding algorithms (DFS, BFS, A*) and have features for maze data management and performance analysis. It aims to provide a comprehensive platform for algorithm learning, teaching demonstrations, and practical applications of maze problems.

## 2. Basic Functional Requirements

### 2.1 Maze Generation Module

- Implement DFS maze generation algorithm:
  - Construct two matrices for the maze size: `maze_map` (maze shape) and `maze_state` (visit status)
  - Use a `memory` list to record DFS states, selecting adjacent nodes in a suitable way for expansion
  - Ensure the generated maze has an appropriate structure, must support custom starting position functionality
  - Input parameters: `size` (maze dimensions), `start_point` (starting point coordinates, default [0,0])
  - Output: maze matrix (numpy.ndarray, dtype=uint8, values only 0 and 1), generation time statistics, start coordinates, end coordinates

- Implement PRIM maze generation algorithm:
  - Construct a vector with a depth of 5 for the maze size, including visit flags and wall statuses
  - Use `memory` to record relevant information, selecting nodes as appropriate
  - Convert the wall status matrix into a standard maze format, must support custom starting position functionality
  - Input parameters: `size` (maze dimensions), `start_point` (starting point coordinates, default [0,0])
  - Output: maze matrix (numpy.ndarray, dtype=uint8, values only 0 and 1), generation time statistics, start coordinates, end coordinates

- Provide maze post-processing features (wall removal functionality):
  - Randomly remove a reasonable number of walls based on the specified value, and verify maze connectivity after removal
  - Input parameters: `wall_count` (wall removal parameter), `maze_matrix` (original maze matrix)
  - Output: optimized maze matrix (must verify that walls have been removed)

### 2.2 Maze Solving Module

- Implement DFS pathfinding algorithm:
  - Establish coordinate-marked maps and visit status matrices, utilizing stack structures for depth-first search
  - Record relevant search information as appropriate
  - Input parameters: `maze_matrix` (maze matrix), `start_point` (starting point coordinates), `end_point` (ending point coordinates)
  - Output: must contain 4 required components: path coordinate list (non-empty), number of nodes explored, search time, path length
  - Path validity requirements: the path must be appropriate for the maze
  - Performance characteristics: high efficiency for single-path scenarios, relatively low memory usage

- Implement BFS pathfinding algorithm:
  - Establish coordinate-marked maps and visit status matrices, utilizing queue structures for breadth-first search
  - Gradually expand the search range, recording the shortest path, must guarantee finding the shortest path (path length does not exceed DFS)
  - Input parameters: `maze_matrix` (maze matrix), `start_point` (starting point coordinates), `end_point` (ending point coordinates)
  - Output: must contain 4 required components: shortest path coordinate list, number of nodes explored statistics, search time statistics, path length statistics, and data types must be correct
  - Performance characteristics: ensures finding the shortest path, suitable for multi-path mazes

- Implement A* pathfinding algorithm:
  - Establish coordinate-marked maps and visit status matrices, using priority queues for heuristic search
  - Combine actual costs with heuristic functions to optimize search efficiency, must implement heuristic function (e.g., Manhattan distance or Euclidean distance)
  - Must guarantee finding an optimal path of the same length as BFS, and on large mazes the number of nodes explored should be significantly less than BFS (on average less than 50-80% of BFS)
  - Input parameters: `maze_matrix` (maze matrix), `start_point` (starting point coordinates), `end_point` (ending point coordinates)
  - Output: must contain 4 required components: optimal path coordinate list, number of nodes explored statistics, search time statistics, path length statistics
  - Performance characteristics: ensures finding the optimal path, high search efficiency, suitable for complex mazes

### 2.3 Data Management Module

- Implement maze data saving functionality:
  - Support saving in a suitable format, preserving relevant data, with customizable save paths
  - Input parameters: `maze_matrix` (maze matrix), `save_path` (save path), `metadata` (optional metadata)
  - Output: save status and other relevant information

- Implement maze data loading functionality:
  - Support loading in a suitable format, with appropriate checks
  - Input parameters: `load_path` (load path)
  - Output: maze matrix, metadata information, load status

- Implement maze data validation functionality:
  - Check the maze matrix as appropriate
  - Must be able to identify relevant format errors, etc.
  - Input parameters: `maze_matrix` (maze matrix), `start_point` (starting point coordinates, optional), `end_point` (ending point coordinates, optional)
  - Output: validation results (success/failure status), error messages (if any, must include clear error descriptions)
  - Data files: The system must support loading and validating the `evaluation/inputs/disconnected_maze.npy` file (for connectivity check testing)

### 2.4 Performance Analysis Module

- Implement algorithm performance comparison functionality:
  - Capture relevant performance statistics as appropriate
  - Input parameters: `maze_matrix` (maze matrix), `algorithms` (list of algorithms to compare, e.g., DFS, BFS, A*), `iterations` (number of test iterations)
  - Output: must contain a complete performance comparison report (time performance statistics, explored node count comparison, path length comparison for all algorithms) and an appropriate algorithm recommendation

- Implement maze complexity evaluation functionality:
  - Calculate relevant structural statistics, complexity scoring, etc.
  - Input parameters: `maze_matrix` (maze matrix)
  - Output: must contain complete assessment information: complexity score, detailed statistical information (path length, number of branch points, number of dead ends), difficulty level, and the complexity score must correctly reflect maze size and complexity (e.g., a 30x30 maze's complexity score should be higher than a 10x10 maze)

### 2.5 Technical Implementation Requirements

- Code structure requirements:
  - Core modules (must exist and be importable): `maze_generator.py` (maze generator), `path_finder.py` (pathfinder), `maze_validator.py` (maze validator)
  - Algorithm modules (must exist and be importable): `dfs_generator.py`, `prim_generator.py`, `dfs_solver.py`, `bfs_solver.py`, `astar_solver.py`
  - Utility modules (must exist and be importable): `data_manager.py` (data management), `performance.py` (performance analysis)
  - Note: The above 10 core module files must all exist and be successfully importable, with no ImportError exceptions
  - Other modules: `config.py` (configuration management), test modules, example modules, etc.

- Technology stack requirements:
  - Programming language: Python 3.8+
  - Core dependencies: numpy==1.23.4 (numerical computation)
  - Development environment: local Python environment, no front-end UI required

- Data format requirements:
  - Maze matrix format: numpy.ndarray with a suitable encoding of paths and walls
  - Coordinate system: must uniformly use [row, column] format, data type numpy.ndarray or list, all coordinate-related functions (start, end, path coordinates) must have completely consistent format
  - Path data structure: list of coordinates, in a suitable order
  - File storage format: .npy (numpy binary format), .json (configuration file format)

- Error handling requirements:
  - Must gracefully handle the following exceptional inputs: negative maze size, out-of-bounds start coordinates, invalid maze matrices (containing non-numeric types), empty maze matrices, incorrect data types
  - For all exceptional inputs, must return meaningful error messages, and the program must not crash

- Acceptance standards:
  - Functional acceptance: all algorithms are correctly implemented and can generate valid mazes, pathfinding algorithms can find correct paths
  - Performance acceptance: maze generation time within a reasonable range, pathfinding algorithm efficiency meets expectations
  - Quality acceptance: code conforms to Python coding standards, all test cases pass, documentation is complete and accurate