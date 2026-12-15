"""Finite campaigns expanded into the existing qualification queue, no scheduler."""
import math
import statistics

ORDER=('baseline','candidate','candidate','baseline')
COMPARABLE=('engine','providers','fixture','configuration','workload','seed','warmup')


def validate(config):
    spec=config.get('campaign')
    if spec is None:return
    if (spec.get('schema')!='coapi.worker-campaign/v1' or spec.get('order')!=list(ORDER)
            or spec.get('cooldownSeconds')!=30 or len(spec.get('phases',[]))!=4):
        raise ValueError('CAMPAIGN_SCOPE_INVALID')
    phases={p['id']:p for p in config['phases']}
    for index,name in enumerate(spec['phases']):
        phase=phases.get(name,{})
        if (phase.get('campaignRole')!=ORDER[index] or phase.get('executor')!='staging-governor'
                or index and spec['phases'][index-1] not in phase.get('requires',[])):
            raise ValueError('CAMPAIGN_SEQUENCE_INVALID')
    if len(set(spec['phases']))!=4:raise ValueError('CAMPAIGN_DUPLICATE_PHASE')


def readiness(config,phase,history,now):
    spec=config.get('campaign')
    if not spec or phase['id'] not in spec['phases']:return None
    index=spec['phases'].index(phase['id'])
    if not index:return None
    prior=next((r for r in reversed(history) if r.get('phase')==spec['phases'][index-1]),None)
    if not prior or prior.get('state')!='PASS':return 'CAMPAIGN_PREVIOUS_UNPROVED'
    ended=prior.get('finishedAtEpoch')
    if not isinstance(ended,(int,float)) or not math.isfinite(ended) or ended>now:return 'CAMPAIGN_CLOCK_UNPROVED'
    return 'CAMPAIGN_COOLDOWN' if now-ended<spec['cooldownSeconds'] else None


def compare(runs, calibrations=None):
    """Runs are sealed assessments; invalid pairs stay visible, never averaged."""
    if len(runs)!=4 or [r.get('role') for r in runs]!=list(ORDER):
        raise ValueError('CAMPAIGN_SEQUENCE_INVALID')
    if any(r.get('workload',{}).get('contract') == 'controlled-lifecycle-v1' for r in runs):
        return compare_controlled(runs, calibrations)
    pairs=[]
    for first,second in ((0,1),(3,2)):
        a,b=runs[first],runs[second];errors=[]
        if any(r.get('workload',{}).get('contract') == 'natural-lifecycle-v2' for r in (a,b)):
            profiles=[]
            for run in (a,b):
                try: profiles.append(natural_workload_profile(run.get('workload',{})))
                except (ValueError,KeyError,TypeError): errors.append('NATURAL_WORKLOAD_UNPROVED')
            if len(profiles)==2 and profiles[0]!=profiles[1]:
                errors.append('SURVIVING_WORKLOAD_MISMATCH')
        for key in COMPARABLE:
            if a.get('inputs',{}).get(key) is None or a.get('inputs',{}).get(key)!=b.get('inputs',{}).get(key):
                errors.append('INPUT_MISMATCH:'+key)
        for run in (a,b):
            assessment=run.get('assessment')
            if assessment is not None:
                errors.extend(eligibility(assessment)['reasons'])
            for key in ('activityProved','quietVerified','teardownProved','captureComplete','resultParity'):
                if run.get(key) is not True:errors.append('MISSING:'+key)
            if not run.get('receiptSha256'):errors.append('RECEIPT_IDENTITY_MISSING')
            values=run.get('frameAverageMs',[])
            if not values or any(type(v) not in (int,float) or not math.isfinite(v) or v<=0 for v in values):errors.append('FRAME_SAMPLES_INVALID')
        pairs.append(dict(indices=[first,second],usable=not errors,reasons=sorted(set(errors)),
            medianFrameDifferenceMs=None if errors else statistics.median(b['frameAverageMs'])-statistics.median(a['frameAverageMs']),
            sampleCounts=[len(a.get('frameAverageMs',[])),len(b.get('frameAverageMs',[]))]))
    return dict(schema='coapi.worker-comparison/v1',pairs=pairs,
                status='COMPARABLE' if all(p['usable'] for p in pairs) else 'INCOMPLETE',
                performanceEffectivenessProved=False,releaseReady=False)


def controlled_activity(run):
    workload=run.get('workload',{})
    if (workload.get('contract')!='controlled-lifecycle-v1' or workload.get('status')!='PASS'
            or workload.get('fixedAI')!=36 or workload.get('naturalAttritionAllowed') is not False
            or workload.get('performanceEligibility',{}).get('eligible') is not True):
        raise ValueError('CONTROLLED_WORKLOAD_UNPROVED')
    for key in ('activityProved','quietVerified','teardownProved','captureComplete','resultParity'):
        if run.get(key) is not True:raise ValueError('CONTROLLED_MISSING:'+key)
    if not run.get('receiptSha256'):raise ValueError('CONTROLLED_RECEIPT_MISSING')
    frames=run.get('frameAverageMs',[])
    if not frames or any(type(v) not in (int,float) or not math.isfinite(v) or v<=0 for v in frames):
        raise ValueError('CONTROLLED_NATIVE_FRAMES_MISSING')
    phases=workload.get('performance',{}).get('phases',{})
    if phases.get('settling',{}).get('samples')!=6 or phases.get('measure',{}).get('samples')!=18:
        raise ValueError('CONTROLLED_WINDOW_COVERAGE')
    activity=[*workload.get('observedShotsByVehicle',[]), *workload.get('movementWindowsByVehicle',[])]
    if len(activity)!=6 or any(type(v) is not int or v<=0 for v in activity):
        raise ValueError('CONTROLLED_VEHICLE_ACTIVITY')
    counts=phases['measure']['observedActionCounts']
    activity += [counts.get('projectilesFired'), counts.get('movedCharacters')]
    if any(type(v) is not int or v<=0 for v in activity):raise ValueError('CONTROLLED_ACTIVITY_MISSING')
    rows=[r for r in workload['lifecycle']['observations'] if r['phase']=='measure']
    if len(rows)!=18 or any(len(r['actors'])!=36 or len(r['vehicles'])!=3 for r in rows):
        raise ValueError('CONTROLLED_POPULATION_COVERAGE')
    if any(a[1]!=0 for r in rows for a in r['actors']):raise ValueError('CONTROLLED_CASUALTY')
    if any(not v['alive'] or v['expectedCrewPresent']!=2 for r in rows for v in r['vehicles']):
        raise ValueError('CONTROLLED_CREW_CHANGED')
    if run.get('assessment') is not None and not eligibility(run['assessment'])['eligible']:
        raise ValueError('CONTROLLED_ASSESSMENT_INELIGIBLE')
    return activity


def controlled_population(run):
    """Retain sampled occupancy/engine/ambient differences, not just totals."""
    workload = run['workload']
    rows = [r for r in workload['lifecycle']['observations'] if r['phase'] == 'measure']
    census = workload['performance']['phases']['measure']['groundPopulationCensus']
    if len(census) != 18:
        raise ValueError('CONTROLLED_AMBIENT_CENSUS_INCOMPLETE')
    fields = ('BirdAgents', 'ActiveBirdAgents', 'BudgetedActiveBirdAgents')
    result = []
    for row, counts in zip(rows, census):
        if any(type(counts.get(k)) is not int or counts[k] < 0 for k in fields):
            raise ValueError('CONTROLLED_AMBIENT_CENSUS_INCOMPLETE')
        result.append(dict(actors=sorted(row['actors']),
            vehicles=[(v['alive'],v['engine'],v['occupants'],v['currentDriver'],v['currentGunner'],
                       v['initialCapacity'],v['currentCapacity'],v['presentSeats']) for v in row['vehicles']],
            ambient=tuple(counts[k] for k in fields)))
    return result


def controlled_pair(a,b, *, calibration=False):
    errors=[];activity=[];populations=[]
    for key in COMPARABLE:
        if a.get('inputs',{}).get(key) is None or a['inputs'][key]!=b.get('inputs',{}).get(key):
            errors.append('INPUT_MISMATCH:'+key)
    for run in (a,b):
        try:
            activity.append(controlled_activity(run))
            populations.append(controlled_population(run))
        except (KeyError,TypeError,ValueError) as error:errors.append(str(error))
    if len(populations)==2 and populations[0]!=populations[1]:
        errors.append('CONTROLLED_POPULATION_OR_OCCUPANCY_MISMATCH')
    if a.get('receiptSha256')==b.get('receiptSha256'):errors.append('CONTROLLED_DUPLICATE_RECEIPT')
    if calibration and (not a.get('buildIdentity') or a.get('buildIdentity')!=b.get('buildIdentity')):
        errors.append('CONTROLLED_CALIBRATION_BUILD_MISMATCH')
    if len(activity)==2 and any(abs(y-x)/max(x,y)>0.10 for x,y in zip(*activity)):
        errors.append('CONTROLLED_ACTIVITY_SPREAD_EXCEEDS_10_PERCENT')
    differences=limit=None
    if not errors:
        baseline=statistics.mean(a['frameAverageMs']);candidate=statistics.mean(b['frameAverageMs'])
        differences=candidate-baseline;limit=max(0.5,baseline*0.05)
        exceeded = abs(differences) > limit if calibration else differences > limit
        if exceeded:
            errors.append('CONTROLLED_FRAME_VARIANCE' if calibration else 'CONTROLLED_FRAME_REGRESSION')
    return dict(usable=not errors,reasons=sorted(set(errors)),meanFrameDifferenceMs=differences,
                allowedDifferenceMs=limit,activity=activity)


def compare_controlled(runs, calibrations):
    """Predeclared six-run contract; never discard an inconvenient run."""
    if len(runs)!=4 or [r.get('role') for r in runs]!=list(ORDER):raise ValueError('CAMPAIGN_SEQUENCE_INVALID')
    errors=[];calibration=None
    for role in ORDER[:2]:
        identities = {r.get('buildIdentity') for r in runs if r.get('role') == role}
        if len(identities) != 1 or None in identities or '' in identities:
            errors.append('CONTROLLED_ROLE_BUILD_MISMATCH:'+role)
    if not isinstance(calibrations,list) or len(calibrations)!=2:
        errors.append('CONTROLLED_TWO_CALIBRATIONS_REQUIRED')
    else:
        calibration=controlled_pair(*calibrations,calibration=True)
        if not calibration['usable']:errors.append('CONTROLLED_CALIBRATION_UNPROVED')
        if any(c.get('buildIdentity')!=runs[0].get('buildIdentity') for c in calibrations):
            errors.append('CONTROLLED_CALIBRATION_BASELINE_MISMATCH')
        identities=[r.get('receiptSha256') for r in calibrations+runs]
        if len(set(identities))!=6:errors.append('CONTROLLED_DUPLICATE_RECEIPT')
        for c in calibrations:
            if c.get('inputs')!=runs[0].get('inputs'):errors.append('CONTROLLED_CALIBRATION_INPUT_MISMATCH')
    pairs=[dict(indices=[a,b],**controlled_pair(runs[a],runs[b])) for a,b in ((0,1),(3,2))]
    passed=not errors and all(p['usable'] for p in pairs)
    return dict(schema='coapi.worker-controlled-comparison/v1',calibration=calibration,pairs=pairs,
                reasons=sorted(set(errors)),status='COMPARABLE' if passed else 'INCOMPLETE',
                controlledWorkloadRegressionAccepted=passed,
                excludedScope='Production casualty/destruction costs and historical FPS-collapse causation',
                performanceEffectivenessProved=False,releaseReady=False)


def natural_workload_profile(workload):
    """Compare every measured window, never select only favourable survivors."""
    if (workload.get('contract')!='natural-lifecycle-v2' or workload.get('status')!='PASS'
            or workload.get('performanceEligibility',{}).get('eligible') is not True):
        raise ValueError('NATURAL_WORKLOAD_UNPROVED')
    rows=[r for r in workload['lifecycle']['observations'] if r['phase']=='measure']
    if len(rows)!=18: raise ValueError('NATURAL_WORKLOAD_COVERAGE')
    census=workload.get('performance',{}).get('phases',{}).get('measure',{}).get('groundPopulationCensus',[])
    bird_fields=('BirdAgents','ActiveBirdAgents','BudgetedActiveBirdAgents')
    has_birds=any(any(k in row for k in bird_fields) for row in census)
    if has_birds and (len(census)!=18 or any(not all(type(row.get(k)) is int for k in bird_fields) for row in census)):
        raise ValueError('NATURAL_AMBIENT_CENSUS_INCOMPLETE')
    profile=[]
    for index,row in enumerate(rows):
        actors,vehicles=row['actors'],row['vehicles']
        if len(actors)!=36 or len(vehicles)!=3: raise ValueError('NATURAL_WORKLOAD_POPULATION')
        profile.append(dict(lifeStates=[a[1] for a in sorted(actors)],
            vehicleStates=[(v['alive'],v['engine'],v['occupants'],v['currentDriver'],v['currentGunner']) for v in vehicles],
            attributedShots=[sum(n for _,n in v['shotActors']) for v in vehicles]))
        if has_birds:profile[-1]['ambientBirdAgents']=tuple(census[index][k] for k in bird_fields)
    return profile


def eligibility(assessment):
    """Independent correctness and observation gates; never a universal PASS."""
    reasons=[]
    if assessment.get('schema')!='coapi.worker-assessment/v1':reasons.append('ASSESSMENT_SCHEMA')
    claims=assessment.get('correctness',[])
    if not isinstance(claims,list) or not claims:reasons.append('CORRECTNESS_MISSING')
    else:
        for claim in claims:
            if not isinstance(claim,dict) or not claim.get('id') or claim.get('status')!='PROVED' or not claim.get('witnesses'):
                reasons.append('CORRECTNESS_UNPROVED')
    for field in ('captureComplete','observerAvailable','quietVerified','teardownProved'):
        if assessment.get('observation',{}).get(field) is not True:reasons.append('OBSERVATION:'+field)
    return dict(schema='coapi.performance-eligibility/v1',eligible=not reasons,
                reasons=sorted(set(reasons)),performanceEffectivenessProved=False)
