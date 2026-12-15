# Growth strategy (v3, from 2026-12-10)

## Goals
1. 1,000 followers -> owner applies as a TikTok Shop affiliate (18+, US, identity check; owner does this himself).
2. Then $200+/month from affiliate commission. Math: US average commission is about 13%; at ~$30 products
   that's ~$4 per sale, so ~50 sales/month (~2/day). Beauty/health pay 15-25%, electronics 5-12%: favour
   higher-commission categories when we start linking products.
3. Self-sustaining: no paid tools, no owner time. If a paid upgrade would clearly help, propose it in the Sunday report
   with cost and expected benefit (e.g. Buffer paid plan for more queue slots, a FastMoss/Kalodata plan for fresher data).

## Affiliate phase notes (after 1,000)
- Under 5,000 followers TikTok runs a pilot: max 3 shoppable videos a day, 3 shoppable LIVEs a week, products only from
  shops with 95%+ performance score; full access at 5,000 followers + 30 days.
- Product links (yellow basket) are added in the TikTok app; Buffer cannot attach them. Plan: Buffer "notification"
  posts for shoppable videos so the owner taps once to add the link, or the owner pins products in Showcase.
- Free samples need sales in the last 120 days, so the first sales come from products we feature without samples.

## Why v1 failed
- Avg watch time 1.7-2.7s on ~28s videos; frame 0 was a blank background; long multi-product videos; neon "cheap" look.

## House style v3: tools/studio.py (Apple-like)
- Inter type, lots of space, one accent colour per video, line icons, soft cards, thin progress line, no neon/outlines.
- No voice and no AI-generated media; TikTok AI flag OFF; never "AI" on screen. Clean content only.
- Frame 0 = hook, fully visible (thumbnail). 10-16 s, one idea per video, 4-5 scenes, CTA last.
- VARIETY (owner request): never reuse the same theme+accent on consecutive posts; no two posts in a day share a
  layout sequence; rotate scene kinds (number, card, vs, bars, ring, list, timeline, statement). Rotate topics:
  product data (what's selling, who sells it), how it sold (LIVE vs video, price trick), how TikTok Shop works
  (rules, commissions, fees), platform news, under-$25 single find, guess-the-number, which-sold-more.
- Do NOT use Black Friday / Cyber Monday data or framing (owner request). Prefer data from the last 7-14 days; if only
  older data exists, use the evergreen "how TikTok Shop works" or platform-news angles instead.
- Hooks are about the viewer or a puzzle, never about the page.
- IDEAS: ideas.md is the idea bank (8 pillars, ~40 ideas). Don't depend on product data reports: each day = 3 different
  pillars + 3 different hook formulas; product-data videos only when a fresh report (<=14 days) exists. Re-verify every
  fact against its source before use, mark used ideas, add 3+ new ideas every Sunday.

## Hook and comment rules (v3.1, from 2026-12-11 owner request, based on Dec 8-10 metrics)
- LEAD WITH ONE BIG NUMBER: the hook's "big" line on frame 0 states one specific, sourced figure (a %, $ amount,
  multiple or count), not a bare question or a statement without a number. The three best posts so far all did this
  ($4.5M in 4 days: 107 views; 43% under $25: 83 views; LIVE +255%: best watch time). Posts without one got 25-28 views.
  Keep the figure readable at thumbnail size. Do not hide the hook's number behind a tease; a guess-the-number format may
  tease a second number, but frame 0 still shows one. Still no Black Friday / Cyber Monday framing.
- NUMBER ON SCREEN IN THE FIRST SECOND: most viewers leave at about 2 s, so scene 1 must make sense with the sound off and
  without reading anything else. No intro, eyebrow-only or logo frames before the number.
- ASK ON SCREEN, NOT ONLY IN THE CAPTION: caption questions got 0 comments on every post. Put the comment question as a
  short "statement" scene right before the CTA (one line, under ~8 words, e.g. "Beauty or electronics?"), and end the
  caption on the same question.
- Judge these after 3 days of posts (metrics lag ~24h) and log the result in the experiment log.

## Quality check (every video, before commit)
1. Preview frame 0 and the busiest scene at full size; look at them.
2. Render, then run tools/check_video.py spec video. Fix every FAIL and re-render.
3. Open the contact sheet: on every frame the words, numbers, icon and product must describe the same thing. If a
   voice is ever used, what is said must match what is on screen. Check each claim is exactly what the source says.

## Experiment log
- 2026-12-10: v1 (neon, 28s, voice) avg watch 1.7-2.7s. Switched to studio v3. Compare from here.
- 2026-12-10 metrics check: v1 posts 25-107 views, avg watch 1.5-2.7s, except the LIVE how-it-sold post (24.3s avg on 30 views; likely a few rewatchers, too small to call). Studio posts from Dec 10 have ~0-2 views so far (metrics lag ~24h). Re-check before judging v3.
- Next: Green Monday (Dec 14) calendar video belongs on the Dec 12 or Dec 13 slot (Hubfluence confirms Dec 14, 2026).
- 2026-12-11: owner asked to apply v3.1 hook rules (big number on frame 0, question on screen). Starts with the Dec 12 posts; compare views, avg watch and comments vs Dec 10-11 studio posts.
- 2026-12-11 metrics (as of Dec 11 16:46 UTC): first studio posts Dec 10: affiliate catch 69 views/1.9s avg, commission by category 59 views/2.5s, Post-view Search 10 views/2.5s. Avg watch still ~2-2.5s, same as v1; Dec 11-12 v3.1 posts (number on frame 0, question scene) are the test. No winner yet.
- 2026-12-12 metrics (as of Dec 12 15:48 UTC): Dec 11 v3.1-style posts: box-free returns 32 views/3.97s avg (best studio watch time so far), buyer spend 16/3.03s, not-Gen-Z 12/2.82s. Avg watch up from ~2-2.5s (Dec 10) to ~3-4s, but views fell to 12-32. 0 comments on every post, including on-screen questions. Dec 12 posts not reported yet. Keep v3.1; watch whether views recover.
- 2026-12-13 metrics (as of Dec 13 14:48 UTC): Dec 12 v3.1 posts: free samples 120-day rule 88 views/3.57s avg, 87% of creators under $5K 80 views/1.86s, Green Monday 12 views/4.27s. A specific number on frame 0 (120 days, 87%) brought views back to 80-88, up from 12-48 on Dec 11. Green Monday's frame 0 was a date, not a stat, and got only 12. Avg watch is still about 2-4s, and there are 0 comments across all 17 posts. Keep v3.1. Dec 13 posts have no metrics yet.
- 2026-12-14 experiment: a "vs" reveal against a household-name retailer (TikTok Shop's 2026 forecast vs Target online, eMarketer's own comparison) to test whether a familiar rival lifts watch time. Also testing a date hook (USPS Dec 17) for a second time.
- 2026-12-14 metrics (as of Dec 14 13:50 UTC): the two best Dec 12 posts kept growing: free samples 120-day rule 123 views/4.14s avg (most-viewed post so far), 87% of creators under $5K 84 views/2.32s. Green Monday has the best v3 watch time, 5.6s, on only 26 views. Dec 13 posts (first day): commission timing 57/1.94s, no Christmas sale 22/1.84s, brand video 31% 15/1.4s. Takeaway: creator rules and creator money win views; generic brand/video-craft stats lose. Keep one creator-rule post a day, cut video craft to once a week. Still 0 comments. Dec 14 posts have no metrics yet.
- 2026-12-15 experiment: a shopper-utility date (holiday returns until Feb 10) as a myth-vs-fact hook, against the creator-rule format that is winning.

## Weekly plan: Dec 15-21 (tt-content-planner, built 2026-12-13)
Times stay 12:17 PM / 4:47 PM / 8:23 PM ET. Each day uses 3 pillars and 3 formulas. Every frame 0 shows one sourced number, and each video has an on-screen question before the CTA.
Goal for the week: average watch time of 4s+ on at least 5 posts (best so far is 4.27s), plus the first comment.
Mix: 7 save formulas (T3/T7/T9), 6 comment formulas (T4/T6), 2+ share formulas (T5), and every post is built for completion (13-15s).
| Day | 12:17 | 4:47 | 8:23 |
|---|---|---|---|
| Tue 15 | DONE: Myth, holiday returns run to Feb 10 (T6; replaced #14, too close to the Dec 10 pilot video) | DONE: How it works #7 early unlock, "176" points (T3) | Shopper stats #60 "35% of US adults" (T4 guess, tease), DONE |
| Wed 16 | Platform news #47 IP policy (T6; confirm on Seller University) | How it sold #62 LIVE 14% of sales (T3) | Video craft #33 hook shapes (T7) |
| Thu 17 | Money math #61 what a seller keeps (T9, example) | Interactive #25 guess the commission (T4) | Calendar: USPS Ground cutoff is today (T5; only if not repetitive, else #58 withdrawals T9) |
| Fri 18 | Calendar #51 Super Saturday Dec 19, NRF figure (T3) | How it works #3 open vs target collab (T6) | How it works #2 yellow basket (T4) |
| Sat 19 | How it works #52 gift cards $10-$500 (T3, confirm current) | Myth #17 buying followers (T6) | Video craft #57 retention by category (T7) |
| Sun 20 | Product data #21 last-minute gifts under $25 (T7, only with fresh data, else #56 median price $22.90 T3) | How it works #9 seller bind (T6) | Shopper stats #31/#41 70% of social buyers (T4) |
| Mon 21 | Calendar #22 post-Christmas season (T3) | Creator money #10 sales for $200 (T9, example) | Interactive #27 true or false (T4) |
Re-verify every fact in the run it is used; swap in a bank idea if a fact can't be verified.
