"""Authorized local camera discovery via ONVIF WS-Discovery and LAN port scan."""

from __future__ import annotations

import asyncio
import ipaddress
import logging
import socket
import uuid
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from urllib.parse import urlparse

import httpx
import psutil

logger = logging.getLogger("hik_ai.discovery")

WS_DISCOVERY_ADDR = ("239.255.255.250", 3702)

_WS_PROBE_TEMPLATE = """<?xml version="1.0" encoding="UTF-8"?>
<e:Envelope xmlns:e="http://www.w3.org/2003/05/soap-envelope"
            xmlns:w="http://schemas.xmlsoap.org/ws/2004/08/addressing"
            xmlns:d="http://schemas.xmlsoap.org/ws/2005/04/discovery"
            xmlns:dn="http://www.onvif.org/ver10/network/wsdl">
  <e:Header>
    <w:MessageID>uuid:{msg_id}</w:MessageID>
    <w:To e:mustUnderstand="true">urn:schemas-xmlsoap-org:ws:2005:04:discovery</w:To>
    <w:Action a:mustUnderstand="true" xmlns:a="http://schemas.xmlsoap.org/ws/2004/08/addressing">http://schemas.xmlsoap.org/ws/2005/04/discovery/Probe</w:Action>
  </e:Header>
  <e:Body>
    <d:Probe>
      <d:Types>dn:NetworkVideoTransmitter</d:Types>
    </d:Probe>
  </e:Body>
</e:Envelope>"""


@dataclass(slots=True)
class NetworkInterfaceInfo:
    name: str
    ip_address: str
    netmask: str
    cidr: str
    is_virtual: bool


@dataclass(slots=True)
class DiscoveredDevice:
    ip_address: str
    discovery_method: str
    manufacturer: str = "Unknown"
    model: str = "Unknown"
    device_type: str = "ip_camera"
    rtsp_port: int = 554
    http_port: int = 80
    onvif_xaddrs: list[str] = field(default_factory=list)
    scopes: list[str] = field(default_factory=list)
    suggested_name: str = ""


def list_local_ipv4_interfaces() -> list[NetworkInterfaceInfo]:
    """Detect active local IPv4 interfaces and their /24 or configured subnets."""
    interfaces: list[NetworkInterfaceInfo] = []
    addrs = psutil.net_if_addrs()
    stats = psutil.net_if_stats()
    for iface_name, addr_list in addrs.items():
        if iface_name in stats and not stats[iface_name].isup:
            continue
        lower_name = iface_name.lower()
        is_virtual = any(
            marker in lower_name
            for marker in ("vethernet", "wsl", "vmware", "virtualbox", "hyper-v", "loopback", "docker")
        )
        for addr in addr_list:
            if addr.family != socket.AF_INET or not addr.address or not addr.netmask:
                continue
            if addr.address.startswith("127.") or addr.address.startswith("169.254."):
                continue
            try:
                net = ipaddress.IPv4Network(f"{addr.address}/{addr.netmask}", strict=False)
                interfaces.append(
                    NetworkInterfaceInfo(
                        name=iface_name,
                        ip_address=addr.address,
                        netmask=addr.netmask,
                        cidr=str(net),
                        is_virtual=is_virtual,
                    )
                )
            except ValueError:
                continue
    return interfaces


def _parse_ws_discovery_response(xml_bytes: bytes, source_ip: str) -> DiscoveredDevice | None:
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError:
        return None

    xaddrs: list[str] = []
    scopes: list[str] = []
    for elem in root.iter():
        tag = elem.tag.split("}")[-1]
        if tag == "XAddrs" and elem.text:
            xaddrs.extend(elem.text.strip().split())
        elif tag == "Scopes" and elem.text:
            scopes.extend(elem.text.strip().split())

    manufacturer = "Unknown"
    model = "Unknown"
    device_type = "ip_camera"
    for scope in scopes:
        lower = scope.lower()
        if "/hardware/" in lower:
            model = scope.split("/")[-1]
        elif "/name/" in lower and manufacturer == "Unknown":
            name_val = scope.split("/")[-1]
            if "hik" in name_val.lower() or "ds-" in name_val.lower():
                manufacturer = "Hikvision"
        elif "hikvision" in lower:
            manufacturer = "Hikvision"
        elif "/type/" in lower and "nvr" in lower:
            device_type = "nvr"
        elif "/type/" in lower and "dvr" in lower:
            device_type = "dvr"

    if any(x for x in xaddrs if "hikvision" in x.lower()) or model.upper().startswith("DS-"):
        manufacturer = "Hikvision"

    http_port = 80
    for xaddr in xaddrs:
        parsed = urlparse(xaddr)
        if parsed.port:
            http_port = parsed.port
            break

    if model.upper().startswith(("DS-7", "DS-8", "DS-9")):
        device_type = "dvr" if "71" in model or "72" in model else "nvr"

    return DiscoveredDevice(
        ip_address=source_ip,
        discovery_method="onvif_ws_discovery",
        manufacturer=manufacturer,
        model=model,
        device_type=device_type,
        rtsp_port=554,
        http_port=http_port,
        onvif_xaddrs=xaddrs,
        scopes=scopes,
        suggested_name=f"{manufacturer} {model}".strip() if model != "Unknown" else f"ONVIF {source_ip}",
    )


def discover_onvif_devices(timeout_seconds: float = 2.5, bind_ip: str = "0.0.0.0") -> list[DiscoveredDevice]:
    """Send ONVIF WS-Discovery multicast probe and collect responding devices."""
    devices_by_ip: dict[str, DiscoveredDevice] = {}
    probe_msg = _WS_PROBE_TEMPLATE.format(msg_id=uuid.uuid4()).encode("utf-8")

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
    try:
        sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 2)
        sock.settimeout(0.4)
        if bind_ip != "0.0.0.0":
            try:
                sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(bind_ip))
            except OSError:
                pass
        sock.sendto(probe_msg, WS_DISCOVERY_ADDR)

        loop_deadline = asyncio.get_event_loop().time() + timeout_seconds if _has_running_loop() else None
        import time

        end_time = time.monotonic() + timeout_seconds
        while time.monotonic() < end_time:
            try:
                data, (src_ip, _) = sock.recvfrom(65535)
                parsed = _parse_ws_discovery_response(data, src_ip)
                if parsed and src_ip not in devices_by_ip:
                    devices_by_ip[src_ip] = parsed
            except TimeoutError:
                continue
            except OSError:
                break
        _ = loop_deadline
    finally:
        sock.close()

    return list(devices_by_ip.values())


def _has_running_loop() -> bool:
    try:
        asyncio.get_running_loop()
        return True
    except RuntimeError:
        return False


async def _check_tcp_port(ip: str, port: int, timeout: float = 0.45) -> bool:
    try:
        _, writer = await asyncio.wait_for(asyncio.open_connection(ip, port), timeout=timeout)
        writer.close()
        await writer.wait_closed()
        return True
    except Exception:
        return False


async def _fingerprint_http_banner(ip: str, port: int) -> tuple[str, str]:
    """Read public HTTP server headers/login page title without any auth attempts."""
    try:
        async with httpx.AsyncClient(timeout=1.0, verify=False) as client:
            resp = await client.get(f"http://{ip}:{port}/")
            server = resp.headers.get("Server", "")
            body_snippet = resp.text[:1024].lower()
            if "hikvision" in server.lower() or "hikvision" in body_snippet or "dnvrs-webs" in server.lower():
                return "Hikvision", "dvr_or_nvr"
            if "app-webs" in server.lower():
                return "Hikvision", "ip_camera"
            if "dahua" in server.lower() or "dahua" in body_snippet:
                return "Dahua", "ip_camera"
    except Exception:
        pass
    return "Unknown", "ip_camera"


async def scan_authorized_subnet(
    cidr: str,
    ports: tuple[int, ...] = (554, 80, 8000),
    concurrency: int = 48,
) -> list[DiscoveredDevice]:
    """Scan a user-authorized private RFC1918 subnet for RTSP/Hikvision devices."""
    network = ipaddress.IPv4Network(cidr, strict=False)
    if not network.is_private:
        raise ValueError("Subnet scanning is strictly restricted to private local IPv4 ranges.")
    if network.num_addresses > 1024:
        raise ValueError("Subnet range too large; specify a /22 or smaller local range (e.g. /24).")

    sem = asyncio.Semaphore(concurrency)
    results: list[DiscoveredDevice] = []

    async def probe_host(ip_str: str) -> None:
        async with sem:
            open_ports: list[int] = []
            for p in ports:
                if await _check_tcp_port(ip_str, p):
                    open_ports.append(p)
            if 554 not in open_ports and 8000 not in open_ports:
                return

            http_port = 80 if 80 in open_ports else (8000 if 8000 in open_ports else 80)
            manufacturer, dev_type = await _fingerprint_http_banner(ip_str, http_port)
            if 8000 in open_ports and manufacturer == "Unknown":
                manufacturer = "Hikvision (Likely)"
                dev_type = "dvr"

            results.append(
                DiscoveredDevice(
                    ip_address=ip_str,
                    discovery_method="lan_port_probe",
                    manufacturer=manufacturer,
                    model="Unknown",
                    device_type=dev_type if dev_type in ("dvr", "nvr", "ip_camera") else "dvr",
                    rtsp_port=554 if 554 in open_ports else 554,
                    http_port=http_port,
                    suggested_name=f"{manufacturer} ({ip_str})",
                )
            )

    tasks = [probe_host(str(ip)) for ip in network.hosts()]
    await asyncio.gather(*tasks)
    return results


async def discover_cameras(subnet_cidr: str | None = None) -> dict:
    """Run ONVIF WS-Discovery and optional authorized subnet scan, merging results by IP."""
    interfaces = list_local_ipv4_interfaces()
    physical_ips = [i.ip_address for i in interfaces if not i.is_virtual]
    bind_ip = physical_ips[0] if physical_ips else "0.0.0.0"

    onvif_devices = await asyncio.to_thread(discover_onvif_devices, 2.5, bind_ip)
    merged: dict[str, DiscoveredDevice] = {d.ip_address: d for d in onvif_devices}

    if subnet_cidr:
        lan_devices = await scan_authorized_subnet(subnet_cidr)
        for dev in lan_devices:
            if dev.ip_address not in merged:
                merged[dev.ip_address] = dev
            else:
                existing = merged[dev.ip_address]
                if existing.manufacturer == "Unknown" and dev.manufacturer != "Unknown":
                    existing.manufacturer = dev.manufacturer

    return {
        "interfaces": [
            {
                "name": i.name,
                "ip_address": i.ip_address,
                "netmask": i.netmask,
                "cidr": i.cidr,
                "is_virtual": i.is_virtual,
            }
            for i in interfaces
        ],
        "devices": [
            {
                "ip_address": d.ip_address,
                "discovery_method": d.discovery_method,
                "manufacturer": d.manufacturer,
                "model": d.model,
                "device_type": d.device_type,
                "rtsp_port": d.rtsp_port,
                "http_port": d.http_port,
                "onvif_xaddrs": d.onvif_xaddrs,
                "suggested_name": d.suggested_name,
            }
            for d in sorted(merged.values(), key=lambda x: x.ip_address)
        ],
    }
