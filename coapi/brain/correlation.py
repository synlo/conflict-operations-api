"""Conservative cross-client timelines; separate unanchored clocks and mirrored reads."""
from .contracts import advisory, bounded_list, finite, identifier, object_keys, require, text


def correlate(events):
    bounded_list(events, 512)
    unique = {}; mirrors = []; edges = []
    for event in events:
        object_keys(event, ("id", "session", "clock", "earliest", "latest", "observationId", "entity", "source"))
        for k in ("id", "session", "clock", "observationId"): identifier(event[k])
        text(event["source"], 256)
        require(event["entity"] is None or isinstance(event["entity"], str), "ENTITY_INVALID")
        finite(event["earliest"]); finite(event["latest"])
        require(event["earliest"] <= event["latest"], "CLOCK_INTERVAL_INVALID")
        require(event["id"] not in unique, "EVENT_ID_DUPLICATE")
        for old in unique.values():
            if old["session"] != event["session"]: continue
            if old["observationId"] == event["observationId"]:
                require(all(old[k] == event[k] for k in ("clock", "earliest", "latest", "entity")), "MIRROR_IDENTITY_DRIFT")
                mirrors.append([old["id"], event["id"]]); continue
            if old["entity"] and old["entity"] == event["entity"]:
                edges.append(dict(kind="same_entity", source=old["id"], target=event["id"]))
            if old["clock"] == event["clock"]:
                if old["latest"] < event["earliest"]:
                    edges.append(dict(kind="precedes", source=old["id"], target=event["id"]))
                elif event["latest"] < old["earliest"]:
                    edges.append(dict(kind="precedes", source=event["id"], target=old["id"]))
        unique[event["id"]] = event
    return advisory("coapi.brain-timeline/v1", events=events, mirrors=mirrors, edges=edges,
                    causationProved=False, independentObservations=len({(e["session"], e["observationId"]) for e in events}))
