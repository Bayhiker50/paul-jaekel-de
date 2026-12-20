#!/usr/bin/env python3
"""Veröffentlicht eine Blickweite-Ausgabe auf der Seite.

Aufruf (im Repo-Hauptverzeichnis):   python3 tools/blickweite.py issues/2026-12-05.json

Voraussetzung: img/blickweite-<start>-diagramm.webp und img/blickweite-<start>-karte.webp liegen bereits vor
(1320 px breit, aus den PNGs der Mail umgewandelt).

Das Skript
  1. schreibt newsletter/<start>.html (eigene Seite der Ausgabe),
  2. setzt die Ausgabe in newsletter/index.html als „Aktuelle Ausgabe“ ein und schiebt die bisherige
     aktuelle Ausgabe in die Liste „Frühere Ausgaben“,
  3. trägt sie in newsletter/feed.xml und sitemap.xml ein und aktualisiert den Link im Labor (labor/index.html).
Es ist wiederholbar: Eine Ausgabe, die schon aktuell ist, wird nur neu geschrieben, nicht doppelt archiviert.

JSON-Felder: start (JJJJ-MM-TT des Wochenbeginns, auch Dateiname), published (Samstag der Veröffentlichung),
week, intro, chart{alt,text}, karte_alt, sections[{title,items[{cat,title,text,sources[[Name,URL]]}]}],
releases[{who,what,text,url}], tone{works,evolving,stuck,note}, notes[].
cat: wirtschaft | recht | sicherheit | gesellschaft | bildung | umwelt
"""
import html, json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CAT = {"wirtschaft": ("aw", "Arbeit & Wirtschaft"), "recht": ("pr", "Politik & Recht"),
       "sicherheit": ("si", "Sicherheit"), "gesellschaft": ("ge", "Gesellschaft"),
       "bildung": ("bg", "Bildung & Gesundheit"), "umwelt": ("ui", "Umwelt & Infrastruktur")}


def e(s):
    return html.escape(str(s), quote=True)


def de(iso):
    y, m, d = iso.split("-")
    return f"{d}.{m}.{y}"


def rfc(iso):
    import datetime
    return datetime.date.fromisoformat(iso).strftime("%a, %d %b %Y") + " 07:00:00 +0000"


def count_items(d):
    return sum(len(s["items"]) for s in d["sections"])


def body(d):
    """Der Inhalt ab 'Diagramm der Woche' bis 'Was diese Ausgabe nicht zeigt'."""
    s = d["start"]
    o = []
    if d.get("chart"):  # fehlt, wenn die Woche kein passendes Diagramm hatte
        o.append("      <h2>Diagramm der Woche</h2>\n      <figure>")
        o.append(f'        <img src="../img/blickweite-{s}-diagramm.webp" alt="{e(d["chart"]["alt"])}" width="1320" loading="lazy">')
        o.append(f'        <figcaption>{e(d["chart"]["text"])}</figcaption>\n      </figure>')
    for sec in d["sections"]:
        o.append(f'      <h2>{e(sec["title"])}</h2>')
        for it in sec["items"]:
            cls, name = CAT[it["cat"]]
            src = ", ".join(f'<a href="{e(u)}">{e(t)}</a>' for t, u in it["sources"])
            o.append(f'''      <div class="meldung">
        <span class="kat {cls}">{e(name)}</span>
        <h3>{e(it["title"])}</h3>
        <p>{e(it["text"])} <span class="quelle">Quelle: {src}</span></p>
      </div>''')
    o.append('      <h2>Neu erschienen</h2>\n      <ul class="neu">')
    for r in d["releases"]:
        o.append(f'        <li><strong>{e(r["who"])}</strong>, {e(r["what"])}: {e(r["text"].rstrip("."))} '
                 f'<a href="{e(r["url"])}">Quelle</a></li>')
    o.append("      </ul>\n")
    o.append(f'''      <h2>Diese Ausgabe auf einen Blick</h2>
      <figure>
        <img src="../img/blickweite-{s}-karte.webp" alt="{e(d["karte_alt"])}" width="1320" loading="lazy">
      </figure>''')
    t = d["tone"]
    o.append(f'''      <p class="ton-titel">Tonbilanz: {t["works"]} funktioniert · {t["evolving"]} entwickelt sich · {t["stuck"]} hakt</p>
      <div class="ton" role="img" aria-label="Tonbilanz: {t["works"]} funktioniert, {t["evolving"]} entwickelt sich, {t["stuck"]} hakt">
        <span class="t1" style="flex:{t["works"]}"></span><span class="t2" style="flex:{t["evolving"]}"></span><span class="t3" style="flex:{t["stuck"]}"></span>
      </div>
      <p class="ton-note">{e(t["note"])}</p>
''')
    o.append("      <h2>Was diese Ausgabe nicht zeigt</h2>")
    for n in d["notes"]:
        o.append(f'      <p class="nicht">{e(n)}</p>')
    return "\n".join(o)


def first_clause(text):
    m = re.split(r"[;:.]", text, maxsplit=1)[0]
    return m.strip()


def kurz(text, n=160):
    """Kürzt Beschreibungen für Suchmaschinen auf höchstens n Zeichen."""
    if len(text) <= n:
        return text
    cut = text[: n - 3]
    return cut[: cut.rfind(" ")].rstrip(",;:") + " …"


def main(path):
    with open(os.path.join(ROOT, path), encoding="utf-8") as f:
        d = json.load(f)
    s, pub, n = d["start"], d["published"], count_items(d)
    title = f'Blickweite – {d["week"]}'
    nl = os.path.join(ROOT, "newsletter")

    # --- aktuelle Ausgabe aus der Übersicht lesen (wird zur früheren Ausgabe) ---
    idx_path = os.path.join(nl, "index.html")
    idx = open(idx_path, encoding="utf-8").read()
    m = re.search(r'<article class="ausgabe aktuell">.*?</article>', idx, re.S)
    old = m.group(0)
    old_start = re.search(r'href="(\d{4}-\d\d-\d\d)\.html">eigene Seite', old).group(1)
    prev = None
    if old_start != s:
        prev = dict(
            start=old_start,
            published=re.search(r"Aktuelle Ausgabe · (\d\d\.\d\d\.\d{4}) · (\d+) Meldungen", old).group(1),
            count=re.search(r"Aktuelle Ausgabe · (\d\d\.\d\d\.\d{4}) · (\d+) Meldungen", old).group(2),
            week=re.search(r'<h2 class="ausgabe-titel">(.*?)</h2>', old).group(1),
            excerpt=(first_clause(re.sub(r"<[^>]+>", "", re.search(r"<figcaption>(.*?)</figcaption>", old, re.S).group(1))) + "."
                     if "<figcaption>" in old else re.search(r'<p class="lead">(.*?)</p>', old, re.S).group(1)),
        )

    # --- 1. eigene Seite ---
    tpl = open(os.path.join(ROOT, "tools", "ausgabe.template.html"), encoding="utf-8").read()
    nav_prev = (f'<a href="{prev["start"]}.html">← {prev["week"]}</a> ' if prev else "")
    page_file = os.path.join(nl, f"{s}.html")
    if not prev and os.path.exists(page_file):  # erneuter Lauf: bisherigen Link zur Vorwoche behalten
        mm = re.search(r'<nav class="ausgaben-nav">(<a href="[^"]*">←[^<]*</a> )', open(page_file, encoding="utf-8").read())
        nav_prev = mm.group(1) if mm else ""
    article = f'''    <article class="ausgabe">
      <span class="tag">Newsletter</span>
      <h1>Blickweite: {e(d["week"])}</h1>
      <div class="meta">Ausgabe vom {de(pub)} · {n} Meldungen · {len(d["releases"])} Neuerscheinungen</div>

      <p class="lead">{e(d["intro"])}</p>

{body(d)}

      <nav class="ausgaben-nav">{nav_prev}<a href="index.html">Alle Ausgaben</a></nav>
    </article>'''
    page = (tpl.replace("{{TITLE}}", e(title)).replace("{{DESC}}", e(kurz(f"Blickweite, der Newsletter zu KI weltweit: {d['week']}. {d['intro']}")))
            .replace("{{START}}", s).replace("{{ARTICLE}}", article))
    open(os.path.join(nl, f"{s}.html"), "w", encoding="utf-8").write(page)

    # --- 2. Übersicht ---
    new_art = f'''<article class="ausgabe aktuell">
      <p class="aktuell-label">Aktuelle Ausgabe · {de(pub)} · {n} Meldungen · <a href="{s}.html">eigene Seite</a></p>
      <h2 class="ausgabe-titel">{e(d["week"])}</h2>
      <p class="lead">{e(d["intro"])}</p>

{body(d)}
    </article>'''
    idx = idx.replace(old, new_art)
    if prev:
        li = f'''      <li>
        <a class="post" href="{prev["start"]}.html">
          <span class="meta">{prev["published"]} · {prev["count"]} Meldungen</span>
          <span class="title">{prev["week"]}</span>
          <p class="excerpt">{prev["excerpt"]}</p>
        </a>
      </li>
'''
        marker = '<h2 id="archiv">Frühere Ausgaben</h2>\n    <ul class="posts">\n'
        assert marker in idx
        idx = idx.replace(marker, marker + li)
    open(idx_path, "w", encoding="utf-8").write(idx)

    # --- 3. Feed, Sitemap, Startseite ---
    feed_p = os.path.join(nl, "feed.xml")
    feed = open(feed_p, encoding="utf-8").read()
    if f"newsletter/{s}.html" not in feed:
        item = f'''    <item>
      <title>{e(title)}</title>
      <link>https://paul-jaekel.de/newsletter/{s}.html</link>
      <guid>https://paul-jaekel.de/newsletter/{s}.html</guid>
      <pubDate>{rfc(pub)}</pubDate>
      <description>{e(d["intro"])}</description>
    </item>
'''
        feed = feed.replace("    <item>", item + "    <item>", 1)
        open(feed_p, "w", encoding="utf-8").write(feed)

    sm_p = os.path.join(ROOT, "sitemap.xml")
    sm = open(sm_p, encoding="utf-8").read()
    if f"newsletter/{s}<" not in sm:
        sm = re.sub(r'(<url><loc>https://paul-jaekel\.de/newsletter/</loc><lastmod>)[^<]*(</lastmod></url>)', rf"\g<1>{pub}\2", sm)
        sm = sm.replace('  <url><loc>https://paul-jaekel.de/newsletter/20',
                        f'  <url><loc>https://paul-jaekel.de/newsletter/{s}</loc><lastmod>{pub}</lastmod></url>\n'
                        '  <url><loc>https://paul-jaekel.de/newsletter/20', 1)
    sm = re.sub(r'(<url><loc>https://paul-jaekel\.de/labor/</loc><lastmod>)[^<]*(</lastmod></url>)', rf"\g<1>{pub}\2", sm)
    open(sm_p, "w", encoding="utf-8").write(sm)

    home_p = os.path.join(ROOT, "labor", "index.html")
    home = open(home_p, encoding="utf-8").read()
    home2 = re.sub(r'<a href="\.\./newsletter/\d{4}-\d\d-\d\d\.html">KI-Woche[^<]*</a>',
                   f'<a href="../newsletter/{s}.html">{e(d["week"])}</a>', home)
    assert home2 != home or s in home, "Labor-Link auf aktuelle Ausgabe nicht gefunden"
    open(home_p, "w", encoding="utf-8").write(home2)
    print(f"OK: {s} ({n} Meldungen) veröffentlicht" + (f", {prev['start']} ins Archiv verschoben" if prev else ""))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
