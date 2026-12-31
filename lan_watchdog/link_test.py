import os
import re
import subprocess


PING_COUNT = 8
PING_PACKET_SIZE = 1024
PING_TIME_PATTERN = re.compile(r"time[=<]\s*([\d.]+)\s*ms", re.IGNORECASE)
PING_SEQUENCE_PATTERN = re.compile(r"\bicmp_seq=(\d+)\b", re.IGNORECASE)


def _output_text(value):
    if isinstance(value, bytes):
        return value.decode(errors="replace")
    return value or ""


def _unavailable(message, timed_out=False):
    return {
        "available": False,
        "error": message,
        "timed_out": timed_out,
    }


def _ping_command(ip, sample_count=PING_COUNT):
    if os.name == "nt":
        return [
            "ping",
            "-n",
            str(sample_count),
            "-w",
            "750",
            "-l",
            str(PING_PACKET_SIZE),
            ip,
        ], max(2, sample_count)
    max_wait_seconds = 5 if sample_count >= PING_COUNT else max(1, sample_count)
    return [
        "ping",
        "-n",
        "-c",
        str(sample_count),
        "-i",
        "0.2",
        "-W",
        "1",
        "-w",
        str(max_wait_seconds),
        "-s",
        str(PING_PACKET_SIZE),
        ip,
    ], max_wait_seconds + 2


def _ping_samples(output, sample_count=PING_COUNT):
    samples = [None] * sample_count
    if os.name == "nt":
        index = 0
        for line in output.splitlines():
            lowered = line.lower()
            if "reply from" not in lowered and "request timed out" not in lowered:
                continue
            if index >= sample_count:
                break
            match = PING_TIME_PATTERN.search(line)
            if match:
                samples[index] = float(match.group(1))
            index += 1
        return samples

    for line in output.splitlines():
        sequence = PING_SEQUENCE_PATTERN.search(line)
        if not sequence:
            continue
        index = int(sequence.group(1)) - 1
        if 0 <= index < sample_count:
            latency = PING_TIME_PATTERN.search(line)
            if latency:
                samples[index] = float(latency.group(1))
    return samples


def run_packet_loss_test(ip, sample_count=PING_COUNT):
    command, timeout_seconds = _ping_command(ip, sample_count)
    timed_out = False
    return_code = None
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=timeout_seconds,
            check=False,
        )
        output = (result.stdout or "") + "\n" + (result.stderr or "")
        return_code = result.returncode
        if return_code not in (0, 1):
            return _unavailable(
                f"Il comando ping è terminato con codice {return_code}: "
                f"{output.strip() or 'nessun dettaglio disponibile'}"
            )
    except subprocess.TimeoutExpired as exc:
        output = "\n".join(
            part for part in (_output_text(exc.stdout), _output_text(exc.stderr)) if part
        )
        timed_out = True
    except OSError as exc:
        return _unavailable(f"Impossibile eseguire ping: {exc}")

    samples = _ping_samples(output, sample_count)
    latencies = [sample for sample in samples if sample is not None]
    if return_code == 0 and not latencies:
        return _unavailable(
            "Il comando ping non ha restituito campioni interpretabili."
        )
    received_count = len(latencies)
    lost_count = sample_count - received_count
    return {
        "available": True,
        "sample_count": sample_count,
        "received_count": received_count,
        "packet_loss_percent": round(lost_count * 100.0 / sample_count, 1),
        "average_latency_ms": (
            round(sum(latencies) / received_count, 2) if received_count else None
        ),
        "minimum_latency_ms": round(min(latencies), 2) if latencies else None,
        "maximum_latency_ms": round(max(latencies), 2) if latencies else None,
        "samples": [
            {"sequence": index + 1, "latency_ms": latency}
            for index, latency in enumerate(samples)
        ],
        "timed_out": timed_out,
    }


def run_link_test(ip):
    return {
        "packet_loss": run_packet_loss_test(ip, sample_count=1),
    }
