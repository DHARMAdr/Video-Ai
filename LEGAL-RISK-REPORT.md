# ShortsForge: legal, privacy and accessibility risk report (2026-12-11)

Not legal advice. I am an AI, not a lawyer. Have a lawyer in India (and in any country where you sell) read the
policies once before you publish or charge money. Where I did not know a fact I wrote `[[PLACEHOLDER]]`.

## What I could and could not check
- No website exists in the repos, so I built one: `site/` (home, privacy, terms, cookies, refunds, accessibility). It has
  no cookies, no analytics, no outside fonts or scripts, so it needs **no cookie banner**.
- I do not know your name or company, address, email, where you live, or where your users are. Fill the `DETAILS` block in
  `site/build_site.py`, run `python site/build_site.py`, then publish the `site/` folder.
- I assumed you operate from India (your time zone). Tell me if not and I will change the law section.

## Questions you asked
| Question | Answer |
|---|---|
| Do I need cookie consent? | **Not today.** A site with no cookies, no analytics and no embeds needs none. The moment you add Google Analytics, Meta Pixel, YouTube embeds, a chat widget or ads you do (GDPR/ePrivacy, and good practice under India's DPDP Act). Add a banner with Accept and Reject equal in size first. |
| Refund policy? | Free app: nothing to refund (page says so). If you charge: India's Consumer Protection (E-Commerce) Rules 2020 need clear refund terms and a grievance officer; the EU gives a 14-day withdrawal right for digital goods unless the buyer agrees to start straight away. Fill `refund.html`. |
| Consent on every form? | The site has **no forms**, so none needed. If you add a contact or newsletter form: an unticked checkbox, a link to the privacy page, a plain purpose ("reply to your question"), no pre-ticked boxes, and a way to withdraw. Under DPDP consent must be specific and withdrawable; for newsletters keep a record of when and how. |
| Reviews and claims we cannot back up | The home page makes only claims I can support from the code: runs on your PC, no account, cuts clips, editor exports files. It says the highlight finder can miss moments and promises no views or income. **Do not add** "viral guaranteed", "best", "#1", "AI that never misses", star ratings or testimonials unless real, dated and from real users (fake or paid reviews are illegal in India under the Consumer Protection Act 2019 and CCPA guidelines on misleading ads, and in the EU/UK). The old README/PROJECT.md wording about kill detection accuracy should not be repeated as a promise: measure it first (open item: accuracy check on Sample1). |
| Alt text, contrast, keyboard | Site: all done and tested (`tests/test_v023_site.py`: lang, one h1, skip link, alt, no external files, contrast at least 4.5:1 in light and dark). App: buttons have names and tooltips, keyboard shortcuts exist, Tab works on the timeline; the timeline is still mouse-heavy (see risk 9). |
| Copyright of every image | Repo images: `icon.png/ico/svg` (made for this project; I could not confirm who drew them: **confirm you own it**), Lucide icons (ISC licence, notice present), emoji stickers are drawn from a system font (see risk 5). The mockup file you gave me (NovaCut) was used only as a layout idea; I copied no logo, name, text or images. I did not use "NovaCut" as a product name. |
| Laws where we operate | India: DPDP Act 2023 (+ Rules), IT Act 2000 and SPDI Rules 2011, Consumer Protection Act 2019 and E-Commerce Rules 2020, Copyright Act 1957, Rights of Persons with Disabilities Act 2016 (access). If you serve EU/UK users: GDPR/UK GDPR. US users: CCPA if you are large; COPPA if children under 13 are targeted. |

## Risks, most serious first
1. **Game footage and streamer content (high).** The app's main use is clipping Valorant and streams. The footage belongs to Riot Games and the streamer; music in it belongs to labels. Riot allows non-commercial content under its policy but not everything; streamers can file DMCA claims. Terms already say you are not affiliated with Riot and users must have rights. Do not use Riot logos or the word Valorant in the product name or icon, and keep the `algorithm_core` docs descriptive.
2. **Music and sounds (high).** Users who add songs get strikes. Do not bundle music. The app's "Music" starter row is only a row name.
3. **Voice and face (medium-high).** Text-to-speech and voiceover can mimic voices; the face finder processes faces. Terms ban cloning without consent; keep it local; never add cloud face recognition without consent and a privacy update.
4. **Privacy statements must stay true (medium).** The policy says nothing is sent to you. If you ever add telemetry, crash reports, an account or cloud sync, update `privacy.html` first. Dictation may use Microsoft or Google speech services through the web view; the policy says so.
5. **Fonts and emoji (medium).** Emoji stickers are rendered from a font on the user's PC. Fonts such as Segoe UI Emoji may not be redistributed; the app does not ship one. Check that the Windows build does not bundle a restricted font. Noto Emoji is open licensed if you want to bundle one.
6. **Third-party model and tool licences (medium).** ffmpeg builds from BtbN (GPL builds need the source offer and GPL notice if you redistribute the binary), llama.cpp (MIT), U2-Net `u2netp.onnx` (Apache-2.0), PP-HumanSeg (Apache-2.0), Whisper or other speech models (check licence of each file you ship). Add the missing notices to `THIRD_PARTY_NOTICES.md` (U2-Net, ffmpeg GPL offer, llama.cpp, any speech model). **I have not added these because I could not confirm the exact builds you ship; do this before a public release.**
7. **Web search scraping (medium).** `websearch.py` reads DuckDuckGo, Bing, Yahoo and Mojeek HTML pages. Their terms usually forbid automated scraping. Prefer official APIs (Tavily with the user's own key, Wikipedia API, Stack Exchange API) and make scraping off by default.
8. **YouTube downloading (medium-high, if present).** Downloading from YouTube breaks YouTube's terms and can break copyright law. The app should only open files the user supplies. Please confirm no downloader is shipped.
9. **Accessibility of the app (medium).** Under India's RPwD Act and the EU's European Accessibility Act, commercial products may need to be accessible. The timeline needs more keyboard-only controls, screen-reader names for clips, and a high-contrast look. Planned, not done.
10. **Children (medium).** Young creators may use it. The privacy policy says not for children without a parent; do not market to under-13s.
11. **Trademarks (low-medium).** Do not name YouTube, TikTok, Instagram, Riot or Valorant in ads as if endorsed. The terms carry a "no connection" notice.
12. **Open-source licence of your own code (low).** There is no LICENSE file in the repo that I could see. Add one (MIT or all rights reserved) so users know what they may do.
13. **Payment (only if you sell).** Use a payment provider (Razorpay, Stripe, Gumroad) so you never touch card data; GST invoice rules apply in India above the turnover limit.

## What you must do next
1. Replace every `[[...]]` in `site/build_site.py`, run it, publish `site/`.
2. Confirm who made the icon, pick a LICENSE, and add the missing third-party notices (risk 6).
3. Read the policies once with a lawyer; keep the date current whenever the app changes what it sends.
