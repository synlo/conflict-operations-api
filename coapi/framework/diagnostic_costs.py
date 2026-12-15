"""Bounded diagnostic choice and elapsed-time accounting; no execution rights."""
import math
import statistics
import json
from datetime import datetime


def receipt_costs(root, references):
    from ..workbench.measurement_contracts import bound
    rows=[];sources=[]
    if not isinstance(references,list) or len(references)>128:raise ValueError('PIPELINE_REFERENCE_BOUND')
    for item in references:
        reference=item['receipt'];path=bound(root,reference,limit=32*1024**2)
        doc=json.loads(path.read_text(encoding='utf-8-sig'))
        containers=[(key,doc[key]) for key in ('native','process') if isinstance(doc.get(key),dict)]
        selected=item.get('timingSource')
        if selected is not None and selected not in ('native','process'):
            raise ValueError('PIPELINE_TIMING_SOURCE')
        if selected is None and len(containers)>1:
            raise ValueError('PIPELINE_AMBIGUOUS_TIMING_SOURCE')
        native=doc.get(selected,{}) if selected else (containers[0][1] if containers else {})
        if not isinstance(native,dict):raise ValueError('PIPELINE_TIMING_SOURCE')
        row=dict(operation=reference['sha256'],phase=item['phase'],clock=item.get('clock'))
        if number(native.get('elapsedSeconds')) and native['elapsedSeconds']>=0:
            row['elapsedSeconds']=native['elapsedSeconds']
        for source,target in (('startedAtUtc','started'),('finishedAtUtc','ended')):
            try:
                stamp=datetime.fromisoformat(native[source].replace('Z','+00:00'))
                if stamp.tzinfo is not None:row[target]=stamp.timestamp()
            except (ValueError,KeyError,TypeError):pass
        rows.append(row);sources.append(reference)
    return dict(pipeline(rows),sources=sources,clockSemantics='RECEIPT_WALL_CLOCK_NOT_MONOTONIC')

VENUES=('SEALED_EVIDENCE','OFFLINE','TINY','MEDIUM','FULL')
PHASES=('preparation','compilation','packing','publication','download','staging','engine','analysis')


class PhaseMetrics:
    """In-process monotonic measurements; unknown work stays explicitly unattributed."""
    def __init__(self):
        import time
        self.started = time.perf_counter()
        self.spans = []

    def measure(self, name):
        from contextlib import contextmanager
        import time
        @contextmanager
        def span():
            start = time.perf_counter()
            try:
                yield
            finally:
                self.spans.append((name, start, time.perf_counter()))
        return span()

    def report(self):
        import time
        elapsed = time.perf_counter() - self.started
        covered = union_seconds([(a, b) for _, a, b in self.spans])
        names = sorted({name for name, _, _ in self.spans})
        return dict(clock='monotonic_in_process', elapsedSeconds=elapsed,
                    phases={n:sum(b-a for name,a,b in self.spans if name==n) for n in names},
                    unattributedSeconds=max(0, elapsed-covered),
                    phaseDurationsMayOverlap=True)


class PhaseHashes:
    """Hash once per immutable phase; detect drift and rehash at its boundary.

    Never persists metadata as content proof. Call finish() before trusting a
    phase result; the final full read also detects equal-size/mtime replacement.
    """
    def __init__(self, metrics=None):
        self.metrics = metrics or PhaseMetrics()
        self.entries = {}
        self.bytes_read = 0
        self.cache_hits = 0

    @staticmethod
    def identity(path):
        s = path.stat()
        return (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns)

    def _read(self, path):
        import hashlib
        before = self.identity(path)
        with self.metrics.measure('hashing'), path.open('rb') as stream:
            value = hashlib.file_digest(stream, 'sha256').hexdigest()
        self.bytes_read += before[2]
        if self.identity(path) != before:
            raise ValueError('PHASE_INPUT_CHANGED_DURING_HASH')
        return before, value

    def digest(self, path):
        from pathlib import Path
        # Preserve the lookup path: stat/read follow its current target, so a
        # retargeted link changes file identity. Re-resolving every cached hit
        # was more expensive than hashing these small files on Windows.
        path = Path(path).absolute()
        prior = self.entries.get(path)
        if prior:
            if self.identity(path) != prior[0]:
                raise ValueError('PHASE_INPUT_CHANGED')
            self.cache_hits += 1
            return prior[1]
        self.entries[path] = self._read(path)
        return self.entries[path][1]

    def finish(self):
        for path, prior in self.entries.items():
            if self._read(path) != prior:
                raise ValueError('PHASE_INPUT_CHANGED_AT_BOUNDARY')
        return dict(filesHashed=len(self.entries), bytesHashed=self.bytes_read,
                    cacheHits=self.cache_hits, boundaryRehashed=True,
                    timing=self.metrics.report())


def number(v):return type(v) in (int,float) and math.isfinite(v)


def union_seconds(intervals):
    total=0;end=None
    for a,b in sorted(intervals):
        total+=b-a if end is None else max(0,b-max(a,end))
        end=b if end is None else max(end,b)
    return total


def critical_path(rows):
    """Observed declared dependency chain, never inferred from timestamps alone."""
    if not isinstance(rows,list) or not 1<=len(rows)<=512:raise ValueError('PIPELINE_BOUND')
    nodes={};clocks=set()
    for row in rows:
        key=row.get('operation');deps=row.get('dependsOn')
        if (not isinstance(key,str) or not key or key in nodes or not isinstance(deps,list)
                or len(deps)>512 or any(not isinstance(x,str) for x in deps) or len(set(deps))!=len(deps)
                or not number(row.get('started')) or not number(row.get('ended'))
                or row['ended']<row['started'] or not isinstance(row.get('clock'),str) or not row['clock']):
            raise ValueError('PIPELINE_DEPENDENCY_INPUT')
        nodes[key]=row;clocks.add(row['clock'])
    if len(clocks)!=1:raise ValueError('PIPELINE_UNANCHORED_DEPENDENCIES')
    if any(dep not in nodes for row in rows for dep in row['dependsOn']):
        raise ValueError('PIPELINE_MISSING_DEPENDENCY')
    remaining=set(nodes);done={}
    while remaining:
        ready=sorted(k for k in remaining if all(d in done for d in nodes[k]['dependsOn']))
        if not ready:raise ValueError('PIPELINE_DEPENDENCY_CYCLE')
        for key in ready:
            row=nodes[key];deps=row['dependsOn'];wait=0;chain=[];cost=0
            if deps:
                finished=max(nodes[d]['ended'] for d in deps)
                if row['started']<finished:raise ValueError('PIPELINE_PREREQUISITE_OVERLAP')
                wait=row['started']-finished
                parent=max(deps,key=lambda d:(done[d]['seconds'],d))
                chain=done[parent]['operations'];cost=done[parent]['seconds']
            done[key]=dict(seconds=cost+wait+row['ended']-row['started'],
                           operations=chain+[key],prerequisiteWaitSeconds=wait)
            remaining.remove(key)
    end=max(done,key=lambda k:(done[k]['seconds'],k))
    return dict(schema='coapi.declared-critical-path/v1',**done[end],
                waits={k:v['prerequisiteWaitSeconds'] for k,v in done.items()},
                scope='Declared dependencies only; omitted work is not proved absent',grantsAuthority=False)


def pipeline(rows):
    if not isinstance(rows,list) or len(rows)>512:raise ValueError('PIPELINE_BOUND')
    seen={};by_phase={p:[] for p in PHASES};unknown=[];clocks={};unanchored=[]
    for row in rows:
        if row.get('phase') not in PHASES or not row.get('operation'):
            raise ValueError('PIPELINE_IDENTITY')
        key=row['operation']
        if key in seen:
            if seen[key]!=row:raise ValueError('PIPELINE_CONFLICTING_OPERATION')
            continue
        seen[key]=row
        a,b=row.get('started'),row.get('ended');clock=row.get('clock')
        if not number(a) or not number(b) or b<a or not isinstance(clock,str) or not clock:
            duration=row.get('elapsedSeconds')
            if number(duration) and duration>=0:
                by_phase[row['phase']].append(duration);unanchored.append(key)
            else:unknown.append(key)
            continue
        by_phase[row['phase']].append(b-a)
        clocks.setdefault(clock,[]).append((a,b))
    windows={k:dict(busySeconds=union_seconds(v),spanSeconds=max(b for a,b in v)-min(a for a,b in v))
             for k,v in clocks.items()}
    return dict(schema='coapi.pipeline-cost/v1',phases={k:dict(count=len(v),elapsedSumSeconds=sum(v))
               for k,v in by_phase.items()},clockWindows=windows,unknownOperations=unknown,
               unanchoredOperations=unanchored,
               wallSpanSeconds=next(iter(windows.values()))['spanSeconds'] if len(windows)==1 and not unanchored and not unknown else None,
               duplicateRows=len(rows)-len(seen),criticalPathProved=False,
               note='Clock-window span includes waits; summed phase durations may overlap.',grantsAuthority=False)


def choose(actions, hypotheses, failures=(), *, root=None):
    """Deterministic advice. Callers supply reviewed predictions, never commands."""
    if (not isinstance(actions,list) or len(actions)>32 or not isinstance(hypotheses,list)
            or not 2<=len(hypotheses)<=16 or len(set(hypotheses))!=len(hypotheses)):
        raise ValueError('DIAGNOSTIC_BOUND')
    ranked=[];excluded=[];seen=set()
    version2=any('experiment' in action for action in actions)
    for action in actions:
        key=action.get('id');venue=action.get('venue');predictions=action.get('predictions',{})
        if not isinstance(key,str) or not key or key in seen or venue not in VENUES:
            raise ValueError('DIAGNOSTIC_ACTION')
        seen.add(key)
        if version2:
            from .experiment_contract import admission, distinguished_pairs, semantic_identity
            reason=admission(action,hypotheses,failures,root=root)
            if reason:
                excluded.append(dict(id=key,reason=reason));continue
        if action.get('prerequisitesProved') is not True:
            excluded.append(dict(id=key,reason='PREREQUISITE_UNPROVED'));continue
        if not isinstance(action.get('inputIdentity'),str) or not action['inputIdentity']:
            excluded.append(dict(id=key,reason='INPUT_IDENTITY_REQUIRED'));continue
        if not version2 and any(f.get('id')==key and f.get('inputIdentity')==action['inputIdentity'] for f in failures):
            excluded.append(dict(id=key,reason='UNCHANGED_FAILED_ACTION'));continue
        if (set(predictions)!=set(hypotheses) or any(not isinstance(x,str) or not x for x in predictions.values())
                or len(set(predictions.values()))<2):
            excluded.append(dict(id=key,reason='NO_DISTINGUISHING_PREDICTION'));continue
        costs=action.get('matchedElapsedSeconds',[])
        if not isinstance(costs,list) or len(costs)>16 or any(not number(v) or v<0 for v in costs):
            raise ValueError('DIAGNOSTIC_COST')
        ranked.append(dict(id=key,venue=venue,inputIdentity=action['inputIdentity'],predictions=predictions,
                           elapsedMedianSeconds=statistics.median(costs) if costs else None,
                           costSamples=len(costs),distinguishedOutcomes=len(set(predictions.values()))))
        if version2:
            ranked[-1].update(distinguishedPairs=distinguished_pairs(predictions),
                semanticIdentity=semantic_identity(action),
                nativeLaunches=action['experiment']['budget']['nativeLaunches'],
                scratchBytes=action['experiment']['budget']['scratchBytes'])
    ranked.sort(key=lambda r:(VENUES.index(r['venue']),-r['distinguishedOutcomes'],
                              r['elapsedMedianSeconds'] is None,r['elapsedMedianSeconds'] or 0,r['id']))
    if version2:
        ranked.sort(key=lambda r:(-r['distinguishedPairs'],r['nativeLaunches'],
            r['elapsedMedianSeconds'] is None,r['elapsedMedianSeconds'] or 0,r['scratchBytes'],r['id']))
    return dict(schema='coapi.diagnostic-choice/v2' if version2 else 'coapi.diagnostic-choice/v1',ranked=ranked,excluded=excluded,
                nextAction=ranked[0]['id'] if ranked else None,grantsAuthority=False,
                selectionPolicy='Distinguished pairs, launch budget, measured cost, scratch' if version2 else
                    'Lowest valid venue, distinguishing outcomes, matched measured cost')


def main():
    import argparse
    from pathlib import Path
    parser=argparse.ArgumentParser(description='Offline diagnostic choice or receipt timing report. No execution authority.')
    parser.add_argument('mode',choices=('choose','pipeline','critical-path'))
    parser.add_argument('--root',type=Path,required=True)
    parser.add_argument('--request',type=Path,required=True)
    args=parser.parse_args()
    if args.request.stat().st_size>65536:raise ValueError('DIAGNOSTIC_REQUEST_BOUND')
    request=json.loads(args.request.read_text(encoding='utf-8-sig'))
    result=(choose(request['actions'],request['hypotheses'],request.get('failures',[])) if args.mode=='choose'
            else critical_path(request['operations']) if args.mode=='critical-path'
            else receipt_costs(args.root,request['receipts']))
    print(json.dumps(result,indent=2))


if __name__=='__main__':main()
