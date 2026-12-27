import logging
import os
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse

import weather
from advisor import House, advise

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
LAT = float(os.getenv("LAT", "52.134"))   # Mallow
LON = float(os.getenv("LON", "-8.641"))
PLACE = os.getenv("PLACE", "Mallow, Co. Cork")
INDEX = Path(__file__).parent / "static" / "index.html"

def defaults():
    """House defaults can be set as Railway variables, e.g. KWP=5.2"""
    return {k: v for k in House().__dict__ if (v := os.getenv(k.upper())) is not None}

@app.get("/")
def index():
    return FileResponse(INDEX)

@app.get("/health")
def health():
    return {"ok": True}

@app.get("/api/advice")
async def advice(request: Request, soc: float = 50):
    house = House.from_params({**defaults(), **request.query_params})
    try:
        raw = await weather.fetch(LAT, LON, house.tilt, house.azimuth)
        raw2 = await weather.fetch(LAT, LON, house.tilt2, house.azimuth2) if house.kwp2 else None
        days = weather.to_days(raw, raw2)
    except Exception:
        logging.exception("forecast failed")
        raise HTTPException(502, "Could not get the forecast. Try again in a few minutes.")
    now = datetime.now(ZoneInfo("Europe/Dublin"))
    today = now.date().isoformat()
    days = [d for d in days if d["date"] >= today]
    # Round up: a load cannot start in an hour that has partly gone.
    start = min(now.hour + (1 if now.minute > 10 else 0), 24)
    results = advise(days, house, soc if soc == soc else 50, start)
    for day, result in zip(days, results):
        result.update({k: day[k] for k in ("sunrise", "sunset", "daylight_h", "sunshine_h")})
        result["rain"] = [h["rain_prob"] for h in day["hours"]]
        temps = [h["temp"] for h in day["hours"]]
        result.update(tmin=min(temps), tmax=max(temps))
    return {"place": PLACE, "lat": LAT, "lon": LON, "now_minute": now.minute, "updated": now.strftime("%H:%M"), "now_hour": now.hour,
            "now": days[0]["hours"][now.hour], "house": house.__dict__, "days": results}
