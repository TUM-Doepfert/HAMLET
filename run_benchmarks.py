import os
import subprocess
import sys
import platform

def run_command(command, cwd=None):
    """Run a command and return its output"""
    print(f"Running: {command}")
    result = subprocess.run(command, shell=True, check=True, text=True, 
                           capture_output=True, cwd=cwd)
    return result.stdout.strip()

def main():
    # Determine the Python executable to use
    if platform.system() == "Windows":
        venv_python = os.path.join("venv", "Scripts", "python.exe")
    else:
        venv_python = os.path.join("venv", "bin", "python")
    
    # Check if venv exists
    if not os.path.exists(venv_python):
        print("Virtual environment not found. Setting it up...")
        run_command(f'python setup_venv.py')
    
    # Run the benchmark
    print("\n=== Running benchmarks ===")
    run_command(f'"{venv_python}" benchmark_duckdb.py')
    
    print("\nBenchmark completed. Results are available in the benchmark_results directory.")
    print("You can view the comparison results in benchmark_results/improvements/.")

if __name__ == "__main__":
    main()