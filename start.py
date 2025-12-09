#!/usr/bin/env python3
"""
DE Agent - Simple Launcher

Usage:
    python start.py ui          # Start the web UI (default)
    python start.py console     # Run in console mode
    python start.py --help      # Show help
"""

import sys
import os
import subprocess
import time
import signal
import socket
from pathlib import Path

# Project root
PROJECT_ROOT = Path(__file__).parent
os.chdir(PROJECT_ROOT)

# Add to path
sys.path.insert(0, str(PROJECT_ROOT))

# Default ports
API_PORT = 8000
UI_PORT = 8501


def is_port_in_use(port):
    """Check if a port is already in use."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        return s.connect_ex(('localhost', port)) == 0


def find_free_port(start_port):
    """Find a free port starting from start_port."""
    port = start_port
    while is_port_in_use(port):
        port += 1
        if port > start_port + 100:
            raise RuntimeError(f"Could not find free port near {start_port}")
    return port


def kill_existing_processes():
    """Kill any existing processes on our ports."""
    for port in [API_PORT, UI_PORT]:
        try:
            # Find and kill process on port
            result = subprocess.run(
                ['lsof', '-ti', f':{port}'],
                capture_output=True, text=True
            )
            if result.stdout.strip():
                pids = result.stdout.strip().split('\n')
                for pid in pids:
                    try:
                        os.kill(int(pid), signal.SIGKILL)
                    except:
                        pass
        except:
            pass


def print_banner():
    """Print the DE Agent banner."""
    print("""
╔══════════════════════════════════════════════════════════════════════╗
║                                                                      ║
║   ██████╗ ███████╗     █████╗  ██████╗ ███████╗███╗   ██╗████████╗   ║
║   ██╔══██╗██╔════╝    ██╔══██╗██╔════╝ ██╔════╝████╗  ██║╚══██╔══╝   ║
║   ██║  ██║█████╗      ███████║██║  ███╗█████╗  ██╔██╗ ██║   ██║      ║
║   ██║  ██║██╔══╝      ██╔══██║██║   ██║██╔══╝  ██║╚██╗██║   ██║      ║
║   ██████╔╝███████╗    ██║  ██║╚██████╔╝███████╗██║ ╚████║   ██║      ║
║   ╚═════╝ ╚══════╝    ╚═╝  ╚═╝ ╚═════╝ ╚══════╝╚═╝  ╚═══╝   ╚═╝      ║
║                                                                      ║
║   Data Engineering Schema Change Automation                          ║
║                                                                      ║
╚══════════════════════════════════════════════════════════════════════╝
""")


def check_dependencies():
    """Check and install required dependencies."""
    print("Checking dependencies...")

    required = ['fastapi', 'uvicorn', 'streamlit', 'requests']
    missing = []

    for pkg in required:
        try:
            __import__(pkg)
        except ImportError:
            missing.append(pkg)

    if missing:
        print(f"Installing missing packages: {', '.join(missing)}")
        subprocess.run([
            sys.executable, '-m', 'pip', 'install', '-q',
            'fastapi', 'uvicorn[standard]', 'streamlit', 'requests', 'python-multipart'
        ])
        print("Dependencies installed!")
    else:
        print("All dependencies OK!")


def start_ui():
    """Start the web UI (API + Streamlit)."""
    global API_PORT, UI_PORT

    print_banner()
    check_dependencies()

    print("\nStarting DE Agent Web UI...\n")

    # Check for port conflicts and offer to kill existing processes
    if is_port_in_use(API_PORT) or is_port_in_use(UI_PORT):
        print(f"Port {API_PORT} or {UI_PORT} is already in use.")
        response = input("Kill existing processes and continue? [Y/n]: ").strip().lower()
        if response != 'n':
            print("Killing existing processes...")
            kill_existing_processes()
            time.sleep(1)
        else:
            # Find alternative ports
            API_PORT = find_free_port(8000)
            UI_PORT = find_free_port(8501)
            print(f"Using alternative ports: API={API_PORT}, UI={UI_PORT}")

    api_process = None
    ui_process = None

    def cleanup(sig=None, frame=None):
        print("\n\nShutting down...")
        if api_process:
            api_process.terminate()
            try:
                api_process.wait(timeout=3)
            except:
                api_process.kill()
        if ui_process:
            ui_process.terminate()
            try:
                ui_process.wait(timeout=3)
            except:
                ui_process.kill()
        sys.exit(0)

    signal.signal(signal.SIGINT, cleanup)
    signal.signal(signal.SIGTERM, cleanup)

    try:
        # Start API server
        print(f"Starting API server on http://localhost:{API_PORT}...")
        api_process = subprocess.Popen(
            [sys.executable, '-m', 'uvicorn', 'api.server:app',
             '--host', '0.0.0.0', '--port', str(API_PORT)]
        )

        # Wait for API to be ready
        time.sleep(3)

        # Check if API started
        if api_process.poll() is not None:
            print("ERROR: API server failed to start!")
            return 1

        # Verify API is responding
        import socket
        for _ in range(10):
            try:
                with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                    s.settimeout(1)
                    if s.connect_ex(('localhost', API_PORT)) == 0:
                        print("API server started!")
                        break
            except:
                pass
            time.sleep(0.5)
        else:
            print("WARNING: API server may not be responding yet")

        # Update UI to use correct API port
        os.environ['DE_AGENT_API_PORT'] = str(API_PORT)

        # Start Streamlit UI
        print(f"Starting Streamlit UI on http://localhost:{UI_PORT}...")
        ui_process = subprocess.Popen(
            [sys.executable, '-m', 'streamlit', 'run', 'ui/app.py',
             '--server.port', str(UI_PORT),
             '--server.headless', 'true',
             '--browser.gatherUsageStats', 'false'],
            env={**os.environ, 'DE_AGENT_API_PORT': str(API_PORT)}
        )

        time.sleep(3)

        print(f"""
╔══════════════════════════════════════════════════════════════════════╗
║  DE Agent is running!                                                ║
╠══════════════════════════════════════════════════════════════════════╣
║                                                                      ║
║  Web UI:     http://localhost:{UI_PORT:<5}                                  ║
║  API Docs:   http://localhost:{API_PORT}/docs                              ║
║                                                                      ║
║  Press Ctrl+C to stop                                                ║
╚══════════════════════════════════════════════════════════════════════╝
""")

        # Try to open browser
        try:
            import webbrowser
            webbrowser.open(f'http://localhost:{UI_PORT}')
        except:
            pass

        # Wait for processes
        while True:
            time.sleep(1)
            if api_process.poll() is not None or ui_process.poll() is not None:
                break

    except Exception as e:
        print(f"Error: {e}")
        cleanup()
        return 1

    cleanup()
    return 0


def run_console():
    """Run DE Agent in console mode."""
    print_banner()

    print("""
Console Mode - Interactive DE Agent

Options:
  1. Run with mapping file
  2. Run with sample mapping (demo)
  3. Exit

""")

    choice = input("Select option [1-3]: ").strip()

    if choice == '1':
        mapping_file = input("Enter path to mapping document JSON: ").strip()
        if not Path(mapping_file).exists():
            print(f"ERROR: File not found: {mapping_file}")
            return 1

        auto = input("Auto-approve all phases? [y/N]: ").strip().lower() == 'y'
        cr_id = input("Change Request ID (optional): ").strip() or None

        # Run the workflow
        from src.agents.orchestrator_agent import run_de_agent
        import json

        with open(mapping_file) as f:
            mapping_content = json.load(f)

        result = run_de_agent(
            mapping_content=mapping_content,
            change_request_id=cr_id,
            auto_approve=auto
        )

        print(f"\nWorkflow completed with status: {result.status}")
        return 0 if result.status == "completed" else 1

    elif choice == '2':
        # Demo with sample mapping
        print("\nRunning demo with sample mapping...")

        sample_mapping = {
            "metadata": {
                "change_id": "CR-DEMO-001",
                "description": "Demo: Add telematics columns",
                "requested_by": "Demo User",
                "priority": "medium"
            },
            "columns": [
                {
                    "column_name": "telematics_data",
                    "data_type": "VARIANT",
                    "description": "JSON data from vehicle telematics",
                    "operation": "ADD"
                },
                {
                    "column_name": "prior_claims_count",
                    "data_type": "NUMBER(10,0)",
                    "description": "Count of previous claims",
                    "operation": "ADD"
                }
            ],
            "target_tables": ["STAGE.CLAIMS", "DOMAIN.CLAIMS"],
            "procedures": ["SP_PROCESS_CLAIMS"]
        }

        from src.agents.orchestrator_agent import run_de_agent

        result = run_de_agent(
            mapping_content=sample_mapping,
            change_request_id="CR-DEMO-001",
            auto_approve=False
        )

        print(f"\nWorkflow completed with status: {result.status}")
        return 0 if result.status == "completed" else 1

    else:
        print("Exiting.")
        return 0


def show_help():
    """Show help message."""
    print("""
DE Agent - Data Engineering Schema Change Automation

Usage:
    python start.py [command]

Commands:
    ui          Start the web UI (default)
    console     Run in interactive console mode
    help        Show this help message

Examples:
    python start.py              # Start web UI
    python start.py ui           # Start web UI
    python start.py console      # Run in console

Web UI:
    - Upload mapping documents via browser
    - Visual phase progress tracking
    - Click to approve/reject each phase
    - Download generated SQL files

Console Mode:
    - Interactive command-line interface
    - Run with custom mapping files
    - Demo mode with sample data

For more information, see docs/README.md
""")


def main():
    """Main entry point."""
    args = sys.argv[1:] if len(sys.argv) > 1 else ['ui']

    command = args[0].lower() if args else 'ui'

    if command in ['ui', 'web', 'start']:
        return start_ui()
    elif command in ['console', 'cli', 'terminal']:
        return run_console()
    elif command in ['help', '-h', '--help']:
        show_help()
        return 0
    else:
        print(f"Unknown command: {command}")
        show_help()
        return 1


if __name__ == '__main__':
    sys.exit(main())
