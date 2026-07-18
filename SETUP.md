# Driftsättning

## 1. Ta reda på vilken Pi det är

När du har SSH:at in (eller kopplat skärm/tangentbord), kör:

```bash
cat /proc/device-tree/model
```

Ger t.ex. `Raspberry Pi 4 Model B Rev 1.4` eller `Raspberry Pi 5 Model B Rev 1.0`.

Båda klarar det här projektet utan problem — gpsd + en liten Flask-app är helt lätt jobb.
Pi 5 är snabbare och har snabbare I/O, men spelar ingen roll här. Enda praktiska
skillnaden: Pi 5 saknar analog ljud/komposit-video och har annat GPIO-bibliotek om du
senare vill koppla in mer hårdvara.

## 2. Flasha SD-kortet

Använd Raspberry Pi Imager (https://www.raspberrypi.com/software/):

1. Välj OS: **Raspberry Pi OS Lite (64-bit)** — du behöver inget skrivbord, bara SSH.
2. Klicka kugghjulet (avancerade inställningar) innan du skriver:
   - Aktivera SSH, sätt lösenord eller din publika SSH-nyckel
   - Konfigurera Wi-Fi (SSID/lösenord, land: SE)
   - Sätt hostname, t.ex. `gpstracker`
3. Skriv till kortet, sätt i Pi:n, starta.
4. Anslut: `ssh pi@gpstracker.local` (eller vad du satte som hostname/lösenord).

## 3. GPS-puck (Bluetooth — GlobalSat BT-359)

Den puck vi faktiskt använder (BT-359, SiRF-chip) är Bluetooth, inte USB —
USB-porten är bara laddning. Om du har en riktig USB-GPS istället (t.ex.
BU-353N5/VK-172), hoppa till "USB-alternativ" nedan.

**Viktigt om routern:** om ditt WiFi har MAC-filtrering (t.ex. UniFi) —
det påverkar inte Bluetooth, bara WiFi. Se steg 2 (Wi-Fi) om Pi:n inte
dyker upp i klientlistan där.

Parkoppla (ingen PIN behövs för denna puck, öppen SPP):

```bash
sudo hciconfig hci0 up
sudo hcitool scan          # notera MAC-adressen, t.ex. 00:0D:B5:37:88:61
sudo rfcomm bind 0 <MAC> 1
cat /dev/rfcomm0           # ska ge $GPGGA/$GPRMC-rader (NMEA). Ctrl-C för att avbryta.
```

Om datan är binärt skräp istället för NMEA-text: pucken kan ha växlat till
SiRF binärläge (händer ibland vid batteri-ur/i-cykling). gpsd hanterar
SiRF binärt automatiskt också — kolla `gpsd -N -D5 -n /dev/rfcomm0` och
leta efter `"driver":"SiRF"` i klientutdata, det räcker.

**Länken är känd flaky** (svag/marginell BT-länk, kan fastna i
"config"-state). Därför finns `gps-bt-bind.service` (i detta repo) — en
enkel self-heal-loop som kollar var 60:e sekund och räddar/omstartar
gpsd om länken tappats. Installera den:

```bash
sudo cp gps-bt-bind.service /etc/systemd/system/
sudo nano /etc/systemd/system/gps-bt-bind.service   # byt ut MAC-adressen om annan puck
sudo systemctl daemon-reload
sudo systemctl enable --now gps-bt-bind.service
```

### USB-alternativ

Sätt i en USB-seriell GPS, kontrollera att den syns:

```bash
lsusb
ls /dev/ttyUSB* /dev/ttyACM*   # en av dessa ska dyka upp
```

## 4. Installera gpsd

```bash
sudo apt update
sudo apt install -y gpsd gpsd-clients python3-gps python3-flask
```

Redigera `/etc/default/gpsd`:

```
DEVICES="/dev/rfcomm0"    # eller /dev/ttyUSB0 / ttyACM0 vid USB-GPS, se steg 3
GPSD_OPTIONS="-n"
```

Starta om och testa:

```bash
sudo systemctl restart gpsd
cgps -s
```

Du bör se satelliter och efter en stund en fix (kan ta 30–60 sek utomhus första
gången, "cold start"). **GPS kräver fri sikt mot himlen** — fungerar dåligt/inte
alls inomhus.

## 5. Kopiera koden till Pi:n

Från din Mac, i mappen `rpi-gps-tracker`:

```bash
scp -r app.py templates static gps-tracker.service gps-bt-bind.service pi@gpstracker.local:/home/pi/rpi-gps-tracker/
```

## 6. Kör som tjänst

```bash
ssh pi@gpstracker.local
sudo cp /home/pi/rpi-gps-tracker/gps-tracker.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now gps-tracker
sudo systemctl status gps-tracker
```

## 7. Öppna live-kartan

Från valfri enhet på samma nätverk:

```
http://gpstracker.local:5000
```

Loggen sparas i `tracker.db` (SQLite) på Pi:n — en rad per fix, med tid,
position, höjd, hastighet, antal satelliter och skattad noggrannhet (eph).

## Felsökning

- Ingen fix alls → kolla `cgps -s`, se till att antennen har fri sikt utomhus.
- Sidan visar "Väntar på GPS-fix" → `systemctl status gps-tracker` och
  `journalctl -u gps-tracker -f` för loggar.
- Fel enhetsnamn → `dmesg | grep tty` efter att du satt i GPS-pucken.
