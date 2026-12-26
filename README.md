# LAN Watchdog

Monitoraggio automatico della rete LAN tramite Raspberry Pi 2B.

LAN Watchdog controlla periodicamente la raggiungibilità dei dispositivi configurati, registra le misurazioni in un database SQLite e mostra lo stato della rete attraverso una dashboard web.

## 1. Requisiti

- Raspberry Pi 2 Model B
- Raspberry Pi OS / Debian
- Python 3
- Connessione alla rete locale
- PC Windows con browser web (per consultare la dashboard)

## 2. Accesso alla dashboard

Da un dispositivo collegato alla stessa rete locale, aprire il browser e visitare:

**http://192.168.1.144:5000**

La dashboard mostra:
- Stato generale della rete.
- Stato dei dispositivi monitorati.
- Latenza e perdita di pacchetti.
- Storico delle misurazioni.
- Eventi di disconnessione.
- Statistiche di uptime.

## 3. Avvio automatico

LAN Watchdog è configurato come servizio **systemd**.

Il servizio:
- Si avvia automaticamente all'accensione del Raspberry Pi.
- Continua a funzionare anche dopo la chiusura della sessione SSH.
- Si riavvia automaticamente in caso di terminazione anomala.
- Registra i log nel journal di sistema.

Non è necessario avviare manualmente Python.

## 4. Comandi principali

Eseguire questi comandi tramite SSH sul Raspberry Pi.

### Verificare lo stato

```bash
sudo systemctl status lan-watchdog
```

### Avviare il servizio

```bash
sudo systemctl start lan-watchdog
```

### Arrestare il servizio

```bash
sudo systemctl stop lan-watchdog
```

### Riavviare il servizio

```bash
sudo systemctl restart lan-watchdog
```

### Abilitare l'avvio automatico

```bash
sudo systemctl enable lan-watchdog
```

### Disabilitare l'avvio automatico

```bash
sudo systemctl disable lan-watchdog
```

### Verificare se è attivo

```bash
sudo systemctl is-active lan-watchdog
```

## 5. Consultazione dei log

Visualizzare gli ultimi 40 messaggi:

```bash
sudo journalctl -u lan-watchdog -n 40 --no-pager
```

Seguire i log in tempo reale:

```bash
sudo journalctl -u lan-watchdog -f
```

Visualizzare i log dall'avvio corrente:

```bash
sudo journalctl -u lan-watchdog -b
```

Per uscire dalla visualizzazione in tempo reale premere `CTRL+C`.

### Limitare la dimensione del journal

Il journal systemd conserva i log di tutti i servizi del Raspberry. Per impostare un limite globale di 100 MB e 30 giorni:

```bash
sudo mkdir -p /etc/systemd/journald.conf.d
sudo tee /etc/systemd/journald.conf.d/lan-watchdog-retention.conf >/dev/null <<'EOF'
[Journal]
SystemMaxUse=100M
RuntimeMaxUse=100M
MaxRetentionSec=30day
EOF
sudo systemctl restart systemd-journald
sudo journalctl --vacuum-time=30d --vacuum-size=100M
```

Questi limiti si applicano anche ai log degli altri servizi.

## 6. Sviluppo e aggiornamento del codice

Il progetto viene sviluppato su Windows tramite Visual Studio Code e sincronizzato con il Raspberry Pi usando l'estensione SFTP.

Cartella locale:

```text
C:\Users\giuli\Documents\GitHub\lan-watchdog
```

Cartella sul Raspberry Pi:

```text
/home/giuli/lan-watchdog
```

La configurazione SFTP utilizza `uploadOnSave: true`.

Di conseguenza, quando viene salvato un file in VS Code, questo viene trasferito automaticamente sul Raspberry Pi.

### Avviare SFTP e inviare i file

SFTP non viene avviato come servizio separato sul Raspberry Pi: utilizza la porta SSH del sistema. Assicurarsi che SSH sia attivo sul Raspberry Pi e che sia raggiungibile dalla rete:

```bash
sudo systemctl status ssh
```

Se necessario, avviare e abilitare SSH:

```bash
sudo systemctl enable --now ssh
```

Su Windows:

1. Aprire la cartella locale `C:\Users\giuli\Documents\GitHub\lan-watchdog` in Visual Studio Code.
2. Installare l'estensione **SFTP** di Natizyskunk, se non è già installata.
3. Verificare che esista il file `.vscode/sftp.json`: contiene l'indirizzo `192.168.1.144`, la porta `22`, l'utente `giuli` e il percorso remoto `/home/giuli/lan-watchdog`.
4. Per inviare un singolo file: aprire il file nell'editor, premere `CTRL+SHIFT+P` e scegliere `SFTP: Upload Active File`.
5. Per inviare una cartella: aprire la cartella radice del progetto nell'Esplora file di VS Code, fare clic con il tasto destro sulla cartella `lan-watchdog` e scegliere `Upload Folder`. Questo metodo evita l'avviso `missing targets`, che viene mostrato da `SFTP: Upload Active Folder` quando nessuna cartella è selezionata o attiva.
6. In alternativa, premere `CTRL+SHIFT+P` e scegliere `SFTP: Upload Folder`, quindi selezionare la cartella `lan-watchdog` nella finestra proposta.
7. Per sincronizzare i file modificati localmente con il Raspberry Pi, usare `SFTP: Sync Local -> Remote` dal pannello comandi.

Al primo collegamento, SFTP chiede la password dell'utente `giuli`. Con `uploadOnSave: true`, ogni file salvato viene inviato automaticamente alla relativa cartella sul Raspberry Pi.

File esclusi dal trasferimento:

```text
.vscode
.git
__pycache__
.venv
instance
logs
*.pyc
```

Il database in `instance/` non viene quindi sovrascritto tramite SFTP. Dopo un invio manuale o automatico dei file sorgente, applicare le modifiche al servizio come descritto di seguito.

### Risolvere "missing targets" durante Upload Folder

L'avviso indica che il comando non è stato associato a una cartella del workspace. Controllare quanto segue:

1. Aprire il progetto con `File > Apri cartella...` e scegliere `C:\Users\giuli\Documents\GitHub\lan-watchdog`, non solo aprire il singolo file `README.md`.
2. Nell'Esplora file di VS Code, espandere il progetto e selezionare o fare clic con il tasto destro sulla cartella `lan-watchdog`.
3. Usare il menu contestuale `Upload Folder`, oppure selezionare la cartella nella finestra di `SFTP: Upload Folder`.
4. Se il comando continua a fallire, aprire `SFTP: Config`, verificare il percorso `remotePath` `/home/giuli/lan-watchdog` e ricaricare VS Code con `Developer: Reload Window`.

Il messaggio `download C:\Users\giuli\Documents\GitHub\lan-watchdog\README.md` indica un'operazione di download tentata da SFTP. Per trasferire i file locali verso il Raspberry Pi usare esclusivamente i comandi `Upload`, non `Download` o `Sync Remote -> Local`.

### Riavviare il servizio dopo l'aggiornamento

Dopo aver modificato e salvato il codice, collegarsi al Raspberry tramite SSH ed eseguire:

```bash
sudo systemctl restart lan-watchdog
```

Verificare che il servizio sia ripartito:

```bash
sudo systemctl status lan-watchdog
```

Controllare eventuali errori:

```bash
sudo journalctl -u lan-watchdog -n 40 --no-pager
```

**Attenzione:** il caricamento SFTP aggiorna i file, ma non riavvia automaticamente il servizio. Il riavvio tramite systemd è necessario per applicare le modifiche al codice Python.

## 7. Configurazione dei dispositivi

I dispositivi da monitorare sono definiti in `config.py`.

Parametri principali:

| Parametro | Valore |
|---|---:|
| Intervallo monitoraggio | 5 secondi |
| Timeout ping | 1 secondo |
| Fallimenti consecutivi per DOWN | 2 |
| Conservazione misurazioni | 600.000 controlli per dispositivo (~35 giorni) |
| Conservazione eventi chiusi | 90 giorni |
| Dimensione massima storico dashboard | 240 punti |

Per modificare dispositivi o parametri, intervenire in `config.py` e riavviare il servizio.

## 8. Database

Il database utilizzato è SQLite.

Percorso:

```text
/home/giuli/lan-watchdog/instance/lan_watchdog.db
```

Contiene:
- Misurazioni di rete.
- Eventi di disconnessione e ripristino.
- Informazioni necessarie al calcolo dell'uptime.

Le misurazioni più vecchie del limite configurato vengono eliminate periodicamente. Gli eventi chiusi vengono conservati per 90 giorni; gli eventi DOWN ancora aperti non vengono eliminati. Lo spazio liberato nel database SQLite viene riutilizzato; la dimensione del file non necessariamente diminuisce subito.

**Importante:** non cancellare o ricreare il database durante la normale manutenzione, altrimenti si rischia di perdere lo storico.

Prima di interventi importanti è consigliabile effettuare una copia di sicurezza:

```bash
cp instance/lan_watchdog.db instance/lan_watchdog_backup.db
```

## 9. Test del progetto

Per eseguire i test automatici:

```bash
cd /home/giuli/lan-watchdog
source .venv/bin/activate
python -m unittest discover -s tests -v
```

I test verificano il funzionamento del database, delle API e della logica di monitoraggio.

## 10. Risoluzione dei problemi

### La dashboard non si apre

Controllare il servizio:

```bash
sudo systemctl status lan-watchdog
```

Controllare che la porta 5000 sia in ascolto:

```bash
sudo ss -ltnp | grep 5000
```

Provare la connessione locale:

```bash
curl -I http://127.0.0.1:5000
```

### Il servizio non parte

Consultare i log:

```bash
sudo journalctl -u lan-watchdog -n 100 --no-pager
```

Dopo aver corretto eventuali errori:

```bash
sudo systemctl restart lan-watchdog
```

### Un dispositivo risulta DOWN

Verificare la connettività dal Raspberry Pi:

```bash
ping -c 4 192.168.1.152
```

Sostituire l'indirizzo IP con quello del dispositivo da controllare.

Un ping fallito non dimostra necessariamente una disconnessione fisica: potrebbero esserci firewall, dispositivi spenti o sospesi.

---

## 11. Informazioni sul servizio

| Proprietà | Valore |
|---|---|
| Nome servizio | `lan-watchdog` |
| Utente Linux | `giuli` |
| Directory progetto | `/home/giuli/lan-watchdog` |
| Ambiente Python | `.venv` |
| Porta HTTP | `5000` |
| Server web | Waitress |
| Framework | Flask |
| Database | SQLite |
| Gestione servizio | systemd |

**LAN Watchdog – Monitoraggio automatico della rete locale.**