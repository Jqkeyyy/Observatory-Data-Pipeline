import subprocess
import sys
import time
import os
import signal
from pathlib import Path

# Dir paths
BACKEND_DIR = Path("backend")
DB_DIR = BACKEND_DIR / "db"
FRONTEND_DIR = Path("frontend/Observtory_Data_Pipeline")
VENV_DIR = BACKEND_DIR / "venv"

processes = []


def get_venv_python():
    if os.name == "nt":
        candidates = (
            VENV_DIR / "Scripts" / "python.exe",
            VENV_DIR / "bin" / "python.exe",
            VENV_DIR / "bin" / "python3.exe",
        )
    else:
        candidates = (
            VENV_DIR / "bin" / "python3",
            VENV_DIR / "bin" / "python",
        )

    for candidate in candidates:
        if candidate.is_file():
            return candidate.absolute()

    raise FileNotFoundError(f"Could not find the virtual environment Python in {VENV_DIR}")


def cleanup(signum, frame):
    """ terminate backend and frontend processes on Ctrl+C."""
    print("\n\n Shutting down backend and frontend servers...")
    for p in processes:
        if p.poll() is None:
            p.terminate()
            if os.name == 'nt':
                try:
                    p.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    p.kill()
    sys.exit(0)

signal.signal(signal.SIGINT, cleanup)
signal.signal(signal.SIGTERM, cleanup)

def run_cmd(cmd, cwd=None):
    """Run a command, using the shell only when needed."""
    result = subprocess.run(cmd, shell=isinstance(cmd, str), cwd=cwd)
    if result.returncode != 0:
        sys.exit(result.returncode)

def install_deps():
    print("Installing Frontend dependencies...\n")
    run_cmd("npm install", cwd=FRONTEND_DIR)

    print("\n\nSetting up Python Virtual environment")
    if not Path(VENV_DIR).exists():
        run_cmd([sys.executable, "-m", "venv", "venv"], cwd=BACKEND_DIR)
        print("\nCreated virtual environment at backend/venv")
    
    print(f"\n\nUpdating virtual environment at {VENV_DIR}...")
    python_bin = get_venv_python()
    run_cmd([str(python_bin), "-m", "pip", "install", "--upgrade", "pip"])
    run_cmd([str(python_bin), "-m", "pip", "install", "-r", str(BACKEND_DIR / "requirements.txt")])

def start():
    print("\n\nStarting Database...")
    python_bin = get_venv_python()
    run_cmd([str(python_bin), "scripts/setup_db.py"], cwd=BACKEND_DIR)

    print("\n\nStarting Server in background...")
    # Server needs to start INSIDE of virtual enviroment
    backend_proc = subprocess.Popen([str(python_bin), "server.py"], cwd=str(BACKEND_DIR))
    processes.append(backend_proc)

    print("\n\nStarting Frontend in background...")
    frontend_proc = subprocess.Popen("npm run dev", shell=True, cwd=str(FRONTEND_DIR))
    processes.append(frontend_proc)

    for p in processes:
        p.wait()

def main():
    print("Setting up Local Environment\n\n")
    install_deps()
    start()

if __name__ == "__main__":
    main()