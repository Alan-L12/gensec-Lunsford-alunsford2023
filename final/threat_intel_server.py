# Author: Alan Lunsford (FAU ID: alunsford2023)
"""
Threat Intelligence MCP Server for the Final Project.
Provides live OSINT and threat-intel lookup tools over stdio using free,
unauthenticated public endpoints (Shodan InternetDB and ip-api).
"""

import ipaddress
import json
import urllib.error
import urllib.request
from mcp.server.fastmcp import FastMCP

mcp = FastMCP("ThreatIntel-MCP-Server")


def _fetch_json(url: str, timeout: int = 8) -> dict:
    """Helper function to perform a safe HTTP GET request and parse JSON."""
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "FAU-GenSec-ThreatIntel-Client/1.0"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


@mcp.tool()
def lookup_ip_shodan_internetdb(ip_address: str) -> dict:
    """
    Query Shodan InternetDB for open ports, known CVEs, hostnames, and threat tags
    associated with a public IPv4 address.

    Args:
        ip_address: Target IPv4 address to investigate.

    Returns:
        A dictionary with ports, vulns (CVEs), hostnames, tags, and risk summary.
    """
    try:
        ip_obj = ipaddress.ip_address(ip_address.strip())
    except ValueError:
        return {"error": f"Invalid IP address format: {ip_address}"}

    if ip_obj.is_private or ip_obj.is_loopback or ip_obj.is_reserved:
        return {
            "ip": str(ip_obj),
            "status": "PRIVATE_OR_RESERVED",
            "note": "Internal/private IP addresses are not indexed in public Shodan data.",
        }

    url = f"https://internetdb.shodan.io/{ip_obj}"
    try:
        data = _fetch_json(url)
        vulns = data.get("vulns", [])
        ports = data.get("ports", [])
        risk = "HIGH" if vulns else ("MEDIUM" if len(ports) > 3 else "LOW")
        return {
            "ip": str(ip_obj),
            "ports": ports,
            "hostnames": data.get("hostnames", []),
            "tags": data.get("tags", []),
            "vulns": vulns,
            "assessed_risk": risk,
        }
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return {"ip": str(ip_obj), "status": "NO_RECORDS_FOUND", "assessed_risk": "LOW"}
        return {"error": f"Shodan InternetDB HTTP error: {exc.code}"}
    except Exception as exc:
        return {"error": f"Lookup failed: {exc}"}


@mcp.tool()
def geolocate_and_enrich_ip(ip_address: str) -> dict:
    """
    Retrieve ASN, ISP, organization, geolocation, and proxy/hosting flags for an IP.

    Args:
        ip_address: Target IPv4 address to enrich.

    Returns:
        A dictionary containing network ownership and hosting/proxy indicators.
    """
    try:
        ip_obj = ipaddress.ip_address(ip_address.strip())
    except ValueError:
        return {"error": f"Invalid IP address format: {ip_address}"}

    if ip_obj.is_private or ip_obj.is_loopback:
        return {"ip": str(ip_obj), "status": "INTERNAL_NETWORK"}

    url = f"http://ip-api.com/json/{ip_obj}?fields=status,message,country,regionName,city,isp,org,as,proxy,hosting"
    try:
        data = _fetch_json(url)
        if data.get("status") != "success":
            return {"ip": str(ip_obj), "error": data.get("message", "Enrichment failed")}
        return {
            "ip": str(ip_obj),
            "country": data.get("country"),
            "region": data.get("regionName"),
            "city": data.get("city"),
            "isp": data.get("isp"),
            "organization": data.get("org"),
            "asn": data.get("as"),
            "is_proxy_or_vpn": data.get("proxy", False),
            "is_datacenter_hosting": data.get("hosting", False),
        }
    except Exception as exc:
        return {"error": f"Enrichment lookup failed: {exc}"}


if __name__ == "__main__":
    mcp.run(transport="stdio")
