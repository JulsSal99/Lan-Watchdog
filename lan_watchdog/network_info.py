import ipaddress
import json
import os
import re
import shutil
import subprocess


MAX_NEIGHBORS = 512
MAC_PATTERN = re.compile(r"\b(?:[0-9a-f]{2}[:-]){5}[0-9a-f]{2}\b", re.IGNORECASE)


def _run(command):
    return subprocess.run(
        command,
        capture_output=True,
        text=True,
        errors="replace",
        timeout=3,
        check=False,
    )


def _parse_linux_addresses(output):
    interfaces = []
    for item in json.loads(output or "[]"):
        if item.get("ifname") == "lo":
            continue
        for address in item.get("addr_info", []):
            if address.get("family") != "inet":
                continue
            ip = address.get("local")
            prefix = address.get("prefixlen")
            try:
                network = ipaddress.ip_interface(f"{ip}/{prefix}").network
            except (TypeError, ValueError):
                continue
            interfaces.append(
                {
                    "name": item.get("ifname") or "Sconosciuta",
                    "address": ip,
                    "network": str(network),
                    "gateway": None,
                }
            )
    return interfaces


def _parse_linux_routes(output, interfaces):
    for route in json.loads(output or "[]"):
        interface = next(
            (item for item in interfaces if item["name"] == route.get("dev")),
            None,
        )
        if interface and route.get("gateway"):
            interface["gateway"] = route["gateway"]


def _parse_linux_neighbors(output):
    neighbors = []
    for item in json.loads(output or "[]"):
        ip = item.get("dst")
        mac = item.get("lladdr")
        if not ip or not mac or not MAC_PATTERN.fullmatch(mac):
            continue
        try:
            if ipaddress.ip_address(ip).version != 4:
                continue
        except ValueError:
            continue
        states = item.get("state", [])
        if isinstance(states, str):
            states = [states]
        neighbors.append(
            {
                "ip": ip,
                "mac_address": mac.replace("-", ":").upper(),
                "interface": item.get("dev"),
                "state": ", ".join(states) if states else None,
            }
        )
        if len(neighbors) >= MAX_NEIGHBORS:
            break
    return neighbors


def _parse_windows_interfaces(output):
    data = json.loads(output or "[]")
    if isinstance(data, dict):
        data = [data]
    interfaces = []
    for item in data:
        addresses = item.get("IPv4Address") or []
        gateways = item.get("IPv4DefaultGateway") or []
        if isinstance(addresses, dict):
            addresses = [addresses]
        if isinstance(gateways, dict):
            gateways = [gateways]
        for address in addresses:
            ip = address.get("IPAddress")
            prefix = address.get("PrefixLength")
            try:
                network = ipaddress.ip_interface(f"{ip}/{prefix}").network
            except (TypeError, ValueError):
                continue
            interfaces.append(
                {
                    "name": item.get("InterfaceAlias") or "Sconosciuta",
                    "address": ip,
                    "network": str(network),
                    "gateway": gateways[0].get("NextHop") if gateways else None,
                }
            )
    return interfaces


def _parse_windows_neighbors(output):
    neighbors = []
    interface = None
    for line in (output or "").splitlines():
        if line.lower().startswith("interface:"):
            fields = line.split()
            interface = fields[1] if len(fields) > 1 else None
            continue
        fields = line.split()
        if len(fields) < 3 or fields[-1].lower() not in ("dynamic", "static"):
            continue
        try:
            address = ipaddress.ip_address(fields[0])
        except ValueError:
            continue
        match = MAC_PATTERN.fullmatch(fields[1])
        if address.version != 4 or not match:
            continue
        neighbors.append(
            {
                "ip": str(address),
                "mac_address": match.group(0).replace("-", ":").upper(),
                "interface": interface,
                "state": fields[-1].upper(),
            }
        )
        if len(neighbors) >= MAX_NEIGHBORS:
            break
    return neighbors


def _command_output(command, notes, description):
    try:
        result = _run(command)
    except (OSError, subprocess.TimeoutExpired) as exc:
        notes.append(f"{description}: {exc}")
        return None
    if result.returncode:
        detail = (result.stderr or result.stdout or "").strip()
        notes.append(
            f"{description} non riuscita."
            + (f" {detail[:200]}" if detail else "")
        )
        return None
    return result.stdout


def get_network_snapshot():
    notes = []
    interfaces = []
    neighbors = []

    if os.name == "nt":
        powershell = shutil.which("powershell") or shutil.which("pwsh")
        arp = shutil.which("arp")
        if powershell:
            output = _command_output(
                [
                    powershell,
                    "-NoProfile",
                    "-NonInteractive",
                    "-Command",
                    "Get-NetIPConfiguration | Where-Object { $_.IPv4Address -and $_.NetAdapter.Status -eq 'Up' } | ConvertTo-Json -Depth 4 -Compress",
                ],
                notes,
                "Lettura delle interfacce IPv4",
            )
            if output is not None:
                try:
                    interfaces = _parse_windows_interfaces(output)
                except (json.JSONDecodeError, TypeError, AttributeError) as exc:
                    notes.append(f"Formato delle interfacce IPv4 non valido: {exc}")
        else:
            notes.append("PowerShell non disponibile per leggere le interfacce IPv4.")
        if arp:
            output = _command_output([arp, "-a"], notes, "Lettura della cache ARP")
            if output is not None:
                neighbors = _parse_windows_neighbors(output)
        else:
            notes.append("Il comando di sistema arp non è disponibile.")
    else:
        ip = shutil.which("ip")
        if ip:
            output = _command_output(
                [ip, "-j", "-4", "addr", "show"],
                notes,
                "Lettura delle interfacce IPv4",
            )
            if output is not None:
                try:
                    interfaces = _parse_linux_addresses(output)
                except (json.JSONDecodeError, TypeError, AttributeError) as exc:
                    notes.append(f"Formato delle interfacce IPv4 non valido: {exc}")
            output = _command_output(
                [ip, "-j", "route", "show", "default"],
                notes,
                "Lettura del gateway predefinito",
            )
            if output is not None:
                try:
                    _parse_linux_routes(output, interfaces)
                except (json.JSONDecodeError, TypeError, AttributeError) as exc:
                    notes.append(f"Formato delle rotte non valido: {exc}")
            output = _command_output(
                [ip, "-j", "neigh", "show"],
                notes,
                "Lettura della cache ARP",
            )
            if output is not None:
                try:
                    neighbors = _parse_linux_neighbors(output)
                except (json.JSONDecodeError, TypeError, AttributeError) as exc:
                    notes.append(f"Formato della cache ARP non valido: {exc}")
        else:
            notes.append("Il comando di sistema ip non è disponibile.")

    return {
        "interfaces": interfaces,
        "neighbors": neighbors,
        "notes": notes,
    }
