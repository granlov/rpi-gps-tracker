# Testplan: skarp drift

Jag har ingen nätverksåtkomst till din Pi, så varje fas kör du och klistrar
tillbaka output till mig — jag felsöker/verifierar löpande utifrån det.

## Fas 1 — Grundstart
1. Flasha SD-kort enligt `SETUP.md` (SSH + Wi-Fi förkonfigurerat).
2. Boota Pi:n, verifiera SSH: `ssh pi@gpstracker.local`.
3. Bekräfta modell: `cat /proc/device-tree/model`.

**Klart när:** du är inloggad via SSH.

## Fas 2 — GPS-hårdvara
1. Sätt i USB-GPS-pucken.
2. `lsusb` — syns enheten?
3. `dmesg | grep tty` — vilket device (`/dev/ttyUSB0` eller `/dev/ttyACM0`)?

**Klart när:** du har ett device-namn att sätta i gpsd-config.

## Fas 3 — gpsd fungerar fristående
1. Installera: `sudo apt install -y gpsd gpsd-clients python3-gps python3-flask`
2. Sätt device i `/etc/default/gpsd`, `sudo systemctl restart gpsd`.
3. `cgps -s` utomhus (fri sikt mot himlen) — vänta på 3D-fix (kan ta 30–60s kallstart).

**Klart när:** `cgps` visar en 3D-fix med rimligt antal satelliter (>4).
Detta är den vanligaste bromsklossen — testa den isolerat innan appen kopplas på.

## Fas 4 — Deploya appen
1. `scp -r app.py templates static gps-tracker.service pi@gpstracker.local:/home/pi/rpi-gps-tracker/`
2. Installera som tjänst (se `SETUP.md` steg 6).
3. `journalctl -u gps-tracker -f` — starta tjänsten och titta på loggen live.

**Klart när:** tjänsten startar utan fel och du ser den plocka upp fixar i loggen.

## Fas 5 — Live-karta, funktionstest
1. Öppna `http://gpstracker.local:5000` från en annan enhet på samma nät.
2. Bekräfta att markören dyker upp och flyttar sig när du rör GPS-pucken/Pi:n.
3. Kolla statusraden (fix-typ, antal satelliter, skattad noggrannhet `eph`).

**Klart när:** kartan uppdaterar position i realtid och statusraden ser rimlig ut.

## Fas 6 — Fälttest (verklig rörelse)
1. Ta med Pi + GPS utomhus (t.ex. i en ryggsäck om det ska vara mobilt), gå/cykla en känd sträcka.
2. Jämför loggad sträcka (`tracker.db`, tabellen `fixes`) mot verklig rutt — t.ex. exportera och titta i Google Maps/QGIS.
3. Notera typisk `eph` (skattad noggrannhet) under rörelse vs stillastående.

**Klart när:** spårad rutt stämmer visuellt med den du faktiskt gick, och
noggrannheten ligger i förväntat intervall (1–3 m öppen himmel).

## Fas 7 — Stabilitet
1. Låt tjänsten gå några timmar/över natten.
2. `sudo systemctl status gps-tracker` — fortfarande uppe?
3. `sudo reboot` — kommer tjänsten upp automatiskt igen? (`enable` gjort i Fas 4)
4. Kolla att `tracker.db` växer i rimlig takt (inte tom, inte explosiv).

**Klart när:** tjänsten överlever omstart och kör obevakat utan krascher.

## Definition of Done
- [ ] 3D-fix uppnås utomhus inom ~1 min
- [ ] Live-karta visar korrekt, uppdaterad position
- [ ] Rutt i loggen matchar verklig rörelse
- [ ] Tjänst startar automatiskt efter reboot
- [ ] Kört stabilt minst ett par timmar utan krasch

## Nästa steg efter godkänd testplan
Säg till när du är i Fas 1 eller 2 så går vi igenom output tillsammans.
