#!/usr/bin/env python3
"""Controllo dei link di site_v20. Sola lettura: segnala, non modifica nulla.

Uso (dalla cartella site_v20):  python scripts/check_links.py
Codice di uscita: 0 = nessun problema, 1 = problemi trovati.
"""
import posixpath
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parent.parent
SITE = "https://storyline-engine.com"
HOSTS = {"storyline-engine.com", "www.storyline-engine.com"}

# Eccezioni. Pagine bilingui con un solo URL (cambio lingua via assets/lang.js):
# escluse dal controllo della lingua, sia come origine sia come destinazione.
BILINGUAL = {"post-comfyui-modelli.html", "post-comfyui-modelli2.html"}


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links, self.canonical, self.hreflang = [], [], []
        self._a = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "a":
            self._close()
            if a.get("href") is not None:
                self._a = [a["href"], self.getpos()[0], ""]
        elif tag == "link":
            rel = (a.get("rel") or "").lower().split()
            if "canonical" in rel:
                self.canonical.append(a.get("href") or "")
            elif "alternate" in rel and a.get("hreflang"):
                self.hreflang.append((a["hreflang"].lower(), a.get("href") or ""))

    def handle_data(self, data):
        if self._a:
            self._a[2] += data

    def handle_endtag(self, tag):
        if tag == "a":
            self._close()

    def _close(self):
        if self._a:
            self.links.append(tuple(self._a))
            self._a = None


def lang(f):
    return "en" if f.startswith("en/") or f.endswith("-storyboard-en.html") else "it"


def counterpart(f):
    """File della stessa pagina nell'altra lingua (può non esistere)."""
    if f.endswith("-storyboard-en.html"):
        return f.replace("-storyboard-en.html", "-storyboard.html")
    if f.endswith("-storyboard.html"):
        return f.replace("-storyboard.html", "-storyboard-en.html")
    return f[3:] if f.startswith("en/") else "en/" + f


def clean_url(f):
    path = "/" + f[: -len(".html")]
    if path == "/index" or path.endswith("/index"):
        path = path[: -len("index")]
    return SITE + path


def main():
    # I nomi sono confrontati rispettando maiuscole e minuscole, come online.
    files = {
        p.relative_to(ROOT).as_posix()
        for p in ROOT.rglob("*")
        if p.is_file() and not any(x.startswith(".") for x in p.relative_to(ROOT).parts)
    }
    pages = sorted(
        f for f in files
        if f.endswith(".html") and (f.count("/") == 0 or (f.startswith("en/") and f.count("/") == 1))
    )
    found = {k: [] for k in ("lingua", "mancanti", "html", "canonical")}

    for f in pages:
        page = Page()
        page.feed((ROOT / f).read_text(encoding="utf-8-sig"))
        page.close()
        page._close()
        base = "/en/" if f.startswith("en/") else "/"

        for href, line, text in page.links:
            u = urlsplit(href.strip())
            if u.scheme not in ("", "http", "https") or (u.netloc and u.netloc not in HOSTS):
                continue
            if not u.path and not u.netloc:
                continue  # ancora o query sulla stessa pagina
            raw = unquote(u.path) or "/"
            path = posixpath.normpath(posixpath.join(base, raw))
            if raw.endswith("/") and path != "/":
                path += "/"
            rel = path.lstrip("/")
            if rel == "" or rel.endswith("/"):
                options = [rel + "index.html"]
                if rel:
                    options.append(rel.rstrip("/") + ".html")
            else:
                options = [rel, rel + ".html", rel + "/index.html"]
            target = next((o for o in options if o in files), None)
            where = f"{f}:{line}  {href}"

            if target is None:
                found["mancanti"].append(where)
                continue
            if not target.endswith(".html"):
                continue
            if u.path.endswith(".html"):
                found["html"].append(where)

            switch = "".join(c for c in text if c.isalpha()).upper() in ("IT", "EN")
            if switch and target == counterpart(f):
                continue
            if f in BILINGUAL or target in BILINGUAL:
                continue
            other = counterpart(target)
            if lang(target) != lang(f) and other in files:
                found["lingua"].append(f"{where}  ->  esiste {other}")

        # canonical e hreflang: solo dove sono presenti, più canonical mancanti
        if not page.canonical:
            if f.startswith("en/") or counterpart(f) in files:
                found["canonical"].append(f"{f}  canonical assente")
        else:
            if len(page.canonical) > 1:
                found["canonical"].append(f"{f}  più di un canonical")
            for c in page.canonical:
                if c != clean_url(f):
                    found["canonical"].append(f"{f}  canonical {c}  (atteso {clean_url(f)})")
        other = counterpart(f)
        if other in files and f not in BILINGUAL:
            pair = {lang(f): clean_url(f), lang(other): clean_url(other)}
            tags = dict(page.hreflang)
            for code in ("it", "en"):
                if tags.get(code) != pair.get(code):
                    found["canonical"].append(
                        f"{f}  hreflang {code}: {tags.get(code, 'assente')}  (atteso {pair.get(code)})")
            if "x-default" in tags and tags["x-default"] not in pair.values():
                found["canonical"].append(f"{f}  hreflang x-default: {tags['x-default']}")
        else:
            for code, url in page.hreflang:
                if f not in BILINGUAL and url != clean_url(f):
                    found["canonical"].append(f"{f}  hreflang {code}: {url}  (nessuna versione nell'altra lingua)")

    titles = {
        "lingua": "1. Link verso l'altra lingua (esiste la versione giusta)",
        "mancanti": "2. Link interni a pagine o file inesistenti",
        "html": "3. Link interni che finiscono in .html",
        "canonical": "4. canonical / hreflang non corrispondenti",
    }
    print(f"Pagine controllate: {len(pages)}")
    for key, title in titles.items():
        print(f"\n{title}: {len(found[key])}")
        for item in found[key]:
            print("  " + item)
    return 1 if any(found.values()) else 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
