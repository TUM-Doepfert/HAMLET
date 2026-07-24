import sys
import os
import time
import psutil
import shutil
import matplotlib.pyplot as plt
from datetime import datetime
import numpy as np

sys.path.append(".")  # Add the current directory to the Python path
from hamlet import Executor

def run_benchmark(scenario_path, num_workers, run_name=None):
    """
    Run a benchmark test with the specified number of workers.

    Args:
        scenario_path: Path to the scenario folder
        num_workers: Number of workers to use
        run_name: Optional name for the run (for output files)

    Returns:
        dict: Performance metrics including execution time and memory usage
    """
    process = psutil.Process(os.getpid())

    # Initialize metrics
    metrics = {
        'num_workers': num_workers,
        'start_time': datetime.now(),
        'memory_usage': [],
        'timestamps': []
    }

    # Record initial memory usage
    initial_memory = process.memory_info().rss / (1024 * 1024)  # MB
    metrics['memory_usage'].append(initial_memory)
    metrics['timestamps'].append(0)

    print(f"\nStarting benchmark with {num_workers} worker{'s' if num_workers > 1 else ''}...")
    print(f"Initial memory usage: {initial_memory:.2f} MB")

    # Start timing
    start_time = time.time()

    # Setup memory monitoring in a separate thread
    import threading
    stop_monitoring = threading.Event()

    def monitor_memory():
        while not stop_monitoring.is_set():
            current_memory = process.memory_info().rss / (1024 * 1024)  # MB
            elapsed = time.time() - start_time
            metrics['memory_usage'].append(current_memory)
            metrics['timestamps'].append(elapsed)
            time.sleep(1)  # Check every second

    # Start memory monitoring
    monitor_thread = threading.Thread(target=monitor_memory)
    monitor_thread.start()

    try:
        # Run the scenario
        executor = Executor(scenario_path, num_workers=num_workers)
        executor.run()

        # Stop timing
        end_time = time.time()
        execution_time = end_time - start_time

        # Stop memory monitoring
        stop_monitoring.set()
        monitor_thread.join()

        # Record final metrics
        metrics['end_time'] = datetime.now()
        metrics['execution_time'] = execution_time
        metrics['peak_memory'] = max(metrics['memory_usage'])
        metrics['memory_increase'] = metrics['peak_memory'] - initial_memory

        print(f"Benchmark completed in {execution_time:.2f} seconds")
        print(f"Peak memory usage: {metrics['peak_memory']:.2f} MB")
        print(f"Memory increase: {metrics['memory_increase']:.2f} MB")

        # Save results if run_name is provided
        if run_name:
            # Extract directory and base name from run_name
            results_dir = os.path.dirname(run_name)
            base_name = os.path.basename(run_name)
            os.makedirs(results_dir, exist_ok=True)

            # Save metrics to file
            with open(os.path.join(results_dir, f"{base_name}_metrics.txt"), 'w') as f:
                f.write(f"Number of workers: {num_workers}\n")
                f.write(f"Start time: {metrics['start_time']}\n")
                f.write(f"End time: {metrics['end_time']}\n")
                f.write(f"Execution time: {execution_time:.2f} seconds\n")
                f.write(f"Initial memory: {initial_memory:.2f} MB\n")
                f.write(f"Peak memory: {metrics['peak_memory']:.2f} MB\n")
                f.write(f"Memory increase: {metrics['memory_increase']:.2f} MB\n")

            # Plot memory usage over time
            plt.figure(figsize=(10, 6))
            plt.plot(metrics['timestamps'], metrics['memory_usage'])
            plt.title(f"Memory Usage Over Time ({num_workers} worker{'s' if num_workers > 1 else ''})")
            plt.xlabel("Time (seconds)")
            plt.ylabel("Memory Usage (MB)")
            plt.grid(True)
            plt.savefig(os.path.join(results_dir, f"{base_name}_memory_usage.png"))

        return metrics

    except Exception as e:
        # Stop memory monitoring in case of error
        stop_monitoring.set()
        monitor_thread.join()
        print(f"Error during benchmark: {e}")
        raise

def compare_benchmarks(metrics_list):
    """
    Compare multiple benchmark runs and visualize the results.

    Args:
        metrics_list: List of metrics dictionaries from multiple benchmark runs
    """
    results_dir = "benchmark_results"
    os.makedirs(results_dir, exist_ok=True)

    # Extract data for comparison
    workers = [m['num_workers'] for m in metrics_list]
    execution_times = [m['execution_time'] for m in metrics_list]
    peak_memories = [m['peak_memory'] for m in metrics_list]
    memory_increases = [m['memory_increase'] for m in metrics_list]

    # Create comparison plots
    plt.figure(figsize=(15, 10))

    # Execution time comparison
    plt.subplot(2, 1, 1)
    plt.bar(workers, execution_times, color='blue')
    plt.title("Execution Time Comparison")
    plt.xlabel("Number of Workers")
    plt.ylabel("Execution Time (seconds)")
    plt.xticks(workers)
    plt.grid(axis='y')

    # Memory usage comparison
    plt.subplot(2, 1, 2)
    width = 0.35
    x = np.arange(len(workers))
    plt.bar(x - width/2, peak_memories, width, label='Peak Memory')
    plt.bar(x + width/2, memory_increases, width, label='Memory Increase')
    plt.title("Memory Usage Comparison")
    plt.xlabel("Number of Workers")
    plt.ylabel("Memory (MB)")
    plt.xticks(x, workers)
    plt.legend()
    plt.grid(axis='y')

    plt.tight_layout()
    plt.savefig(os.path.join(results_dir, "benchmark_comparison.png"))

    # Save comparison data to file
    with open(os.path.join(results_dir, "benchmark_comparison.txt"), 'w') as f:
        f.write("Benchmark Comparison\n")
        f.write("===================\n\n")

        for i, workers_count in enumerate(workers):
            f.write(f"Workers: {workers_count}\n")
            f.write(f"Execution time: {execution_times[i]:.2f} seconds\n")
            f.write(f"Peak memory: {peak_memories[i]:.2f} MB\n")
            f.write(f"Memory increase: {memory_increases[i]:.2f} MB\n")
            f.write("\n")

        # Calculate speedup relative to single core
        if 1 in workers:
            single_core_time = execution_times[workers.index(1)]
            f.write("Speedup relative to single core:\n")
            for i, workers_count in enumerate(workers):
                if workers_count > 1:
                    speedup = single_core_time / execution_times[i]
                    f.write(f"{workers_count} workers: {speedup:.2f}x\n")
            f.write("\n")

if __name__ == "__main__":
    # Path to the scenario with grid
    scenario_path = os.path.join("scenarios", "scenario_with_grid")

    # Create a directory for the optimized benchmark results
    results_dir = "benchmark_results_optimized"
    os.makedirs(results_dir, exist_ok=True)

    # Run benchmarks with different numbers of workers
    metrics_list = []

    # Single-core benchmark
    print("\n=== Running optimized single-core benchmark ===")
    metrics_1 = run_benchmark(scenario_path, 1, os.path.join(results_dir, "single_core"))
    metrics_list.append(metrics_1)

    # Multi-core benchmarks (adjust based on available cores)
    cpu_count = psutil.cpu_count(logical=False)
    if cpu_count >= 2:
        print("\n=== Running optimized dual-core benchmark ===")
        metrics_2 = run_benchmark(scenario_path, 2, os.path.join(results_dir, "dual_core"))
        metrics_list.append(metrics_2)

    if cpu_count >= 4:
        print("\n=== Running optimized quad-core benchmark ===")
        metrics_4 = run_benchmark(scenario_path, 4, os.path.join(results_dir, "quad_core"))
        metrics_list.append(metrics_4)

    # Compare all benchmarks
    compare_benchmarks(metrics_list)

    # Save comparison to the optimized results directory
    shutil.copy(
        os.path.join("benchmark_results", "benchmark_comparison.png"),
        os.path.join(results_dir, "benchmark_comparison.png")
    )
    shutil.copy(
        os.path.join("benchmark_results", "benchmark_comparison.txt"),
        os.path.join(results_dir, "benchmark_comparison.txt")
    )

    print(f"\nOptimized benchmark completed. Results saved in the '{results_dir}' directory.")

    # Compare with previous benchmark results if available
    prev_results_dir = "benchmark_results"
    if os.path.exists(os.path.join(prev_results_dir, "benchmark_comparison.txt")):
        print("\nComparing with previous benchmark results:")

        # Load previous benchmark data
        prev_metrics = {}
        with open(os.path.join(prev_results_dir, "benchmark_comparison.txt"), 'r') as f:
            lines = f.readlines()
            for i in range(len(lines)):
                if "Workers: 1" in lines[i]:
                    prev_metrics[1] = float(lines[i+1].split(":")[1].split()[0])
                elif "Workers: 2" in lines[i]:
                    prev_metrics[2] = float(lines[i+1].split(":")[1].split()[0])
                elif "Workers: 4" in lines[i]:
                    prev_metrics[4] = float(lines[i+1].split(":")[1].split()[0])

        # Load current benchmark data
        curr_metrics = {}
        for m in metrics_list:
            curr_metrics[m['num_workers']] = m['execution_time']

        # Compare and print improvement
        print("\nExecution time improvement:")
        for workers in sorted(curr_metrics.keys()):
            if workers in prev_metrics:
                improvement = (prev_metrics[workers] - curr_metrics[workers]) / prev_metrics[workers] * 100
                print(f"{workers} workers: {prev_metrics[workers]:.2f}s -> {curr_metrics[workers]:.2f}s ({improvement:.2f}% improvement)")

        # Check if multi-core is now faster than single-core
        if 1 in curr_metrics and 2 in curr_metrics:
            speedup_2 = curr_metrics[1] / curr_metrics[2]
            print(f"\nSpeedup with 2 workers: {speedup_2:.2f}x (higher is better)")

        if 1 in curr_metrics and 4 in curr_metrics:
            speedup_4 = curr_metrics[1] / curr_metrics[4]
            print(f"Speedup with 4 workers: {speedup_4:.2f}x (higher is better)")

    print("\nBenchmark analysis completed.")
