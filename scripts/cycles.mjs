import assert from "node:assert/strict";
import { createHash } from "node:crypto";

export const dates = ["2024-06-01", "2024-06-02"];
export const deploymentArgs = ["BER", dates[0], 2n];
export const sha = input => createHash("sha256").update(input).digest("hex");

export function canonical(value) {
  if (typeof value === "bigint") return Number(value);
  if (Array.isArray(value)) return value.map(canonical);
  if (value instanceof Map) return canonical(Object.fromEntries(value));
  if (value !== null && typeof value === "object") {
    return Object.fromEntries(Object.keys(value).sort().map(key => [key, canonical(value[key])]));
  }
  return value;
}

async function acquire(day) {
  const source = `https://archive-api.open-meteo.com/v1/archive?latitude=52.52&longitude=13.41&start_date=${day}&end_date=${day}`
    + "&hourly=temperature_2m&timezone=GMT&models=era5";
  const response = await fetch(source, { signal: AbortSignal.timeout(25000) });
  assert(response.ok, `ERA5 HTTP ${response.status}`);
  const data = await response.json();
  assert.equal(data.utc_offset_seconds, 0);
  assert.equal(data.hourly_units.temperature_2m, "°C");
  assert.deepEqual(data.hourly.time, Array.from({ length: 24 }, (_, hour) => `${day}T${String(hour).padStart(2, "0")}:00`));
  assert.equal(data.hourly.temperature_2m.length, 24);
  const samples_tenths_c = data.hourly.temperature_2m.map(value => {
    assert(Number.isFinite(value) && value >= -100 && value <= 70);
    return Math.sign(value) * Math.round(Math.abs(value) * 10);
  });
  const grid_lat_e4 = Math.round(data.latitude * 10000), grid_lon_e4 = Math.round(data.longitude * 10000);
  assert.deepEqual([grid_lat_e4, grid_lon_e4], [525000, 135000]);
  return { source, grid_lat_e4, grid_lon_e4, samples_tenths_c };
}

const range = (a, b) => Math.abs(a[1] - b[1]);

export function batchCount(samples, final) {
  // Collapse plateaus before locating extrema in the complete prefix.
  const unique = samples.flatMap((value, index) => value === samples[index + 1] ? [] : [[index, value]]);
  const reversals = unique.filter(([, value], i) => {
    if (i === unique.length - 1) return final;
    if (i === 0) return true;
    return (value - unique[i - 1][1]) * (unique[i + 1][1] - value) < 0;
  });
  let residual = [];
  const cycles = [];
  const emit = (a, b, half_cycles) => cycles.push({ from_hour: a[0], to_hour: b[0], range_tenths_c: range(a, b), half_cycles });
  for (const point of reversals) {
    while (residual.length >= 2 && range(residual.at(-1), point) >= range(residual.at(-2), residual.at(-1))) {
      emit(residual.at(-2), residual.at(-1), residual.length === 2 ? 1 : 2);
      residual = residual.length === 2 ? residual.slice(1) : residual.slice(0, -2);
    }
    residual.push(point);
  }
  if (final) {
    residual.slice(1).forEach((point, index) => emit(residual[index], point, 1));
    residual = [];
  }
  const spectrum = {};
  for (const { range_tenths_c, half_cycles } of cycles) spectrum[range_tenths_c] = (spectrum[range_tenths_c] ?? 0) + half_cycles;
  return { cycles, spectrum, residual, pending: final ? null : unique.at(-1) };
}

export async function independentlyEvaluate() {
  const evidence = await Promise.all(dates.map(acquire));
  const steps = [{ label: "deploy" }];
  let emitted = 0;
  for (const [index, day] of dates.entries()) {
    const processed = index + 1, final = processed === dates.length;
    const series = evidence.slice(0, processed).flatMap(item => item.samples_tenths_c);
    const result = batchCount(series, final);
    const summary = { site: "BER", start: dates[0], days: dates.length, processed, final,
      grid: [525000, 135000], pending: result.pending, reversals: result.residual, spectrum: result.spectrum };
    const cycles = result.cycles.slice(emitted);
    emitted = result.cycles.length;
    steps.push({ label: `append-day-${processed}`, method: "append_day", args: [day],
      record: canonical({ day, evidence: evidence[index], cycles, final, summary }) });
  }
  assert(steps[2].record.cycles.some(cycle => cycle.from_hour < 24 && cycle.to_hour >= 24));
  return { steps, summary: steps.at(-1).record.summary };
}
