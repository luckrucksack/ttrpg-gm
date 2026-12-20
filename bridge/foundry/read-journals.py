#!/usr/bin/env python3
"""Dump the FULL text of every journal in a Foundry world - no 500-char cap.

Why: the bridge's get_journal HTML-strips each page and cuts it to its first
500 characters, so long pages (NPC dossiers, handouts) come back partial. The
untruncated text lives in the world's LevelDB; this reads it from a COPY (safe
while Foundry runs) so you can verify, display, or rebuild journal content.

This is the only copy. The GM's skill points here; do not vendor a second one.

Usage:
  python3 bridge/foundry/read-journals.py [world_id] [--out DIR]

Foundry 14 storage facts (verified against the live world):
  - A journal ENTRY is a document under key ``!journal!<journalId>``; its
    ``pages`` array holds page ids (order comes from each page's ``sort``).
  - Each PAGE is its own document under ``!journal.pages!<journalId>.<pageId>``
    carrying the full HTML in ``text.content``.
  - LevelDB log records use block framing (32 KiB blocks, 7-byte headers,
    FULL/FIRST/MIDDLE/LAST fragments). A naive "find JSON in strings" scan
    silently drops records that straddle a block seam - one journal went
    missing that way. Parse the framing (see logical_records); do not text-scan.
  - A log mixes puts with deletes: the current state is LAST-WRITE-WINS over
    raw keys. Tombstones must be applied - skip them and any document deleted
    since the log began resurfaces as a live entry (deleted journals reappeared
    in a dump before this was handled).
  - Caveat: only ``*.log`` files are parsed. A record already compacted into an
    .ldb table file will not appear; if a journal is missing, that is the cause.
"""
import argparse
import glob
import html
import json
import os
import re
import shutil
import struct
import sys
import tempfile

DEFAULT_DATA = os.path.expanduser("~/Library/Application Support/FoundryVTT/Data")
DEFAULT_OUT = os.path.expanduser(
    "~/.hermes/profiles/%s/cache/scratch/journal-dump" % os.environ.get("HERMES_PROFILE", "ttrpg")
)
BLOCK = 32768


def varint(buf, i):
    shift = result = 0
    while True:
        b = buf[i]
        i += 1
        result |= (b & 0x7F) << shift
        if not (b & 0x80):
            return result, i
        shift += 7


def split_batch(rec):
    """A leveldb write batch -> (key, value, deleted) triples."""
    if len(rec) < 12:
        return
    count = struct.unpack_from("<I", rec, 8)[0]
    i = 12
    for _ in range(count):
        if i >= len(rec):
            return
        tag = rec[i]
        i += 1
        klen, i = varint(rec, i)
        key = rec[i:i + klen]
        i += klen
        if tag == 1:  # put
            vlen, i = varint(rec, i)
            val = rec[i:i + vlen]
            i += vlen
            yield key, val, False
        elif tag == 2:  # delete (tombstone)
            yield key, b"", True


def logical_records(path):
    """Yield (key, value, deleted) from a leveldb .log file, reassembling block fragments."""
    data = open(path, "rb").read()
    pending = b""
    for b0 in range(0, len(data), BLOCK):
        block = data[b0:b0 + BLOCK]
        off = 0
        while off + 7 <= len(block):
            _crc, length, rtype = struct.unpack_from("<IHB", block, off)
            off += 7
            if length == 0 and rtype == 0:  # zero padding to block end
                break
            frag = block[off:off + length]
            off += length
            if rtype == 1:  # FULL
                yield from split_batch(frag)
                pending = b""
            elif rtype == 2:  # FIRST
                pending = frag
            elif rtype == 3:  # MIDDLE
                pending += frag
            elif rtype == 4:  # LAST
                yield from split_batch(pending + frag)
                pending = b""


def to_text(h):
    """Page HTML -> readable text with bullets preserved."""
    h = re.sub(r"<li[^>]*>", "\n\u2022 ", h)
    h = re.sub(r"</p>|<br\s*/?>|</h[1-6]>|</ul>|</ol>", "\n", h)
    h = re.sub(r"<[^>]+>", "", h)
    h = html.unescape(h)
    return re.sub(r"\n{3,}", "\n\n", h).strip()


def main():
    ap = argparse.ArgumentParser(description="Dump full journal text from a Foundry world.")
    ap.add_argument("world", nargs="?", default=os.environ.get("FOUNDRY_WORLD", "deltagreen"))
    ap.add_argument("--data", default=DEFAULT_DATA)
    ap.add_argument("--out", default=DEFAULT_OUT)
    args = ap.parse_args()

    src = os.path.join(args.data, "worlds", args.world, "data", "journal")
    if not os.path.isdir(src):
        raise SystemExit("no journal db at %s" % src)

    tmp = tempfile.mkdtemp(prefix="journal-dump-")
    copy = os.path.join(tmp, "journal")
    shutil.copytree(src, copy)  # copy first: safe while Foundry is running

    latest = {}  # raw key -> parsed doc, or None for a tombstone; last write wins
    undecodable = 0
    for path in sorted(glob.glob(os.path.join(copy, "*.log"))):
        for key, val, deleted in logical_records(path):
            if deleted:
                latest[key] = None
                continue
            try:
                latest[key] = json.loads(val.decode("utf-8"))
            except (json.JSONDecodeError, UnicodeDecodeError):
                undecodable += 1
                continue
    if undecodable:
        print("read-journals: %d record(s) could not be decoded and are not in the dump"
              % undecodable, file=sys.stderr)

    entries, pages = {}, {}
    for key, obj in latest.items():
        if obj is None:
            continue
        if key.startswith(b"!journal.pages!"):
            pages[obj["_id"]] = obj
        elif key.startswith(b"!journal!") and "pages" in obj:
            entries[obj["_id"]] = obj

    os.makedirs(args.out, exist_ok=True)
    for jid, entry in sorted(entries.items(), key=lambda kv: kv[1]["name"]):
        order = sorted((pages[p] for p in entry["pages"] if p in pages),
                       key=lambda p: p.get("sort", 0))
        parts = ["# %s\n(id %s, %d pages)" % (entry["name"], jid, len(order))]
        total = 0
        for p in order:
            txt = to_text(p.get("text", {}).get("content", ""))
            total += len(txt)
            parts.append("\n## %s\n%s" % (p.get("name"), txt))
        slug = re.sub(r"[^a-z0-9]+", "-", entry["name"].lower())[:44].strip("-")
        with open(os.path.join(args.out, slug + ".txt"), "w") as fh:
            fh.write("\n".join(parts))
        print("%-56s pages=%2d text_chars=%6d -> %s.txt" % (entry["name"], len(order), total, slug))

    shutil.rmtree(tmp, ignore_errors=True)
    print("\n%d journals -> %s" % (len(entries), args.out))


if __name__ == "__main__":
    main()
