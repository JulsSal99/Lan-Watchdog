def diagnose(devices):
    statuses = {
        device["id"]: device["current_status"]
        for device in devices
    }

    known = [
        status for status in statuses.values()
        if status != "UNKNOWN"
    ]

    if not known:
        return "In attesa delle prime misurazioni: nessun dato disponibile."

    if all(status == "DOWN" for status in known) and len(known) == len(statuses):
        return "Tutti gli endpoint monitorati risultano non raggiungibili. Possibile problema di connettività generale."

    if "DOWN" in known:
        down_count = known.count("DOWN")
        total_count = len(statuses)

        return (
            f"Rilevati {down_count} endpoint non raggiungibili "
            f"su {total_count}. Verificare i dispositivi interessati "
            "e la relativa connettività."
        )

    if "UNKNOWN" in statuses.values():
        return "Misurazioni in corso: alcuni endpoint non dispongono ancora di uno stato aggiornato."

    return "Tutti gli endpoint monitorati risultano raggiungibili."