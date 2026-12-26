# sun.daylabs.dev - laundry day advisor

Weather (Open-Meteo) + estimated solar and battery + washer / dryer / dehumidifier.

## Run locally
    pip install -r requirements.txt
    uvicorn app:app --reload        # http://localhost:8000
    python -m pytest tests          # needs pytest

## Deploy on Railway
1. Push this folder to a new GitHub repo.
2. Railway: New Project > Deploy from GitHub repo.
3. Service > Settings > Networking > Custom Domain > `sun.daylabs.dev`.
4. In the DNS for daylabs.dev add BOTH records Railway shows:
   a CNAME named `sun` and a TXT named `_railway-verify.sun`.
   Without the TXT record the domain returns 404.
5. Wait for Railway to show it verified and the certificate issued.

## Your defaults
Edit them under "Our house" on the page (saved per device), or set Railway
variables so every device gets them: KWP, TILT, AZIMUTH, BATTERY_KWH,
DAY_RATE, NIGHT_RATE, EXPORT_RATE, DRYER_KWH, DEHUM_KW, etc.
(names match the fields in advisor.py). LAT, LON, PLACE change the location.

## Limits
- Battery level is set by hand; it is not read from the inverter.
- Day/night tariff only (no peak band), and no scheduled night charging.
- Open-Meteo's free tier is for non-commercial use.
