"""Laundry advice: PV estimate, hourly battery simulation, drying options.
Pure functions, no network, so they can be tested with made-up weather."""
from dataclasses import dataclass, fields

@dataclass
class House:
    # Every number here is a placeholder until replaced with the real one.
    kwp: float = 4.0            # main array size
    tilt: float = 35.0
    azimuth: float = 0.0        # 0 south, -90 east, 90 west
    kwp2: float = 0.0           # second array, if any
    tilt2: float = 35.0
    azimuth2: float = 90.0
    performance: float = 0.80   # inverter, wiring, dirt, heat losses
    battery_kwh: float = 5.0    # usable capacity
    battery_kw: float = 2.5     # max charge / discharge
    efficiency: float = 0.90    # round trip
    base_kw: float = 0.35       # house background load
    day_rate: float = 0.35      # EUR per kWh
    night_rate: float = 0.18
    night_start: int = 23
    night_end: int = 8
    export_rate: float = 0.20
    washer_kwh: float = 0.8
    washer_h: int = 2
    dryer_kwh: float = 1.8      # per load (heat pump ~1.5-2.5, condenser ~3-5)
    dryer_h: int = 2
    dehum_kw: float = 0.25
    dehum_h: int = 8
    earliest: int = 8           # earliest hour to start the washer
    latest: int = 20            # latest hour to start the washer
    done_by: int = 23           # tumble dryer must finish by this hour
    night_dehum: int = 1        # 1: dehumidifier only runs on the night rate
    margin: float = 0.0         # pay up to this much extra to have it dry today

    @classmethod
    def from_params(cls, params):
        house = cls()
        for f in fields(cls):
            try:
                value = float(params[f.name])
            except (KeyError, TypeError, ValueError):
                continue
            if value != value or abs(value) > 1000:  # NaN or silly
                continue
            if f.name not in ("azimuth", "azimuth2"):
                value = max(value, 0.0)
            setattr(house, f.name, int(value) if isinstance(getattr(house, f.name), int) else value)
        house.efficiency = min(max(house.efficiency, 0.5), 1.0)
        house.washer_h = min(max(house.washer_h, 1), 6)
        house.dryer_h = min(max(house.dryer_h, 1), 6)
        house.dehum_h = min(max(house.dehum_h, 1), 18)
        return house

    def price(self, hour):
        s, e = self.night_start, self.night_end
        night = (s <= hour or hour < e) if s > e else (s <= hour < e)
        return self.night_rate if night else self.day_rate

def simulate(pv, house, soc, extra=None, start=0):
    """Run one day hour by hour. pv and extra are kWh per hour.
    Returns net cost in EUR, end-of-day charge, import and export."""
    extra = extra or {}
    one_way = house.efficiency ** 0.5
    cost = imported = exported = 0.0
    for h in range(start, 24):
        net = pv[h] - house.base_kw - extra.get(h, 0.0)
        if net >= 0:
            charge = min(net, house.battery_kw, (house.battery_kwh - soc) / one_way)
            soc += charge * one_way
            out = net - charge
            exported += out
            cost -= out * house.export_rate
        else:
            draw = min(-net, house.battery_kw, soc * one_way)
            soc -= draw / one_way
            buy = -net - draw
            imported += buy
            cost += buy * house.price(h)
    return cost, soc, imported, exported

def extra_cost(pv, house, soc, load, start):
    """What a load really costs: day with it minus day without it,
    counting lost export and battery charge that has to be bought back."""
    base = simulate(pv, house, soc, start=start)
    with_it = simulate(pv, house, soc, load, start)
    refill = house.night_rate / house.efficiency
    cost = with_it[0] - base[0] + (base[1] - with_it[1]) * refill
    return cost, with_it[2] - base[2]

def spread(load, begin, hours, kwh):
    for h in range(begin, begin + hours):
        load[h] = load.get(h, 0.0) + kwh / hours

def best_plan(pv, house, soc, kind, start=0):
    """Cheapest washer start time for 'dryer' or 'dehumidifier'."""
    night = kind != "dryer" and bool(house.night_dehum)
    best = None
    for t in range(max(house.earliest, start), min(house.latest, 23) + 1):
        load = {}
        spread(load, t, house.washer_h, house.washer_kwh)
        second = t + house.washer_h
        if kind == "dryer":
            hours, kwh = house.dryer_h, house.dryer_kwh
        else:
            hours, kwh = house.dehum_h, house.dehum_kw * house.dehum_h
        if night:
            # Wash must be done before the night rate begins (if it begins in the evening).
            if second > (house.night_start if house.night_start >= 12 else 24):
                continue
            second = house.night_start % 24
            # Bought straight from the grid, so the battery is left alone.
            night_cost = sum(house.dehum_kw * house.price((second + i) % 24) for i in range(hours))
            cost, grid = extra_cost(pv, house, soc, load, start)
            cost, grid = cost + night_cost, max(grid, 0.0) + kwh
            load[second] = load.get(second, 0.0) + kwh  # only for the kWh total
        else:
            if second + hours > (min(house.done_by, 24) if kind == "dryer" else 24):
                continue
            spread(load, second, hours, kwh)
            cost, grid = extra_cost(pv, house, soc, load, start)
        if best is None or cost < best["cost"] - 1e-9:
            best = {"start": t, "then": second, "cost": cost,
                    "grid_kwh": max(grid, 0.0), "kwh": sum(load.values())}
    return best

def pv_by_hour(hours, house):
    return [(house.kwp * w["gti"] + house.kwp2 * w.get("gti2", 0.0)) / 1000 * house.performance
            for w in hours]

def dry_window(hours, day, min_hours=4):
    best, run = [], []
    for h in range(24):
        w = hours[h]
        after_sunrise = h >= day["sunrise_h"]
        before_sunset = h + 1 <= day["sunset_h"]
        no_chance = w["rain_prob"] == 0
        no_rain = w["rain_mm"] == 0
        ok = after_sunrise and before_sunset and no_chance and no_rain
        run = run + [h] if ok else []
        if len(run) > len(best):
            best = run
        # TODO 2
    if len(best) < min_hours:
        return None
    return best[0], best[-1] + 1   # hang, collect

def advise_day(day, house, soc, start=0):
    hours = day["hours"]
    pv = pv_by_hour(hours, house)
    soc = min(max(soc, 0.0), house.battery_kwh)
    dryer = best_plan(pv, house, soc, "dryer", start)
    dehum = best_plan(pv, house, soc, "dehumidifier", start)
    if dryer and (not dehum or dryer["cost"] - dehum["cost"] <= house.margin):
        verdict, title = "dry", "Wash and tumble dry"
        diff = dryer["cost"] - dehum["cost"] if dehum else 0
        why = (f"The dryer costs about €{dryer['cost']:.2f} for wash and dry"
               + (f", only €{diff:.2f} more than the dehumidifier." if diff > 0.005
                  else f", €{-diff:.2f} less than the dehumidifier." if diff < -0.005
                  else ", the same as the dehumidifier." if dehum else "."))
    elif dehum:
        verdict, title = "hang", "Wash and hang for the dehumidifier"
        why = (f"About €{dehum['cost']:.2f}"
               + (f", against €{dryer['cost']:.2f} with the dryer." if dryer else ". Too late for a dryer cycle."))
    else:
        verdict, title, why = "wait", "Leave it for tomorrow", "Too late to start a load inside your chosen hours."
    soc_end = simulate(pv, house, soc, start=start)[1]
    return {"date": day["date"], "verdict": verdict, "title": title, "why": why,
            "dryer": dryer, "dehumidifier": dehum,
            "solar_kwh": sum(pv[start:]), "solar_total_kwh": sum(pv), "pv": pv, "line": dry_window(hours, day),
            "soc_end": soc_end}

def advise(days, house, soc_percent, now_hour):
    soc = house.battery_kwh * min(max(soc_percent, 0), 100) / 100
    out = []
    for i, day in enumerate(days):
        result = advise_day(day, house, soc, now_hour if i == 0 else 0)
        soc = result.pop("soc_end")
        out.append(result)
    return out
