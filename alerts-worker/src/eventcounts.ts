import { DurableObject } from "cloudflare:workers";
import type { Env } from "./env";
import { sendTelegram } from "./send";
import { countKey, localDay, nextMondayMorning, weeklySummary, type EventName } from "./events";

// Daily totals for the website's main buttons (see events.ts). One instance ("global") holds one number per
// button per day, and nothing else. Every Monday at 9am New York time it sends Harris the last two weeks'
// totals on Telegram. Totals older than 400 days are deleted.

const DAY = 24 * 3600_000;
const KEEP_DAYS = 400;
// A ceiling per button per day, so a script hammering the address can't run the numbers up without end.
const DAILY_CAP = 5000;

export class EventCounts extends DurableObject<Env> {
  async hit(event: EventName): Promise<void> {
    const now = Date.now(), key = countKey(localDay(now), event);
    const n = (await this.ctx.storage.get<number>(key)) ?? 0;
    if (n < DAILY_CAP) await this.ctx.storage.put(key, n + 1);
    if ((await this.ctx.storage.getAlarm()) === null) await this.ctx.storage.setAlarm(nextMondayMorning(now));
  }

  async alarm(): Promise<void> {
    const now = Date.now();
    const counts = await this.ctx.storage.list<number>({ prefix: "ev:" });
    await sendTelegram(this.env, weeklySummary(counts, localDay(now)));
    const cutoff = localDay(now - KEEP_DAYS * DAY);
    const old = [...counts.keys()].filter((k) => k.slice(3, 13) < cutoff);
    for (let i = 0; i < old.length; i += 128) await this.ctx.storage.delete(old.slice(i, i + 128));
    await this.ctx.storage.setAlarm(nextMondayMorning(now));
  }
}
