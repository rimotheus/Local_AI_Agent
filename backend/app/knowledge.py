"""Local retrieval: full-text search plus links between sections that share terms."""
import re, sqlite3
from functools import lru_cache
from contextlib import closing
from pathlib import Path
from . import config, semantic
from .policy import PolicyError, resolve

DB = Path("knowledge.db")            # outside the workspace
TYPES = {".md", ".txt", ".pdf"}
STOP = set("the and for how what which does can with from that this are is was you your my "
           "into about when where who why documents document saved".split())


def _files():
    folder = config.WORKSPACE / "knowledge"
    for path in sorted(folder.rglob("*")) if folder.is_dir() else []:
        try:
            safe = resolve(config.WORKSPACE, str(path.relative_to(config.WORKSPACE)))
        except PolicyError:
            continue
        if safe.is_file() and safe.suffix.lower() in TYPES and safe.stat().st_size < 60_000_000:
            yield safe


def _sections(path):
    stat = path.stat()           # parse each file once until it changes
    return _parse(path, stat.st_mtime_ns, stat.st_size)


@lru_cache(maxsize=64)
def _parse(path, mtime, size):
    return tuple(_split(path))


def _split(path):
    if path.suffix.lower() == ".pdf":
        from pypdf import PdfReader
        pages = PdfReader(path).pages
        parts = [(f"page {i + 1}", pages[i].extract_text() or "") for i in range(min(len(pages), 600))]
    else:
        text = path.read_text(encoding="utf-8", errors="replace")
        text = re.sub(r"<!-- summary -->.*?<!-- /summary -->", "", text, flags=re.S)  # not evidence
        parts = []
        for block in re.split(r"(?m)^(?=#{1,3} )", text):
            parts.append((block.split("\n", 1)[0].lstrip("# ")[:80], block))
    for heading, body in parts:
        for start in range(0, len(body), 1200):
            if body[start:start + 1200].strip():
                yield heading, body[start:start + 1200]


def _sync(db):
    """Rebuild the index when any file changed."""
    files = list(_files())
    stamp = "v2" + repr([(str(f), f.stat().st_mtime_ns, f.stat().st_size) for f in files])
    db.execute("CREATE TABLE IF NOT EXISTS meta(stamp TEXT)")
    if db.execute("SELECT stamp FROM meta").fetchone() == (stamp,):
        return
    db.executescript("DROP TABLE IF EXISTS chunks; DROP TABLE IF EXISTS edges; DELETE FROM meta;"
                     "CREATE VIRTUAL TABLE chunks USING fts5(source, heading, body, tokenize='porter unicode61');"
                     "CREATE TABLE edges(term TEXT, chunk INTEGER); CREATE INDEX e ON edges(term);")
    for f in files:
        try:
            sections = list(_sections(f))
        except Exception as e:                      # one bad PDF must not stop the rest
            print(f"skipped {f.name}: {e}")
            continue
        for heading, body in sections:
            row = db.execute("INSERT INTO chunks VALUES (?,?,?)",
                             (f.relative_to(config.WORKSPACE).as_posix(), heading, body)).lastrowid
            terms = set(re.findall(r"\b[a-z_]{6,}\b", body.lower()))
            db.executemany("INSERT INTO edges VALUES (?,?)", [(t, row) for t in terms])
    db.execute("INSERT INTO meta VALUES (?)", (stamp,))
    db.commit()


def search(query: str) -> str:
    found = hits(query)
    if not found:
        return "No matches in the knowledge folder. Say you did not find it."
    return "\n\n".join(found)


def hits(query: str) -> list[str]:
    """Merge keyword and meaning results; sections found by both rank first."""
    keyword = keyword_hits(query)        # also refreshes the index
    with closing(sqlite3.connect(DB)) as db:
        sections = [f"[{s} > {h}]\n{b.strip()}" for s, h, b in db.execute("SELECT * FROM chunks")]
    scores = {}
    for ranked in (keyword, semantic.search(query, sections)):
        for rank, text in enumerate(ranked):
            scores[text] = scores.get(text, 0) + 1 / (60 + rank)
    return sorted(scores, key=scores.get, reverse=True)[:6]


def keyword_hits(query: str) -> list[str]:
    words = [w for w in re.findall(r"\w+", query.lower()) if len(w) > 2 and w not in STOP][:12]
    with closing(sqlite3.connect(DB)) as db:
        _sync(db)
        if not words:
            return []
        match = " OR ".join(f'"{w}"*' for w in words)    # "join" also finds "joinpath"
        ids = [r[0] for r in db.execute(
            "SELECT rowid FROM chunks WHERE chunks MATCH ? ORDER BY rank LIMIT 5", (match,))]
        if not ids:
            return []
        marks = ",".join("?" * len(ids))
        # Graph step: add sections linked to the hits by several uncommon terms.
        linked = db.execute(f"""
            SELECT chunk FROM edges WHERE chunk NOT IN ({marks}) AND term IN (
              SELECT term FROM edges WHERE term IN (SELECT term FROM edges WHERE chunk IN ({marks}))
              GROUP BY term HAVING count(*) <= 6)
            GROUP BY chunk HAVING count(*) >= 3 ORDER BY count(*) DESC LIMIT 2""", ids + ids)
        ids += [r[0] for r in linked]
        out = []
        for i in ids:
            source, heading, body = db.execute("SELECT * FROM chunks WHERE rowid=?", (i,)).fetchone()
            out.append(f"[{source} > {heading}]\n{body.strip()}")
    return out
