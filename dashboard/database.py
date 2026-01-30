"""
Database operations
"""

import json
import sqlite3
import logging
import re
from datetime import datetime
from contextlib import contextmanager
from typing import Optional, Dict, Any, List, Tuple

import pandas as pd
from config import DATABASE_FILE, CAMERA_NAMES

logger = logging.getLogger(__name__)


def _sanitize_camera_labels(labels):
    valid = []
    for label in labels or []:
        if label in CAMERA_NAMES and label not in valid:
            valid.append(label)
    return valid


def serialize_camera_config(labels):
    return json.dumps(_sanitize_camera_labels(labels))


def parse_camera_config(raw):
    if not raw:
        return []
    try:
        data = json.loads(raw)
    except (TypeError, json.JSONDecodeError):
        return []
    if isinstance(data, list):
        return _sanitize_camera_labels(data)
    return []


class Database:
    def __init__(self):
        self.db_file = DATABASE_FILE
        self.init_database()

    @staticmethod
    def _normalize_site_id(site_id):
        try:
            return int(site_id)
        except (TypeError, ValueError):
            return site_id
    
    @staticmethod
    def _validate_ip(ip_address: str) -> bool:
        """Validate IP address format (basic validation)"""
        if not ip_address or not isinstance(ip_address, str):
            return False
        ip_pattern = r'^(\d{1,3}\.){3}\d{1,3}$'
        if not re.match(ip_pattern, ip_address.strip()):
            return False
        parts = ip_address.strip().split('.')
        return all(0 <= int(part) <= 255 for part in parts)
    
    @contextmanager
    def _get_connection(self):
        """Context manager for database connections with proper cleanup"""
        conn = None
        try:
            conn = sqlite3.connect(self.db_file, check_same_thread=False)
            yield conn
        except Exception as e:
            if conn:
                conn.rollback()
            logger.error(f"Database error: {e}", exc_info=True)
            raise
        finally:
            if conn:
                conn.close()
    
    def get_connection(self):
        """Legacy method - use _get_connection context manager for new code"""
        return sqlite3.connect(self.db_file, check_same_thread=False)
    
    def init_database(self):
        conn = self.get_connection()
        cursor = conn.cursor()
        
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS sites (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                site_name TEXT UNIQUE NOT NULL,
                zerotier_ip TEXT NOT NULL,
                ssh_username TEXT,
                ssh_password TEXT,
                router_configured BOOLEAN DEFAULT 0,
                latest_code_update TEXT,
                type TEXT,
                ssh_status_manual TEXT DEFAULT 'ACCESSIBLE',
                remarks TEXT DEFAULT '',
                enabled BOOLEAN DEFAULT 1,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS monitoring_results (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                site_id INTEGER NOT NULL,
                ssh_status TEXT NOT NULL,
                ping_ms REAL,
                download_mbps REAL,
                upload_mbps REAL,
                response_time_sec REAL,
                checked_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (site_id) REFERENCES sites(id)
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS site_ping_health (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                site_id INTEGER NOT NULL,
                success INTEGER NOT NULL,
                latency_ms REAL,
                checked_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (site_id) REFERENCES sites(id)
            )
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_site_ping_site_time
            ON site_ping_health (site_id, checked_at)
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS camera_ping_health (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                site_id INTEGER NOT NULL,
                camera_label TEXT NOT NULL,
                success INTEGER NOT NULL,
                checked_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (site_id) REFERENCES sites(id)
            )
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_camera_ping_site_time
            ON camera_ping_health (site_id, camera_label, checked_at)
        """)
        
        # Add indexes for performance
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_monitoring_results_site_time
            ON monitoring_results (site_id, checked_at DESC)
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_monitoring_results_checked_at
            ON monitoring_results (checked_at DESC)
        """)
        
        # Ensure remarks column exists for legacy databases
        cursor.execute("PRAGMA table_info(sites)")
        columns = [row[1] for row in cursor.fetchall()]
        if 'remarks' not in columns:
            cursor.execute("ALTER TABLE sites ADD COLUMN remarks TEXT DEFAULT ''")
        if 'ssh_status_manual' not in columns:
            cursor.execute("ALTER TABLE sites ADD COLUMN ssh_status_manual TEXT DEFAULT 'ACCESSIBLE'")
        if 'camera_count' not in columns:
            cursor.execute("ALTER TABLE sites ADD COLUMN camera_count INTEGER DEFAULT 0")
        if 'camera_config' not in columns:
            cursor.execute("ALTER TABLE sites ADD COLUMN camera_config TEXT DEFAULT ''")
        
        conn.commit()
        conn.close()
    
    def add_site(self, site_name, zerotier_ip, ssh_username=None, ssh_password=None,
                 router_configured=False, latest_code_update="NO", site_type="UNKNOWN",
                 remarks="", camera_count=0, camera_config=None, ssh_status_manual="ACCESSIBLE"):
        """Add a new site with validation and transaction management"""
        if not site_name or not isinstance(site_name, str) or not site_name.strip():
            return False, "Site name is required"
        if not zerotier_ip or not isinstance(zerotier_ip, str):
            return False, "ZeroTier IP is required"
        if not self._validate_ip(zerotier_ip):
            return False, f"Invalid IP address format: {zerotier_ip}"
        
        # Validate camera_config if provided
        if camera_config is not None:
            try:
                parsed = parse_camera_config(camera_config)
                if not isinstance(parsed, list):
                    return False, "Invalid camera_config format"
            except Exception as e:
                return False, f"Invalid camera_config: {e}"
        
        with self._get_connection() as conn:
            cursor = conn.cursor()
            try:
                cursor.execute("""
                    INSERT INTO sites (site_name, zerotier_ip, ssh_username, ssh_password,
                                     router_configured, latest_code_update, type, ssh_status_manual,
                                     remarks, camera_count, camera_config)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (site_name.strip(), zerotier_ip.strip(), ssh_username, ssh_password,
                      router_configured, latest_code_update, site_type, ssh_status_manual,
                      remarks, camera_count,
                      camera_config if camera_config is not None else serialize_camera_config([])))
                conn.commit()
                logger.info(f"Site added: {site_name}")
                return True, "Site added successfully"
            except sqlite3.IntegrityError as e:
                logger.warning(f"Site already exists: {site_name}")
                return False, "Site name already exists"
            except Exception as e:
                logger.error(f"Error adding site {site_name}: {e}", exc_info=True)
                conn.rollback()
                return False, f"Database error: {str(e)}"
    
    def get_all_sites(self, enabled_only=True):
        """Get all sites with proper error handling"""
        try:
            with self._get_connection() as conn:
                query = "SELECT * FROM sites"
                if enabled_only:
                    query += " WHERE enabled = 1"
                query += " ORDER BY site_name"
                df = pd.read_sql_query(query, conn)
                return df
        except Exception as e:
            logger.error(f"Error getting all sites: {e}", exc_info=True)
            return pd.DataFrame()
    
    def get_site_by_id(self, site_id):
        """Get site by ID with error handling"""
        site_id = self._normalize_site_id(site_id)
        try:
            with self._get_connection() as conn:
                df = pd.read_sql_query("SELECT * FROM sites WHERE id = ?", conn, params=(site_id,))
                return df.iloc[0] if not df.empty else None
        except Exception as e:
            logger.error(f"Error getting site by ID {site_id}: {e}", exc_info=True)
            return None
    
    def get_site_by_name(self, site_name):
        """Get site by name with error handling"""
        if not site_name or not isinstance(site_name, str):
            return None
        try:
            with self._get_connection() as conn:
                df = pd.read_sql_query("SELECT * FROM sites WHERE site_name = ?", conn, params=(site_name,))
                return df.iloc[0] if not df.empty else None
        except Exception as e:
            logger.error(f"Error getting site by name {site_name}: {e}", exc_info=True)
            return None
    
    def update_site(self, site_id, **kwargs):
        """Update site with validation and transaction management"""
        if not kwargs:
            return
        site_id = self._normalize_site_id(site_id)
        
        # Validate and process camera_config
        if "camera_config" in kwargs:
            value = kwargs["camera_config"]
            if isinstance(value, list):
                kwargs["camera_config"] = serialize_camera_config(value)
            elif value is not None:
                try:
                    parse_camera_config(value)  # Validate format
                except Exception:
                    logger.warning(f"Invalid camera_config for site {site_id}, skipping")
                    kwargs.pop("camera_config")
        
        # Validate zerotier_ip if provided
        if "zerotier_ip" in kwargs:
            ip = kwargs["zerotier_ip"]
            if not self._validate_ip(ip):
                logger.warning(f"Invalid IP address {ip} for site {site_id}, skipping update")
                kwargs.pop("zerotier_ip")
        
        if "camera_count" in kwargs and kwargs["camera_count"] is None:
            kwargs["camera_count"] = 0
        
        if not kwargs:
            return
        
        with self._get_connection() as conn:
            cursor = conn.cursor()
            try:
                # Use parameterized query to prevent SQL injection
                set_clause = ", ".join([f"{key} = ?" for key in kwargs.keys()])
                values = list(kwargs.values()) + [site_id]
                cursor.execute(f"UPDATE sites SET {set_clause} WHERE id = ?", values)
                conn.commit()
                logger.debug(f"Site {site_id} updated: {list(kwargs.keys())}")
            except Exception as e:
                logger.error(f"Error updating site {site_id}: {e}", exc_info=True)
                conn.rollback()
                raise
    
    def delete_site(self, site_id):
        """Delete site and all related data with transaction management"""
        site_id = self._normalize_site_id(site_id)
        with self._get_connection() as conn:
            cursor = conn.cursor()
            try:
                # Delete all related data in a transaction
                cursor.execute("DELETE FROM camera_ping_health WHERE site_id = ?", (site_id,))
                cursor.execute("DELETE FROM site_ping_health WHERE site_id = ?", (site_id,))
                cursor.execute("DELETE FROM monitoring_results WHERE site_id = ?", (site_id,))
                cursor.execute("DELETE FROM sites WHERE id = ?", (site_id,))
                conn.commit()
                logger.info(f"Site {site_id} and all related data deleted")
            except Exception as e:
                logger.error(f"Error deleting site {site_id}: {e}", exc_info=True)
                conn.rollback()
                raise
    
    def add_monitoring_result(self, site_id, ssh_status, ping_ms=None,
                            download_mbps=None, upload_mbps=None, response_time_sec=None):
        """Add monitoring result with error handling"""
        site_id = self._normalize_site_id(site_id)
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    INSERT INTO monitoring_results 
                    (site_id, ssh_status, ping_ms, download_mbps, upload_mbps, response_time_sec)
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (site_id, ssh_status, ping_ms, download_mbps, upload_mbps, response_time_sec))
                conn.commit()
        except Exception as e:
            logger.error(f"Error adding monitoring result for site {site_id}: {e}", exc_info=True)
            raise
    
    def clear_monitoring_results(self, site_id):
        """Clear monitoring results for a site with error handling"""
        site_id = self._normalize_site_id(site_id)
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("DELETE FROM monitoring_results WHERE site_id = ?", (site_id,))
                conn.commit()
        except Exception as e:
            logger.error(f"Error clearing monitoring results for site {site_id}: {e}", exc_info=True)
            raise
    
    def get_latest_result(self, site_id):
        """Get latest monitoring result with error handling"""
        site_id = self._normalize_site_id(site_id)
        try:
            with self._get_connection() as conn:
                df = pd.read_sql_query("""
                    SELECT * FROM monitoring_results
                    WHERE site_id = ?
                    ORDER BY checked_at DESC
                    LIMIT 1
                """, conn, params=(site_id,))
                return df.iloc[0] if not df.empty else None
        except Exception as e:
            logger.error(f"Error getting latest result for site {site_id}: {e}", exc_info=True)
            return None
    
    def get_site_history(self, site_id, limit=10):
        """Get site monitoring history with error handling"""
        site_id = self._normalize_site_id(site_id)
        try:
            with self._get_connection() as conn:
                df = pd.read_sql_query("""
                    SELECT * FROM monitoring_results
                    WHERE site_id = ?
                    ORDER BY checked_at DESC
                    LIMIT ?
                """, conn, params=(site_id, limit))
                return df
        except Exception as e:
            logger.error(f"Error getting history for site {site_id}: {e}", exc_info=True)
            return pd.DataFrame()

    def log_ping_result(self, site_id, success, latency_ms=None):
        """Log ping result with error handling"""
        site_id = self._normalize_site_id(site_id)
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    "INSERT INTO site_ping_health (site_id, success, latency_ms) VALUES (?, ?, ?)",
                    (site_id, 1 if success else 0, latency_ms),
                )
                conn.commit()
        except Exception as e:
            logger.error(f"Error logging ping result for site {site_id}: {e}", exc_info=True)

    def log_camera_ping(self, site_id, camera_label, success):
        """Log camera ping result with error handling"""
        site_id = self._normalize_site_id(site_id)
        if not camera_label or not isinstance(camera_label, str):
            logger.warning(f"Invalid camera_label: {camera_label}")
            return
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    "INSERT INTO camera_ping_health (site_id, camera_label, success) VALUES (?, ?, ?)",
                    (site_id, camera_label, 1 if success else 0),
                )
                conn.commit()
        except Exception as e:
            logger.error(f"Error logging camera ping for site {site_id}, camera {camera_label}: {e}", exc_info=True)

    def get_latest_camera_statuses(self, site_id):
        """Get latest camera statuses with error handling"""
        site_id = self._normalize_site_id(site_id)
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    SELECT camera_label, success, checked_at
                    FROM (
                        SELECT camera_label, success, checked_at,
                               ROW_NUMBER() OVER (PARTITION BY camera_label ORDER BY checked_at DESC) AS rn
                        FROM camera_ping_health
                        WHERE site_id = ?
                    )
                    WHERE rn = 1
                    """,
                    (site_id,),
                )
                rows = cursor.fetchall()
                return {label: {"success": bool(success), "checked_at": checked_at} for label, success, checked_at in rows}
        except Exception as e:
            logger.error(f"Error getting camera statuses for site {site_id}: {e}", exc_info=True)
            return {}

    def update_latest_monitoring_result(self, site_id, **kwargs):
        """Update latest monitoring result with error handling"""
        if not kwargs:
            return
        site_id = self._normalize_site_id(site_id)
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    SELECT id FROM monitoring_results
                    WHERE site_id = ?
                    ORDER BY checked_at DESC
                    LIMIT 1
                    """,
                    (site_id,),
                )
                row = cursor.fetchone()
                if row:
                    record_id = row[0]
                    set_clause = ", ".join(f"{key} = ?" for key in kwargs.keys())
                    values = list(kwargs.values()) + [record_id]
                    cursor.execute(
                        f"UPDATE monitoring_results SET {set_clause} WHERE id = ?",
                        values,
                    )
                    conn.commit()
        except Exception as e:
            logger.error(f"Error updating monitoring result for site {site_id}: {e}", exc_info=True)
            raise

    def get_ping_stats_since(self, since_dt):
        """Get ping statistics since a date with error handling"""
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    SELECT site_id,
                           SUM(success) AS success_count,
                           COUNT(*) AS total_count
                    FROM site_ping_health
                    WHERE DATETIME(checked_at) >= DATETIME(?)
                    GROUP BY site_id
                    """,
                    (since_dt.isoformat(),),
                )
                rows = cursor.fetchall()
                return {
                    site_id: {"success": success_count or 0, "total": total_count or 0}
                    for site_id, success_count, total_count in rows
                }
        except Exception as e:
            logger.error(f"Error getting ping stats: {e}", exc_info=True)
            return {}


db = Database()
