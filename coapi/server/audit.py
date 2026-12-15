"""Offline preflight. Only counts and field positions leave the parser."""
import re


def review(config):
    if not isinstance(config, dict) or not isinstance(config.get("game"), dict):
        return {"findings": ["Missing game object"]}
    game = config["game"]
    findings, seen = [], set()
    if not isinstance(game.get("scenarioId"), str) or not game["scenarioId"].strip():
        findings.append("Missing scenarioId")
    mods = game.get("mods", [])
    if not isinstance(mods, list):
        return {"findings": findings + ["Invalid mods array"]}
    for i, row in enumerate(mods):
        key = row.get("modId") if isinstance(row, dict) else None
        if not isinstance(key, str) or not re.fullmatch("[a-fA-F0-9]{16}", key):
            findings.append(f"Invalid mod ID at position {i + 1}")
        elif key.upper() in seen:
            findings.append(f"Repeated mod at position {i + 1}")
        else:
            seen.add(key.upper())
    return {"entries": len(mods), "distinct": len(seen), "findings": findings}
