# Performance Improvements in HAMLET

This document outlines the performance improvements made to address the issues identified in the HAMLET framework, particularly the performance degradation over time and the inefficiency of multi-core simulations.

## Issues Identified

1. **Inefficient Database Serialization**: The use of temporary files and inefficient serialization methods for database state management.
2. **Excessive File I/O Operations**: Frequent file operations during parallel execution, leading to I/O bottlenecks.
3. **Suboptimal Process Pool Management**: Inefficient task distribution and process management in multi-core simulations.
4. **Unbounded Cache Growth**: The global cache in agent_pool.py was not properly managed, leading to memory leaks.
5. **Parallel Execution Overhead**: The overhead of parallel execution outweighs the benefits for small task sets.
6. **Memory Pressure During Result Processing**: Inefficient result processing leads to high memory usage.

## Improvements Implemented

### 1. Enhanced Database State Management

**File**: `hamlet/executor/setup.py`

**Changes**:
- Replaced temporary file-based serialization with in-memory serialization using pickle's highest protocol
- Eliminated unnecessary file I/O operations during database state management
- Pre-allocated memory for database serialization to avoid repeated allocations
- Implemented batch processing of timestamps to reduce memory pressure
- Added periodic garbage collection to manage memory usage
- Created database copies only when needed
- Freed memory after serialization

**Expected Impact**:
- Reduced I/O overhead
- Faster database state saving and restoration
- Lower memory footprint
- More stable memory usage
- Reduced risk of out-of-memory errors

### 2. Enhanced Caching Strategy

**File**: `hamlet/executor/utilities/tasks_execution/agent_pool.py`

**Changes**:
- Implemented a more sophisticated caching strategy with multiple clearing conditions:
  - Path changes (different scenario)
  - Counter-based clearing (after 50 function calls instead of 100)
  - Time-based clearing (after 60 seconds)
  - Size-based clearing (when cache exceeds 500 MB)
- Added memory mapping for large files
- Added cache size estimation

**Expected Impact**:
- Reduced memory leaks
- More efficient memory usage
- Better cache freshness

### 3. Improved Process Pool Management

**File**: `hamlet/executor/utilities/tasks_execution/process_pool.py`

**Changes**:
- Added adaptive chunking strategy to balance overhead vs. load balancing
- Implemented serial execution for very small task sets (increased threshold to 4 tasks)
- Used different multiprocessing contexts based on the operating system
- Added pool recreation when the number of workers changes
- Used imap_unordered for better performance when order doesn't matter
- Added special handling for small task sets with larger chunk sizes

**Expected Impact**:
- Better load balancing across cores
- Reduced process creation overhead
- Improved resource utilization
- Faster multi-core execution

### 4. Optimized Result Processing

**File**: `hamlet/executor/utilities/tasks_execution/agent_task_executioner.py`

**Changes**:
- Implemented batch processing for result loading
- Added error handling for failed tasks
- Improved cleanup process with batch-based temporary directory removal
- Added detailed error messages for debugging
- Implemented dynamic batch size calculation based on available memory
- Added explicit garbage collection after each batch
- Added early return for empty result sets

**Expected Impact**:
- Reduced memory pressure during result processing
- More robust error handling
- Faster cleanup operations
- Better adaptation to system resources

### 5. Smarter Parallel Execution Decision

**File**: `hamlet/executor/utilities/tasks_execution/task_executioner.py`

**Changes**:
- Added a check to determine if the number of tasks is small enough to be more efficient when executed serially
- Set a threshold of 4 tasks based on benchmark results
- Added comments to clarify the purpose of each part of the method

**Expected Impact**:
- Reduced overhead for small task sets
- Better decision-making about when to use parallel execution
- Improved overall performance

### 6. Optimized Agent Task Function

**File**: `hamlet/executor/utilities/tasks_execution/agent_pool.py`

**Changes**:
- Used a more lightweight approach to generate unique folder names
- Changed the save_agent call to save only essential data
- Improved error reporting with more context
- Added comments to clarify the purpose of each step
- Implemented specialized processing for small agents
- Added detection of small agent types for optimized processing

**Expected Impact**:
- Reduced disk I/O overhead
- Lower memory usage
- Better error diagnostics
- Faster processing of small agents

### 7. Small Agent Optimizations

**Files**:
- `hamlet/executor/utilities/database/agent_db.py`
- `hamlet/executor/utilities/database/market_db.py`
- `hamlet/executor/utilities/forecasts/forecaster.py`

**Changes**:
- Added save_agent_minimal method to AgentDB for efficient saving of small agent data
- Added load_market_minimal method to MarketDB for loading only essential market data
- Added init_forecaster_minimal method to Forecaster for minimal forecaster initialization
- Implemented specialized helper methods for small agents in each class
- Added filtering of data to include only what's necessary for small agents
- Used more efficient serialization for small agent data

**Expected Impact**:
- Significantly reduced memory usage for small agents
- Faster processing of small agents
- Lower disk I/O for small agents
- Better scalability with large numbers of small agents

## Expected Overall Impact

These improvements should address the performance issues observed in the HAMLET framework:

1. **Reduced Performance Degradation Over Time**: By implementing proper cache management and reducing memory leaks, the performance should remain stable throughout the simulation.

2. **Improved Multi-core Efficiency**: With better process pool management and reduced I/O operations, multi-core simulations should now be faster than single-core simulations.

3. **Lower Memory Usage**: The enhanced caching strategy and more efficient serialization should result in lower overall memory usage.

4. **Increased Stability**: Better error handling and resource management should lead to more stable execution, especially for long-running simulations.

5. **Adaptive Resource Usage**: The system now adapts better to available resources and workload characteristics.

## Verification

The modified benchmark script (`benchmark.py`) can be used to verify these improvements by comparing the performance before and after the changes. The script will:

1. Run benchmarks with different numbers of workers
2. Compare the results with previous benchmark results
3. Calculate and display the improvement in execution time
4. Check if multi-core is now faster than single-core

The results will be saved in the `benchmark_results_optimized` directory for further analysis.
