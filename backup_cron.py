import os
import shutil
import time
import json
import subprocess
import threading
from datetime import datetime, timedelta

def dump_recent_errors(base_dir):
    """
    Extracts explicit error trends, exception payloads, and execution tracebacks
    from the local development workspace logs spanning the last 48 hours.
    """
    logs_dir = os.path.join(base_dir, "logs")
    os.makedirs(logs_dir, exist_ok=True)
    log_file_path = os.path.join(logs_dir, "error_log.txt")
    
    print("[Cron Automation] Aggregating error logs for the last 48 hours...")
    
    error_payloads = []
    threshold_time = datetime.now() - timedelta(hours=48)
    
    # 1. Read directly from the active Git history log state for code faults
    try:
        # Formats output to read: Hash | Commit Message
        git_cmd = ["git", "log", f"--since=48.hours", "--pretty=format:%h - %an: %s"]
        git_output = subprocess.check_output(git_cmd, cwd=base_dir, text=True, stderr=subprocess.DEVNULL)
        if git_output:
            for line in git_output.splitlines():
                if any(x in line.lower() for x in ["fix", "error", "fail", "bug", "crash", "operational"]):
                    error_payloads.append(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Code Evolution Fault Tracker: {line}")
    except Exception:
        pass

    # 2. Extract SQLite or Routing errors embedded in operational log layers
    possible_source_logs = [
        os.path.join(base_dir, "app.log"),
        os.path.join(base_dir, ".antigravity", "history.log")
    ]
    
    for log_path in possible_source_logs:
        if os.path.exists(log_path):
            try:
                with open(log_path, "r", errors="ignore") as f:
                    lines = f.readlines()
                # Target the tail of the log records to find recent 48h data signatures
                for line in lines[-500:]: 
                    if any(err in line for err in ["OperationalError", "IntegrityError", "500 (INTERNAL SERVER ERROR)", "Traceback"]):
                        error_payloads.append(f"Operational Event Frame: {line.strip()}")
            except Exception:
                pass

    # Compile the final report text file (overwriting the old log)
    with open(log_file_path, "w") as log_file:
        log_file.write("====================================================================\n")
        log_file.write(f"KOTODAMA CRON ENGINE — ERROR TRACKING LOG (PAST 48 HOURS)\n")
        log_file.write(f"Generated At: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} (Refreshes Hourly)\n")
        log_file.write("====================================================================\n\n")
        
        if error_payloads:
            # Drop duplicates while keeping order to prevent file bloat
            seen = set()
            for payload in error_payloads:
                if payload not in seen:
                    log_file.write(f"{payload}\n")
                    seen.add(payload)
        else:
            log_file.write("Clean Record: No critical database exceptions or routing crashes detected in the last 48 hours.\n")
            
    print(f"[Cron Automation] Clean error snapshot written to {log_file_path}")


def run_vessel_backups(base_dir):
    """Scans and backs up active isolated databases for all provisioned vessels."""
    instances_dir = os.path.join(base_dir, "instances")
    config_path = os.path.join(base_dir, "config.json")
    
    if not os.path.exists(config_path):
        print("[Cron Backup] Error: master config.json not found.")
        return

    try:
        with open(config_path, "r") as f:
            config_data = json.load(f)
        
        vessels = config_data.get("vessels", [])
        if not vessels and "vessel_slug" in config_data:
            vessels = [config_data]

        for vessel in vessels:
            slug = vessel.get("slug") or vessel.get("vessel_slug")
            if not slug:
                continue

            vessel_folder = os.path.join(instances_dir, slug)
            db_file = os.path.join(vessel_folder, f"{slug}.db")
            backup_dir = os.path.join(vessel_folder, "db_backups")
            backup_file = os.path.join(backup_dir, f"{slug}_backup.db")

            if os.path.exists(db_file):
                os.makedirs(backup_dir, exist_ok=True)
                shutil.copy2(db_file, backup_file)
                print(f"[Cron Backup] Successfully updated backup for vessel: {slug}")
            else:
                print(f"[Cron Backup] Warning: Source DB {db_file} not found. Skipping.")

    except Exception as e:
        print(f"[Cron Backup] Runtime Exception encountered: {e}")


def start_backup_scheduler():
    """Spins up an isolated daemon thread running every 1 hour loop."""
    base_dir = os.path.dirname(os.path.abspath(__file__))
    
    def loop():
        # Short sleep to allow the primary WSGI server block to claim its socket port
        time.sleep(5) 
        while True:
            print("\n⏰ [Cron Automation] Initiating hourly sync loop...")
            
            # 1. Execute Database Backups
            run_vessel_backups(base_dir)
            
            # 2. Extract and overwrite the 48-Hour log file
            dump_recent_errors(base_dir)
            
            # Sleep for exactly 1 hour (3600 seconds)
            time.sleep(3600)

    backup_thread = threading.Thread(target=loop, daemon=True)
    backup_thread.start()