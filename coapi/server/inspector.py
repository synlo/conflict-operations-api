"""Review an offline manifest without printing source paths or player data."""
from graphlib import CycleError, TopologicalSorter
import re

GUID = re.compile(r"[a-fA-F0-9]{16}")


def guid(value):
    if not isinstance(value, str) or not GUID.fullmatch(value):
        raise ValueError("Expected a 16-digit hexadecimal ID")
    return value.upper()


def entries(rows):
    if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
        raise ValueError("Expected an array of objects")
    return rows


def inspect(manifest):
    """Dependencies are an explicit sidecar. Extra fields never enter the report."""
    if not isinstance(manifest, dict):
        raise ValueError("Expected a provider manifest")
    providers = entries(manifest.get("providers"))
    catalog = entries(manifest.get("catalog", []))
    graph, findings, known, size = {}, [], {}, 0
    for index, row in enumerate(providers, 1):
        key = guid(row.get("id"))
        if key in graph:
            findings.append(dict(kind="duplicate-provider", row=index))
            continue
        dependencies = row.get("requires", [])
        if not isinstance(dependencies, list):
            raise ValueError("Expected a list of dependency IDs")
        graph[key] = {guid(x) for x in dependencies}
        n = row.get("bytes")
        if n is not None:
            if type(n) is not int or n < 0:
                raise ValueError("Invalid provider size")
            size += n
            known[key] = n
    for key, deps in graph.items():
        if deps - graph.keys():
            findings.append(dict(kind="missing-dependency", provider=key,
                                 count=len(deps - graph.keys())))
    order = ()
    try:
        sequence = tuple(TopologicalSorter({k: sorted(v) for k, v in graph.items()}).static_order())
        if not findings:
            order = sequence
    except CycleError as exc:
        findings.append(dict(kind="dependency-cycle", chain=exc.args[1]))
    registered, paths = set(), {}
    for i, row in enumerate(catalog, 1):
        provider, item = guid(row.get("provider")), guid(row.get("resource"))
        path = row.get("path")
        if not isinstance(path, str) or not path.strip():
            raise ValueError("Missing catalog path")
        category = row.get("category", "")
        if not isinstance(category, str):
            raise ValueError("Expected a category")
        ref = (category.strip().casefold(), item)
        if provider not in graph:
            findings.append(dict(kind="unmounted-provider", row=i))
        if ref in registered:
            findings.append(dict(kind="duplicate-catalog-entry", row=i))
        registered.add(ref)
        normalized = path.strip().replace("\\", "/").casefold()
        if paths.setdefault(item, normalized) != normalized:
            findings.append(dict(kind="guid-path-conflict", row=i))
    if not graph:
        findings.append(dict(kind="empty-roster"))
    return dict(providerCount=len(graph), catalogCount=len(catalog), declaredBytes=size,
                sizeComplete=bool(graph) and len(known) == len(graph), loadOrder=list(order),
                findings=findings, ok=not findings)


def compare(before, after):
    """Compare two ordered provider snapshots. No raw config or provider labels are returned."""
    def index(value):
        if not inspect(value)["ok"]:
            raise ValueError("Resolve manifest findings before comparing")
        return {guid(p["id"]): (p.get("version"), sorted(guid(x) for x in p.get("requires", [])),
                                 p.get("bytes")) for p in value["providers"]}
    a, b = index(before), index(after)
    common = a.keys() & b.keys()
    return dict(added=sorted(b.keys()-a.keys()), removed=sorted(a.keys()-b.keys()),
                changed=sorted(k for k in common if a[k] != b[k]),
                reordered=[k for k in a if k in common] != [k for k in b if k in common])
