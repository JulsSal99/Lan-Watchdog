def diagnose(devices):
    statuses = {device["id"]: device["current_status"] for device in devices}
    dell = statuses.get("dell-ud22", "UNKNOWN")
    router = statuses.get("router-bridge", "UNKNOWN")
    gateway = statuses.get("gateway", "UNKNOWN")
    internet = statuses.get("internet", "UNKNOWN")
    known = [status for status in statuses.values() if status != "UNKNOWN"]
    if not known:
        return "In attesa delle prime misurazioni: nessuna diagnosi disponibile."
    if all(status == "DOWN" for status in statuses.values()):
        return "Tutti gli endpoint risultano DOWN: possibile problema della Raspberry o della connettività generale."
    if dell == "DOWN" and router == "DOWN":
        return "Dell UD22 e router bridge risultano DOWN: possibile problema della rete locale."
    if dell == "DOWN" and all(
        statuses.get(key) == "UP" for key in ("router-bridge", "gateway", "internet")
    ):
        return "Solo Dell UD22 risulta DOWN: possibile problema della docking station, del collegamento Ethernet o del PC. Un ping fallito non prova che sia scollegato."
    if internet == "DOWN" and all(
        statuses.get(key) == "UP" for key in ("dell-ud22", "router-bridge", "gateway")
    ):
        return "Solo Internet risulta DOWN: possibile problema della connessione Internet o del routing esterno."
    if gateway == "DOWN" and router == "UP":
        return "Il gateway risulta DOWN mentre il router bridge risponde: possibile problema del gateway o del suo percorso di rete."
    if "DOWN" in known:
        return "Rilevati endpoint non raggiungibili: verificare rete e dispositivo interessato; la diagnosi è indicativa."
    if "UNKNOWN" in statuses.values():
        return "Misurazioni in corso: la diagnosi sarà più affidabile quando tutti gli endpoint saranno stati controllati."
    return "Tutti gli endpoint monitorati risultano UP."
