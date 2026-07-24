import os
import subprocess
import sys
import platform
from pathlib import Path

def run_command(command, cwd=None):
    """Run a command and return its output"""
    print(f"Running: {command}")
    result = subprocess.run(command, shell=True, check=True, text=True, 
                           capture_output=True, cwd=cwd)
    return result.stdout.strip()

def main():
    # Determine the Python executable to use
    python_exe = sys.executable
    print(f"Using Python: {python_exe}")
    
    # Create virtual environment
    venv_dir = "venv"
    if not os.path.exists(venv_dir):
        print(f"Creating virtual environment in {venv_dir}...")
        run_command(f'"{python_exe}" -m venv {venv_dir}')
    else:
        print(f"Virtual environment already exists in {venv_dir}")
    
    # Determine the path to the Python executable in the virtual environment
    if platform.system() == "Windows":
        venv_python = os.path.join(venv_dir, "Scripts", "python.exe")
        venv_pip = os.path.join(venv_dir, "Scripts", "pip.exe")
    else:
        venv_python = os.path.join(venv_dir, "bin", "python")
        venv_pip = os.path.join(venv_dir, "bin", "pip")
    
    # Install uv
    print("Installing uv package manager...")
    run_command(f'"{venv_pip}" install uv')
    
    # Determine the path to uv in the virtual environment
    if platform.system() == "Windows":
        uv_exe = os.path.join(venv_dir, "Scripts", "uv.exe")
    else:
        uv_exe = os.path.join(venv_dir, "bin", "uv")
    
    # Install dependencies using uv
    print("Installing dependencies using uv...")
    run_command(f'"{uv_exe}" pip install -r requirements.txt')
    
    print("\nVirtual environment setup complete!")
    print(f"To activate the virtual environment, run:")
    if platform.system() == "Windows":
        print(f"{venv_dir}\\Scripts\\activate")
    else:
        print(f"source {venv_dir}/bin/activate")

if __name__ == "__main__":
    main()