"""
build_site.py - makes the small public website (the .html files next to this file) from the text below.

WHY: one place to edit the legal words and the contact details, so every page stays the same.
HOW: fill in the DETAILS dictionary (the [[...]] values), run  python site/build_site.py , upload the site folder
     to any static host (GitHub Pages, Cloudflare Pages, Netlify). There is no server code, no cookies, no tracking.
HOW TO IMPROVE: have a lawyer in your country read the pages once before you publish; add a language per folder.
"""
import html
from pathlib import Path

HERE = Path(__file__).parent
# ---- FILL THESE IN. Anything still in [[double brackets]] must be replaced before you publish. ----
DETAILS = {
    "name": "ShortsForge",
    "owner": "[[YOUR FULL LEGAL NAME OR COMPANY NAME]]",
    "address": "[[YOUR POSTAL ADDRESS, CITY, STATE, COUNTRY]]",
    "email": "[[YOUR CONTACT EMAIL]]",
    "grievance": "[[GRIEVANCE OFFICER NAME AND EMAIL (needed in India for services with users)]]",
    "country": "India",
    "law_place": "[[YOUR CITY, e.g. Mumbai]], India",
    "repo": "https://github.com/DHARMAdr/Video-Ai",
    "updated": "2026-12-11",
}
D = {k: html.escape(v) for k, v in DETAILS.items()}

NAV = [("index.html", "Home"), ("privacy.html", "Privacy"), ("terms.html", "Terms"), ("cookies.html", "Cookies"),
       ("refund.html", "Refunds"), ("accessibility.html", "Accessibility")]


def page(file, title, body, desc):
    nav = "".join(f'<li><a href="{f}"{" aria-current=\"page\"" if f == file else ""}>{t}</a></li>' for f, t in NAV)
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)} - {D['name']}</title>
<meta name="description" content="{html.escape(desc)}">
<link rel="stylesheet" href="style.css">
</head>
<body>
<a class="skip" href="#main">Skip to the main content</a>
<header><div class="bar"><a class="brand" href="index.html"><img src="icon.png" width="32" height="32" alt="">{D['name']}</a>
<nav aria-label="Main"><ul>{nav}</ul></nav></div></header>
<main id="main" tabindex="-1">
{body}
</main>
<footer><p>{D['name']} is published by {D['owner']}. Contact: <a href="mailto:{D['email']}">{D['email']}</a>.</p>
<p>Last updated {D['updated']}. This website sets no cookies and has no trackers.</p></footer>
</body>
</html>
"""


PAGES = {}

PAGES["index.html"] = ("Home", "ShortsForge turns long videos into short vertical clips on your own Windows PC.", f"""
<h1>{D['name']}: make short vertical videos from long ones, on your own PC</h1>
<p>{D['name']} is a Windows program. You give it a long video; it suggests moments to cut into short vertical clips
and gives you an editor to finish them. The video is worked on <strong>on your computer</strong>.</p>
<h2>What it does</h2>
<ul>
<li>Finds possible highlights in a long video and cuts them into 9:16 clips for you to review.</li>
<li>Gives you a timeline editor with text, pictures, sounds and effects.</li>
<li>Exports ordinary video files that you own and can upload anywhere.</li>
</ul>
<h2>What we do not promise</h2>
<p>The highlight finder is a helper, not a guarantee. It can miss moments and pick the wrong ones, so always look at the
result. We do not promise views, followers or income from any clip.</p>
<h2>Get it</h2>
<p>The source code and the downloads are on <a href="{D['repo']}">GitHub</a>. Read the <a href="terms.html">terms</a>
and the <a href="privacy.html">privacy policy</a> first.</p>
<h2>Your own footage and other people's rights</h2>
<p>You must have the right to use any video, picture, music or voice you put into {D['name']}. See section 4 of the
<a href="terms.html">terms</a>. Game footage, music and streamer content usually belongs to someone else.</p>
""")

PAGES["privacy.html"] = ("Privacy policy", "How ShortsForge and this website handle personal data.", f"""
<h1>Privacy policy</h1>
<p>Last updated {D['updated']}. This policy covers the {D['name']} program and this website. It is written to meet
the Digital Personal Data Protection Act 2023 and the IT Act 2000 of India and, for visitors from the EU or UK, the GDPR.</p>
<h2>1. Who is responsible</h2>
<p>{D['owner']}, {D['address']}. Email: <a href="mailto:{D['email']}">{D['email']}</a>.
Grievance officer: {D['grievance']}.</p>
<h2>2. This website</h2>
<p>The website is static. It sets <strong>no cookies</strong>, runs <strong>no analytics or advertising</strong>, and loads
<strong>no outside fonts or scripts</strong>. The host that serves the files (see the footer or the host's own policy)
may keep ordinary server logs such as your IP address for security.</p>
<h2>3. The program on your PC</h2>
<ul>
<li><strong>Your videos, pictures, sounds, projects and settings stay on your computer</strong> in the folder you choose.
We do not receive them.</li>
<li>The program has no account and no sign-in.</li>
<li>We do not collect usage statistics or crash reports. [[Confirm this is still true before you publish; if you add any, update this page.]]</li>
</ul>
<h2>4. Things that do contact the internet</h2>
<p>Only when you use them:</p>
<ul>
<li><strong>Downloads of tools and models</strong> (ffmpeg, AI models) from GitHub and Hugging Face. Those sites see your IP address.</li>
<li><strong>Web search in the assistant</strong> (Ask Forge): your search words go to the search service you set up
(for example Tavily with your own key, DuckDuckGo, Bing, Wikipedia, Stack Exchange, Google News). Do not type personal data into it.</li>
<li><strong>Dictation with the microphone button</strong> may use the speech service built into Microsoft WebView2, which
can send your voice to Microsoft or Google to turn it into text. If you prefer, use the offline recorder.</li>
<li><strong>Checking for an update</strong>, if you use the update feature, contacts GitHub.</li>
</ul>
<h2>5. Voice, faces and other people</h2>
<p>Clips may contain other people's faces and voices. The face finder runs on your computer to centre the picture.
You are responsible for having the right to record and publish people, and for children's content (see the terms).</p>
<h2>6. Your rights</h2>
<p>You can ask to see, correct or delete personal data we hold, withdraw consent, and complain. In India you may also
complain to the Data Protection Board. In the EU or UK you may complain to your local data protection authority.
Email <a href="mailto:{D['email']}">{D['email']}</a>; we answer within 30 days. Because the program keeps your data only
on your PC, deleting its folder deletes it.</p>
<h2>7. Children</h2>
<p>The program is not meant for children under 18 without a parent. We do not knowingly collect their data.</p>
<h2>8. Security and changes</h2>
<p>Nothing is sent to us, so there is little to protect, but keep your own computer and any API keys safe. If this policy
changes we change the date above.</p>
""")

PAGES["terms.html"] = ("Terms of use", "The rules for using ShortsForge.", f"""
<h1>Terms of use</h1>
<p>Last updated {D['updated']}. By downloading or using {D['name']} you accept these terms. If you do not, do not use it.</p>
<h2>1. The licence</h2>
<p>You may use the program for yourself or your business. The source code is on <a href="{D['repo']}">GitHub</a> and
is covered by the licence file in that repository, plus the notices for other people's parts in THIRD_PARTY_NOTICES.</p>
<h2>2. As is, no guarantee</h2>
<p>The program is provided "as is". It can make mistakes, crash or lose work. Keep copies of your originals. To the extent
the law allows, we are not liable for lost data, lost income or a platform banning your account. Nothing here limits
liability that the law does not let us limit.</p>
<h2>3. The highlight finder</h2>
<p>Its suggestions are automatic and only a starting point. You are responsible for what you publish.</p>
<h2>4. Content and other people's rights</h2>
<ul>
<li>You must own, or have permission for, every video, picture, music track, voice and name you use.</li>
<li>Footage of a game, a stream or a film, and most music, belongs to others. Their rules and takedown rights apply.
For example, Riot Games has its own policy for Valorant content. We are not connected with or endorsed by Riot Games,
Google, YouTube, TikTok, Instagram, Microsoft or any other brand named in the program.</li>
<li>Do not use the program to make unlawful, hateful or deceptive content, to copy someone's voice or face without consent,
or to infringe copyright.</li>
</ul>
<h2>5. Paid features</h2>
<p>[[If you ever sell the program or a plan, describe the price, taxes and the billing here. Today the program is free.]]
Refunds are described on the <a href="refund.html">refund page</a>.</p>
<h2>6. Ending</h2>
<p>You can stop at any time by deleting the program. We may stop offering it.</p>
<h2>7. Law and disputes</h2>
<p>The laws of {D['country']} apply. Courts in {D['law_place']} have jurisdiction, except where your local consumer law says otherwise.
Please email <a href="mailto:{D['email']}">{D['email']}</a> first so we can try to fix it.</p>
<h2>8. Contact</h2>
<p>{D['owner']}, {D['address']}, <a href="mailto:{D['email']}">{D['email']}</a>.</p>
""")

PAGES["cookies.html"] = ("Cookie policy", "This website uses no cookies.", f"""
<h1>Cookie policy</h1>
<p>Last updated {D['updated']}.</p>
<p><strong>This website does not use cookies</strong> and does not store anything in your browser, so there is no
cookie banner and nothing to accept. The {D['name']} program is not a website and does not use browser cookies for tracking.</p>
<h2>If this changes</h2>
<p>If we ever add analytics, advertising, a video embed or a sign-in, we will first add a consent banner that lets you
refuse as easily as you accept, list each cookie here, and only then switch it on. Strictly necessary cookies (for example a
login) need no consent but are still listed.</p>
<h2>Questions</h2><p><a href="mailto:{D['email']}">{D['email']}</a></p>
""")

PAGES["refund.html"] = ("Refund policy", "Refunds for ShortsForge.", f"""
<h1>Refund policy</h1>
<p>Last updated {D['updated']}.</p>
<p>{D['name']} is currently <strong>free</strong>, so nothing is charged and there is nothing to refund.</p>
<h2>If it becomes paid</h2>
<p>[[Replace this with your real rule before selling anything. A fair starting rule: full refund within 14 days if the
program does not work as described, asked for by email, paid back to the original payment method within 7 working days.]]</p>
<p>In India, the Consumer Protection (E-Commerce) Rules 2020 require a clear return and refund description and a
grievance officer; in the EU, buyers of digital items normally have a 14-day right to withdraw unless they agree to start
the download straight away. Your payment service (Razorpay, Stripe, Gumroad) may add its own rules.</p>
<p>Contact: <a href="mailto:{D['email']}">{D['email']}</a></p>
""")

PAGES["accessibility.html"] = ("Accessibility statement", "How accessible this website is and how to report a problem.", f"""
<h1>Accessibility statement</h1>
<p>Last updated {D['updated']}. We aim for WCAG 2.2 level AA on this website.</p>
<h2>What we did</h2>
<ul>
<li>Every page has a language, a skip link, headings in order, and landmarks (header, navigation, main, footer).</li>
<li>You can use everything with the keyboard alone; the focus outline is always visible.</li>
<li>Text and links have a contrast ratio of at least 4.5 to 1; the page works when zoomed to 200% and on a phone.</li>
<li>The logo has an empty alt text because the name is written next to it. No information is only in a picture, a colour or sound.</li>
<li>No animation, no autoplay, no time limits, no forms.</li>
</ul>
<h2>The program</h2>
<p>The {D['name']} window is an editing tool. Buttons have names and tooltips and the main actions have keyboard
shortcuts (press Tab to move, the shortcut list is in the Help menu). The timeline is a visual tool and some actions still need a
mouse; we are improving this. Tell us what is hard.</p>
<h2>Report a problem</h2>
<p>Email <a href="mailto:{D['email']}">{D['email']}</a>. We reply within 7 days. In India you may also contact the
Chief Commissioner for Persons with Disabilities; in the EU, your national enforcement body.</p>
""")

CSS = """/* style.css - the look of the site. WHY: plain, fast, readable. HOW TO IMPROVE: add a dark/light toggle. */
:root { --bg: #ffffff; --ink: #1b2130; --muted: #4a5368; --link: #3b2fc9; --rule: #d6dae6; --panel: #f4f5fa; }
@media (prefers-color-scheme: dark) { :root { --bg: #0e121a; --ink: #eaeef7; --muted: #b3bccd; --link: #a99cff; --rule: #2b3445; --panel: #151b27; } }
* { box-sizing: border-box; }
html { font-size: 112.5%; }
body { margin: 0; background: var(--bg); color: var(--ink); font-family: system-ui, "Segoe UI", Roboto, Arial, sans-serif; line-height: 1.6; }
a { color: var(--link); text-underline-offset: 3px; }
a:focus-visible, main:focus-visible { outline: 3px solid var(--link); outline-offset: 3px; }
.skip { position: absolute; left: -999px; top: 0; background: var(--ink); color: var(--bg); padding: .6rem 1rem; z-index: 10; }
.skip:focus { left: 0; }
header { border-bottom: 1px solid var(--rule); background: var(--panel); }
.bar { max-width: 62rem; margin: 0 auto; padding: .6rem 1rem; display: flex; flex-wrap: wrap; gap: .5rem 1.5rem; align-items: center; justify-content: space-between; }
.brand { display: flex; align-items: center; gap: .6rem; font-weight: 700; color: var(--ink); text-decoration: none; }
nav ul { display: flex; flex-wrap: wrap; gap: .25rem 1rem; list-style: none; margin: 0; padding: 0; }
nav a { color: var(--ink); padding: .35rem .1rem; display: inline-block; min-height: 24px; }
nav a[aria-current="page"] { font-weight: 700; text-decoration: underline; }
main { max-width: 46rem; margin: 0 auto; padding: 1.5rem 1rem 3rem; }
h1 { font-size: 1.8rem; line-height: 1.25; } h2 { font-size: 1.2rem; margin-top: 2rem; }
footer { border-top: 1px solid var(--rule); color: var(--muted); max-width: 62rem; margin: 0 auto; padding: 1rem; font-size: .85rem; }
@media (prefers-reduced-motion: reduce) { * { scroll-behavior: auto !important; transition: none !important; animation: none !important; } }
"""

(HERE / "style.css").write_text(CSS, encoding="utf-8")
for file, (title, desc, body) in PAGES.items():
    (HERE / file).write_text(page(file, title, body, desc), encoding="utf-8")
print("wrote", len(PAGES), "pages")
