#!/usr/bin/env python3
"""
pipeline/ingest_cozyvtt.py — PDF adventure ingestion for CozyVTT.

Takes a PDF adventure module, converts to markdown via MarkItDown,
then uses an LLM to extract structured CozyVTT data (characters, maps, documents, creatures).

Output: CozyVTT-compatible JSON per entity type.
"""

import os
import json
import sys
import shutil
import subprocess
from pathlib import Path
from datetime import datetime

# ── Config ────────────────────────────────────────────────────────────
OUTPUT_BASE = Path(__file__).resolve().parent / "output"
EXTRACTION_PROVIDER = "openrouter"
EXTRACTION_MODEL = "deepseek/deepseek-v4.1-flash"
MAX_CHARS = 80000  # ~26K tokens, safe for extraction model

# ── Stage 1: MarkItDown ──────────────────────────────────────────────

def markitdown_convert(pdf_path: str) -> str:
    """Convert a document to markdown with the MarkItDown CLI."""
    exe = shutil.which("markitdown") or os.path.expanduser("~/.local/bin/markitdown")
    if not os.path.exists(exe):
        raise RuntimeError("markitdown not found; install: uv tool install 'markitdown[pdf]'")
    proc = subprocess.run([exe, pdf_path], capture_output=True, text=True, timeout=600)
    if proc.returncode != 0:
        raise RuntimeError("markitdown failed: " + (proc.stderr or "").strip()[:500])
    return proc.stdout


# ── Stage 2: LLM Extraction ──────────────────────────────────────────

COZYVTT_EXTRACT_PROMPT = """You are an expert TTRPG adventure parser. Extract structured data for CozyVTT import.

Output JSON with these entity types:

1. **characters** — Every named NPC, monster, or significant creature. Include:
   - name, type (npc/monster), gameSystem (e.g., "DELTA_GREEN")
   - data: { attributes: {str,con,dex,int,pow,cha}, hp, wp, san, skills, bonds, motivations, disorders, gear, weapons, notes }
   - tokenImageUrl (optional), folder (chapter/area)

2. **documents** — Adventure text, handouts, NPC dossiers, maps. Include:
   - name, format ("md" or "txt"), content (markdown/text)
   - scope: "CAMPAIGN" (for all adventure content)
   - description, tags (e.g., ["dossier", "handout", "chapter", "map"])

3. **creatures** — Monster/alien templates for the creature library. Include:
   - name, imageUrl, tokenImageUrl
   - data: { attributes, hp, skills, attacks[], armor, traits[] }
   - source: "custom" (all CozyVTT campaigns use custom)

4. **maps** — Map definitions. Include:
   - name, imageUrl (asset://...), width, height, gridSize
   - notes (description of the location)

5. **metadata** — Adventure metadata:
   - adventure_name, system (e.g., "DELTA_GREEN"), extracted_at, source_file

Rules:
- Do NOT invent content. If text lacks statblocks, leave stats as empty objects.
- Extract statblocks PRESERVING original numbers. Do not normalize.
- For documents, preserve original prose. Do not rewrite or summarize.
- If a section has a map, note "has_map: true" in the document.
- Delta Green uses percentile skills (1-100), attributes 1-100.
- Be thorough. Every named entity should appear.
"""

def llm_extract(markdown_text: str, adventure_name: str, game_system: str) -> dict:
    from openai import OpenAI
    
    api_key = os.environ.get("OPENROUTER_API_KEY") or os.environ.get("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("No API key — set OPENROUTER_API_KEY or OPENAI_API_KEY")
    
    base_url = "https://openrouter.ai/api/v1" if os.environ.get("OPENROUTER_API_KEY") else "https://api.openai.com/v1"
    client = OpenAI(api_key=api_key, base_url=base_url)
    
    # Chunk if needed
    if len(markdown_text) > MAX_CHARS:
        markdown_text = markdown_text[:MAX_CHARS] + f"\n\n[... {len(markdown_text) - MAX_CHARS} chars truncated]"
    
    resp = client.chat.completions.create(
        model=EXTRACTION_MODEL,
        messages=[
            {"role": "system", "content": COZYVTT_EXTRACT_PROMPT},
            {"role": "user", "content": f"Game system: {game_system}\n\nExtract adventure data from:\n\n{markdown_text}"},
        ],
        response_format={"type": "json_object"},
        temperature=0.1,
    )
    
    content = resp.choices[0].message.content
    if content is None:
        raise RuntimeError("LLM returned empty content")
    data = json.loads(content)
    data["_source_file"] = adventure_name
    data["_game_system"] = game_system
    return data


# ── Stage 3: Write Output Files ──────────────────────────────────────

def write_output(data: dict, output_dir: Path):
    output_dir.mkdir(parents=True, exist_ok=True)
    
    collections = {
        "characters": data.get("characters", []),
        "documents": data.get("documents", []),
        "creatures": data.get("creatures", []),
        "maps": data.get("maps", []),
    }
    
    for name, entries in collections.items():
        if entries:
            path = output_dir / f"{name}.json"
            with open(path, "w") as f:
                json.dump(entries, f, indent=2)
            print(f"  wrote {len(entries)} {name} → {path}")
    
    meta = {
        "adventure_name": data.get("adventure_name", "unknown"),
        "system": data.get("system", data.get("_game_system", "generic")),
        "extracted_at": datetime.now().isoformat(),
        "source_file": data.get("_source_file", ""),
        "counts": {k: len(collections[k]) for k in collections},
    }
    meta_path = output_dir / "metadata.json"
    with open(meta_path, "w") as f:
        json.dump(meta, f, indent=2)
    print(f"  wrote metadata → {meta_path}")


# ── CLI Entry Point ──────────────────────────────────────────────────

def main():
    if len(sys.argv) < 4:
        print("Usage: python -m pipeline.ingest_cozyvtt raw.md adventure-name game-system output-dir", file=sys.stderr)
        sys.exit(1)
    
    raw_md_path = sys.argv[1]
    adventure_name = sys.argv[2]
    game_system = sys.argv[3]
    output_dir = Path(sys.argv[4])
    
    if not os.path.exists(raw_md_path):
        print(f"File not found: {raw_md_path}", file=sys.stderr)
        sys.exit(1)
    
    print(f"Ingesting: {raw_md_path}")
    print(f"Adventure: {adventure_name}")
    print(f"System: {game_system}")
    print(f"Output: {output_dir}")
    print()
    
    with open(raw_md_path) as f:
        markdown_text = f.read()
    print(f"[1/2] Loaded {len(markdown_text):,} chars of markdown")
    
    print(f"[2/2] Extracting structured data via {EXTRACTION_MODEL}...")
    data = llm_extract(markdown_text, adventure_name, game_system)
    print(f"  found: {len(data.get('characters', []))} characters, "
          f"{len(data.get('documents', []))} documents, "
          f"{len(data.get('creatures', []))} creatures, "
          f"{len(data.get('maps', []))} maps")
    
    write_output(data, output_dir)
    print(f"\nDone. Import with: python -m pipeline.import_cozyvtt {adventure_name} <profile> {output_dir}")


if __name__ == "__main__":
    main()