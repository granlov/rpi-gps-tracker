# rpi-gps-tracker

GPS-tracker för Raspberry Pi med USB-GPS-puck. Loggar position till SQLite
och visar en live-karta i webbläsaren.

- `app.py` — gpsd-lyssnare (bakgrundstråd) + Flask-server + SQLite-loggning
- `templates/index.html` — live-karta (Leaflet), pollar position var 1.5:e sekund
- `static/style.css` — enkel styling
- `gps-tracker.service` — systemd-tjänst för att köra allt automatiskt vid boot
- `SETUP.md` — steg-för-steg för att driftsätta på Pi:n

Se `SETUP.md` för installation. Noggrannhet: en vanlig u-blox-GPS med SBAS/EGNOS
ger typiskt 1–3 meter i öppen terräng — se chatten för detaljer om verklig
"meter-exakt" positionering (RTK) om det behövs.
