#!/usr/bin/env python3
"""Keep the shared parts of every Avello Labs page in sync, and start new pages.

Each page is plain, hand-edited HTML. The parts every page shares sit between marker comments:

    <!-- shared:head -->   ... <!-- /shared:head -->     robots/noindex, security policy, favicon, fonts, CSS, link preview tags
    <!-- shared:header --> ... <!-- /shared:header -->   skip link and site header/nav
    <!-- shared:footer --> ... <!-- /shared:footer -->   footer and the site script

Commands (run from the repo root, Python 3 only, nothing to install):

    python3 scripts/site.py sync
        Rewrites the shared blocks on every page from the templates below, marks the current
        page in the nav, rebuilds the blog list, blog/feed.xml and sitemap.xml, and refreshes
        worker/knowledge.txt (the site text the chat assistant answers from).

    python3 scripts/site.py new /pricing/ "Page title | Avello Labs" "Meta description"
        Creates pricing/index.html with the shared blocks and an empty article to fill in,
        then runs sync.

    python3 scripts/site.py post /blog/my-post/ "Post headline" "Meta description"
        Creates a draft blog post to fill in, then runs sync. Drafts carry noindex and stay out
        of the sitemap and the feed.

    python3 scripts/site.py publish /blog/my-post/
        Marks a draft as published, sets its publish and update dates to today, then runs sync.

    python3 scripts/site.py check-post post.txt
        Checks a post written in the blog text format (scripts/blogpost.py) against every rule a post must pass,
        and prints the result as JSON. Exits 1 if anything needs fixing.

    python3 scripts/site.py import-post post.txt
        Builds a draft post page from that text format (it must pass check-post first), then runs sync.

    python3 scripts/site.py post-image /blog/my-post/ https://unsplash.com/photos/<id> "Alt text" "Photographer" username
    python3 scripts/site.py post-figure /blog/my-post/ https://unsplash.com/photos/<id> "Alt text" "Photographer" username "A heading"
        Gives a post its picture from Unsplash: the hero at the top (also its link preview image), or one picture in
        the text above that section. Saved to assets/blog/<slug>/ as small WebP files, with the photographer's
        credit (scripts/blogimage.py; needs Pillow). A post written in the text format carries its hero in
        "Image:", "Image alt:" and "Image credit:" lines instead, and import-post adds it.

    python3 scripts/site.py problems
        Checks every problem page text file in scripts/problems/ (format: scripts/problems.py), builds each page,
        then runs sync (which also refreshes the homepage's problem buttons). Exits 1 if a file breaks a rule.

    python3 scripts/site.py questions
        Checks every question page text file in scripts/questions/ (format: scripts/questions.py), builds each page
        under /questions/, then runs sync (which lists the published ones on /faq/). Exits 1 if a file breaks a rule.

    python3 scripts/site.py industries
        Checks every industry page text file in scripts/industries/ (format: scripts/industries.py), builds each page
        under /industries/, then runs sync. Exits 1 if a file breaks a rule.

    python3 scripts/site.py check-questions | check-industries
        Only checks the text files against the rules, without building or syncing anything.

    python3 scripts/site.py keywords
        Prints, as JSON, the target keyword each page owns, so new posts don't compete with existing pages.

    python3 scripts/site.py check-keyword "how to show up on google maps"
        Prints, as JSON, the pages a new post with that keyword would compete with (an empty list: none).

Everything outside the markers (titles, meta descriptions, og tags, JSON-LD, page content) is
never touched.
"""
import html
import json
import math
import re
import subprocess
from html.parser import HTMLParser
import sys
from datetime import date, datetime, timezone
from email.utils import format_datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = "https://avellolabs.com"
EMAIL = "harris@avellolabs.com"
# The business phone number as it should be shown, like "(856) 555-0123". Empty hides every phone spot: the
# header's tap-to-call button, the footer, the homepage contact section and the structured data. Run sync after.
PHONE = "856-470-6300"
# True shows the "Text" links (the phone bar on small screens and the contact section) next to the call links.
# Set it to False if PHONE can't receive text messages.
PHONE_TEXTS = True
# Public profiles: the Google Business Profile's share link (in the profile: Share > Copy link) and the LinkedIn
# page. Empty leaves them out. When set, they're linked on /about/ and listed as sameAs in the structured data.
GBP_URL = ""
LINKEDIN_URL = ""

# Preview mode: every page carries noindex. Set to False and run `sync` to go live.
NOINDEX = False

# Folders that aren't part of the site's pages. demo/ is a standalone app demo with its own look, inline styles and
# scripts: the shared head's security policy would block them, so sync leaves it alone (and out of the sitemap).
SKIP = {"concepts", "brand", "work", "demo", "assets", "scripts", "worker", "check-worker", "alerts-worker", "workers-shared", ".git"}

# Chat assistant (see worker/). CHAT_ENDPOINT is the deployed Worker's /chat URL; leave it empty to hide
# the chat. CHAT_DEV_ENDPOINT is used only when the site is opened on localhost, for testing. Set it to
# None before publishing so the security policy doesn't list it.
CHAT_ENDPOINT = "https://avello-chat.avellolabs.workers.dev/chat"
CHAT_DEV_ENDPOINT = None
# Free tools backend (see check-worker/): /check, /preview, /crawlers and /ticket/newsletter. Each tool page
# gets its script from a page-specific block (TOOL_BLOCKS below), which sync fills in from here.
CHECK_BASE = "https://avello-check.avellolabs.workers.dev"
CHECK_ENDPOINT = f"{CHECK_BASE}/check"
# Lead alerts (see alerts-worker/): after a lead is emailed, the browser also posts it here for a Telegram alert.
ALERTS_ENDPOINT = "https://avello-alerts.avellolabs.workers.dev/lead"
# Public by design: Web3Forms access keys only let messages be sent to the key owner's inbox.
WEB3FORMS_KEY = "a6955225-5ff5-4562-ae2d-dfda9193580a"
# Cloudflare Web Analytics (no cookies): the token from Analytics & Logs, Web Analytics, avellolabs.com. Public by
# design, since it shows in the page source. While it's empty, no beacon is added and the security policy doesn't list it.
CF_ANALYTICS_TOKEN = "c13465b4292f4925a76c38488a1eff2e"
# Website quiz on /tools/ (see assets/quiz.js and alerts-worker/src/quiz.ts). TURNSTILE_SITE_KEY is the public
# site key of the "Avello quiz" Turnstile widget. While it's empty, the quiz only shows the guide to download:
# nothing is emailed, and the security policy doesn't list Turnstile.
TURNSTILE_SITE_KEY = "0x4AAAAAAF_2AgkJbluDNPxk"
QUIZ_ENDPOINT = ALERTS_ENDPOINT.rsplit("/", 1)[0] + "/quiz"
# The free guide form on each problem page posts here (same Worker, same Turnstile widget).
# Counts of the main buttons (book a call, call, text, see examples, form sent): daily totals, no cookies. Empty turns it off.
EVENTS_ENDPOINT = ALERTS_ENDPOINT.rsplit("/", 1)[0] + "/event"
GUIDE_ENDPOINT = ALERTS_ENDPOINT.rsplit("/", 1)[0] + "/guide"
# Problem page videos play from YouTube's no-cookie player, loaded only when someone presses play.
VIDEO_FRAME = "https://www.youtube-nocookie.com"
PROBLEMS_DIR = ROOT / "scripts" / "problems"
QUESTIONS_DIR = ROOT / "scripts" / "questions"
INDUSTRIES_DIR = ROOT / "scripts" / "industries"
# The homepage welcome video: its YouTube ID (empty shows nothing), the day it went up, a 1280x720 thumbnail at
# /assets/videos/welcome.jpg, and its transcript (paragraphs) in scripts/videos/welcome-transcript.txt.
WELCOME_VIDEO = "ftNlVSYWDOI"
WELCOME_VIDEO_DATE = "2026-11-15"
WELCOME_VIDEO_TITLE = "Is your website bringing you calls?"
WELCOME_VIDEO_DESCRIPTION = ("If you run a business in South Jersey or Philly, it usually comes down to one of three things: customers "
                             "can't find you, visitors don't call, or admin eats your evenings. Pick the one that sounds like you.")

# Blog (see blog/). Each post is a hand-written page at /blog/<slug>/. Its head says whether it's a draft
# (<meta name="blog:status">) and when it was published and updated (article:published_time and
# article:modified_time). From those, sync fills in the byline and reading time, the Article schema, the
# related links, the list on /blog/, blog/feed.xml and the sitemap.
BLOG_NAME = "Avello Labs blog"
BLOG_AUTHOR = "Avello Labs"
# The person who writes the posts, shown in the byline ("By Harris, Avello Labs") and as the article's author.
BLOG_AUTHOR_PERSON = "Harris"
BLOG_DESCRIPTION = "Practical website, search and AI answer tips for small local businesses."
WORDS_PER_MINUTE = 230

# Website build price ("Websites from ..."), shown wherever a page has <!-- shared:price --> markers, and in the
# homepage schema. Write it the way it should read, like "$1,500". While it's empty, every element marked data-price
# is hidden, and the chat assistant doesn't see it either.
PRICE_FROM = "$1,200"

# Monthly plans, the main offer on every page (shared:care-table, shared:plans-summary and the footer's plan strip).
# Care plan prices as they should read. GROWTH_PRICE is the Growth plan's monthly price, like "$499": while it's
# empty, the Growth plan shows "Quoted for your business" instead of a price, and sync prints a reminder.
CARE_PLANS = [("Basic", "$99"), ("Pro", "$149"), ("Premium", "$249")]
GROWTH_PRICE = "$449"

# The search a page is written to rank for. Blog posts carry theirs in <meta name="blog:keyword">; these are the
# other pages'. A new post's keyword must not compete with any of them (check-post).
PAGE_KEYWORDS = {
    "/": "fast websites and monthly website care for local businesses",
    "/seo/": "why seo matters for local businesses",
    "/aeo/": "what is aeo",
    "/website-care/": "ongoing website care",
    "/web-apps/": "custom web apps for small businesses",
    "/check/": "free website check",
    "/tools/": "free seo and aeo tools",
    "/tools/search-preview/": "google search preview tool",
    "/tools/ai-crawler-check/": "ai crawler check robots.txt",
    "/tools/schema-generator/": "local business schema generator",
    "/faq/": "website seo and care plan questions",
    "/about/": "about avello labs",
    "/plans/": "monthly website care and seo plans",
    "/industries/": "websites and seo for local businesses by industry",
    "/tools/website-cost-calculator/": "how much is my website costing me",
    "/fleet/": "verizon connect reveal reports for service fleets",
}

# Pages whose text the chat assistant answers from.
KNOWLEDGE_PAGES = ["/", "/seo/", "/aeo/", "/website-care/", "/web-apps/", "/tools/", "/faq/", "/about/", "/plans/", "/industries/", "/fleet/"]


def origin(url):
    return re.match(r"^https?://[^/]+", url).group(0) if url else ""

CONNECT = " ".join(o for o in ["https://api.web3forms.com", origin(CHAT_ENDPOINT), origin(CHAT_DEV_ENDPOINT or ""), origin(CHECK_ENDPOINT), origin(ALERTS_ENDPOINT)] if o)
CF_SCRIPT, CF_CONNECT = ("https://static.cloudflareinsights.com", "https://cloudflareinsights.com") if CF_ANALYTICS_TOKEN else ("", "")
# 'self' lets checkers such as Lighthouse read this site's own robots.txt from the page; without it they report it as missing.
CONNECT = " ".join(o for o in ["'self'", CONNECT, CF_CONNECT] if o)
TURNSTILE = "https://challenges.cloudflare.com" if TURNSTILE_SITE_KEY else ""
SCRIPT_SRC = " ".join(o for o in ["'self'", CF_SCRIPT, TURNSTILE] if o)
FRAME_SRC = "frame-src " + " ".join(o for o in [TURNSTILE, VIDEO_FRAME] if o) + "; "
CSP = (f"default-src 'self'; script-src {SCRIPT_SRC}; style-src 'self' https://fonts.googleapis.com; "
       f"font-src https://fonts.gstatic.com; img-src 'self' data:; connect-src {CONNECT}; {FRAME_SRC}"
       "form-action https://api.web3forms.com; base-uri 'self'; object-src 'none'")

NAV = [("/seo/", "SEO"), ("/aeo/", "AEO"), ("/website-care/", "Website care"), ("/web-apps/", "Web apps"),
       ("/styles/", "Styles"), ("/plans/", "Plans"), ("/tools/", "Free tools")]

# Pages that count as part of a nav item, besides the ones under its own path.
NAV_ALSO = {"/tools/": ["/check/"]}


# Link previews (iMessage, Slack, LinkedIn, Facebook, X). Every page shares one 1200x630 preview image. A page's
# title and description come from its own og tags, or else its <title> and meta description, or else the home page's.
OG_IMAGE = f"{SITE}/assets/og-image.png"
OG_IMAGE_ALT = "Avello Labs logo on a dark navy background"
HOME_TITLE = "Avello Labs | Fast Websites and Monthly Website Care"
HOME_DESCRIPTION = "Custom websites for local businesses, with Google SEO, AI search optimization and monthly care built in. Live in about a week once we have your content."


def social_tags(text, url):
    """Open Graph and Twitter card tags. The basic og tags a page writes itself (outside the markers) are left alone;
    any it lacks are added here."""
    own = _strip_blocks(text)
    t = re.search(r"<title>(.*?)</title>", own, re.S)
    title = _meta(own, "property", "og:title") or (html.unescape(t.group(1).strip()) if t else "") or HOME_TITLE
    desc = _meta(own, "property", "og:description") or _meta(own, "name", "description") or HOME_DESCRIPTION
    basics = {"og:type": "website", "og:site_name": "Avello Labs", "og:title": title, "og:description": desc, "og:url": SITE + url}
    tags = [("property", k, v) for k, v in basics.items() if not _meta(own, "property", k)]
    # A blog post with a picture (scripts/blogimage.py) shares that picture. Any other page can name its own 1200x630
    # picture in its head (<meta name="share:image" content="/assets/..."> plus share:image-alt); the rest share the logo.
    picture = post_image(own)
    own_image, own_alt = _meta(own, "name", "share:image"), _meta(own, "name", "share:image-alt")
    if picture:
        image, alt = SITE + picture["og"], picture["alt"]
    elif own_image.startswith("/assets/") and own_alt and (ROOT / own_image.strip("/")).exists():
        image, alt = SITE + own_image, own_alt
    else:
        image, alt = OG_IMAGE, OG_IMAGE_ALT
    tags += [("property", "og:image", image), ("property", "og:image:width", "1200"), ("property", "og:image:height", "630"),
             ("property", "og:image:alt", alt), ("name", "twitter:card", "summary_large_image"),
             ("name", "twitter:title", title), ("name", "twitter:description", desc), ("name", "twitter:image", image)]
    return "\n".join(f'<meta {attr}="{k}" content="{html.escape(v)}">' for attr, k, v in tags)


def shared_head(text="", url="/"):
    robots = ('<!-- Preview only: keeps search engines out. Set NOINDEX = False in scripts/site.py and run sync to go live. -->\n'
              '<meta name="robots" content="noindex, nofollow">\n') if NOINDEX else ""
    return f"""<!-- shared:head -->
{robots}<meta http-equiv="Content-Security-Policy" content="{CSP}">
<link rel="icon" type="image/png" sizes="48x48" href="/brand/favicon-48.png">
<link rel="icon" type="image/png" sizes="96x96" href="/brand/favicon-96.png">
<link rel="icon" type="image/png" sizes="192x192" href="/brand/favicon-192.png">
<link rel="icon" type="image/svg+xml" href="/brand/favicon.svg">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&amp;display=swap">
<link rel="stylesheet" href="/assets/site.css">
{business_schema()}
{social_tags(text, url)}
<!-- /shared:head -->"""


def phone_tel():
    """PHONE as a tel: link target, like +18565550123."""
    digits = re.sub(r"\D", "", PHONE)
    return "+" + (digits if len(digits) > 10 else "1" + digits)


PHONE_ICON = ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" '
              'aria-hidden="true"><path d="M22 16.9v3a2 2 0 0 1-2.2 2 19.8 19.8 0 0 1-8.6-3.1 19.5 19.5 0 0 1-6-6A19.8 19.8 0 0 1 2.1 4.2 '
              '2 2 0 0 1 4.1 2h3a2 2 0 0 1 2 1.7c.1 1 .4 1.9.7 2.8a2 2 0 0 1-.5 2.1L8 9.9a16 16 0 0 0 6 6l1.3-1.3a2 2 0 0 1 2.1-.4c.9.3 1.8.6 '
              '2.8.7a2 2 0 0 1 1.7 2Z"/></svg>')


def phone_link(cls):
    if not PHONE:
        return f"<!-- PHONE: set PHONE in scripts/site.py and run sync to show a tap-to-call number here ({cls}) -->"
    return f'<a class="{cls}" href="tel:{phone_tel()}">{PHONE_ICON}<span>{html.escape(PHONE)}</span></a>'


TEXT_ICON = ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" '
             'aria-hidden="true"><path d="M21 12a8 8 0 0 1-11.8 7L4 20l1.1-4.6A8 8 0 1 1 21 12Z"/></svg>')
MAIL_ICON = ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" '
             'aria-hidden="true"><rect x="3" y="5" width="18" height="14" rx="2"/><path d="m3 7 9 6 9-6"/></svg>')


def reach_links():
    """The homepage contact section's "Or skip the form" links: call, text (if PHONE_TEXTS) and email."""
    links = []
    if PHONE:
        links.append(f'<a class="reach" href="tel:{phone_tel()}">{PHONE_ICON}<span>Call {html.escape(PHONE)}</span></a>')
        if PHONE_TEXTS:
            links.append(f'<a class="reach" href="sms:{phone_tel()}">{TEXT_ICON}<span>Text {html.escape(PHONE)}</span></a>')
    links.append(f'<a class="reach" href="mailto:{EMAIL}">{MAIL_ICON}<span>{EMAIL}</span></a>')
    inner = "\n".join("          " + l for l in links)
    return f'<!-- shared:reach -->\n        <div class="reach-links">\n{inner}\n        </div>\n        <!-- /shared:reach -->'


def quick_bar(url=""):
    """Phones only: the one main button, with tap-to-call and tap-to-text, fixed to the bottom of the screen.
    Not on the Fleet Insights page, which has its own offer."""
    if url == "/fleet/":
        return ""
    call = f'\n  <a class="quick-link" href="tel:{phone_tel()}">{PHONE_ICON}<span>Call</span></a>' if PHONE else ""
    text = f'\n  <a class="quick-link" href="sms:{phone_tel()}">{TEXT_ICON}<span>Text</span></a>' if PHONE and PHONE_TEXTS else ""
    return f"""<nav class="quick-bar" id="quick-bar" aria-label="Get in touch">{call}{text}
  <a class="btn" href="/#contact">Book a free call</a>
</nav>
"""


def profiles():
    """[(url, label)] of the public profiles that are set."""
    return [(u, label) for u, label in [(GBP_URL, "Google Business Profile"), (LINKEDIN_URL, "LinkedIn")] if u]


def profile_links():
    """The "Find us elsewhere" list on /about/, from GBP_URL and LINKEDIN_URL. Empty leaves only a reminder."""
    if not profiles():
        return ("<!-- shared:profiles --><!-- PROFILES: set GBP_URL (and LINKEDIN_URL) in scripts/site.py and run sync "
                "to link the Google Business Profile here --><!-- /shared:profiles -->")
    items = "\n".join(f'          <li><a class="text-link" href="{html.escape(u)}" target="_blank" rel="noopener">{label}</a> '
                      f'<span class="sr">(opens in a new tab)</span></li>' for u, label in profiles())
    return f"""<!-- shared:profiles -->
        <h2 id="elsewhere">Find us elsewhere</h2>
        <p>Check us out for yourself:</p>
        <ul>
{items}
        </ul>
        <!-- /shared:profiles -->"""


def faq_schema(text):
    """FAQPage structured data built from the questions in the page's own <div class="faq">, so the two always match."""
    # The price is a shared block inside the answer text: keep its value, drop the other shared blocks.
    own = _strip_blocks(unwrap_prices(text))
    blocks = re.findall(r'<div class="faq">(.*?)\n\s*</div>', own, re.S)
    pairs = [p for b in blocks for p in re.findall(r"<details>\s*<summary>(.*?)</summary>(.*?)</details>", b, re.S)]

    def plain(s):
        text = " ".join(html.unescape(re.sub(r"<[^>]+>", " ", s)).split())
        return re.sub(r" ([,.;:!?)])", r"\1", text)      # "<b>More info</b>, then" -> "More info, then"

    data = {"@context": "https://schema.org", "@type": "FAQPage",
            "mainEntity": [{"@type": "Question", "name": plain(q), "acceptedAnswer": {"@type": "Answer", "text": plain(a)}}
                           for q, a in pairs]}
    return f'<!-- shared:faq-schema -->\n<script type="application/ld+json">{json.dumps(data, ensure_ascii=False)}</script>\n<!-- /shared:faq-schema -->'


def question_files():
    return sorted(QUESTIONS_DIR.glob("*.txt")) if QUESTIONS_DIR.is_dir() else []


def question_fields():
    sys.path.insert(0, str(ROOT / "scripts"))
    import questions
    return [questions.parse(f.read_text())["fields"] for f in question_files()]


def question_list():
    """The published question pages, listed on /faq/ (drafts left out)."""
    sys.path.insert(0, str(ROOT / "scripts"))
    import questions
    live = sorted((f for f in question_fields() if not questions.is_draft(f) and (ROOT / f["URL"].strip("/") / "index.html").exists()),
                  key=lambda f: f["Question"].lower())
    if not live:
        return "<!-- shared:question-list --><!-- Published question pages (site.py questions) are listed here. --><!-- /shared:question-list -->"
    items = "\n".join(f'          <li><a href="{html.escape(f["URL"])}">{html.escape(f["Question"])}</a></li>' for f in live)
    return f"""<!-- shared:question-list -->
        <h2 id="more-answers">More answers</h2>
        <ul class="question-list">
{items}
        </ul>
        <!-- /shared:question-list -->"""


# The care plan table: (row, why it matters, Basic, Pro, Premium). True means included, None means not included,
# text is shown as written.
CARE_ROWS = [
    ("Hosting", "Your site loads fast on secure hosting, so people don't give up before they call", True, True, True),
    ("Uptime and SSL monitoring", "We hear about it if your site goes down or its security certificate is about to run out, and we fix it fast", True, True, True),
    ("Backups", "Copies of your site we can put back if something goes wrong. A bad day doesn't mean starting over", True, True, True),
    ("SEO and AI search upkeep", "Your titles, business details and structured data kept current, so Google and AI tools show the right details", None, True, True),
    ("Monthly edits", "New hours, services or photos, done for you. No logging in and figuring it out", None, "1 hour", "3 hours"),
    ("Monthly report", "What we checked, what we changed and how the site is doing, so you can see what you're paying for", None, True, True),
    ("Faster support", "Your requests go first, for when a change can't wait", None, None, True),
]
# What the Growth plan includes each month (a draft for Harris to confirm, 2026-11-26).
GROWTH_ITEMS = [
    "Everything in the Pro care plan",
    "Your Google Business Profile kept fresh: a post each month, your new photos added, details checked",
    "One new page or post a month, aimed at something your customers search for",
    "A monthly look at how you show up on Google and in AI answers, and fixes for what's holding you back",
]


def care_from():
    return CARE_PLANS[0][1] if CARE_PLANS else ""


def growth_price_html():
    if GROWTH_PRICE:
        return f'{html.escape(GROWTH_PRICE)}<small>/mo</small>'
    return '<span class="quoted">Quoted for your business</span>'


def care_table():
    def cell(v):
        if v is True:
            return '<td><span class="yes" aria-hidden="true">✓</span><span class="sr">Included</span></td>'
        if v is None:
            return '<td><span class="no" aria-hidden="true">–</span><span class="sr">Not included</span></td>'
        return f"<td>{html.escape(v)}</td>"
    heads = "".join(f'<th scope="col">{n}<span class="care-price">{html.escape(pr)}<small>/mo</small></span></th>' for n, pr in CARE_PLANS)
    rows = "\n".join(f'            <tr><th scope="row">{html.escape(r)}<small>{html.escape(why)}</small></th>{"".join(cell(v) for v in vals)}</tr>'
                     for r, why, *vals in CARE_ROWS)
    return ("<!-- shared:care-table -->\n"
            '        <div class="care-scroll">\n'
            '          <table class="care-table">\n'
            "            <thead>\n"
            f'              <tr><th scope="col"><span class="sr">What\'s included</span></th>{heads}</tr>\n'
            "            </thead>\n"
            "            <tbody>\n"
            f"{rows}\n"
            "            </tbody>\n"
            "          </table>\n"
            "        </div>\n"
            "        <!-- /shared:care-table -->")


def plans_summary():
    """The two monthly plans side by side: what you get each month and why it's worth it."""
    growth = "\n".join(f"              <li>{html.escape(i)}</li>" for i in GROWTH_ITEMS)
    return f"""<!-- shared:plans-summary -->
        <div class="plan-cards">
          <section class="plan-card" aria-labelledby="pc-care">
            <p class="eyebrow">Website care</p>
            <h3 id="pc-care">We look after your site, so you don't have to</h3>
            <p class="plan-price"><span>From</span> {html.escape(care_from())}<small>/mo</small></p>
            <ul>
              <li>We keep it online, backed up and up to date, and test your contact form so messages reach you</li>
              <li>On Pro and Premium, we make your changes and send you a short report each month</li>
            </ul>
            <p class="plan-why">A broken form or old hours costs you customers you never hear about. Care catches that early.</p>
            <a class="btn btn-ghost" href="/plans/#care">Compare care plans {ARROW}</a>
          </section>
          <section class="plan-card plan-featured" aria-labelledby="pc-growth">
            <p class="eyebrow">Growth</p>
            <h3 id="pc-growth">Care, plus steady work to get you found</h3>
            <p class="plan-price">{growth_price_html()}</p>
            <ul>
{growth}
            </ul>
            <p class="plan-why">Ads stop the day you stop paying. Work that helps people find you keeps doing its job.</p>
            <a class="btn" href="/plans/#growth">See the Growth plan {ARROW}</a>
          </section>
        </div>
        <!-- /shared:plans-summary -->"""


def promise():
    return """<!-- shared:promise -->
        <section class="promise" aria-labelledby="promise-h">
          <h2 id="promise-h">Our promise</h2>
          <p>We won't promise you the top of Google. Nobody honestly can. Here's what we do promise.</p>
          <ul>
            <li>You hear back from us within 1 business day.</li>
            <li>You see your new site on a preview link, and we change what you want changed before it goes live.</li>
            <li>The 3 fixes from your free review are yours to keep, whether or not you work with us.</li>
            <li>You talk to Harris, the person doing the work.</li>
            <li>Month to month, no contract, cancel anytime.</li>
          </ul>
        </section>
        <!-- /shared:promise -->"""


def industry_files():
    return sorted(INDUSTRIES_DIR.glob("*.txt")) if INDUSTRIES_DIR.is_dir() else []


def industry_fields():
    sys.path.insert(0, str(ROOT / "scripts"))
    import industries
    found = [industries.parse(f.read_text())["fields"] for f in industry_files()]
    return sorted((f for f in found if f.get("URL")), key=lambda f: int(f["Order"]) if f.get("Order", "").isdigit() else 99)


def built_industries():
    return [f for f in industry_fields() if (ROOT / f["URL"].strip("/") / "index.html").exists()]


def industry_links(current):
    items = "\n".join(f'            <li><a href="{html.escape(f["URL"])}">{html.escape(f["Industry"])}</a></li>'
                      for f in built_industries() if f["URL"] != current)
    return f"<!-- shared:industry-links -->\n          <ul>\n{items}\n          </ul>\n          <!-- /shared:industry-links -->"


def industry_list():
    sys.path.insert(0, str(ROOT / "scripts"))
    import blogpost
    cards = "\n".join(
        f'          <li class="industry-card">\n'
        f'            <h3><a href="{html.escape(f["URL"])}">{html.escape(f["Industry"])}</a></h3>\n'
        f'            <p>{blogpost.inline(f["Lede"])}</p>\n'
        f'          </li>' for f in built_industries())
    return f'<!-- shared:industry-list -->\n        <ul class="industry-grid">\n{cards}\n        </ul>\n        <!-- /shared:industry-list -->'


# Prices written into page text: <!-- shared:care-basic -->$99<!-- /shared:care-basic --> and so on. Sync fills each one
# from the settings above, so a hand-written sentence never goes stale. shared:price (the build price, styled) and
# shared:care-from (the cheapest care plan) work the same way.
def price_values():
    vals = {"care-from": care_from(), "growth-price": GROWTH_PRICE or "quoted for your business"}
    for n, pr in CARE_PLANS:
        vals[f"care-{n.lower()}"] = pr
    return vals


def price_block():
    """Matches only the price blocks (care-from, care-basic, growth-price...), never other shared blocks like care-table."""
    names = "|".join(re.escape(n) for n in sorted(price_values(), key=len, reverse=True))
    return re.compile(rf"<!-- shared:({names}) -->(.*?)<!-- /shared:\1 -->", re.S)


def fill_prices(text):
    vals = price_values()
    return price_block().sub(lambda m: f"<!-- shared:{m.group(1)} -->{html.escape(vals[m.group(1)])}<!-- /shared:{m.group(1)} -->", text)


def unwrap_prices(text):
    """The page text with every price block replaced by its value (for schema built from the page's own words)."""
    text = re.sub(r"<!-- shared:price -->(.*?)<!-- /shared:price -->", r"\1", text, flags=re.S)
    return price_block().sub(lambda m: m.group(2), text)


def amount(price):
    """'$1,200' -> 1200 (int when whole), for schema. None when there's no number."""
    digits = re.sub(r"[^\d.]", "", price or "")
    if not digits:
        return None
    n = float(digits)
    return int(n) if n.is_integer() else n


CARE_DESCRIPTIONS = {
    "Basic": "Hosting, uptime and SSL monitoring, and backups.",
    "Pro": "Everything in Basic, plus SEO and AI search upkeep, 1 hour of edits a month and a monthly report.",
    "Premium": "Everything in Pro, with 3 hours of edits a month and faster support.",
}


def home_schema():
    """The homepage's full business description, with every price taken from the settings above."""
    def monthly(name, price, service, desc, url):
        offer = {"@type": "Offer", "name": name, "itemOffered": {"@type": "Service", "name": service, "url": url, "description": desc}}
        if amount(price) is not None:
            offer.update({"price": str(amount(price)), "priceCurrency": "USD",
                          "priceSpecification": {"@type": "UnitPriceSpecification", "price": amount(price), "priceCurrency": "USD",
                                                 "unitCode": "MON", "unitText": "month"}})
        return offer
    build = {"@type": "Offer", "itemOffered": {"@type": "Service", "name": "Website builds", "url": f"{SITE}/#how",
             "description": "Custom 5 to 7 page websites for local businesses that can be live in about a week once we have your "
                            "content, with SEO and AI search basics built in."}}
    if amount(PRICE_FROM) is not None:
        build["priceSpecification"] = {"@type": "PriceSpecification", "minPrice": amount(PRICE_FROM), "priceCurrency": "USD"}
    items = [build,
             {"@type": "Offer", "itemOffered": {"@type": "Service", "name": "SEO", "url": f"{SITE}/seo/",
              "description": "Local search engine optimization for small businesses. Included in the Growth plan, or quoted per project as a one-off."}},
             {"@type": "Offer", "itemOffered": {"@type": "Service", "name": "AEO", "url": f"{SITE}/aeo/",
              "description": "Answer engine optimization, so AI tools like ChatGPT and Google's AI answers can find and recommend a "
                             "business. Included in the Growth plan, or quoted per project as a one-off."}},
             {"@type": "Offer", "itemOffered": {"@type": "Service", "name": "Website care", "url": f"{SITE}/website-care/",
              "description": "Ongoing website updates, monitoring, backups and fixes. Month to month, no contract."}}]
    items += [monthly(f"Website care: {n}", pr, f"Website care: {n} plan", CARE_DESCRIPTIONS.get(n, ""), f"{SITE}/plans/#care")
              for n, pr in CARE_PLANS]
    items.append(monthly("Growth plan", GROWTH_PRICE, "Growth plan: website care and local SEO",
                         "Everything in the Pro care plan, plus monthly Google Business Profile upkeep, one new page or post a "
                         "month, and a monthly check of how the business shows up on Google and in AI answers.", f"{SITE}/plans/#growth"))
    items.append({"@type": "Offer", "itemOffered": {"@type": "Service", "name": "Custom web apps", "url": f"{SITE}/web-apps/",
                  "description": "Simple custom tools like customer portals, status trackers and intake forms. Quoted per project."}})
    org = {"@context": "https://schema.org", "@type": "ProfessionalService", "@id": f"{SITE}/#organization", "name": "Avello Labs LLC",
           "url": f"{SITE}/", "logo": f"{SITE}/brand/icon.svg", "email": EMAIL,
           "address": {"@type": "PostalAddress", "addressLocality": "Collingswood", "addressRegion": "NJ", "postalCode": "08108", "addressCountry": "US"},
           "areaServed": [{"@type": "Place", "name": "South Jersey"}, {"@type": "City", "name": "Philadelphia, PA"}],
           "hasOfferCatalog": {"@type": "OfferCatalog", "name": "Services", "itemListElement": items},
           "sameAs": [u for u, _ in profiles()]}
    if PHONE:
        org["telephone"] = phone_tel()
    return f'<!-- shared:home-schema -->\n<script type="application/ld+json">\n{json.dumps(org, indent=2, ensure_ascii=False)}\n</script>\n<!-- /shared:home-schema -->'


def plan_prices():
    """The care plan prices for the cost calculator's script, and as a line people can read."""
    data = {n: float(re.sub(r"[^\d.]", "", pr)) for n, pr in CARE_PLANS if re.sub(r"[^\d.]", "", pr)}
    text = ", ".join(f"{n} {pr}" for n, pr in CARE_PLANS) + " a month"
    if GROWTH_PRICE:
        text += f". Growth: {GROWTH_PRICE}"
    return (f'<!-- shared:plan-prices --><p class="calc-note" id="plan-prices" data-prices="{html.escape(json.dumps(data))}">'
            f'Our plans: {html.escape(text)} a month. <a class="text-link" href="/plans/">What each one includes</a>.</p><!-- /shared:plan-prices -->')


def plan_strip(url=""):
    # The Fleet Insights page is for fleet owners and ends on its own trial box, so it has no website plans strip.
    if url == "/fleet/":
        return ""
    return f"""<section class="plan-strip" aria-labelledby="plan-strip-h">
  <div class="wrap">
    <div>
      <h2 id="plan-strip-h">Monthly plans from {html.escape(care_from())}</h2>
      <p>We build your site, then look after it every month so it keeps bringing in calls.</p>
    </div>
    <div class="plan-strip-actions">
      <a class="btn" href="/plans/">See the plans</a>
      <a class="btn btn-ghost" href="/#contact">Free 20-minute review</a>
      <a class="btn btn-ghost" href="/check/">Free site check</a>
    </div>
    <p class="plan-strip-more"><a class="text-link" href="/tools/website-cost-calculator/">What's your website costing you? Try the calculator</a></p>
  </div>
</section>
"""


def business_schema():
    """The business and the website, described for search engines on every page. The homepage adds the full details
    (services, area served) under the same @id."""
    org = {"@type": "ProfessionalService", "@id": f"{SITE}/#organization", "name": "Avello Labs LLC", "url": f"{SITE}/",
           "logo": f"{SITE}/brand/icon.svg", "email": EMAIL,
           "address": {"@type": "PostalAddress", "addressLocality": "Collingswood", "addressRegion": "NJ", "postalCode": "08108", "addressCountry": "US"}}
    if PHONE:
        org["telephone"] = phone_tel()
    if profiles():
        org["sameAs"] = [u for u, _ in profiles()]
    # ProfessionalService is a LocalBusiness type. Every page also lists the services, each a schema.org Service.
    org["areaServed"] = [{"@type": "Place", "name": "South Jersey"}, {"@type": "City", "name": "Philadelphia, PA"}]
    services = [("Website design", "/"), ("Monthly website care", "/plans/#care"), ("Growth plan: website care and local SEO", "/plans/#growth"),
                ("Local SEO", "/seo/"), ("Answer engine optimization (AEO)", "/aeo/"), ("Custom web apps", "/web-apps/")]
    org["hasOfferCatalog"] = {"@type": "OfferCatalog", "name": "Services", "itemListElement": [
        {"@type": "Offer", "itemOffered": {"@type": "Service", "name": n, "url": f"{SITE}{u}", "provider": {"@id": f"{SITE}/#organization"}}}
        for n, u in services]}
    site = {"@type": "WebSite", "@id": f"{SITE}/#website", "url": f"{SITE}/", "name": "Avello Labs", "publisher": {"@id": f"{SITE}/#organization"}}
    return f'<script type="application/ld+json">{json.dumps({"@context": "https://schema.org", "@graph": [org, site]}, ensure_ascii=False)}</script>'


def shared_header(current):
    links = "\n".join(
        f'      <a class="nav-link" href="{h}"{" aria-current=\"page\"" if (current.startswith(h) or current in NAV_ALSO.get(h, [])) and not h.startswith("/#") else ""}>{l}</a>'
        for h, l in NAV)
    return f"""<!-- shared:header -->
<a class="skip" href="#main">Skip to content</a>
<header class="site">
  <div class="wrap">
    <a class="brand" href="/" aria-label="Avello Labs, home">
      <img src="/brand/logo-horizontal-dark.svg" width="337" height="64" alt="Avello Labs">
    </a>
    {phone_link("call-btn")}
    <button class="menu-btn" id="menu-btn" type="button" aria-expanded="false" aria-controls="site-nav" aria-label="Menu">
      <svg class="bars" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M4 7h16M4 12h16M4 17h16"/></svg>
      <svg class="x" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18"/></svg>
    </button>
    <nav class="site-nav" id="site-nav" aria-label="Main">
{links}
      {phone_link("nav-phone")}
      <a class="btn btn-small" href="/#contact">Book a free call</a>
    </nav>
  </div>
</header>
<!-- /shared:header -->"""


def shared_footer(blog=False, url=""):
    blog_link = '\n          <li><a href="/blog/">Blog</a></li>' if blog else ""
    return f"""<!-- shared:footer -->
{plan_strip(url)}{quick_bar(url)}<footer class="site">
  <div class="wrap">
    <div class="foot-grid">
      <div class="foot-brand">
        <img src="/brand/logo-horizontal-dark.svg" width="337" height="64" alt="Avello Labs">
        <p>Websites that help local businesses get found and get calls, looked after every month so you don't have to.</p>
      </div>
      <div>
        <h2>Services</h2>
        <ul>
          <li><a href="/seo/">SEO</a></li>
          <li><a href="/aeo/">AEO</a></li>
          <li><a href="/website-care/">Website care</a></li>
          <li><a href="/web-apps/">Web apps</a></li>
          <li><a href="/web-apps/#custom-software">Custom software</a></li>
          <li><a href="/fleet/">Fleet Insights</a></li>
        </ul>
        <h2 class="foot-sub">Common problems</h2>
        <ul>
{problem_links()}
        </ul>
      </div>
      <div>
        <h2>Free tools</h2>
        <ul>
          <li><a href="/check/">Free site check</a></li>
          <li><a href="/tools/search-preview/">Search preview</a></li>
          <li><a href="/tools/ai-crawler-check/">AI crawler check</a></li>
          <li><a href="/tools/schema-generator/">Schema generator</a></li>
          <li><a href="/tools/website-cost-calculator/">Website cost calculator</a></li>
        </ul>
      </div>
      <div>
        <h2>Company</h2>
        <ul>
          <li><a href="/about/">About us</a></li>
          <li><a href="/plans/">Monthly plans</a></li>
          <li><a href="/industries/">Who we help</a></li>
          <li><a href="/#real-work">Our work</a></li>
          <li><a href="/faq/">FAQ</a></li>{blog_link}
          <li><a href="/#contact">Contact</a></li>
          <li><a href="/privacy/">Privacy policy</a></li>
          <li><a href="/terms/">Terms of use</a></li>
        </ul>
      </div>
      <div>
        <h2>Contact</h2>
        <address>
          <a href="mailto:{EMAIL}">{EMAIL}</a><br>{f'{chr(10)}          <a href="tel:{phone_tel()}">{html.escape(PHONE)}</a><br>' if PHONE else ""}
          Avello Labs LLC<br>
          PO Box 141<br>
          Collingswood, NJ 08108-9998
        </address>
      </div>
    </div>
    {newsletter_form("foot")}
    <div class="foot-bottom">
      <span>© <span data-year>{date.today().year}</span> Avello Labs LLC. All rights reserved.</span>
      <span><a href="/privacy/">Privacy</a> · <a href="/terms/">Terms</a></span>
    </div>
  </div>
</footer>

<script src="/assets/site.js"{f' data-events="{EVENTS_ENDPOINT}"' if EVENTS_ENDPOINT else ""} defer></script>
<script src="/assets/newsletter.js" data-ticket="{CHECK_BASE}/ticket/newsletter" data-alerts="{ALERTS_ENDPOINT}" data-web3forms="{WEB3FORMS_KEY}" defer></script>
{chat_script()}{analytics_script()}
<!-- /shared:footer -->"""


NEWSLETTER_CONSENT = ("Send me the Avello Labs newsletter: practical website and search tips for small businesses, "
                      "about once a month. Unsubscribe anytime by replying \"unsubscribe\" or emailing harris@avellolabs.com.")


def newsletter_form(prefix, heading_tag="h2"):
    """The newsletter signup box. `prefix` keeps element ids unique when a page has more than one box."""
    return f"""<form class="nl-form" novalidate aria-labelledby="{prefix}-nl-h">
      <{heading_tag} class="nl-title" id="{prefix}-nl-h">Website tips, about once a month</{heading_tag}>
      <p class="nl-sub">Practical website and search tips for small businesses. No spam.</p>
      <div class="hp" aria-hidden="true"><label for="{prefix}-nl-bot">Leave this box unticked</label><input type="checkbox" id="{prefix}-nl-bot" name="botcheck" tabindex="-1" autocomplete="off"></div>
      <div class="nl-fields">
        <div class="field"><label for="{prefix}-nl-name">Name <small>(optional)</small></label><input id="{prefix}-nl-name" name="name" autocomplete="name" maxlength="80"></div>
        <div class="field"><label for="{prefix}-nl-email">Email</label><input id="{prefix}-nl-email" name="email" type="email" inputmode="email" autocomplete="email" maxlength="120" required></div>
        <button class="btn" type="submit">Send me the tips</button>
      </div>
      <label class="nl-consent"><input type="checkbox" name="consent" required> <span>{html.escape(NEWSLETTER_CONSENT)}</span></label>
      <p class="form-status" role="status" aria-live="polite"></p>
      <p class="nl-note">We only use your email for the newsletter. See our <a href="/privacy/#newsletter">privacy policy</a>.</p>
    </form>"""


# Page-specific tool scripts. A page opts in with <!-- shared:NAME --> ... <!-- /shared:NAME --> markers.
TOOL_BLOCKS = {
    "check": ("/assets/check.css", "/assets/check.js", f'data-endpoint="{CHECK_ENDPOINT}" data-web3forms="{WEB3FORMS_KEY}" data-alerts="{ALERTS_ENDPOINT}"'),
    "tool-hub": ("/assets/tools.css", "/assets/quiz.js", f'data-endpoint="{QUIZ_ENDPOINT}" data-sitekey="{TURNSTILE_SITE_KEY}"'),
    "tool-preview": ("/assets/tools.css", "/assets/preview.js", f'data-endpoint="{CHECK_BASE}/preview"'),
    "tool-crawlers": ("/assets/tools.css", "/assets/crawlers.js", f'data-endpoint="{CHECK_BASE}/crawlers"'),
    "tool-schema": ("/assets/tools.css", "/assets/schema-gen.js", ""),
    "problem": ("/assets/problem.css", "/assets/problem.js", f'data-endpoint="{GUIDE_ENDPOINT}" data-sitekey="{TURNSTILE_SITE_KEY}"'),
}


def tool_block(name):
    css, js, attrs = TOOL_BLOCKS[name]
    lines = [f"<!-- shared:{name} -->", f'<link rel="stylesheet" href="{css}">']
    if js:
        lines.append(f'<script src="{js}" {attrs} defer></script>'.replace("  ", " "))
    lines.append(f"<!-- /shared:{name} -->")
    return "\n".join(lines)


def analytics_script():
    if not CF_ANALYTICS_TOKEN:
        return ""
    beacon = json.dumps({"token": CF_ANALYTICS_TOKEN})
    return f"\n<script src=\"{CF_SCRIPT}/beacon.min.js\" data-cf-beacon='{beacon}' defer></script>"


def chat_script():
    if not (CHAT_ENDPOINT or CHAT_DEV_ENDPOINT):
        return ""
    dev = f' data-dev-endpoint="{CHAT_DEV_ENDPOINT}"' if CHAT_DEV_ENDPOINT else ""
    return (f'<link rel="stylesheet" href="/assets/chat.css">\n'
            f'<script src="/assets/chat.js" data-endpoint="{CHAT_ENDPOINT}"{dev} data-web3forms="{WEB3FORMS_KEY}" data-alerts="{ALERTS_ENDPOINT}" defer></script>')


ARROW = ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.25" stroke-linecap="round" '
         'stroke-linejoin="round" aria-hidden="true"><path d="M5 12h14M13 6l6 6-6 6"/></svg>')


def _meta(text, attr, name):
    m = re.search(rf'<meta {attr}="{re.escape(name)}" content="([^"]*)">', text)
    return html.unescape(m.group(1)) if m else ""


def _strip_blocks(text):
    return re.sub(r"<!-- shared:([\w-]+) -->.*?<!-- /shared:\1 -->", "", text, flags=re.S)


def post_image(text):
    """A post's picture, from its head (see scripts/blogimage.py): {"base", "og", "alt", "name", "user", "id"}, or
    None if it has none or its files are missing."""
    base, alt = _meta(text, "name", "blog:image"), _meta(text, "name", "blog:image-alt")
    credit = _meta(text, "name", "blog:image-credit").split("|")
    if not re.fullmatch(r"/assets/blog/[a-z0-9-]+/hero", base) or not alt or len(credit) != 3:
        return None
    folder = base.rsplit("/", 1)[0]
    if not (ROOT / folder.strip("/") / "og.jpg").exists():
        return None
    return {"base": folder, "og": f"{folder}/og.jpg", "alt": alt, "name": credit[0], "user": credit[1], "id": credit[2]}


def post_hero(post):
    """The picture at the top of a post, with its "Photo by X on Unsplash" credit (empty for a post without one)."""
    pic = post["image"]
    if not pic:
        return "<!-- shared:post-hero --><!-- /shared:post-hero -->"
    sys.path.insert(0, str(ROOT / "scripts"))
    import blogimage
    return ("<!-- shared:post-hero -->\n" + blogimage.figure(pic["base"], blogimage.HERO, pic["alt"], pic["name"], pic["user"])
            + "\n        <!-- /shared:post-hero -->")


def blog_posts():
    """Every post under /blog/, newest first, with the details sync needs. Exits on a post with missing details."""
    posts = []
    for url, f in pages():
        if not re.fullmatch(r"/blog/[^/]+/", url):
            continue
        text = f.read_text()
        status = _meta(text, "name", "blog:status")
        published, modified = _meta(text, "property", "article:published_time"), _meta(text, "property", "article:modified_time")
        h1 = re.search(r"<h1[^>]*>(.*?)</h1>", text, re.S)
        body = re.search(r'<article class="prose">(.*?)</article>', _strip_blocks(text), re.S)
        problems = [what for what, ok in [
            ('<meta name="blog:status"> set to draft or published', status in ("draft", "published")),
            ("article:published_time as YYYY-MM-DD", re.fullmatch(r"\d{4}-\d\d-\d\d", published)),
            ("article:modified_time as YYYY-MM-DD", re.fullmatch(r"\d{4}-\d\d-\d\d", modified)),
            ("an <h1>", h1), ('an <article class="prose">', body), ("a meta description", _meta(text, "name", "description"))] if not ok]
        if problems:
            sys.exit(f"{f}: blog post needs " + ", ".join(problems))
        words = len(re.findall(r"[\w’']+", html.unescape(re.sub(r"<[^>]+>", " ", body.group(1)))))
        faq = re.search(r'<div class="faq">(.*?)</div>', body.group(1), re.S)
        qa = re.findall(r"<summary>(.*?)</summary>\s*<p>(.*?)</p>", faq.group(1), re.S) if faq else []
        posts.append({
            "url": url, "file": f, "draft": status == "draft",
            "headline": html.unescape(re.sub(r"<[^>]+>", "", h1.group(1))).strip(),
            "description": _meta(text, "name", "description"),
            "published": published, "modified": modified,
            "words": words, "minutes": max(1, math.ceil(words / WORDS_PER_MINUTE)),
            "keyword": _meta(text, "name", "blog:keyword"),
            "news": _meta(text, "name", "blog:type") == "news",
            "image": post_image(text),
            "faq": [tuple(html.unescape(re.sub(r"<[^>]+>", "", x)).strip() for x in pair) for pair in qa],
        })
    return sorted(posts, key=lambda p: (p["published"], p["url"]), reverse=True)


def nice_date(iso):
    d = date.fromisoformat(iso)
    return f"{d.strftime('%B')} {d.day}, {d.year}"


def blog_head(post, posts):
    """Head block for /blog/ and each post: stylesheet, feed link, noindex while unpublished, Article schema."""
    hidden = post["draft"] if post else not any(not p["draft"] for p in posts)
    lines = ["<!-- shared:blog-head -->", '<link rel="stylesheet" href="/assets/blog.css">',
             f'<link rel="alternate" type="application/rss+xml" title="{BLOG_NAME}" href="{SITE}/blog/feed.xml">']
    if hidden:
        note = "Draft" if post else "No published posts yet"
        lines.append(f'<!-- {note}: keeps search engines out until `python3 scripts/site.py publish` is run. -->\n'
                     '<meta name="robots" content="noindex, nofollow">')
    if post:
        schema = {
            "@context": "https://schema.org",
            "@type": "Article",
            "headline": post["headline"],
            "description": post["description"],
            "url": SITE + post["url"],
            "mainEntityOfPage": SITE + post["url"],
            "datePublished": post["published"],
            "dateModified": post["modified"],
            "author": {"@type": "Person", "name": BLOG_AUTHOR_PERSON, "worksFor": {"@type": "Organization", "name": BLOG_AUTHOR, "url": SITE + "/"}},
            "publisher": {"@type": "Organization", "name": BLOG_AUTHOR, "url": SITE + "/",
                          "logo": {"@type": "ImageObject", "url": SITE + "/brand/icon.svg"}},
            "inLanguage": "en-US",
            "wordCount": post["words"],
            "timeRequired": f"PT{post['minutes']}M",
            "isPartOf": {"@type": "Blog", "name": BLOG_NAME, "url": SITE + "/blog/"},
        }
        if post["image"]:
            schema["image"] = [SITE + post["image"]["og"], f'{SITE}{post["image"]["base"]}/hero-1600.webp']
        lines.append('<script type="application/ld+json">\n' + json.dumps(schema, indent=2, ensure_ascii=False).replace("</", "<\\/") + "\n</script>")
        if post["faq"]:
            faq = {"@context": "https://schema.org", "@type": "FAQPage",
                   "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}}
                                  for q, a in post["faq"]]}
            lines.append('<script type="application/ld+json">\n' + json.dumps(faq, indent=2, ensure_ascii=False).replace("</", "<\\/") + "\n</script>")
    lines.append("<!-- /shared:blog-head -->")
    return "\n".join(lines)


def byline(post):
    when = (f'<span class="draft-tag">Draft</span>' if post["draft"]
            else f'<time datetime="{post["published"]}">{nice_date(post["published"])}</time>')
    news = '<span class="news-tag">News</span> <span aria-hidden="true">·</span> ' if post.get("news") else ""
    return f'{news}By {BLOG_AUTHOR_PERSON}, {BLOG_AUTHOR} <span aria-hidden="true">·</span> {when} <span aria-hidden="true">·</span> {post["minutes"]} min read'


def post_meta(post):
    lines = ["<!-- shared:post-meta -->", f'<p class="post-meta">{byline(post)}</p>']
    if post["modified"] > post["published"] and not post["draft"]:
        lines.append(f'<p class="post-updated">Updated <time datetime="{post["modified"]}">{nice_date(post["modified"])}</time></p>')
    if post["draft"]:
        lines.append('<p class="draft-note"><strong>Draft, not published.</strong> Search engines are told to skip this page, '
                     "and it isn't in the sitemap or the blog feed yet.</p>")
    lines.append("<!-- /shared:post-meta -->")
    return "\n".join(lines)


def post_aside(post, posts):
    """Related links beside each post: the free site check, the free tools, and other posts.
    A published post only links to other published posts; a draft links to everything, for review."""
    others = [p for p in posts if p["url"] != post["url"] and (post["draft"] or not p["draft"])][:3]
    more = ""
    if others:
        items = "\n".join(f'          <li><a href="{p["url"]}">{html.escape(p["headline"])}</a></li>' for p in others)
        more = f"""
      <div class="aside-card">
        <h2>More from the blog</h2>
        <ul>
{items}
        </ul>
      </div>"""
    built = built_industries()
    who = ""
    if built:
        links = "\n".join(f'          <li><a href="{html.escape(f["URL"])}">{html.escape(f["Industry"])}</a></li>' for f in built)
        who = f"""
      <div class="aside-card">
        <h2>Who we help</h2>
        <ul>
{links}
        </ul>
      </div>"""
    return f"""<!-- shared:post-aside -->
      <aside class="aside" aria-label="Related">
      <div class="aside-card">
        <h2>Free site check</h2>
        <p>The free site check scores 10 SEO and AEO basics on any page in a few seconds.</p>
        <a class="btn" href="/check/">Free site check</a>
      </div>
      <div class="aside-card">
        <h2>Free tools</h2>
        <ul>
          <li><a href="/tools/ai-crawler-check/">AI crawler check</a></li>
          <li><a href="/tools/search-preview/">Search preview</a></li>
          <li><a href="/tools/schema-generator/">Business schema generator</a></li>
          <li><a href="/tools/">See all free tools</a></li>
        </ul>
      </div>
      <div class="aside-card">
        <h2>Monthly plans</h2>
        <p>We build your site, then look after it every month, from {html.escape(care_from())} a month.</p>
        <a class="btn btn-ghost" href="/plans/">See the plans</a>
      </div>{more}{who}
      </aside>
      <!-- /shared:post-aside -->"""


# Google's Preferred Sources badge, using the deeplink method and the official graphic from Google's guide:
# https://developers.google.com/search/docs/appearance/preferred-sources
# The deeplink loads nothing from Google until the visitor clicks, unlike the JavaScript button.
PREFERRED_SOURCE_URL = f"https://www.google.com/preferences/source?q={SITE.split('//')[1]}"


def preferred_source(name):
    return f"""<!-- shared:{name} -->
      <div class="pref-source">
        <p>Want more of our posts in your Google results? Google says it shows more from the sources you pick in Top Stories.</p>
        <a href="{PREFERRED_SOURCE_URL}" rel="noopener"><img src="/assets/google-preferred-source.png" width="169" height="54" alt="Add Avello Labs as a preferred source on Google"></a>
      </div>
      <!-- /shared:{name} -->"""


def blog_list(posts):
    """The post list on /blog/. Once anything is published it lists published posts only; until then /blog/
    carries noindex and lists the drafts, so they can be reviewed in place."""
    posts = [p for p in posts if not p["draft"]] or posts
    if not posts:
        return '<!-- shared:blog-list -->\n      <p class="post-empty">The first posts are on the way.</p>\n      <!-- /shared:blog-list -->'
    cards = "\n".join(f"""        <li class="post-card">
          <h2><a href="{p["url"]}">{html.escape(p["headline"])}</a></h2>
          <p class="post-meta">{byline(p)}</p>
          <p>{html.escape(p["description"])}</p>
          <span class="post-go" aria-hidden="true">Read the post {ARROW}</span>
        </li>""" for p in posts)
    return f'<!-- shared:blog-list -->\n      <ul class="post-list">\n{cards}\n      </ul>\n      {preferred_source("blog-follow")}\n      <!-- /shared:blog-list -->'


def blog_feed(posts):
    """RSS 2.0 feed of published posts. Dates are fixed at noon UTC so they read as the right day everywhere in the US."""
    live = [p for p in posts if not p["draft"]]
    stamp = lambda iso: format_datetime(datetime.fromisoformat(iso + "T12:00:00").replace(tzinfo=timezone.utc))
    x = lambda t: html.escape(t, quote=False)
    items = "".join(f"""    <item>
      <title>{x(p["headline"])}</title>
      <link>{SITE}{p["url"]}</link>
      <guid isPermaLink="true">{SITE}{p["url"]}</guid>
      <pubDate>{stamp(p["published"])}</pubDate>
{"      <category>News</category>" + chr(10) if p.get("news") else ""}      <description>{x(p["description"])}</description>
    </item>
""" for p in live)
    built = f"    <lastBuildDate>{stamp(max(p['modified'] for p in live))}</lastBuildDate>\n" if live else ""
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">
  <channel>
    <title>{BLOG_NAME}</title>
    <link>{SITE}/blog/</link>
    <description>{x(BLOG_DESCRIPTION)}</description>
    <language>en-us</language>
    <atom:link href="{SITE}/blog/feed.xml" rel="self" type="application/rss+xml"/>
{built}{items}  </channel>
</rss>
"""


class _Text(HTMLParser):
    """Pulls readable text out of a page's <main>, skipping forms, buttons, dialogs, asides, SVGs and anything hidden."""
    SKIP_TAGS = {"script", "style", "svg", "form", "button", "dialog", "aside", "noscript", "picture"}
    BLOCK = {"p", "li", "h1", "h2", "h3", "h4", "summary", "dt", "dd", "tr", "div", "section", "article"}

    def __init__(self):
        super().__init__()
        self.in_main = False
        self.skip = 0
        self.hidden = []  # tag names of the hidden element being skipped, and of same-named tags nested in it
        self.out = []

    def handle_starttag(self, tag, attrs):
        if self.hidden:
            if tag == self.hidden[0]:
                self.hidden.append(tag)
            return
        # Hidden elements, and decoration marked aria-hidden (icons, the care table's check marks, whose words sit
        # beside them for screen readers), are skipped.
        if self.in_main and any(name == "hidden" or (name == "aria-hidden" and value == "true") for name, value in attrs):
            self.hidden = [tag]
            return
        if tag == "main":
            self.in_main = True
        elif self.in_main and tag in self.SKIP_TAGS:
            self.skip += 1
        elif self.in_main and not self.skip:
            if tag in ("h1", "h2", "h3"):
                self.out.append("\n\n" + "#" * int(tag[1]) + " ")
            elif tag == "li":
                self.out.append("\n- ")
            elif tag in ("th", "td"):
                self.out.append(" | ")
            elif tag in ("small", "sup") or (tag == "span" and "price" in (dict(attrs).get("class") or "")):
                self.out.append(" ")
            elif tag in self.BLOCK:
                self.out.append("\n")

    def handle_endtag(self, tag):
        if self.hidden:
            if tag == self.hidden[0]:
                self.hidden.pop()
            return
        if tag == "main":
            self.in_main = False
        elif self.in_main and tag in self.SKIP_TAGS and self.skip:
            self.skip -= 1

    def handle_data(self, data):
        if self.in_main and not self.skip and not self.hidden:
            self.out.append(re.sub(r"\s+", " ", data))

    def text(self):
        t = "".join(self.out)
        t = re.sub(r"[ \t]{2,}", " ", t)
        t = re.sub(r"[ \t]+\n", "\n", t)
        t = re.sub(r"\n[ \t]+", "\n", t)
        return re.sub(r"\n{3,}", "\n\n", t).strip()


def knowledge():
    parts = []
    for url in KNOWLEDGE_PAGES:
        f = ROOT / url.strip("/") / "index.html"
        page = f.read_text()
        title = html.unescape(re.search(r"<title>(.*?)</title>", page).group(1))
        parser = _Text()
        parser.feed(page)
        parts.append(f"=== {SITE}{url} ({title}) ===\n{parser.text()}")
    out = ROOT / "worker" / "knowledge.txt"
    out.write_text("\n\n".join(parts) + "\n")
    print(f"worker/knowledge.txt: {len(out.read_text())} characters from {len(parts)} pages")


# A removed page keeps its URL as a small redirect page (GitHub Pages can't send real redirects), marked with
# <meta name="redirect-to" content="/new/path/">. Sync leaves it alone, and it stays out of the sitemap, the
# blog list and the feed. Write one with redirect_page().
REDIRECT_MARK = '<meta name="redirect-to"'
# The style demos under /styles/ (one page per effect, and the sample sites for invented businesses) have their own
# look and no shared header or footer. Each carries this tag, so sync leaves it alone and it stays out of the sitemap.
STANDALONE_MARK = '<meta name="avello-standalone"'


def redirect_page(target, title):
    t, u = html.escape(title), html.escape(target)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>{t} | Avello Labs</title>
{REDIRECT_MARK} content="{u}">
<meta name="robots" content="noindex, follow">
<link rel="canonical" href="{SITE}{u}">
<meta http-equiv="refresh" content="0; url={u}">
</head>
<body>
<p>This page has moved. <a href="{u}">Go to the new page</a>.</p>
</body>
</html>
"""


def pages():
    """Every index.html that belongs to the site, with its URL path (redirect pages left out)."""
    found = []
    for f in sorted(ROOT.rglob("index.html")):
        rel = f.relative_to(ROOT)
        text = f.read_text()
        if rel.parts[0] in SKIP or REDIRECT_MARK in text or STANDALONE_MARK in text:
            continue
        url = "/" + "/".join(rel.parts[:-1]) + ("/" if len(rel.parts) > 1 else "")
        found.append((url, f))
    # GitHub Pages shows 404.html for any address that doesn't exist. It gets the shared blocks but no sitemap entry.
    if (ROOT / "404.html").exists():
        found.append(("/404.html", ROOT / "404.html"))
    return found


def replace_block(text, name, new, path):
    pattern = re.compile(rf"<!-- shared:{name} -->.*?<!-- /shared:{name} -->", re.S)
    if not pattern.search(text):
        sys.exit(f"{path}: missing <!-- shared:{name} --> markers")
    return pattern.sub(lambda _: new, text, count=1)


def sync():
    found = pages()
    posts = blog_posts()
    by_url = {p["url"]: p for p in posts}
    live = [p for p in posts if not p["draft"]]
    for url, f in found:
        text = f.read_text()
        text = replace_block(text, "head", shared_head(text, url), f)
        text = replace_block(text, "header", shared_header(url), f)
        text = replace_block(text, "footer", shared_footer(blog=bool(live), url=url), f)
        for name in TOOL_BLOCKS:
            if f"<!-- shared:{name} -->" in text:
                text = replace_block(text, name, tool_block(name), f)
        price = f'<!-- shared:price --><span class="price-amount">{html.escape(PRICE_FROM)}</span><!-- /shared:price -->'
        text = re.sub(r"<!-- shared:price -->.*?<!-- /shared:price -->", lambda _: price, text, flags=re.S)
        text = re.sub(r"<(\w+)([^>]*?) data-price(?: hidden)?>", lambda m: f"<{m.group(1)}{m.group(2)} data-price{'' if PRICE_FROM else ' hidden'}>", text)
        if "<!-- shared:contact-phone -->" in text:
            inner = phone_link("mail") if PHONE else "<!-- PHONE: set PHONE in scripts/site.py and run sync to show the number here -->"
            text = replace_block(text, "contact-phone", f"<!-- shared:contact-phone -->{inner}<!-- /shared:contact-phone -->", f)
        if "<!-- shared:reach -->" in text:
            text = replace_block(text, "reach", reach_links(), f)
        if "<!-- shared:welcome-video -->" in text:
            text = replace_block(text, "welcome-video", welcome_video(), f)
        if "<!-- shared:problem-buttons -->" in text:
            text = replace_block(text, "problem-buttons", problem_buttons(), f)
        if "<!-- shared:call-btn -->" in text:
            inner = f'<a class="btn" href="tel:{phone_tel()}">Call {html.escape(PHONE)}</a>' if PHONE else ""
            text = re.sub(r"<!-- shared:call-btn -->.*?<!-- /shared:call-btn -->",
                          lambda _: f"<!-- shared:call-btn -->{inner}<!-- /shared:call-btn -->", text, flags=re.S)
        for name, fn in [("care-table", care_table), ("plans-summary", plans_summary), ("promise", promise),
                         ("industry-list", industry_list), ("plan-prices", plan_prices)]:
            if f"<!-- shared:{name} -->" in text:
                text = replace_block(text, name, fn(), f)
        if "<!-- shared:industry-links -->" in text:
            text = replace_block(text, "industry-links", industry_links(url), f)
        text = fill_prices(text)
        if "<!-- shared:home-schema -->" in text:
            text = replace_block(text, "home-schema", home_schema(), f)
        if "<!-- shared:faq-schema -->" in text:
            text = replace_block(text, "faq-schema", faq_schema(text), f)
        if "<!-- shared:profiles -->" in text:
            text = replace_block(text, "profiles", profile_links(), f)
        if "<!-- shared:question-list -->" in text:
            text = replace_block(text, "question-list", question_list(), f)
        if url == "/blog/":
            text = replace_block(text, "blog-head", blog_head(None, posts), f)
            text = replace_block(text, "blog-list", blog_list(posts), f)
        elif url in by_url:
            post = by_url[url]
            text = replace_block(text, "blog-head", blog_head(post, posts), f)
            text = replace_block(text, "post-meta", post_meta(post), f)
            text = replace_block(text, "post-aside", post_aside(post, posts), f)
            if "<!-- shared:post-follow -->" not in text:
                text = re.sub(r"(\s*)</article>", r"\1<!-- shared:post-follow --><!-- /shared:post-follow -->\1</article>", text, count=1)
            text = replace_block(text, "post-follow", preferred_source("post-follow"), f)
            if "<!-- shared:post-hero -->" not in text:
                text = text.replace('<article class="prose">', '<article class="prose">\n        <!-- shared:post-hero --><!-- /shared:post-hero -->', 1)
            text = replace_block(text, "post-hero", post_hero(post), f)
        f.write_text(text)
        print("synced", url)
    # Links written into a published post's text are the author's, so they're only flagged, never changed.
    for p in live:
        for d in posts:
            if d["draft"] and f'href="{d["url"]}' in _strip_blocks(p["file"].read_text()):
                print(f"WARNING: {p['url']} is published but links to the draft {d['url']}. Publish it too, or remove the link.")
    if (ROOT / "blog").is_dir():
        (ROOT / "blog" / "feed.xml").write_text(blog_feed(posts))
        print(f"blog/feed.xml: {len(live)} published, {len(posts) - len(live)} left out as drafts")

    # Drafts, and /blog/ while nothing is published, carry noindex, so they stay out of the sitemap too. So does any
    # other page that sets its own noindex (a draft question page, for one).
    def own_noindex(f):
        return re.search(r'<meta name="robots" content="[^"]*noindex', _strip_blocks(f.read_text())) is not None

    def listed(url, f):
        return (url != "/404.html" and not (url in by_url and by_url[url]["draft"]) and not (url == "/blog/" and not live)
                and not own_noindex(f))

    def lastmod(url, f):
        return by_url[url]["modified"] if url in by_url else (committed(f) or date.fromtimestamp(f.stat().st_mtime).isoformat())

    hidden = {url for url, f in found if url != "/404.html" and own_noindex(f)} | {u for u, p in by_url.items() if p["draft"]}
    for url, f in found:
        if url in hidden or url == "/404.html" or (url in by_url and by_url[url]["draft"]):
            continue
        own = _strip_blocks(f.read_text())
        for h in sorted(hidden):
            if f'href="{h}"' in own:
                print(f"WARNING: {url} is live but links to {h}, which is hidden from search (draft or noindex).")
    rows = "".join(f"  <url><loc>{SITE}{url}</loc><lastmod>{lastmod(url, f)}</lastmod></url>\n"
                   for url, f in found if listed(url, f))
    (ROOT / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n'
                                      '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + rows + "</urlset>\n")
    print(f"sitemap.xml: {rows.count('<url>')} pages")
    if not GROWTH_PRICE:
        print("REMINDER: GROWTH_PRICE is empty in scripts/site.py, so the Growth plan shows \"Quoted for your business\".")
    knowledge()


def problem_buttons():
    """The homepage's "one of these 3 situations" buttons, one per problem page."""
    links = "\n".join(f'        <a class="problem-btn" href="{html.escape(f["URL"])}"><span>{html.escape(f["Button"])}</span> {ARROW}</a>'
                      for f in problem_fields())
    return f'<!-- shared:problem-buttons -->\n      <div class="problem-btns">\n{links}\n      </div>\n      <!-- /shared:problem-buttons -->'


def welcome_video():
    sys.path.insert(0, str(ROOT / "scripts"))
    import problems
    fields = {"Video": WELCOME_VIDEO, "Video-date": WELCOME_VIDEO_DATE, "Video-title": WELCOME_VIDEO_TITLE, "Headline": WELCOME_VIDEO_TITLE}
    t = ROOT / "scripts" / "videos" / "welcome-transcript.txt"
    transcript = t.read_text().splitlines() if WELCOME_VIDEO and t.exists() else []
    inner = problems.video_html("welcome", fields, transcript, "      ", SITE).replace("scripts/problems/welcome.txt", "WELCOME_VIDEO in scripts/site.py")
    if WELCOME_VIDEO:
        video = {"@context": "https://schema.org", "@type": "VideoObject", "name": WELCOME_VIDEO_TITLE, "description": WELCOME_VIDEO_DESCRIPTION,
                 "thumbnailUrl": f"{SITE}/assets/videos/welcome.jpg", "uploadDate": WELCOME_VIDEO_DATE,
                 "embedUrl": f"https://www.youtube-nocookie.com/embed/{WELCOME_VIDEO}", "publisher": {"@id": f"{SITE}/#organization"}}
        if transcript:
            video["transcript"] = " ".join(line.strip() for line in transcript if line.strip())
        inner += f'\n      <script type="application/ld+json">{json.dumps(video, ensure_ascii=False)}</script>'
    return f"<!-- shared:welcome-video -->\n{inner}\n      <!-- /shared:welcome-video -->"


def committed(f):
    """The date of the last commit that changed this file, if it has no changes since (None outside a git clone, or
    for a changed file). A fresh clone gives every file today's time, so the file's own time can't be trusted."""
    try:
        args = ["git", "-C", str(ROOT)]
        dirty = subprocess.run(args + ["status", "--porcelain", "--", str(f)], capture_output=True, text=True, timeout=10)
        last = subprocess.run(args + ["log", "-1", "--format=%cs", "--", str(f)], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    if dirty.returncode or last.returncode or dirty.stdout.strip() or not last.stdout.strip():
        return None
    return last.stdout.strip()


def new(url, title, desc):
    if not (url.startswith("/") and url.endswith("/")):
        sys.exit("The page path must start and end with a slash, like /blog/my-post/")
    out = ROOT / url.strip("/") / "index.html"
    if out.exists():
        sys.exit(f"{out} already exists")
    t, d = html.escape(title), html.escape(desc)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
{shared_head()}
<title>{t}</title>
<meta name="description" content="{d}">
<link rel="canonical" href="{SITE}{url}">
<meta property="og:type" content="article">
<meta property="og:site_name" content="Avello Labs">
<meta property="og:title" content="{t}">
<meta property="og:description" content="{d}">
<meta property="og:url" content="{SITE}{url}">
</head>
<body>
{shared_header(url)}

<main id="main">
  <section class="page-hero">
    <div class="wrap">
      <p class="crumbs"><a href="/">Home</a> / TODO section name</p>
      <h1>TODO headline</h1>
      <p class="lede">TODO one or two sentences that sum up the page.</p>
    </div>
  </section>
  <div class="page-body">
    <div class="wrap">
      <article class="prose">
        <h2>TODO first heading</h2>
        <p>TODO</p>
      </article>
    </div>
  </div>
</main>

{shared_footer()}
</body>
</html>
""")
    print("created", out)
    sync()


def post_page(url, title, headline, desc, lede, article, keyword="", news=False):
    """A blog post page (a draft), with the shared blocks left empty for sync to fill in."""
    t, h, d, today = html.escape(title), html.escape(headline), html.escape(desc), date.today().isoformat()
    kw = f'\n<meta name="blog:keyword" content="{html.escape(keyword)}">' if keyword else ""
    kw += '\n<meta name="blog:type" content="news">' if news else ""
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<!-- shared:head --><!-- /shared:head -->
<title>{t}</title>
<meta name="description" content="{d}">
<link rel="canonical" href="{SITE}{url}">
<meta name="blog:status" content="draft">{kw}
<meta property="article:published_time" content="{today}">
<meta property="article:modified_time" content="{today}">
<meta property="og:type" content="article">
<meta property="og:site_name" content="Avello Labs">
<meta property="og:title" content="{h}">
<meta property="og:description" content="{d}">
<meta property="og:url" content="{SITE}{url}">
<!-- shared:blog-head --><!-- /shared:blog-head -->
</head>
<body>
<!-- shared:header --><!-- /shared:header -->

<main id="main">
  <section class="page-hero">
    <div class="wrap">
      <p class="crumbs"><a href="/">Home</a> / <a href="/blog/">Blog</a></p>
      <h1>{h}</h1>
      <p class="lede">{lede}</p>
      <!-- shared:post-meta --><!-- /shared:post-meta -->
    </div>
  </section>
  <div class="page-body">
    <div class="wrap page-grid">
      <article class="prose">
        <!-- shared:post-hero --><!-- /shared:post-hero -->
{article}
      <!-- shared:post-follow --><!-- /shared:post-follow -->
      </article>
      <!-- shared:post-aside --><!-- /shared:post-aside -->
    </div>
  </div>
</main>

<!-- shared:footer --><!-- /shared:footer -->
</body>
</html>
"""


def new_post_file(url):
    if not re.fullmatch(r"/blog/[a-z0-9-]+/", url):
        sys.exit("The post path must look like /blog/my-post/ (lowercase letters, numbers and dashes)")
    out = ROOT / url.strip("/") / "index.html"
    if out.exists():
        sys.exit(f"{out} already exists")
    if not (ROOT / "blog" / "index.html").exists():
        sys.exit("blog/index.html is missing")
    out.parent.mkdir(parents=True, exist_ok=True)
    return out


def post(url, headline, desc):
    out = new_post_file(url)
    out.write_text(post_page(url, f"{headline} | Avello Labs", headline, desc,
                             "TODO one or two sentences that sum up the post.",
                             "        <h2>TODO first heading</h2>\n        <p>TODO</p>"))
    print("created", out)
    sync()


def problem_files():
    return sorted(PROBLEMS_DIR.glob("*.txt")) if PROBLEMS_DIR.is_dir() else []


def problem_fields():
    """The fields of every problem page text file, in homepage button order."""
    sys.path.insert(0, str(ROOT / "scripts"))
    import problems
    found = [problems.parse(f.read_text())["fields"] for f in problem_files()]
    return sorted(found, key=lambda f: int(f.get("Order", "9")))


def problem_links():
    return "\n".join(f'          <li><a href="{html.escape(f["URL"])}">{html.escape(f["Crumb"])}</a></li>' for f in problem_fields())


def build_problems():
    """Checks and builds every problem page from scripts/problems/, then runs sync."""
    sys.path.insert(0, str(ROOT / "scripts"))
    import problems
    found = {url for url, _ in pages()} | {problems.parse(f.read_text())["fields"].get("URL") for f in problem_files()}
    anchors = set(re.findall(r'\bid="([^"]+)"', (ROOT / "index.html").read_text()))
    guides = guide_titles()
    failed = False
    for f in problem_files():
        text = f.read_text()
        bad = problems.check(text, found, anchors, taken_keywords(), guides)
        if bad:
            failed = True
            print(f"{f.relative_to(ROOT)} isn't ready:\n  " + "\n  ".join(bad))
            continue
        url = problems.parse(text)["fields"]["URL"]
        out = ROOT / url.strip("/") / "index.html"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(problems.page_html(text, SITE, "Avello Labs", guides, tool_block("problem")))
        print("built", url)
    sync()
    if failed:
        sys.exit(1)


def known_pages():
    """Every page path that exists or will be built from a text file (for link checks)."""
    return ({url for url, _ in pages()} | {f.get("URL") for f in question_fields()} | {f.get("URL") for f in industry_fields()})


def check_files(kind):
    """Checks every question or industry text file without building anything. Exits 1 if any breaks a rule."""
    sys.path.insert(0, str(ROOT / "scripts"))
    mod = __import__(kind)
    files = question_files() if kind == "questions" else industry_files()
    anchors = set(re.findall(r'\bid="([^"]+)"', (ROOT / "index.html").read_text()))
    found, taken, failed = known_pages(), taken_keywords(), False
    for f in files:
        bad = mod.check(f.read_text(), found, anchors, taken)
        print(f"{f.relative_to(ROOT)}: " + ("ok" if not bad else "isn't ready:\n  " + "\n  ".join(bad)))
        failed = failed or bool(bad)
    return not failed


def draft_questions():
    sys.path.insert(0, str(ROOT / "scripts"))
    import questions
    return {f["URL"] for f in question_fields() if f.get("URL") and questions.is_draft(f)}


def build_industries(run_sync=True):
    """Checks and builds every industry page from scripts/industries/, then runs sync. Links to draft question
    pages are left out until those pages are published (`site.py questions` rebuilds these pages too)."""
    sys.path.insert(0, str(ROOT / "scripts"))
    import industries
    hide = draft_questions()
    anchors = set(re.findall(r'\bid="([^"]+)"', (ROOT / "index.html").read_text()))
    found, failed = known_pages(), False
    for f in industry_files():
        text = f.read_text()
        bad = industries.check(text, found, anchors, taken_keywords())
        if bad:
            failed = True
            print(f"{f.relative_to(ROOT)} isn't ready:\n  " + "\n  ".join(bad))
            continue
        out = ROOT / industries.parse(text)["fields"]["URL"].strip("/") / "index.html"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(industries.page_html(text, SITE, "Avello Labs", hide))
        print("built", industries.parse(text)["fields"]["URL"])
    if run_sync:
        sync()
    if failed and run_sync:
        sys.exit(1)
    return not failed


def build_questions():
    """Checks and builds every question page from scripts/questions/, then runs sync."""
    sys.path.insert(0, str(ROOT / "scripts"))
    import questions
    found = known_pages()
    anchors = set(re.findall(r'\bid="([^"]+)"', (ROOT / "index.html").read_text()))
    failed = False
    for f in question_files():
        text = f.read_text()
        bad = questions.check(text, found, anchors, taken_keywords())
        if bad:
            failed = True
            print(f"{f.relative_to(ROOT)} isn't ready:\n  " + "\n  ".join(bad))
            continue
        fields = questions.parse(text)["fields"]
        out = ROOT / fields["URL"].strip("/") / "index.html"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(questions.page_html(text, SITE, "Avello Labs", PHONE, phone_tel() if PHONE else ""))
        print("built", fields["URL"], "(draft: noindex, not in the sitemap or on /faq/)" if questions.is_draft(fields) else "")
    if industry_files():
        failed = not build_industries(run_sync=False) or failed
    sync()
    if failed:
        sys.exit(1)


def guide_titles():
    """{key: title} of the free guides, read from the quiz script so there's one list."""
    js = (ROOT / "assets" / "quiz.js").read_text()
    block = js[js.index("var GUIDES = {"):js.index("};", js.index("var GUIDES = {"))]
    return dict(re.findall(r'"([a-z-]+)": "([^"]+)"', block))


def taken_keywords():
    """[(url, keyword)] for every page that owns a target keyword: the main pages and every regular blog post. News
    posts own none (owner, 2026-11-02), so they never block a later regular post."""
    out = list(PAGE_KEYWORDS.items()) + [(f["URL"], f["Keyword"].lower()) for f in problem_fields() + question_fields() + industry_fields()
                                         if f.get("Keyword") and f.get("URL")]
    for p in blog_posts():
        if not p["news"]:
            out.append((p["url"], p["keyword"] or p["headline"].lower()))
    return out


def post_rules():
    """What check-post needs to know about the site: its page paths, the home page's sections, the taken keywords."""
    sys.path.insert(0, str(ROOT / "scripts"))
    import blogpost
    found = {url for url, _ in pages()}
    anchors = set(re.findall(r'\bid="([^"]+)"', (ROOT / "index.html").read_text()))
    return blogpost, found, anchors, taken_keywords()


def check_post(path):
    blogpost, found, anchors, taken = post_rules()
    text = Path(path).read_text()
    problems = blogpost.check(text, found, anchors, taken)
    out = {"ok": not problems, "problems": problems}
    if not problems:
        fields = blogpost.parse(text)["fields"]
        out.update(blogpost.stats(text), slug=fields["Slug"], url=f"/blog/{fields['Slug']}/", keyword=fields["Keyword"].lower(),
                   type="news" if blogpost.is_news(fields) else "post")
    print(json.dumps(out, indent=2))
    return out


def import_post(path):
    blogpost, found, anchors, taken = post_rules()
    text = Path(path).read_text()
    problems = blogpost.check(text, found, anchors, taken)
    if problems:
        sys.exit("The post isn't ready:\n  " + "\n  ".join(problems))
    post_ = blogpost.parse(text)
    f = post_["fields"]
    url = f"/blog/{f['Slug']}/"
    out = new_post_file(url)
    out.write_text(post_page(url, f["Title"] + blogpost.SUFFIX, f["Headline"], f["Description"],
                             blogpost.inline(f["Lede"], blogpost.source_of(f)), blogpost.body_html(post_), f["Keyword"].lower(),
                             blogpost.is_news(f)))
    print("created", out)
    if f.get("Image"):
        add_picture("hero", url, f["Image"], f.get("Image alt", ""), *blogpost.credit_parts(f.get("Image credit", "")), run_sync=False)
    sync()


def add_picture(kind, url, photo, alt, name, user, heading=None, run_sync=True):
    """Give a post its hero picture, or one picture in its text (scripts/blogimage.py), then sync."""
    sys.path.insert(0, str(ROOT / "scripts"))
    import blogimage
    try:
        if kind == "hero":
            blogimage.add_hero(ROOT, url, photo, alt, name, user)
        else:
            blogimage.add_figure(ROOT, url, photo, alt, name, user, heading)
    except blogimage.ImageError as e:
        sys.exit(f"The picture wasn't added: {e}")
    print("picture added to", url)
    if run_sync:
        sync()


def publish(url):
    f = ROOT / url.strip("/") / "index.html"
    if not (re.fullmatch(r"/blog/[^/]+/", url) and f.exists()):
        sys.exit(f"No blog post at {url}")
    text, today = f.read_text(), date.today().isoformat()
    if '<meta name="blog:status" content="draft">' not in text:
        sys.exit(f"{url} isn't a draft")
    text = text.replace('<meta name="blog:status" content="draft">', '<meta name="blog:status" content="published">')
    text = re.sub(r'(<meta property="article:(?:published|modified)_time" content=")[^"]*', rf"\g<1>{today}", text)
    f.write_text(text)
    print("published", url)
    sync()


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "sync":
        sync()
    elif len(sys.argv) == 5 and sys.argv[1] == "new":
        new(*sys.argv[2:])
    elif len(sys.argv) == 5 and sys.argv[1] == "post":
        post(*sys.argv[2:])
    elif len(sys.argv) == 3 and sys.argv[1] == "publish":
        publish(sys.argv[2])
    elif len(sys.argv) == 3 and sys.argv[1] == "check-post":
        sys.exit(0 if check_post(sys.argv[2])["ok"] else 1)
    elif len(sys.argv) == 3 and sys.argv[1] == "import-post":
        import_post(sys.argv[2])
    elif len(sys.argv) == 7 and sys.argv[1] == "post-image":
        add_picture("hero", *sys.argv[2:])
    elif len(sys.argv) == 8 and sys.argv[1] == "post-figure":
        add_picture("figure", *sys.argv[2:])
    elif len(sys.argv) == 3 and sys.argv[1] == "check-keyword":
        blogpost = post_rules()[0]
        print(json.dumps([{"url": u, "keyword": k} for u, k in taken_keywords() if blogpost.too_close(sys.argv[2], k)]))
    elif len(sys.argv) == 2 and sys.argv[1] == "problems":
        build_problems()
    elif len(sys.argv) == 2 and sys.argv[1] == "questions":
        build_questions()
    elif len(sys.argv) == 2 and sys.argv[1] == "industries":
        build_industries()
    elif len(sys.argv) == 2 and sys.argv[1] in ("check-questions", "check-industries"):
        sys.exit(0 if check_files(sys.argv[1].split("-", 1)[1]) else 1)
    elif len(sys.argv) == 2 and sys.argv[1] == "keywords":
        print(json.dumps([{"url": u, "keyword": k} for u, k in taken_keywords()], indent=2))
    else:
        sys.exit(__doc__)
