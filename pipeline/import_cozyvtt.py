#!/usr/bin/env python3
"""
pipeline/import_cozyvtt.py — Import extracted adventure data into CozyVTT via MCP.

Uses the hermes CLI with the bugbear-rodeo profile to execute MCP tool calls.
This is fully automated — no manual CozyVTT UI steps needed.
"""

import json
import sys
import os
import asyncio
import subprocess
from pathlib import Path
from datetime import datetime


def run_hermes_tool(profile: str, tool: str, args: dict) -> dict:
    """Execute a CozyVTT MCP tool via hermes CLI."""
    # Build the tool call as JSON
    tool_call = {
        "tool": tool,
        "arguments": args
    }
    
    # Use hermes to execute the tool
    # This requires the hermes gateway to be running with the profile
    cmd = [
        "hermes", "-p", profile, "mcp", "call",
        "--tool", tool,
        "--args", json.dumps(args)
    ]
    
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        if result.returncode != 0:
            return {"error": result.stderr.strip() or f"Exit code {result.returncode}"}
        return json.loads(result.stdout)
    except subprocess.TimeoutExpired:
        return {"error": "Tool call timed out"}
    except json.JSONDecodeError:
        return {"error": f"Invalid JSON response: {result.stdout[:200]}"}


async def import_via_hermes(profile: str, entities: dict) -> dict:
    """Import all entities by calling hermes MCP tools."""
    all_results = {}
    
    # Import maps first (needed for tokens)
    if entities.get("maps"):
        print("\nImporting maps...")
        results = {"created": [], "failed": []}
        for mp in entities["maps"]:
            name = mp.get("name", "Map")
            image_url = mp.get("imageUrl", "")
            width = mp.get("width", 40)
            height = mp.get("height", 30)
            grid_size = mp.get("gridSize", 50)
            
            if not image_url:
                results["failed"].append({"name": name, "error": "No imageUrl"})
                continue
            
            res = run_hermes_tool(profile, "map_create", {
                "name": name,
                "image_url": image_url,
                "width": width,
                "height": height,
                "grid_size": grid_size
            })
            if "error" in res:
                results["failed"].append({"name": name, "error": res["error"]})
            else:
                results["created"].append({"name": name, "id": res.get("map", {}).get("id")})
                print(f"  ✓ Map: {name}")
        all_results["maps"] = results
    
    # Import characters
    if entities.get("characters"):
        print("\nImporting characters...")
        results = {"created": [], "failed": []}
        for char in entities["characters"]:
            name = char.get("name", "Unnamed")
            data = char.get("data", {})
            token_image_url = char.get("tokenImageUrl", "")
            
            res = run_hermes_tool(profile, "character_create", {
                "name": name,
                "data": data if data else None,
                "token_image_url": token_image_url
            })
            if "error" in res:
                results["failed"].append({"name": name, "error": res["error"]})
            else:
                char_data = res.get("character", {})
                results["created"].append({"name": name, "id": char_data.get("id")})
                print(f"  ✓ Character: {name}")
        all_results["characters"] = results
    
    # Import creatures
    if entities.get("creatures"):
        print("\nImporting creatures...")
        results = {"created": [], "failed": []}
        for creature in entities["creatures"]:
            name = creature.get("name", "Creature")
            image_url = creature.get("imageUrl", "")
            token_image_url = creature.get("tokenImageUrl", image_url)
            data = creature.get("data", {})
            
            # Note: CozyVTT creature creation API varies; try document approach
            # For now, create as a document with creature data
            res = run_hermes_tool(profile, "document_create", {
                "name": f"Creature: {name}",
                "format": "md",
                "content": f"# {name}\n\n**Image:** {image_url}\n\n**Data:**\n```json\n{json.dumps(data, indent=2)}\n```",
                "scope": "CAMPAIGN",
                "description": f"Creature template: {name}"
            })
            if "error" in res:
                results["failed"].append({"name": name, "error": res["error"]})
            else:
                results["created"].append({"name": name, "id": res.get("asset", {}).get("id")})
                print(f"  ✓ Creature: {name}")
        all_results["creatures"] = results
    
    # Import documents (handouts, dossiers, chapters)
    if entities.get("documents"):
        print("\nImporting documents...")
        results = {"created": [], "failed": []}
        for doc in entities["documents"]:
            name = doc.get("name", "Document")
            format_ = doc.get("format", "md")
            content = doc.get("content", "")
            scope = doc.get("scope", "CAMPAIGN")
            description = doc.get("description", "")
            
            res = run_hermes_tool(profile, "document_create", {
                "name": name,
                "format": format_,
                "content": content,
                "scope": scope,
                "description": description
            })
            if "error" in res:
                results["failed"].append({"name": name, "error": res["error"]})
            else:
                asset_id = res.get("asset", {}).get("id")
                results["created"].append({"name": name, "id": asset_id})
                print(f"  ✓ Document: {name}")
                
                # Share into campaign if CAMPAIGN scope
                if scope == "CAMPAIGN" and asset_id:
                    share_res = run_hermes_tool(profile, "document_share", {
                        "document_id": asset_id
                    })
                    if "error" in share_res:
                        print(f"    ⚠ Share failed: {share_res['error']}")
        all_results["documents"] = results
    
    return all_results


async def main(adventure_name: str, profile: str, extract_dir: Path):
    print(f"=== Importing {adventure_name} into CozyVTT ===")
    print(f"Profile: {profile}")
    print(f"Extract dir: {extract_dir}")
    print()
    
    # Load extracted data
    entities = {}
    for name in ("characters", "documents", "creatures", "maps"):
        f = extract_dir / f"{name}.json"
        if f.exists():
            entities[name] = json.loads(f.read_text())
        else:
            entities[name] = []
        print(f"  loaded {len(entities[name])} {name}")
    
    if not any(entities.values()):
        print("No entities to import.")
        return
    
    # Check hermes is available
    if not shutil.which("hermes"):
        print("ERROR: hermes command not found")
        sys.exit(1)
    
    # Import via hermes MCP
    all_results = await import_via_hermes(profile, entities)
    
    # Summary
    print("\n=== Import Summary ===")
    total_created = sum(len(r.get("created", [])) for r in all_results.values())
    total_failed = sum(len(r.get("failed", [])) for r in all_results.values())
    print(f"Created: {total_created}")
    print(f"Failed: {total_failed}")
    
    for category, result in all_results.items():
        if result.get("failed"):
            print(f"\n{category} failures:")
            for f in result["failed"]:
                print(f"  - {f['name']}: {f['error']}")
    
    # Write import log
    log = {
        "adventure": adventure_name,
        "profile": profile,
        "imported_at": datetime.now().isoformat(),
        "results": all_results,
        "totals": {"created": total_created, "failed": total_failed}
    }
    log_path = extract_dir / "import_log.json"
    with open(log_path, "w") as f:
        json.dump(log, f, indent=2)
    print(f"\nImport log: {log_path}")


if __name__ == "__main__":
    import shutil
    if len(sys.argv) < 4:
        print("Usage: python -m pipeline.import_cozyvtt <adventure-name> <profile> <extract-dir>", file=sys.stderr)
        sys.exit(1)
    
    adventure_name = sys.argv[1]
    profile = sys.argv[2]
    extract_dir = Path(sys.argv[3])
    
    asyncio.run(main(adventure_name, profile, extract_dir))