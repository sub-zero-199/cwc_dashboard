"""
Background Monitoring Script
Run hourly, only between 12:00-18:00
"""

import concurrent.futures
import re
import time
import logging
from datetime import datetime

import subprocess

import pandas as pd
import paramiko

from config import *
from database import db
from monitoring import monitor
from utils import get_site_camera_labels, resolve_credentials

logger = logging.getLogger(__name__)

def should_run():
    """Check if current time is between 12:00 and 18:00"""
    current_hour = datetime.now().hour
    return 12 <= current_hour < 18

PING_REGEX = re.compile(r"time[=<]\s*([0-9.]+)\s*ms")


def ping_host(ip_address: str, timeout_seconds: int = 1):
    start = time.perf_counter()
    try:
        result = subprocess.run(
            ["ping", "-c", "1", "-W", str(timeout_seconds), ip_address],
            capture_output=True,
            text=True,
            check=False,
        )
    except Exception:
        return False, None

    success = result.returncode == 0
    latency_ms = None
    if success:
        match = PING_REGEX.search(result.stdout)
        if match:
            latency_ms = float(match.group(1))
        else:
            latency_ms = (time.perf_counter() - start) * 1000
    return success, latency_ms


def check_cameras_via_ssh(site_row):
    """Check camera status via SSH with proper error handling"""
    camera_labels = get_site_camera_labels(site_row)
    if not camera_labels:
        return

    username, password = resolve_credentials(site_row)
    ssh = None
    try:
        ssh = paramiko.SSHClient()
        ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        ssh.connect(
            site_row["zerotier_ip"],
            username=username,
            password=password,
            timeout=SSH_TIMEOUT,
            banner_timeout=SSH_TIMEOUT,
        )
    except paramiko.AuthenticationException as e:
        logger.warning(f"SSH auth failed for {site_row['site_name']}: {e}")
        for camera_label in camera_labels:
            try:
                db.log_camera_ping(site_row["id"], camera_label, False)
            except Exception as db_err:
                logger.error(f"Error logging camera ping: {db_err}")
        return
    except (paramiko.SSHException, OSError, TimeoutError) as e:
        logger.debug(f"SSH connection failed for {site_row['site_name']}: {e}")
        for camera_label in camera_labels:
            try:
                db.log_camera_ping(site_row["id"], camera_label, False)
            except Exception as db_err:
                logger.error(f"Error logging camera ping: {db_err}")
        return
    except Exception as e:
        logger.error(f"Unexpected error connecting to {site_row['site_name']}: {e}", exc_info=True)
        for camera_label in camera_labels:
            try:
                db.log_camera_ping(site_row["id"], camera_label, False)
            except Exception as db_err:
                logger.error(f"Error logging camera ping: {db_err}")
        return

    try:
        for camera_label in camera_labels:
            cam_ip = CAMERA_IP_MAP.get(camera_label)
            if not cam_ip:
                continue
            cmd = f"ping -c 1 -W 2 {cam_ip}"
            success = False
            try:
                stdin, stdout, stderr = ssh.exec_command(cmd, timeout=SSH_TIMEOUT)
                exit_status = stdout.channel.recv_exit_status()
                success = exit_status == 0
            except Exception as e:
                logger.debug(f"Camera ping failed for {camera_label} at {site_row['site_name']}: {e}")
                success = False
            
            try:
                db.log_camera_ping(site_row["id"], camera_label, success)
            except Exception as db_err:
                logger.error(f"Error logging camera ping for {camera_label}: {db_err}")
    finally:
        if ssh:
            try:
                ssh.close()
            except Exception:
                pass


def process_site(site_row, force_speedtest=False):
    """Worker function to test a site (without speed test) and persist the result."""
    site = site_row.copy()
    site_id = site["id"]
    site_name = site["site_name"]
    ip = site["zerotier_ip"]
    print(f"\n  Testing: {site_name} ({ip})")

    try:
        result = monitor.test_site(site, run_speed_test=force_speedtest)
        
        # Clear old results and add new one in transaction-like manner
        try:
            db.clear_monitoring_results(site_id)
            db.add_monitoring_result(
                site_id=result["site_id"],
                ssh_status=result["ssh_status"],
                ping_ms=result["ping_ms"],
                download_mbps=result["download_mbps"],
                upload_mbps=result["upload_mbps"],
                response_time_sec=result["response_time_sec"],
            )
        except Exception as db_err:
            logger.error(f"Database error for {site_name}: {db_err}", exc_info=True)
            raise
        
        # Update site status - single update with all fields
        connection_type = result.get("connection_type")
        update_fields = {"ssh_status_manual": result["ssh_status"]}
        if connection_type and connection_type != "UNKNOWN":
            update_fields["type"] = connection_type
        
        try:
            db.update_site(site_id=site_id, **update_fields)
        except Exception as db_err:
            logger.error(f"Error updating site {site_name}: {db_err}", exc_info=True)
        
        status_line = f"    Status: {result['ssh_status']}"
        payload = None
        if result["ssh_status"] in ("ACCESSIBLE", "ACCESSIBLE BUT TOO SLOW"):
            payload = {
                "site_id": site_id,
                "site_name": site_name,
                "ip": ip,
                "site_dict": site.to_dict(),
            }
        
        # Check cameras if accessible
        if result["ssh_status"] in ("ACCESSIBLE", "ACCESSIBLE BUT TOO SLOW"):
            try:
                check_cameras_via_ssh(site)
            except Exception as cam_err:
                logger.error(f"Error checking cameras for {site_name}: {cam_err}", exc_info=True)

        if force_speedtest:
            payload = None

        return site_name, True, status_line, payload
    except Exception as exc:
        error_msg = f"    Error: {exc}"
        logger.error(f"Error processing site {site_name}: {exc}", exc_info=True)
        print(error_msg)
        
        # Fallback: try basic ping
        try:
            _, fallback_latency = ping_host(ip)
        except Exception as ping_err:
            logger.debug(f"Fallback ping failed for {ip}: {ping_err}")
            fallback_latency = None
        
        # Update database with fallback result
        try:
            db.clear_monitoring_results(site_id)
            db.add_monitoring_result(
                site_id=site_id,
                ssh_status="NOT ACCESSIBLE",
                ping_ms=fallback_latency,
                download_mbps=None,
                upload_mbps=None,
                response_time_sec=None,
            )
            db.update_site(
                site_id=site_id,
                ssh_status_manual="NOT ACCESSIBLE",
            )
        except Exception as db_err:
            logger.error(f"Error updating fallback result for {site_name}: {db_err}", exc_info=True)
        
        return site_name, False, error_msg, None


def run_speed_test_job(payload):
    """Run speed test job with proper error handling"""
    site_dict = payload["site_dict"]
    site_id = payload["site_id"]
    site_name = payload["site_name"]
    ip = payload["ip"]

    username, password = resolve_credentials(site_dict)
    try:
        ping, download, upload = monitor.run_speed_test(ip, username, password)
        try:
            db.update_latest_monitoring_result(
                site_id,
                ping_ms=ping,
                download_mbps=download,
                upload_mbps=upload,
            )
        except Exception as db_err:
            logger.error(f"Error updating speed test results for {site_name}: {db_err}", exc_info=True)
            raise
        
        lines = []
        if ping is not None:
            lines.append(f"    Speedtest Ping: {ping:.1f} ms")
        if download is not None:
            lines.append(f"    Download: {download:.2f} Mbps")
        if upload is not None:
            lines.append(f"    Upload: {upload:.2f} Mbps")
        detail = "\n".join(lines) if lines else "    Speedtest completed."
        return site_name, True, detail
    except Exception as exc:
        msg = f"    Speedtest failed: {exc}"
        logger.error(f"Speedtest failed for {site_name}: {exc}", exc_info=True)
        print(msg)
        return site_name, False, msg


def monitor_all_sites(max_workers=None, target_sites=None, force_speedtest=False):
    """Monitor all enabled sites using fast SSH checks followed by throttled speed tests."""
    sites = db.get_all_sites(enabled_only=True)
    if target_sites:
        sites = sites[sites["site_name"].isin(target_sites)]

    if sites.empty:
        print("No sites to monitor")
        return

    print(f"\n[{datetime.now()}] Starting monitoring cycle...")
    worker_count = max_workers or MAX_MONITOR_WORKERS
    worker_count = max(1, min(worker_count, len(sites)))
    print(f"Total sites: {len(sites)} (SSH workers: {worker_count})")

    speedtest_targets = []

    with concurrent.futures.ThreadPoolExecutor(max_workers=worker_count) as executor:
        futures = [executor.submit(process_site, site, force_speedtest) for _, site in sites.iterrows()]
        for future in concurrent.futures.as_completed(futures):
            site_name, success, details, payload = future.result()
            prefix = "✅" if success else "❌"
            print(f"{prefix} {site_name}")
            if details:
                print(details)
            if payload and not force_speedtest:
                speedtest_targets.append(payload)

    if speedtest_targets and MAX_SPEEDTEST_WORKERS > 0:
        speed_workers = max(1, min(MAX_SPEEDTEST_WORKERS, len(speedtest_targets)))
        print(f"\n[{datetime.now()}] Running speed tests for {len(speedtest_targets)} sites (workers: {speed_workers})")
        with concurrent.futures.ThreadPoolExecutor(max_workers=speed_workers) as executor:
            futures = [executor.submit(run_speed_test_job, payload) for payload in speedtest_targets]
            for future in concurrent.futures.as_completed(futures):
                site_name, success, details = future.result()
                prefix = "🚀" if success else "⚠️"
                print(f"{prefix} {site_name}")
                if details:
                    print(details)
    else:
        print("\nNo sites qualified for speed tests or speed tests disabled.")

    print(f"\n[{datetime.now()}] Monitoring cycle completed")

def main():
    print("="*70)
    print("BACKGROUND SITE MONITORING (12:00-18:00 ONLY)")
    print("="*70)
    print(f"Started at: {datetime.now()}")
    print("="*70)
    
    if should_run():
        monitor_all_sites()
    else:
        print(f"Outside monitoring window (12:00-18:00)")
        print(f"Current time: {datetime.now().strftime('%H:%M:%S')}")

if __name__ == "__main__":
    main()
