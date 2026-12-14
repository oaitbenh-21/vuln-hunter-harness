import test from "node:test";
import assert from "node:assert/strict";
import { formatBytes, formatDate, pct, relativeTime, titleCase } from "../lib/utils";

test("formatBytes renders sensible units", () => {
  assert.equal(formatBytes(0), "0 B");
  assert.equal(formatBytes(512), "512 B");
  assert.equal(formatBytes(2048), "2 KB");
  assert.equal(formatBytes(5 * 1024 * 1024), "5 MB");
});

test("pct rounds a fraction", () => {
  assert.equal(pct(0.5), "50%");
  assert.equal(pct(0), "0%");
});

test("titleCase converts snake and kebab case", () => {
  assert.equal(titleCase("needs_review"), "Needs Review");
  assert.equal(titleCase("open-redirect"), "Open Redirect");
});

test("formatDate handles missing and invalid values", () => {
  assert.equal(formatDate(null), "—");
  assert.equal(formatDate("not-a-date"), "not-a-date");
});

test("relativeTime labels a past timestamp", () => {
  const past = new Date(Date.now() - 30_000).toISOString();
  assert.match(relativeTime(past), /ago$/);
});

test("relativeTime handles missing values", () => {
  assert.equal(relativeTime(null), "—");
});
