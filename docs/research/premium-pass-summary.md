# Premium pass: summary

December 11, 2026. Branch `premium-pass`, committed locally. Not merged, not pushed, not deployed.
Full research and audit: `docs/research/premium-pass.md`.

## The honest headline

The site was already good on what the research supports most: prices up front, one clear button at the top, a
simple fast design, easy contact. The biggest gaps left are things only Harris can supply (below). The three
changes built here are small and safe. Expect a modest lift from them, not a big one.

## What was built (homepage only)

1. **Harris named by the button and on the quiz card.** The hero line now reads "A free 20-minute call with
   Harris, who does the work". The quiz card says the answers go straight to Harris. No photo in either place: the
   photo shows once, in the "Hi, I'm Harris" section.
2. **"Check us yourself" replaced "100/100 on our own check".** It shows the page's four Google Lighthouse
   scores with the date, and a link that runs Google's PageSpeed test on the page.
3. **"Hi, I'm Harris" and "Our promise" moved from 9th section to 3rd**, so they come before the prices.

Also checked: 119 pages and about 5,400 links, anchors and images for errors. None broken, nothing to fix.

## What was left alone, on purpose

- No hero picture or animation. The research favours simple, familiar pages.
- No badges, logo strips, video testimonials or big round numbers. Weak evidence, and we have no honest ones.
- No testimonials, reviews, results or guarantee. We have none that are real yet.
- The quiz. See "Watch" below.

## What only Harris can close (bigger than anything built here)

1. Five Google reviews, then set `GBP_URL` in `scripts/site.py`.
2. Up to three client quotes with full name and business.
3. One real before and after from client work, with permission.
4. A decision on a guarantee (for example: don't like the design on the preview link, don't pay).
5. A larger, brighter photo. The current one is small and dark at this size.

## Second opinion

The Codex CLI was started but hung for about 12 hours with no output, so it was stopped. A strict self-review
was done instead. Findings:

- **Fixed:** the quiz card said "He gets back to you". Changed to "Harris, who gets back to you".
- **Open, check before merging:** the scores shown (99, 100, 100, 100) come from our own Lighthouse run on the
  live site on December 10. Google's PageSpeed tool rate-limited this computer, so the numbers were not confirmed
  on Google's own page. Click "Run Google's test on this page" once. If Google shows a clearly lower Performance
  number, change the figure or drop that tile.
- **Done December 11:** after going live, three Lighthouse runs on avellolabs.com gave 99, 99 and 98 for
  Performance and 100 for the rest, so the page shows 99, 100, 100, 100 with that date.
- **Accepted:** the PageSpeed link sends people to Google in a new tab. That is the point of checkable proof.
- **Changed December 11:** the small photos in the hero and quiz were removed at Harris's request. The photo
  shows once, in the "Hi, I'm Harris" section.

## Watch

The research does not back a multi-step form for a form this short, and none of the 10 agency sites uses one.
Read the Monday step counts for two or three weeks. If most people who answer question 1 stop at question 2 or
3, go back to the single short form.

## Checks run on the branch

- `scripts/test_site.py`: 46 tests pass.
- Quiz and tracking: 26 of 26 browser checks pass (steps, back button, offers, counts, no JavaScript).
- No sideways scroll at 390.
- Lighthouse mobile, local: 100 performance, 100 accessibility, 100 SEO. Best practices shows 96 only on a local
  server (the analytics beacon is blocked there); the live site scores 100. One of five runs gave 94 performance
  while the computer was busy; the other four gave 100.
