"""Daily bot: find new PSU Connect articles, summarise them, write data.json."""
import json
import re
import time
from datetime import date
from pathlib import Path

import trafilatura
from google import genai

SITE = "https://www.psuconnect.in"
PAGES = ["", "/psu-news", "/power-sector-news", "/railway-news", "/bank-news"]
LINK = re.compile(r'href="(?:https://www\.psuconnect\.in)?(/[a-z0-9-]+/[a-z0-9-]+/(\d{5,}))"')
DATA = Path("data.json")
MAX_NEW = 25
MODEL = "gemini-3.5-flash-lite"  # free tier model
client = genai.Client()  # reads GEMINI_API_KEY


def ask(prompt):
    for wait in (30, 60, None):
        time.sleep(7)  # stay within the free per-minute limit
        try:
            return client.models.generate_content(model=MODEL, contents=prompt).text or ""
        except Exception:
            if wait is None:
                raise
            time.sleep(wait)


def find_links():
    found = {}
    for page in PAGES:
        html = trafilatura.fetch_url(SITE + page) or ""
        for path, number in LINK.findall(html):
            found[SITE + path] = int(number)
    return sorted(found, key=found.get, reverse=True)


def analyse(url):
    page = trafilatura.fetch_url(url)
    text = trafilatura.extract(page) if page else None
    if not text:
        return None
    out = ask(f"""Reply with JSON only, with keys:
"title", "summary" (2 sentences in your own words),
"theme" (Energy, Coal and minerals, Defence, Infrastructure, Finance, Digital, Safety, Routine),
"entities" (up to 5 organisations or places, using common short names),
"stage" (announced, approved, awarded, commissioned or other).
Do not guess.

ARTICLE:
{text[:15000]}""")
    item = json.loads(out[out.find("{"):out.rfind("}") + 1])
    item.update(url=url, added=date.today().isoformat())
    return item


data = json.loads(DATA.read_text()) if DATA.exists() else {"brief": "", "items": []}
seen = {i["url"] for i in data["items"]}
links = find_links()
if not links:
    raise SystemExit("No article links found. The website layout may have changed.")

added = 0
for url in [u for u in links if u not in seen][:MAX_NEW]:
    try:
        item = analyse(url)
    except Exception as e:
        print("Skipped", url, e)
        continue
    if item:
        data["items"].insert(0, item)
        added += 1

if added:
    data["items"] = data["items"][:1000]
    recent = [i for i in data["items"] if i.get("theme") != "Routine"][:100]
    data["brief"] = ask(
        "Write a spoken news brief of under 250 words from these items only. Say what is "
        "new, then what it suggests about where India is heading, and label that part as "
        "your reading. Plain sentences, no headings or symbols.\n" + json.dumps(recent))
    data["updated"] = date.today().isoformat()

DATA.write_text(json.dumps(data, ensure_ascii=False, indent=1))
print("Added", added)
