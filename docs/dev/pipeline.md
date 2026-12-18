# Pipeline (PDF → Foundry)

Experimental. Converts PDF adventure modules into Foundry-importable JSON.

---

## Overview

```
PDF Adventure → MarkItDown → LLM Extraction → Foundry JSON → Import
```

### When to Use

- Adventure has no Foundry module
- You own the PDF and want to run it
- Homebrew adventures written in PDF

### When NOT to Use

- Official Foundry module exists (use it — better data, tested)
- Adventure is mostly maps/images (PDF text extraction loses layout)

---

## Pipeline Steps

### 1. MarkItDown Extraction

```bash
# Requires: pip install 'markitdown[pdf]'
markitdown adventure.pdf -o adventure.md
```

Or via Python:
```python
from markitdown import MarkItDown
md = MarkItDown()
result = md.convert("adventure.pdf")
print(result.text_content)
```

### 2. LLM Structured Extraction

Feed the markdown to an LLM with a strict schema prompt:

```python
# Prompt asks for:
# - Adventure metadata (title, system, recommended level)
# - Scenes (location, description, NPCs, events, clues)
# - NPCs (stats, motivations, voice)
# - Items (stats, descriptions)
# - Maps (references to image files)
# - Handouts (text content)
```

Output: Structured JSON matching Foundry's import schema.

### 3. Foundry JSON Generation

Transform extracted data into Foundry's compendium format:

```json
{
  "name": "Adventure Name",
  "type": "JournalEntry",
  "pages": [
    { "name": "Scene 1: The Hook", "type": "text", "content": "..." },
    { "name": "NPC: Sheriff Potter", "type": "text", "content": "..." }
  ],
  "folder": "Adventure Name",
  "flags": { "core": { "sourceId": "..." } }
}
```

Actors, Items, Scenes become separate documents.

### 4. Import to Foundry

1. Foundry → Setup → Compendium Packs → "Import Data"
2. Select the generated JSON files
3. Verify actors, items, journals, scenes imported correctly

---

## Current Status

| Step | Status |
|------|--------|
| MarkItDown extraction | ✅ Working |
| LLM extraction | ⚠️ Experimental (needs tuned prompts) |
| Foundry JSON generation | ⚠️ Partial (actors/journals work, maps need work) |
| Full adventure import | ❌ Not yet reliable |

---

## Tools

```bash
# Install MarkItDown
pip install 'markitdown[pdf]'

# Quick PDF → Markdown
markitdown input.pdf -o output.md

# With LLM (requires API key)
python pipeline/ingest.py adventure.pdf --output pipeline/output/adventure/
```

---

## Files

| File | Purpose |
|------|---------|
| `pipeline/ingest.py` | Main entry: PDF → MarkItDown → LLM → structured JSON |
| `pipeline/import_foundry/` | Foundry JSON generation |
| `pipeline/import_foundry/plan.py` | Generates import plan (what to create) |
| `pipeline/import_foundry/plan.py` | Executes import via MCP bridge |

---

## Prompt Engineering

The LLM extraction uses a carefully crafted prompt (in `ingest.py`) that:

1. Defines the output schema (JSON Schema)
2. Provides Delta Green / system-specific guidance
3. Asks for scene breakdown with NPCs, clues, events
4. Requests NPC stats in system format
5. Asks for map references (not map generation)

---

## Limitations

| Limitation | Impact |
|------------|--------|
| Maps not extracted | Manual map setup needed |
| Complex tables lost | Handout tables need manual cleanup |
| Image extraction | Only text; images need manual handling |
| System-specific stats | LLM may hallucinate wrong stat blocks |
| Cross-references | Links between scenes/NPCs may break |

---

## Future Work

- [ ] Better map handling (extract images, place tokens)
- [ ] System-specific stat validation
- [ ] Cross-reference resolution (NPC → scene, clue → location)
- [ ] Batch processing for multi-chapter adventures
- [ ] Visual review UI before import

---

## Alternative: Manual Prep

For now, the reliable path for published adventures:

1. Buy the Foundry module
2. Install in Foundry
3. Run `./scripts/new-campaign.sh my-campaign`
4. `hermes -p ttrpg` → play

The pipeline is for adventures that *don't* have a module yet.