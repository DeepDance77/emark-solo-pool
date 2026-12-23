import test from "node:test";
import assert from "node:assert/strict";
import { DASH, formatAgo, formatBytes, formatDifficulty, formatDuration, formatHashrate, formatNumber, formatPercent, formatDem, formatTime, relErrorLabel, shortHash } from "../src/lib/format.ts";

test("Hashrate: Einheiten und drei gueltige Stellen", () => {
  assert.equal(formatHashrate(0), "0 H/s");
  assert.equal(formatHashrate(950), "950 H/s");
  assert.equal(formatHashrate(1_500), "1,50 kH/s");
  assert.equal(formatHashrate(12_345_678), "12,3 MH/s");
  assert.equal(formatHashrate(1.23e12), "1,23 TH/s");
  assert.equal(formatHashrate(335e12), "335 TH/s");
  assert.equal(formatHashrate(2.5e18), "2,50 EH/s");
  assert.equal(formatHashrate(999_700), "1,00 MH/s");            // keine "1000 kH/s"
});
test("Hashrate: fehlende oder ungueltige Werte ergeben einen Strich", () => {
  for (const v of [null, undefined, NaN, Infinity, -5]) assert.equal(formatHashrate(v as number), DASH);
});
test("Difficulty", () => {
  assert.equal(formatDifficulty(256), "256");
  assert.equal(formatDifficulty(0.5), "0,5");
  assert.equal(formatDifficulty(3.5), "3,5");
  assert.equal(formatDifficulty(1024), "1,02 k");
  assert.equal(formatDifficulty(1_048_576), "1,05 M");
  assert.equal(formatDifficulty(9.007e15), "9,01 P");
  assert.equal(formatDifficulty(1e-10), "1,0e-10");
  assert.equal(formatDifficulty(0), "0");
  assert.equal(formatDifficulty(null), DASH);
  assert.equal(formatDifficulty(-1), DASH);
});
test("Zahlen und Prozent", () => {
  assert.equal(formatNumber(1234567), "1.234.567");
  assert.equal(formatNumber(null), DASH);
  assert.equal(formatPercent(99.987), "99,99 %");
  assert.equal(formatPercent(40, 0), "40 %");
  assert.equal(formatPercent(undefined), DASH);
});
test("Dauer und 'vor ...'", () => {
  assert.equal(formatDuration(12), "12 s");
  assert.equal(formatDuration(60), "1 Min");
  assert.equal(formatDuration(192), "3 Min 12 s");
  assert.equal(formatDuration(7500), "2 Std 5 Min");
  assert.equal(formatDuration(7200), "2 Std");
  assert.equal(formatDuration(100_000), "1 T 3 Std");
  assert.equal(formatDuration(86400), "1 T");
  assert.equal(formatDuration(-1), DASH);
  assert.equal(formatAgo(2), "gerade eben");
  assert.equal(formatAgo(192), "vor 3 Min 12 s");
  assert.equal(formatAgo(null), "nie");
  assert.equal(formatAgo(undefined, "unbekannt"), "unbekannt");
});
test("DEM exakt aus Einheiten (1 DEM = 1.000.000), ohne Rundungsfehler", () => {
  assert.equal(formatDem(17_000_000), "17 DEM");
  assert.equal(formatDem(1_500_000), "1,5 DEM");
  assert.equal(formatDem(12_500_000), "12,5 DEM");
  assert.equal(formatDem(16_990_000), "16,99 DEM");
  assert.equal(formatDem(1), "0,000001 DEM");
  assert.equal(formatDem(0), "0 DEM");
  assert.equal(formatDem(1_234_567_000_000), "1.234.567 DEM");
  assert.equal(formatDem(-2_250_000), "-2,25 DEM");
  assert.equal(formatDem(1.5), DASH);
  assert.equal(formatDem(null), DASH);
});
test("Bytes, Zeit, Hash, Unsicherheit", () => {
  assert.equal(formatBytes(512), "512 B");
  assert.equal(formatBytes(2048), "2,00 KiB");
  assert.equal(formatBytes(123 * 1024 ** 3), "123 GiB");
  assert.equal(formatBytes(null), DASH);
  assert.equal(formatTime(1_700_000_000, "UTC"), "14.11.2023, 22:13:20");
  assert.equal(formatTime(0), DASH);
  assert.equal(formatTime(null), DASH);
  assert.equal(shortHash("0000000090ae6bab6c2abd99179a7632b84f286f876def641dd35c3221eee7be"), "00000000…eee7be");
  assert.equal(shortHash("abc"), "abc");
  assert.equal(shortHash(null), DASH);
  assert.equal(relErrorLabel(0.577), "±58 %");
  assert.equal(relErrorLabel(null), "");
});
