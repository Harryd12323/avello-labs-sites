// Conversion counts for the website's main buttons: how many times a day each one was used. Nothing about the
// visitor is kept: no cookie, no ID, no IP address, no page history. The site posts {"e": "<name>"} to POST /event
// (assets/site.js), EventCounts (eventcounts.ts) adds one to that day's total, and Harris gets the totals on
// Telegram every Monday morning. This file is the plain logic, so it can be tested without a Worker.

// q_need, q_business and q_reach are the contact quiz's questions, counted when answered (once per visit), so the
// drop from one line to the next shows where people stop. The optional last question has no count: "form" follows it.
export const EVENTS = {
  book: "Book a free call", call: "Call", text: "Text", examples: "See examples",
  q_need: "Quiz 1, said what they need", q_business: "Quiz 2, gave their business", q_reach: "Quiz 3, gave a phone or email",
  form: "Contact form sent",
} as const;
export type EventName = keyof typeof EVENTS;

const TZ = "America/New_York";
const HOUR = 3600_000, DAY = 24 * HOUR;

/** The event named in a POST /event body, or null for anything else. */
export function parseEvent(raw: string): EventName | null {
  if (raw.length > 200) return null;
  try {
    const e = (JSON.parse(raw) as { e?: unknown } | null)?.e;
    return typeof e === "string" && Object.hasOwn(EVENTS, e) ? (e as EventName) : null;
  } catch {
    return null;
  }
}

/** The calendar day in New York, like 2026-12-10. */
export function localDay(ms: number): string {
  return new Intl.DateTimeFormat("en-CA", { timeZone: TZ, year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date(ms));
}

export function countKey(day: string, event: EventName): string {
  return `ev:${day}:${event}`;
}

/** The n days before `day` (not counting it), oldest first. */
export function daysBefore(day: string, n: number): string[] {
  const noon = Date.parse(`${day}T12:00:00Z`);
  return Array.from({ length: n }, (_, i) => new Date(noon - (n - i) * DAY).toISOString().slice(0, 10));
}

/** The first Monday 9am (New York) after `ms`. Steps an hour at a time, so daylight saving changes can't throw it off. */
export function nextMondayMorning(ms: number): number {
  const fmt = new Intl.DateTimeFormat("en-US", { timeZone: TZ, weekday: "short", hour: "numeric", hourCycle: "h23" });
  for (let t = Math.floor(ms / HOUR) * HOUR + HOUR; ; t += HOUR) {
    const parts = fmt.formatToParts(new Date(t));
    const get = (type: string) => parts.find((p) => p.type === type)?.value;
    if (get("weekday") === "Mon" && Number(get("hour")) === 9) return t;
  }
}

/** The Monday message: each button's total for the 7 days before `today`, beside the 7 days before those. */
export function weeklySummary(counts: Map<string, number>, today: string): string {
  const last = daysBefore(today, 7), prior = daysBefore(last[0], 7);
  const total = (days: string[], e: EventName) => days.reduce((sum, d) => sum + (counts.get(countKey(d, e)) ?? 0), 0);
  const lines = (Object.keys(EVENTS) as EventName[]).map((e) => `${EVENTS[e]}: ${total(last, e)} (week before: ${total(prior, e)})`);
  return [`Website buttons, ${last[0]} to ${last[6]}`, ...lines].join("\n");
}
