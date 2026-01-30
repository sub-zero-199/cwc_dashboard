"""
Daily Automatic Scheduler for Monitoring and Camera Refresh
Automatically starts at 11 AM and refreshes all sites until completion (must finish by 5 PM)
Optimized for 200+ sites
"""

import threading
import time
import logging
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

from config import BASE_DIR
from database import db

logger = logging.getLogger(__name__)

# Schedule window: 11 AM to 5 PM (6 hours = 360 minutes)
SCHEDULE_START_HOUR = 11  # 11 AM
SCHEDULE_END_HOUR = 17    # 5 PM
WINDOW_DURATION_MINUTES = (SCHEDULE_END_HOUR - SCHEDULE_START_HOUR) * 60  # 360 minutes

# Track if daily tasks have been run today
_last_run_date = None
_scheduler_running = False
_scheduler_thread = None
_refresh_in_progress = False


def is_within_schedule_window():
    """Check if current time is within the schedule window (11 AM to 5 PM)"""
    current_hour = datetime.now().hour
    return SCHEDULE_START_HOUR <= current_hour < SCHEDULE_END_HOUR


def has_run_today():
    """Check if daily tasks have already been run today"""
    global _last_run_date
    today = datetime.now().date()
    if _last_run_date == today:
        return True
    return False


def mark_run_complete():
    """Mark that daily tasks have been completed today"""
    global _last_run_date
    _last_run_date = datetime.now().date()


def get_time_until_11am():
    """Calculate seconds until 11 AM today (or 0 if past 11 AM)"""
    now = datetime.now()
    target_time = now.replace(hour=SCHEDULE_START_HOUR, minute=0, second=0, microsecond=0)
    
    # If 11 AM has passed today, return 0 (start immediately)
    if now >= target_time:
        return 0
    
    # Calculate seconds until 11 AM
    delta = target_time - now
    return delta.total_seconds()


def get_remaining_time_minutes():
    """Get remaining minutes until 5 PM"""
    now = datetime.now()
    end_time = now.replace(hour=SCHEDULE_END_HOUR, minute=0, second=0, microsecond=0)
    
    if now >= end_time:
        return 0
    
    delta = end_time - now
    return delta.total_seconds() / 60


def refresh_all_sites_monitoring_batch():
    """Refresh monitoring for all sites in batch (optimized for 200+ sites)"""
    try:
        script_path = BASE_DIR / "manual_refresh.py"
        if not script_path.exists():
            logger.error(f"Monitoring script not found: {script_path}")
            return False
        
        # Use batch processing (no --site argument = all sites)
        # The script internally uses parallel processing for efficiency
        result = subprocess.run(
            [sys.executable, str(script_path)],
            capture_output=True,
            text=True,
            check=False,
            cwd=str(BASE_DIR),
            timeout=7200,  # 2 hour timeout for all sites (optimized for 200+ sites)
        )
        
        if result.returncode == 0:
            logger.info("✅ Monitoring refresh completed for all sites")
            return True
        else:
            logger.warning(f"⚠️ Monitoring refresh completed with errors (code: {result.returncode})")
            return False
            
    except subprocess.TimeoutExpired:
        logger.error("❌ Monitoring refresh timed out")
        return False
    except Exception as exc:
        logger.error(f"❌ Error refreshing monitoring: {exc}")
        return False


def refresh_all_sites_cameras_batch():
    """Refresh cameras for all sites in batch (optimized for 200+ sites)"""
    try:
        script_path = BASE_DIR / "camera_capture.py"
        if not script_path.exists():
            logger.error(f"Camera capture script not found: {script_path}")
            return False
        
        # Use batch processing (no --site argument = all sites)
        result = subprocess.run(
            [sys.executable, str(script_path)],
            capture_output=True,
            text=True,
            check=False,
            cwd=str(BASE_DIR),
            timeout=7200,  # 2 hour timeout for all sites (optimized for 200+ sites)
        )
        
        if result.returncode == 0:
            logger.info("✅ Camera refresh completed for all sites")
            return True
        else:
            logger.warning(f"⚠️ Camera refresh completed with errors (code: {result.returncode})")
            return False
            
    except subprocess.TimeoutExpired:
        logger.error("❌ Camera refresh timed out")
        return False
    except Exception as exc:
        logger.error(f"❌ Error refreshing cameras: {exc}")
        return False


def run_daily_tasks():
    """Run all daily tasks - refresh all sites (monitoring then cameras)"""
    global _refresh_in_progress
    
    if _refresh_in_progress:
        logger.warning("Daily refresh already in progress, skipping...")
        return
    
    _refresh_in_progress = True
    
    try:
        # Get all enabled sites
        sites = db.get_all_sites(enabled_only=True)
        if sites.empty:
            logger.info("No enabled sites found for daily refresh")
            mark_run_complete()
            return
        
        total_sites = len(sites)
        logger.info("=" * 70)
        logger.info("STARTING DAILY AUTOMATIC REFRESH")
        logger.info(f"Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        logger.info(f"Total sites to refresh: {total_sites}")
        logger.info(f"Started at: {SCHEDULE_START_HOUR}:00 (11 AM), must complete by {SCHEDULE_END_HOUR}:00 (5 PM)")
        logger.info("=" * 70)
        
        start_time = datetime.now()
        remaining_time = get_remaining_time_minutes()
        
        logger.info(f"Available time: {remaining_time:.1f} minutes (until 5 PM)")
        logger.info("Using optimized batch processing for efficiency...")
        logger.info("")
        
        # Step 1: Refresh monitoring for all sites (batch processing)
        logger.info("=" * 70)
        logger.info("STEP 1/2: REFRESHING MONITORING FOR ALL SITES")
        logger.info("=" * 70)
        
        monitoring_start = datetime.now()
        monitoring_success = refresh_all_sites_monitoring_batch()
        monitoring_duration = (datetime.now() - monitoring_start).total_seconds() / 60
        
        logger.info(f"Monitoring refresh completed in {monitoring_duration:.1f} minutes")
        logger.info("")
        
        # Check remaining time before starting cameras
        remaining = get_remaining_time_minutes()
        if remaining < 30:
            logger.warning(f"⚠️ WARNING: Only {remaining:.1f} minutes remaining for camera refresh!")
        if remaining < 10:
            logger.error(f"❌ CRITICAL: Only {remaining:.1f} minutes left! May not complete camera refresh.")
        
        # Step 2: Refresh cameras for all sites (batch processing)
        logger.info("=" * 70)
        logger.info("STEP 2/2: REFRESHING CAMERAS FOR ALL SITES")
        logger.info("=" * 70)
        
        camera_start = datetime.now()
        camera_success = refresh_all_sites_cameras_batch()
        camera_duration = (datetime.now() - camera_start).total_seconds() / 60
        
        logger.info(f"Camera refresh completed in {camera_duration:.1f} minutes")
        
        # Calculate total time taken
        end_time = datetime.now()
        duration = (end_time - start_time).total_seconds() / 60
        
        # Mark as complete
        mark_run_complete()
        
        remaining_after = get_remaining_time_minutes()
        
        logger.info("=" * 70)
        logger.info("DAILY AUTOMATIC REFRESH COMPLETED")
        logger.info(f"Finished at: {end_time.strftime('%Y-%m-%d %H:%M:%S')}")
        logger.info(f"Total duration: {duration:.1f} minutes")
        logger.info(f"Time remaining until 5 PM: {remaining_after:.1f} minutes")
        logger.info(f"Monitoring: {'✅ Success' if monitoring_success else '⚠️ Completed with errors'}")
        logger.info(f"Cameras: {'✅ Success' if camera_success else '⚠️ Completed with errors'}")
        logger.info("=" * 70)
        
    except Exception as exc:
        logger.error(f"Error during daily tasks execution: {exc}", exc_info=True)
    finally:
        _refresh_in_progress = False


def scheduler_loop():
    """Main scheduler loop - waits until 11 AM, then runs refresh"""
    global _scheduler_running
    
    logger.info("Daily scheduler started")
    logger.info(f"Schedule: Starts at {SCHEDULE_START_HOUR}:00 (11 AM), must complete by {SCHEDULE_END_HOUR}:00 (5 PM)")
    
    while _scheduler_running:
        try:
            # Check if day has changed (reset flag for new day)
            global _last_run_date
            current_date = datetime.now().date()
            if _last_run_date and _last_run_date < current_date:
                _last_run_date = None
                logger.info(f"New day detected. Reset daily run flag. Date: {current_date}")
            
            # Check if we're in the schedule window and haven't run today
            if is_within_schedule_window() and not has_run_today():
                # We're in the window and haven't run - start immediately
                run_daily_tasks()
            else:
                # Calculate time until 11 AM
                seconds_until_11am = get_time_until_11am()
                
                if seconds_until_11am > 0:
                    # Wait until 11 AM
                    hours = int(seconds_until_11am // 3600)
                    minutes = int((seconds_until_11am % 3600) // 60)
                    logger.info(f"Waiting until 11 AM... ({hours}h {minutes}m remaining)")
                    
                    # Wait in smaller chunks to check for shutdown
                    wait_chunks = int(seconds_until_11am // 60) + 1  # Check every minute
                    for _ in range(wait_chunks):
                        if not _scheduler_running:
                            break
                        time.sleep(min(60, seconds_until_11am))
                        seconds_until_11am = get_time_until_11am()
                        if seconds_until_11am <= 0:
                            break
                else:
                    # Past 11 AM but either already ran or outside window
                    # Check every 5 minutes
                    time.sleep(300)  # 5 minutes
                    
        except Exception as exc:
            logger.error(f"Error in scheduler loop: {exc}", exc_info=True)
            time.sleep(60)  # Wait 1 minute before retrying on error


def start_scheduler():
    """Start the daily scheduler in a background thread"""
    global _scheduler_running, _scheduler_thread
    
    if _scheduler_running:
        logger.warning("Scheduler is already running")
        return
    
    _scheduler_running = True
    _scheduler_thread = threading.Thread(target=scheduler_loop, daemon=True, name="DailyScheduler")
    _scheduler_thread.start()
    logger.info("Daily scheduler thread started successfully")


def stop_scheduler():
    """Stop the daily scheduler"""
    global _scheduler_running, _scheduler_thread
    
    if not _scheduler_running:
        return
    
    _scheduler_running = False
    if _scheduler_thread:
        _scheduler_thread.join(timeout=5)
    logger.info("Daily scheduler stopped")


def get_scheduler_status():
    """Get current scheduler status information"""
    global _scheduler_running, _last_run_date, _refresh_in_progress
    
    status = {
        "running": _scheduler_running,
        "refresh_in_progress": _refresh_in_progress,
        "last_run_date": _last_run_date,
        "has_run_today": has_run_today(),
        "within_window": is_within_schedule_window(),
        "time_until_11am": get_time_until_11am(),
        "remaining_time": get_remaining_time_minutes() if is_within_schedule_window() else None,
    }
    return status


if __name__ == "__main__":
    # For testing: run scheduler directly
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    
    print("Daily Scheduler - Test Mode")
    print(f"Schedule: Starts at {SCHEDULE_START_HOUR}:00 (11 AM), must complete by {SCHEDULE_END_HOUR}:00 (5 PM)")
    print(f"Current time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"Within window: {is_within_schedule_window()}")
    print(f"Has run today: {has_run_today()}")
    print("\nStarting scheduler (press Ctrl+C to stop)...")
    
    try:
        start_scheduler()
        # Keep main thread alive
        while True:
            time.sleep(60)
    except KeyboardInterrupt:
        print("\nStopping scheduler...")
        stop_scheduler()
        print("Scheduler stopped.")
