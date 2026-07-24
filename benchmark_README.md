# Performance Benchmark for HAMLET

This benchmark script is designed to test the performance of the HAMLET framework, specifically focusing on the improvements made to address performance degradation issues in multi-core simulations.

## Background

The HAMLET framework was experiencing performance degradation over time, especially in multi-core simulations. Three main issues were identified and fixed:

1. **Inefficient Database Copying**: Replaced deepcopy operations with more efficient pickle serialization.
2. **Unbounded Process Lifespan**: Set MAX_TASKS_PER_CHILD to 20 in the ProcessPool class to prevent memory leaks.
3. **Uncleaned Global Cache**: Implemented a proper caching mechanism for the cached_general variable with periodic clearing.

## Benchmark Script

The `benchmark.py` script runs the "scenario_with_grid" scenario with different numbers of workers (single-core and multi-core) and measures:

- Execution time
- Memory usage over time
- Peak memory usage
- Memory increase during execution

## How to Run

```bash
python benchmark.py
```

The script will:
1. Run the scenario with a single worker (single-core)
2. Run the scenario with 2 workers (if available)
3. Run the scenario with 4 workers (if available)
4. Compare the results and generate visualizations

## Output

The benchmark results are saved in the `benchmark_results` directory:

- `single_core_metrics.txt`, `dual_core_metrics.txt`, etc.: Detailed metrics for each run
- `single_core_memory_usage.png`, `dual_core_memory_usage.png`, etc.: Memory usage graphs for each run
- `benchmark_comparison.png`: Comparison of execution time and memory usage across different worker counts
- `benchmark_comparison.txt`: Text summary of the comparison, including speedup calculations

## Expected Results

After the performance improvements, we expect:

1. Multi-core simulations to be faster than single-core simulations
2. No significant increase in memory usage over time
3. Stable performance throughout the simulation
4. Better adaptation to different workload characteristics
5. Reduced overhead for small task sets
6. More efficient processing of small agents
7. Lower memory usage for simulations with many small agents
8. Better scalability with increasing number of agents
9. More consistent performance across different hardware configurations

## Interpreting Results

- **Execution Time**: Lower is better. Multi-core simulations should be faster than single-core.
- **Memory Usage**: Should remain stable or increase only moderately during execution.
- **Speedup**: The ratio of single-core execution time to multi-core execution time. Values greater than 1 indicate improvement.

## Notes

- The benchmark uses the Python `psutil` library to monitor memory usage.
- Memory is measured in MB (megabytes).
- The script creates a new thread to monitor memory usage every second during execution.
