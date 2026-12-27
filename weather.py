"""Forecast from Open-Meteo (free for non-commercial use, no key)."""
import time
import httpx

URL = "https://api.open-meteo.com/v1/forecast"
HOURLY = ("temperature_2m,relative_humidity_2m,precipitation,precipitation_probability,"
          "wind_speed_10m,cloud_cover,global_tilted_irradiance")
DAILY = "sunrise,sunset,daylight_duration,sunshine_duration"
_cache = {}

async def fetch(lat, lon, tilt, azimuth):
    key = (lat, lon, round(tilt), round(azimuth))
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < 1800:
        return hit[1]
    params = {"latitude": lat, "longitude": lon, "tilt": key[2], "azimuth": key[3],
              "hourly": HOURLY, "daily": DAILY, "timezone": "Europe/Dublin", "forecast_days": 6}
    async with httpx.AsyncClient(timeout=15) as client:
        r = await client.get(URL, params=params)
        r.raise_for_status()
    if len(_cache) > 100:
        _cache.clear()
    _cache[key] = (time.time(), r.json())
    return _cache[key][1]

def to_days(raw, raw2=None):
    """Reshape the API response into 24-slot days."""
    h = raw["hourly"]
    index = {t: i for i, t in enumerate(h["time"])}
    index2 = {t: i for i, t in enumerate(raw2["hourly"]["time"])} if raw2 else {}
    num = lambda v: 0.0 if v is None else float(v)
    d = raw["daily"]
    days = []
    for n, date in enumerate(d["time"]):
        hours = []
        for hour in range(24):
            i = index.get(f"{date}T{hour:02d}:00")
            if i is None:  # the hour skipped by the clock change
                i = index[f"{date}T{max(hour - 1, 0):02d}:00"]
            # Radiation is averaged over for the PRECEDING hour, so read one ahead.
            j = min(i + 1, len(h["time"]) - 1)
            w = {"temp": num(h["temperature_2m"][i]), "humidity": num(h["relative_humidity_2m"][i]),
                 "wind": num(h["wind_speed_10m"][i]), "cloud": num(h["cloud_cover"][i]),
                 "rain_mm": num(h["precipitation"][j]), "rain_prob": 100.0 if h["precipitation_probability"][j] is None else float(h["precipitation_probability"][j]),
                 "gti": num(h["global_tilted_irradiance"][j])}
            if raw2:
                k = index2.get(h["time"][j])
                w["gti2"] = num(raw2["hourly"]["global_tilted_irradiance"][k]) if k is not None else 0.0
            hours.append(w)
        rise, sets = d["sunrise"][n][-5:], d["sunset"][n][-5:]
        as_h = lambda s: int(s[:2]) + int(s[3:]) / 60
        days.append({"date": date, "hours": hours, "sunrise": rise, "sunset": sets,
                     "sunrise_h": as_h(rise), "sunset_h": as_h(sets),
                     "daylight_h": num(d["daylight_duration"][n]) / 3600,
                     "sunshine_h": num(d["sunshine_duration"][n]) / 3600})
    return days
