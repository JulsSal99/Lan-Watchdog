import os
import re
import shutil
import subprocess


MAC_PATTERN = re.compile(r"\b(?:[0-9a-f]{2}[:-]){5}[0-9a-f]{2}\b", re.IGNORECASE)
NEIGHBOR_STATES = {
    "DELAY",
    "FAILED",
    "INCOMPLETE",
    "NOARP",
    "PERMANENT",
    "PROBE",
    "REACHABLE",
    "STALE",
}


def _result(mac_address=None, interface=None, state=None, note=None):
    return {
        "mac_address": mac_address,
        "interface": interface,
        "state": state,
        "note": note,
    }


def _not_in_cache():
    return _result(
        note=(
            "MAC non presente nella cache di rete locale; potrebbe essere un "
            "dispositivo su un'altra subnet o non ancora rilevato."
        )
    )


def _parse_linux_neighbor(output, ip):
    for line in output.splitlines():
        fields = line.split()
        if not fields or fields[0] != ip:
            continue

        interface = None
        if "dev" in fields:
            index = fields.index("dev")
            if index + 1 < len(fields):
                interface = fields[index + 1]

        mac_address = None
        if "lladdr" in fields:
            index = fields.index("lladdr")
            if index + 1 < len(fields):
                match = MAC_PATTERN.fullmatch(fields[index + 1])
                if match:
                    mac_address = match.group(0).replace("-", ":").upper()

        state = next(
            (field.upper() for field in fields if field.upper() in NEIGHBOR_STATES),
            None,
        )
        if mac_address:
            return _result(mac_address, interface, state)
    return _not_in_cache()


def _parse_windows_neighbor(output, ip):
    for line in output.splitlines():
        fields = line.split()
        if not fields or fields[0] != ip:
            continue
        match = MAC_PATTERN.search(line)
        if not match:
            continue
        state = next(
            (field.upper() for field in fields[2:] if field.lower() in ("dynamic", "static")),
            None,
        )
        return _result(match.group(0).replace("-", ":").upper(), state=state)
    return _not_in_cache()


def get_neighbor_info(ip):
    if os.name == "nt":
        executable = shutil.which("arp")
        command = [executable, "-a", ip] if executable else None
    else:
        executable = shutil.which("ip")
        command = [executable, "neigh", "show", "to", ip] if executable else None

    if command is None:
        return _result(note="Il comando di sistema per leggere la cache ARP non è disponibile.")

    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=2,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return _result(note="Lettura della cache ARP scaduta.")
    except OSError as exc:
        return _result(note=f"Impossibile leggere la cache ARP: {exc}")

    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip()
        return _result(
            note=(
                "Lettura della cache ARP non riuscita."
                + (f" {detail[:200]}" if detail else "")
            )
        )

    if os.name == "nt":
        return _parse_windows_neighbor(result.stdout or "", ip)
    return _parse_linux_neighbor(result.stdout or "", ip)
