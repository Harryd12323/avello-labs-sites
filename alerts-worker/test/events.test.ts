import { test } from "node:test";
import assert from "node:assert/strict";
import { EVENTS, parseEvent, localDay, countKey, daysBefore, nextMondayMorning, weeklySummary } from "../src/events.ts";

test("only the known button and quiz step names are accepted", () => {
  for (const e of ["book", "call", "text", "examples", "q_need", "q_business", "q_reach", "form"]) assert.equal(parseEvent(JSON.stringify({ e })), e);
  assert.equal(Object.keys(EVENTS).length, 8);
  for (const bad of ["", "book", "null", "[]", '{"e":"signup"}', '{"e":5}', '{"e":"toString"}', '{"e":"book","x":"' + "y".repeat(300) + '"}'])
    assert.equal(parseEvent(bad), null, bad);
});

test("days are New York days", () => {
  assert.equal(localDay(Date.parse("2026-12-11T03:30:00Z")), "2026-12-10");   // 10:30pm the evening before
  assert.equal(localDay(Date.parse("2026-12-11T05:30:00Z")), "2026-12-11");
  assert.deepEqual(daysBefore("2026-03-02", 3), ["2026-02-27", "2026-02-28", "2026-03-01"]);
});

test("the summary goes out on Monday at 9am New York time, through daylight saving changes", () => {
  const ny = (ms: number) => new Date(ms).toLocaleString("en-US", { timeZone: "America/New_York", weekday: "short", hour: "numeric", minute: "2-digit", hourCycle: "h23" });
  assert.equal(nextMondayMorning(Date.parse("2026-12-10T20:00:00Z")), Date.parse("2026-12-14T14:00:00Z"));
  assert.equal(ny(nextMondayMorning(Date.parse("2026-12-10T20:00:00Z"))), "Mon 09:00");
  assert.equal(ny(nextMondayMorning(Date.parse("2026-03-06T12:00:00Z"))), "Mon 09:00");                       // clocks change Mar 8
  assert.equal(nextMondayMorning(Date.parse("2026-12-14T14:00:00Z")), Date.parse("2026-12-21T14:00:00Z"));    // sent just now: next week
});

test("the summary totals the last 7 days beside the 7 before, and leaves today out", () => {
  const counts = new Map<string, number>([
    [countKey("2026-12-14", "book"), 99],                                      // today: not counted yet
    [countKey("2026-12-13", "book"), 4], [countKey("2026-12-07", "book"), 3],  // last week: 7
    [countKey("2026-12-06", "book"), 2], [countKey("2026-11-30", "book"), 1],  // week before: 3
    [countKey("2026-11-29", "book"), 50],                                      // older: ignored
    [countKey("2026-12-10", "form"), 2], [countKey("2026-12-09", "q_need"), 6], [countKey("2026-12-09", "q_reach"), 3],
  ]);
  assert.equal(weeklySummary(counts, "2026-12-14"), [
    "Website buttons, 2026-12-07 to 2026-12-13", "Book a free call: 7 (week before: 3)", "Call: 0 (week before: 0)",
    "Text: 0 (week before: 0)", "See examples: 0 (week before: 0)", "Quiz 1, said what they need: 6 (week before: 0)",
    "Quiz 2, gave their business: 0 (week before: 0)", "Quiz 3, gave a phone or email: 3 (week before: 0)", "Contact form sent: 2 (week before: 0)",
  ].join("\n"));
  assert.doesNotMatch(weeklySummary(counts, "2026-12-14"), /\p{Extended_Pictographic}/u);
});
