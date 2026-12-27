from advisor import House, advise, simulate, extra_cost

def day(gti=0, humidity=90):
    hours = [{"temp": 9, "humidity": humidity, "wind": 10, "cloud": 80, "rain_mm": 0, "rain_prob": 0,
              "gti": gti if 9 <= h < 16 else 0} for h in range(24)]
    return {"date": "2026-12-26", "hours": hours, "sunrise_h": 8.7, "sunset_h": 18.0}

def test_energy_balances_without_battery():
    house = House(battery_kwh=0, base_kw=1)
    cost, soc, imported, exported = simulate([0] * 24, house, 0)
    assert soc == 0 and exported == 0 and abs(imported - 24) < 1e-9

def test_load_is_free_of_grid_when_sun_covers_it():
    house = House(battery_kwh=0, base_kw=0)
    cost, grid = extra_cost([5] * 24, house, 0, {12: 2}, 0)
    assert grid == 0 and abs(cost - 2 * house.export_rate) < 1e-9

def test_cheap_dryer_wins_and_hungry_dryer_loses():
    assert advise([day()], House(dryer_kwh=1.0, night_dehum=0), 50, 8)[0]["verdict"] == "dry"
    assert advise([day()], House(dryer_kwh=4.5, night_dehum=0), 50, 8)[0]["verdict"] == "hang"

def test_only_the_two_indoor_options():
    for d in (day(), day(500, humidity=50)):
        assert advise([d], House(), 50, 8)[0]["verdict"] in ("dry", "hang")

def test_late_evening_waits():
    assert advise([day()], House(), 50, 22)[0]["verdict"] == "wait"

def test_bad_input_is_ignored():
    house = House.from_params({"kwp": "nan", "dryer_h": "99", "day_rate": "x"})
    assert house.kwp == 4.0 and house.dryer_h == 6 and house.day_rate == 0.35

def test_night_dehumidifier_runs_at_cheap_rate():
    plan = advise([day()], House(), 50, 8)[0]["dehumidifier"]
    assert plan["then"] == 23 and plan["start"] + 2 <= 23
    anytime = advise([day()], House(night_dehum=0), 50, 8)[0]["dehumidifier"]
    assert plan["cost"] < anytime["cost"]
