# LAN Watchdog

Monitoraggio automatico della rete LAN tramite Raspberry Pi 2B.

LAN Watchdog controlla periodicamente la raggiungibilità dei dispositivi configurati, registra le misurazioni in un database SQLite e mostra lo stato della rete attraverso una dashboard web.

## 1. Requisiti

- Raspberry Pi 2 Model B
- Raspberry Pi OS / Debian
- Python 3
- Connessione alla rete locale
- PC Windows con browser web (per consultare la dashboard)

Per eseguire il traceroute dalla modale dei dettagli installare anche il comando di sistema:

```bash
sudo apt install traceroute
```

Per il traceroute UDP, in assenza di `traceroute` il server prova a usare `tracepath`. Le modalità ICMP (`-I`) e TCP (`-T`) richiedono invece `traceroute`; se il comando necessario non è disponibile, la modale mostra un errore esplicito.

La qualità del collegamento viene misurata in tempo reale con ping ICMP da 1 KiB a intervalli di circa un secondo, mostrando perdita pacchetti, latenza, jitter medio e grafico degli ultimi 60 campioni. Il monitoraggio parte automaticamente all'apertura della modale; i pulsanti Avvia e Sospendi lo controllano, e chiudere la modale interrompe i test. Ping e traceroute partono dal Raspberry Pi e non richiedono l'installazione o l'avvio di servizi sui dispositivi monitorati. I dettagli includono il MAC, l'interfaccia e lo stato ARP quando il Raspberry Pi li trova nella propria cache di rete; il MAC non è visibile per gli host su altre subnet. Non viene eseguito un test di throughput: una misura attendibile richiederebbe un servizio di test in esecuzione sul dispositivo remoto.

LAN Watchdog è installabile come PWA dai browser compatibili. Aprire il menu del browser e scegliere **Installa app** oppure **Aggiungi alla schermata Home**. L'installazione e il service worker richiedono HTTPS (fa eccezione `localhost`); l'interfaccia viene memorizzata per l'apertura offline, ma dati e monitoraggio richiedono il Raspberry Pi raggiungibile.

## 2. Accesso alla dashboard

Da un dispositivo collegato alla stessa rete locale, aprire il browser e visitare:

**http://IP_DEL_RASPBERRY:5000**

Al primo avvio, creare il nome utente e la password dell'amministratore. Per gli
accessi successivi usare le credenziali create. L'amministratore può aggiungere
altri utenti da **Impostazioni**.

La dashboard mostra:
- Stato generale della rete.
- Stato dei dispositivi monitorati.
- Latenza e perdita di pacchetti.
- Storico delle misurazioni.
- Eventi di disconnessione.
- Statistiche di uptime.

La scheda **Network** mostra le interfacce IPv4, le reti/gateway e i dispositivi
già presenti nella cache ARP del server. È una lettura passiva: non vengono
scansionati gli indirizzi della subnet. La ricerca di un router controlla solo
se il suo IP è nella cache locale; per consultare la tabella ARP del modem
servirebbe un'integrazione specifica per quel modello con credenziali autorizzate.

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

La dashboard è realizzata in React. Dopo aver modificato i file in `frontend/src`,
ricompilare gli asset prima di sincronizzarli:

```powershell
npm install
npm run build
```

Il bundle prodotto in `static/react/` è servito da Flask e usa nomi versionati.
La cartella generata resta inclusa in Git e nel trasferimento SFTP; non escludere
`static/react/`. `node_modules/` invece è ignorata da Git e SFTP. Dopo ogni build,
sincronizzare il progetto con `SFTP: Sync Local -> Remote` e riavviare il servizio.
Per sviluppo interattivo, avviare Flask e usare `npm run dev` in un secondo terminale.

La pagina separata `/settings` permette di configurare i dispositivi monitorati,
gestire gli utenti, sospendere o riprendere i ping e scegliere la posizione degli
avvisi di dispositivo offline. Per ogni dispositivo si possono scegliere icona,
attivazione, ping, intervallo e notifiche. Dispositivi, utenti e preferenze
vengono salvati nel database SQLite. Le frecce accanto ai dispositivi ne cambiano
l'ordine, persistito nella colonna `sort_order` e applicato anche alla dashboard.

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
3. Copiare `.vscode/sftp.example.json` in `.vscode/sftp.json` e inserire il proprio indirizzo, utente e percorso remoto. Il file `sftp.json` è locale e escluso da Git.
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
node_modules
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

La sezione **Impostazioni** della dashboard include uno switch per sospendere o
riprendere in tempo reale i ping di tutti i dispositivi. Quando sono sospesi,
la dashboard e lo storico restano disponibili e mostrano l'ultima misurazione.
La preferenza vale fino al riavvio del servizio.

`config.json` mantiene i parametri tecnici dell'applicazione e fornisce i
dispositivi iniziali quando si crea un database nuovo. All'avvio il programma usa
`config.json`; se il file non esiste, usa i valori di `config.example.json`.
Durante la distribuzione, creare `config.json` copiando l'esempio:

```bash
cp config.example.json config.json
```

Il file `config.json` è escluso da Git e non viene sovrascritto durante gli aggiornamenti.

Parametri principali:

| Parametro | Valore |
|---|---:|
| Intervallo monitoraggio | 5 secondi |
| Timeout ping | 1 secondo |
| Fallimenti consecutivi per DOWN | 2 |
| Conservazione misurazioni | 600.000 controlli per dispositivo (~35 giorni) |
| Conservazione eventi chiusi | 90 giorni |
| Dimensione massima storico dashboard | 240 punti |

Per cambiare i dispositivi dopo il primo avvio, usare **Impostazioni**: il
database è la fonte persistente per la configurazione live, che si applica al
monitoraggio senza riavviare il servizio. La stessa pagina permette di esportare
e importare un file JSON con i dispositivi e le preferenze di visualizzazione.
Il file non include utenti o password; i dispositivi assenti dal file importato
vengono disattivati, senza cancellare i relativi dati storici.
Per cambiare i parametri tecnici, intervenire in `config.json` e riavviare il
servizio.

Ogni dispositivo può avere una categoria e una relativa icona nella dashboard:

| Categoria | Valore JSON |
|---|---|
| Router | `router` |
| Access point | `access-point` |
| PC | `pc` |
| Server | `server` |
| Laptop | `laptop` |
| PC fisso | `pc-fisso` |
| Cellulare | `cellulare` |
| Generico | `generico` |

Esempio:

```json
{"id": "dell-ud22", "name": "Dell UD22", "ip": "192.168.1.152", "category": "generico"}
```

### Modalità debug e release

La configurazione supporta due profili:

- `release`: log informativi e intervallo di monitoraggio normale.
- `debug`: log dettagliati, controlli più frequenti e database separato `instance/lan_watchdog-debug.db`.

Su Windows è possibile usare i programmi di avvio inclusi:

```bat
run_debug.bat
run_release.bat
```

In alternativa, impostare il profilo tramite ambiente:

```bash
LAN_WATCHDOG_PROFILE=debug python app.py
LAN_WATCHDOG_PROFILE=release python app.py
```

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
- Dispositivi monitorati, utenti (password salvate come hash) e preferenze
  dell'applicazione.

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
ping -c 4 IP_DEL_DISPOSITIVO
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