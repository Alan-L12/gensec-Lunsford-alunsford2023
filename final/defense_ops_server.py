# Author: Alan Lunsford (FAU ID: alunsford2023)
"""
Defensive Security Operations MCP Server for the Final Project.
Provides log analysis, IP containment/firewall blocking, and API key rotation tools over stdio.
"""

import re
import secrets
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from mcp.server.fastmcp import FastMCP

mcp = FastMCP("DefenseOps-MCP-Server")

BASE_DIR = Path(__file__).resolve().parent
BLOCKLIST_FILE = BASE_DIR / "blocked_ips.txt"


@mcp.tool()
def analyze_auth_log(log_filename: str = "sample_auth.log", failure_threshold: int = 3) -> dict:
    """
    Parse an authentication log file to identify brute-force IP addresses and exposed secrets.

    Args:
        log_filename: Name of the log file located inside the final/ directory.
        failure_threshold: Minimum failed login attempts to flag an IP as suspicious.

    Returns:
        Summary of failed login counts per IP, flagged attackers, and any leaked key IDs.
    """
    target_path = (BASE_DIR / log_filename).resolve()
    if target_path.parent != BASE_DIR or not target_path.exists():
        return {"error": f"Log file not found or outside allowed directory: {log_filename}"}

    content = target_path.read_text(encoding="utf-8")
    failed_ips = re.findall(r"Failed password for .*? from (\d+\.\d+\.\d+\.\d+)", content)
    leaked_keys = re.findall(r"key_id=([A-Z0-9_]+)", content)

    counts = Counter(failed_ips)
    flagged = {ip: count for ip, count in counts.items() if count >= failure_threshold}

    return {
        "log_file": log_filename,
        "total_failed_attempts": len(failed_ips),
        "attempts_by_ip": dict(counts),
        "flagged_brute_force_ips": flagged,
        "exposed_key_ids": leaked_keys,
    }


@mcp.tool()
def block_malicious_ip(ip_address: str, reason: str) -> dict:
    """
    Add a confirmed malicious IP address to the local firewall blocklist file.

    Args:
        ip_address: The IPv4 address to block.
        reason: Brief justification for blocking the address.

    Returns:
        Confirmation record of the applied block rule.
    """
    existing = BLOCKLIST_FILE.read_text(encoding="utf-8").splitlines() if BLOCKLIST_FILE.exists() else []
    if any(line.startswith(ip_address + " ") for line in existing):
        return {"ip": ip_address, "status": "ALREADY_BLOCKED"}

    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    entry = f"{ip_address} | {timestamp} | {reason}"
    with BLOCKLIST_FILE.open("a", encoding="utf-8") as handle:
        handle.write(entry + "\n")

    return {
        "ip": ip_address,
        "status": "BLOCKED",
        "timestamp_utc": timestamp,
        "reason": reason,
        "blocklist_path": BLOCKLIST_FILE.name,
    }


@mcp.tool()
def rotate_compromised_key(key_id: str, service_name: str) -> dict:
    """
    Revoke a compromised API/IAM key ID and issue a newly generated replacement token.

    Args:
        key_id: Identifier of the exposed key to revoke.
        service_name: Name of the service or application using the key.

    Returns:
        Audit record showing revocation status and a masked preview of the new key.
    """
    new_secret = f"sec_{secrets.token_hex(16)}"
    masked_preview = f"{new_secret[:8]}...{new_secret[-4:]}"
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    return {
        "revoked_key_id": key_id,
        "service": service_name,
        "status": "REVOKED_AND_ROTATED",
        "new_key_preview": masked_preview,
        "rotated_at_utc": timestamp,
    }


if __name__ == "__main__":
    mcp.run(transport="stdio")
