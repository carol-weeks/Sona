#!/usr/bin/env python3
"""Make website/whats-new.html from WHATS-NEW.txt.

    python3 website/make-whats-new.py WHATS-NEW.txt website/whats-new.html

GitHub runs this each time the website is copied to SourceForge
(.github/workflows/website.yml), so the page always says what the file in
main says. The look is taken from how-sona-works.html (its <style>), so the
two pages match. The page also says when the download was made, from
disc.json, which the upload script puts beside the page; with no disc.json
(or no JavaScript) that line just isn't there.

WHATS-NEW.txt is plain text: a few lines of introduction, then for each day
a heading underlined with dashes, and under it entries starting "- ". An
entry's later lines are indented by two spaces; lines indented "  - " are a
list inside the entry.
"""

import html
import re
import sys


def parse(text):
    """[(day, [entry]), ...] where entry is (paragraph lines, [sub-items]);
    and the introduction lines before the first day."""
    lines = text.splitlines()
    days, intro = [], []
    i = 0
    while i < len(lines):
        line = lines[i]
        nxt = lines[i + 1] if i + 1 < len(lines) else ""
        if line.strip() and re.fullmatch(r"-{3,}", nxt.strip()) and not line.startswith(" "):
            if line.strip().lower().startswith("what's new"):   # the title
                i += 2
                continue
            days.append((line.strip(), []))
            i += 2
            continue
        if days:
            entries = days[-1][1]
            if line.startswith("- "):
                entries.append(([line[2:].strip()], []))
            elif line.startswith("  - ") and entries:
                entries[-1][1].append([line[4:].strip()])
            elif line.startswith("    ") and entries and entries[-1][1]:
                entries[-1][1][-1].append(line.strip())
            elif line.startswith("  ") and entries:
                (entries[-1][1][-1] if entries[-1][1] else entries[-1][0]).append(line.strip())
        elif line.strip() and not re.fullmatch(r"=+", line.strip()) \
                and not re.fullmatch(r"=+", nxt.strip()):   # not the title
            intro.append(line.strip())
        i += 1
    return intro, days


def anchor(day):
    return re.sub(r"[^a-z0-9]+", "-", day.lower()).strip("-")


def render(text, style):
    intro, days = parse(text)
    e = html.escape
    out = ["<!DOCTYPE html>", '<html lang="en">', "<head>", '<meta charset="utf-8">',
           '<meta name="viewport" content="width=device-width, initial-scale=1">',
           "<title>What's new in Sona</title>", style, "</head>", "<body>",
           '<a href="#main" class="skip">Skip to the list</a>',
           "<header>", "<h1>What's new in Sona</h1>",
           '<p class="tagline">Every change that reaches Sona computers, newest first. '
           'The same list is on every Sona desktop as "What\'s new in Sona".</p>',
           '<p id="disc-made" hidden></p>',
           '<p><a href="index.html">Back to the Sona home page</a></p>', "</header>",
           '<main id="main">']
    if intro:
        out.append("<p>" + e(" ".join(intro)) + "</p>")
    if days:
        out.append('<nav aria-label="Days"><p>Jump to a day:</p><ul>')
        out += [f'<li><a href="#{anchor(d)}">{e(d)}</a></li>' for d, _ in days[:15]]
        out.append("</ul></nav>")
    for day, entries in days:
        out.append(f'<section aria-labelledby="{anchor(day)}">')
        out.append(f'<h2 id="{anchor(day)}">{e(day)}</h2>')
        out.append("<ul>")
        for para, subs in entries:
            item = e(" ".join(para))
            if subs:
                item += "<ul>" + "".join(f"<li>{e(' '.join(s))}</li>" for s in subs) + "</ul>"
            out.append(f"<li>{item}</li>")
        out.append("</ul></section>")
    out += ["</main>", DISC_SCRIPT, "</body>", "</html>", ""]
    return "\n".join(out)


# Says when the download was made, from disc.json (written by the upload
# script after each new disc). Plain text, set before anyone reads it.
DISC_SCRIPT = """<script>
fetch("disc.json", {cache: "no-store"}).then(r => r.ok ? r.json() : null).then(d => {
  if (!d || !d.made) return;
  const when = new Date(d.made).toLocaleString("en-US", {dateStyle: "long", timeStyle: "short", timeZoneName: "short"});
  for (const p of document.querySelectorAll("#disc-made")) {
    p.textContent = "The Sona download was made on " + when + ". Everything listed up to that day "
      + "is on it; anything newer reaches a Sona computer through Update everything in Sona Manager.";
    p.hidden = false;
  }
}).catch(() => {});
</script>"""


def main():
    src, dest = sys.argv[1], sys.argv[2]
    with open(src, encoding="utf-8") as f:
        text = f.read()
    # The look of the How Sona works page, beside this script.
    import os
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "how-sona-works.html"), encoding="utf-8") as f:
        page = f.read()
    style = page[page.index("<style>"):page.index("</style>") + len("</style>")]
    with open(dest, "w", encoding="utf-8") as f:
        f.write(render(text, style))


if __name__ == "__main__":
    main()
