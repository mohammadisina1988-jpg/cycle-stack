# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }

from datetime import date, timedelta
import json
import re

from genlayer import *


SOURCE = "https://archive-api.open-meteo.com/v1/archive"
SITES = {"BER": ("52.52", "13.41"), "PHX": ("33.45", "-112.07"), "OSL": ("59.91", "10.75")}


def _fixed(value, places: int) -> int:
    raw = str(value)
    if re.fullmatch(r"-?[0-9]{1,3}(?:\.[0-9]{1,16})?", raw) is None:
        raise ValueError("Invalid decimal")
    whole, _, fraction = raw.lstrip("-").partition(".")
    digits = fraction.ljust(places + 1, "0")
    magnitude = int(whole) * 10 ** places + int(digits[:places]) + (int(digits[places]) >= 5)
    return -magnitude if raw.startswith("-") else magnitude


def _observe(site: str, day: str) -> dict:
    lat, lon = SITES[site]
    source = (f"{SOURCE}?latitude={lat}&longitude={lon}&start_date={day}&end_date={day}"
              "&hourly=temperature_2m&timezone=GMT&models=era5")
    response = gl.nondet.web.get(source)
    if response.status != 200 or len(response.body) > 16_384:
        raise gl.vm.UserError("ERA5 temperature evidence unavailable")
    try:
        data = json.loads(response.body, parse_float=str)
        hourly = data["hourly"]
        grid_lat, grid_lon = _fixed(data["latitude"], 4), _fixed(data["longitude"], 4)
        if (data["utc_offset_seconds"] != 0 or data["hourly_units"]["temperature_2m"] != "°C"
                or hourly["time"] != [f"{day}T{i:02d}:00" for i in range(24)]
                or len(hourly["temperature_2m"]) != 24 or abs(grid_lat - _fixed(lat, 4)) > 5000
                or abs(grid_lon - _fixed(lon, 4)) > 5000):
            raise ValueError("Temperature series identity mismatch")
        samples = [_fixed(sample, 1) for sample in hourly["temperature_2m"]]
        if any(not -1000 <= sample <= 700 for sample in samples):
            raise ValueError("Temperature outside supported range")
        return {"source": source, "grid_lat_e4": grid_lat, "grid_lon_e4": grid_lon, "samples_tenths_c": samples}
    except (TypeError, ValueError, KeyError):
        raise gl.vm.UserError("Invalid or incomplete ERA5 temperature evidence") from None


def _cycle(left: list[int], right: list[int], half_cycles: int) -> dict:
    return {"from_hour": left[0], "to_hour": right[0], "range_tenths_c": abs(left[1] - right[1]),
            "half_cycles": half_cycles}


def _push(stack: list[list[int]], point: list[int], cycles: list[dict]) -> None:
    stack.append(point)
    while len(stack) >= 3:
        left, middle, right = stack[-3:]
        if abs(right[1] - middle[1]) < abs(middle[1] - left[1]):
            break
        if len(stack) == 3:
            cycles.append(_cycle(left, middle, 1))
            del stack[0]
        else:
            cycles.append(_cycle(left, middle, 2))
            del stack[-3:-1]


def _advance(state: dict, samples: list[int], start_hour: int, final: bool) -> list[dict]:
    cycles = []
    pending, direction, stack = state["pending"], state["direction"], state["reversals"]
    for hour, value in enumerate(samples, start_hour):
        if pending is not None and value != pending[1]:
            next_direction = 1 if value > pending[1] else -1
            if direction != next_direction:
                _push(stack, pending, cycles)
            direction = next_direction
        pending = [hour, value]
    if final:
        _push(stack, pending, cycles)
        cycles.extend(_cycle(left, right, 1) for left, right in zip(stack, stack[1:]))
        stack.clear()
        pending, direction = None, 0
    state["pending"], state["direction"] = pending, direction
    spectrum = state["spectrum"]
    for item in cycles:
        key = str(item["range_tenths_c"])
        spectrum[key] = spectrum.get(key, 0) + item["half_cycles"]
    return cycles


def _encode(obj: dict) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"))


class CycleStack(gl.Contract):
    site: str
    start: str
    days: u256
    processed: u256
    accumulator: str
    observations: TreeMap[str, str]

    def __init__(self, site: str, start: str, days: u256):
        if site not in SITES or not 1 <= days <= 7 or re.fullmatch(r"20[0-8][0-9]-[0-9]{2}-[0-9]{2}", start) is None:
            raise gl.vm.UserError("Invalid site, start date or day count")
        try:
            date.fromisoformat(start)
        except ValueError:
            raise gl.vm.UserError("Invalid site, start date or day count") from None
        self.site, self.start, self.days, self.processed = site, start, days, u256(0)
        self.accumulator = _encode({"pending": None, "direction": 0, "reversals": [], "spectrum": {}})

    @gl.public.write
    def append_day(self, day: str) -> dict:
        processed = int(self.processed)
        if self.processed == self.days:
            raise gl.vm.UserError("Time series is complete")
        expected = (date.fromisoformat(self.start) + timedelta(days=processed)).isoformat()
        if day != expected:
            raise gl.vm.UserError("Expected the next archive day")
        site, prior, final = self.site, self.accumulator, self.processed + 1 == self.days

        def evaluate() -> str:
            evidence = _observe(site, day)
            state = json.loads(prior)
            if processed:
                if state["grid"] != [evidence["grid_lat_e4"], evidence["grid_lon_e4"]]:
                    raise gl.vm.UserError("ERA5 grid cell changed during the series")
            else:
                state["grid"] = [evidence["grid_lat_e4"], evidence["grid_lon_e4"]]
            cycles = _advance(state, evidence["samples_tenths_c"], processed * 24, final)
            return _encode({"day": day, "evidence": evidence, "cycles": cycles, "state": state, "final": final})

        def validate(leader) -> bool:
            if not isinstance(leader, gl.vm.Return):
                return False
            try:
                return leader.calldata == evaluate()
            except gl.vm.UserError:
                return False

        result = json.loads(gl.vm.run_nondet_unsafe(evaluate, validate))
        self.accumulator = _encode(result.pop("state"))
        self.observations[day] = _encode(result)
        self.processed = u256(processed + 1)
        return {**result, "summary": self.get_summary()}

    @gl.public.view
    def get_day(self, day: str) -> dict | None:
        return json.loads(self.observations[day]) if len(day) == 10 and day in self.observations else None

    @gl.public.view
    def get_summary(self) -> dict:
        state = json.loads(self.accumulator)
        return {"site": self.site, "start": self.start, "days": int(self.days), "processed": int(self.processed),
                "final": self.processed == self.days, "grid": state.get("grid"), "pending": state["pending"],
                "reversals": state["reversals"], "spectrum": state["spectrum"]}
