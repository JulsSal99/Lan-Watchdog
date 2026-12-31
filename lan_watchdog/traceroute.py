import os
import shutil
import subprocess
import time


class TracerouteUnavailable(RuntimeError):
    pass


def _output_text(value):
    if isinstance(value, bytes):
        return value.decode(errors="replace")
    return value or ""


def run_traceroute(ip, protocol="udp"):
    if protocol not in ("udp", "icmp", "tcp"):
        raise ValueError("Protocollo traceroute non valido.")

    if os.name == "nt":
        if protocol != "icmp":
            raise TracerouteUnavailable(
                "Su Windows è disponibile solo il traceroute ICMP tramite tracert."
            )
        executable = shutil.which("tracert")
        command = [executable, "-d", "-h", "12", "-w", "750", ip]
    else:
        executable = shutil.which("traceroute")
        if executable:
            protocol_flag = {"udp": [], "icmp": ["-I"], "tcp": ["-T"]}[protocol]
            command = [
                executable,
                *protocol_flag,
                "-n",
                "-q",
                "1",
                "-m",
                "12",
                "-w",
                "1",
                ip,
            ]
        elif protocol == "udp":
            executable = shutil.which("tracepath")
            command = [executable, "-n", "-m", "12", ip] if executable else []
        else:
            raise TracerouteUnavailable(
                "ICMP e TCP richiedono il comando traceroute installato sul server."
            )

    if not executable:
        if os.name == "nt":
            raise TracerouteUnavailable(
                "Il comando tracert non è disponibile sul server Windows."
            )
        raise TracerouteUnavailable(
            "Traceroute non disponibile sul server. Installa traceroute o tracepath."
        )

    started = time.monotonic()
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=18,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        output = "\n".join(
            part
            for part in (_output_text(exc.stdout), _output_text(exc.stderr))
            if part
        )
        return {
            "command": os.path.basename(executable),
            "protocol": protocol,
            "output": output,
            "duration_seconds": round(time.monotonic() - started, 2),
            "timed_out": True,
            "exit_code": None,
        }

    output = "\n".join(
        part
        for part in (_output_text(result.stdout), _output_text(result.stderr))
        if part
    )
    return {
        "command": os.path.basename(executable),
        "protocol": protocol,
        "output": output,
        "duration_seconds": round(time.monotonic() - started, 2),
        "timed_out": False,
        "exit_code": result.returncode,
    }
