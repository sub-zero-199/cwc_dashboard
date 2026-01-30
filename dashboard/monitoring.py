"""
SSH and Speed Test Monitoring
"""

import os
import paramiko
import time
import re
import json
import logging

import pandas as pd

from config import *

logger = logging.getLogger(__name__)

PING_LOSS_PATTERN = re.compile(r'([0-9]+)% packet loss')


class SiteMonitor:
    def test_ssh_connection(self, ip_address, username, password):
        """Test SSH connection with proper error handling"""
        ssh = None
        try:
            ssh = paramiko.SSHClient()
            ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
            
            start_time = time.time()
            ssh.connect(ip_address, username=username, password=password,
                      timeout=SSH_TIMEOUT, banner_timeout=SSH_TIMEOUT)
            response_time = time.time() - start_time
            
            stdin, stdout, stderr = ssh.exec_command('echo "test"', timeout=5)
            output = stdout.read().decode().strip()
            
            if response_time > SLOW_CONNECTION_THRESHOLD:
                return 'ACCESSIBLE BUT TOO SLOW', response_time
            else:
                return 'ACCESSIBLE', response_time
        except paramiko.AuthenticationException as e:
            logger.warning(f"SSH authentication failed for {ip_address}: {e}")
            return 'NOT ACCESSIBLE', None
        except paramiko.SSHException as e:
            logger.warning(f"SSH error for {ip_address}: {e}")
            return 'NOT ACCESSIBLE', None
        except (TimeoutError, OSError, Exception) as e:
            logger.debug(f"SSH connection failed for {ip_address}: {e}")
            return 'NOT ACCESSIBLE', None
        finally:
            if ssh:
                try:
                    ssh.close()
                except Exception:
                    pass
    
    def _exec_ssh_command(self, ssh, command, timeout):
        stdin, stdout, stderr = ssh.exec_command(command, timeout=timeout)
        exit_status = stdout.channel.recv_exit_status()
        out = stdout.read().decode(errors="ignore").strip()
        err = stderr.read().decode(errors="ignore").strip()
        return exit_status, out, err

    def _parse_speedtest_json(self, text):
        """Parse Ookla speedtest JSON output reliably."""
        if not text:
            return None
        
        # Try to find JSON block - it might be surrounded by other text
        json_start = text.find("{")
        json_end = text.rfind("}")
        if json_start == -1 or json_end == -1 or json_end < json_start:
            return None
        
        block = text[json_start: json_end + 1]
        try:
            data = json.loads(block)
        except json.JSONDecodeError:
            return None
        
        # Extract ping (latency in ms)
        ping = None
        ping_data = data.get('ping', {})
        if isinstance(ping_data, dict):
            ping = ping_data.get('latency')
        elif isinstance(ping_data, (int, float)):
            ping = ping_data
        
        # Extract download speed (bandwidth is in bytes/sec, convert to Mbps)
        download = None
        download_data = data.get('download', {})
        if isinstance(download_data, dict):
            download_bandwidth = download_data.get('bandwidth')
            if download_bandwidth is not None:
                # bandwidth is in bytes/sec, convert to Mbps: (bytes/sec * 8) / 1_000_000
                download = (float(download_bandwidth) * 8) / 1_000_000
            elif 'bytes' in download_data:
                # Alternative format: bytes and elapsed
                bytes_downloaded = download_data.get('bytes', 0)
                elapsed = download_data.get('elapsed', 1)
                if elapsed > 0:
                    download = (float(bytes_downloaded) * 8) / (elapsed * 1_000_000)
        
        # Extract upload speed (bandwidth is in bytes/sec, convert to Mbps)
        upload = None
        upload_data = data.get('upload', {})
        if isinstance(upload_data, dict):
            upload_bandwidth = upload_data.get('bandwidth')
            if upload_bandwidth is not None:
                # bandwidth is in bytes/sec, convert to Mbps: (bytes/sec * 8) / 1_000_000
                upload = (float(upload_bandwidth) * 8) / 1_000_000
            elif 'bytes' in upload_data:
                # Alternative format: bytes and elapsed
                bytes_uploaded = upload_data.get('bytes', 0)
                elapsed = upload_data.get('elapsed', 1)
                if elapsed > 0:
                    upload = (float(bytes_uploaded) * 8) / (elapsed * 1_000_000)
        
        # Return None if all values are None
        if ping is None and download is None and upload is None:
            return None
        
        return ping, download, upload

    def _parse_speedtest_simple(self, text):
        if not text:
            return None

        def extract(pattern):
            match = re.search(pattern, text, re.IGNORECASE)
            return float(match.group(1)) if match else None

        def extract_speed(pattern):
            match = re.search(pattern, text, re.IGNORECASE)
            if not match:
                return None
            value = float(match.group(1))
            unit = (match.group(2) or "").upper()
            factor = 1.0
            if unit.startswith("K"):
                factor = 0.001
            elif unit.startswith("G"):
                factor = 1000.0
            return value * factor

        ping = extract(r"Ping:\s*([0-9.]+)")
        download = extract_speed(r"Download:\s*([0-9.]+)\s*([KMG]?)bit/s")
        upload = extract_speed(r"Upload:\s*([0-9.]+)\s*([KMG]?)bit/s")
        if ping is None and download is None and upload is None:
            return None
        return ping, download, upload

    def _run_speedtest_cli_fallback(self, ssh):
        """Fallback: Try to parse simple text output from speedtest."""
        # Try Ookla speedtest without JSON flag (might output text)
        fallback_cmds = [
            "speedtest --accept-license --accept-gdpr --simple 2>&1",
            "/snap/bin/speedtest --accept-license --accept-gdpr --simple 2>&1",
            "speedtest-cli --simple 2>&1",
        ]
        
        for fallback_cmd in fallback_cmds:
            try:
                exit_status, out, err = self._exec_ssh_command(
                    ssh, fallback_cmd, timeout=SPEED_TEST_TIMEOUT
                )
                combined = "\n".join(part for part in (out, err) if part)
                parsed = self._parse_speedtest_simple(combined)
                if parsed and any(x is not None for x in parsed):
                    return parsed
            except Exception as e:
                logger.debug(f"Speedtest fallback command failed: {e}")
                continue
        
        return None, None, None

    def run_speed_test(self, ip_address, username, password):
        """
        Run speedtest and return (ping_ms, download_mbps, upload_mbps).
        Uses Ookla speedtest CLI with JSON output for reliable parsing.
        """
        ssh = paramiko.SSHClient()
        ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())

        # Check if speedtest is installed (try both snap and apt versions)
        check_cmd = "command -v speedtest >/dev/null 2>&1 || command -v /snap/bin/speedtest >/dev/null 2>&1"
        
        # Primary command: Ookla speedtest with JSON output
        # Using --accept-license and --accept-gdpr to avoid interactive prompts
        # Using -f json for structured output
        speedtest_cmd = "speedtest --accept-license --accept-gdpr -f json 2>&1"
        
        # Fallback: try snap version explicitly
        speedtest_snap_cmd = "/snap/bin/speedtest --accept-license --accept-gdpr -f json 2>&1"
        
        try:
            ssh.connect(ip_address, username=username, password=password, timeout=SSH_TIMEOUT)

            # Check if speedtest is available
            exit_status, _, _ = self._exec_ssh_command(ssh, check_cmd, SSH_TIMEOUT)
            if exit_status != 0:
                # Speedtest not installed, return None
                return None, None, None
            
            # Try primary speedtest command
            try:
                exit_status, out, err = self._exec_ssh_command(
                    ssh, speedtest_cmd, timeout=SPEED_TEST_TIMEOUT
                )
                combined = "\n".join(part for part in (out, err) if part)
                
                # Parse JSON output
                parsed = self._parse_speedtest_json(combined)
                if parsed and any(x is not None for x in parsed):
                    return parsed
                
                # If that failed, try snap version explicitly
                if exit_status != 0:
                    exit_status, out, err = self._exec_ssh_command(
                        ssh, speedtest_snap_cmd, timeout=SPEED_TEST_TIMEOUT
                    )
                    combined = "\n".join(part for part in (out, err) if part)
                    parsed = self._parse_speedtest_json(combined)
                    if parsed and any(x is not None for x in parsed):
                        return parsed
            except Exception as cmd_exc:
                # Try snap version as fallback
                try:
                    exit_status, out, err = self._exec_ssh_command(
                        ssh, speedtest_snap_cmd, timeout=SPEED_TEST_TIMEOUT
                    )
                    combined = "\n".join(part for part in (out, err) if part)
                    parsed = self._parse_speedtest_json(combined)
                    if parsed and any(x is not None for x in parsed):
                        return parsed
                except Exception as e:
                    logger.debug(f"Snap speedtest fallback failed: {e}")
                    pass

            # Final fallback: try simple text output parsing
            return self._run_speedtest_cli_fallback(ssh)
            
        except paramiko.AuthenticationException as e:
            logger.warning(f"Speedtest authentication failed for {ip_address}: {e}")
            return None, None, None
        except paramiko.SSHException as e:
            logger.warning(f"Speedtest SSH error for {ip_address}: {e}")
            return None, None, None
        except (TimeoutError, OSError) as e:
            logger.warning(f"Speedtest timeout/connection error for {ip_address}: {e}")
            return None, None, None
        except Exception as exc:
            logger.error(f"Speedtest run error on {ip_address}: {exc}", exc_info=True)
            return None, None, None
        finally:
            if ssh:
                try:
                    ssh.close()
                except Exception:
                    pass
    
    def determine_connection_type(self, ip_address, username, password):
        """Determine connection type (WLAN/SIM) with proper error handling"""
        # Use configurable URL instead of hardcoded
        test_url = os.getenv("CONNECTION_TEST_URL", "https://www.google.com")
        ssh = None
        try:
            ssh = paramiko.SSHClient()
            ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
            ssh.connect(ip_address, username=username, password=password, timeout=SSH_TIMEOUT)
            cmd = f"curl -I {test_url} --max-time 5"
            stdin, stdout, stderr = ssh.exec_command(cmd, timeout=SSH_TIMEOUT)
            exit_status = stdout.channel.recv_exit_status()
            if exit_status == 0:
                return "WLAN"
            return "SIM"
        except Exception as e:
            logger.debug(f"Connection type detection failed for {ip_address}: {e}")
            return "SIM"
        finally:
            if ssh:
                try:
                    ssh.close()
                except Exception:
                    pass
    
    def test_site(self, site_data, run_speed_test=True):
        username = site_data.get('ssh_username')
        if not username or pd.isna(username):
            username = DEFAULT_SSH_USERNAME
        
        password = site_data.get('ssh_password')
        if not password or pd.isna(password):
            password = DEFAULT_SSH_PASSWORD
        
        result = {
            'site_id': site_data['id'],
            'ssh_status': None,
            'ping_ms': None,
            'download_mbps': None,
            'upload_mbps': None,
            'response_time_sec': None,
            'connection_type': site_data.get('type') or 'UNKNOWN',
        }
        
        status, response_time = self.test_ssh_connection(
            site_data['zerotier_ip'], username, password
        )
        
        result['ssh_status'] = status
        result['response_time_sec'] = response_time
        
        if status in ['ACCESSIBLE', 'ACCESSIBLE BUT TOO SLOW']:
            result['connection_type'] = self.determine_connection_type(
                site_data['zerotier_ip'], username, password
            )
            if run_speed_test:
                ping, download, upload = self.run_speed_test(
                    site_data['zerotier_ip'], username, password
                )
                result['ping_ms'] = ping
                result['download_mbps'] = download
                result['upload_mbps'] = upload
        
        return result


monitor = SiteMonitor()
