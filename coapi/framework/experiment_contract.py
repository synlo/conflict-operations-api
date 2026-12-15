"""Deterministic experiment prerequisites and bounded candidate compilation."""
from copy import deepcopy
from pathlib import Path
import json
from .core import sha256_json

IDENTITY_KEYS = {'engine','providers','package','configuration','harness','instrument','transaction'}

PREREQUISITE_PROFILES = {
    'boarding243': {'PRELAUNCH': {'arguments','tool','dependencies','capacity'},
                    'RUNTIME': {'agents','seats','native-spawn-settled','reachable-target'}},
    'radio-transaction': {'PRELAUNCH': {'arguments','tool','dependencies','capacity'},
                    'RUNTIME': {'player','squad','persistence','truck','supplies','inventory'}},
}

def verified_prerequisites(root, ref, identity, stage, *, profile=None):
    """Check sealed, identity-bound setup observations before interpreting a trial."""
    from .core import reference
    from .core import sha256_file
    value = reference(root, ref)
    if (value.get('schema') != 'coapi.native-prerequisites/v1'
            or value.get('identity') != identity or value.get('stage') != stage
            or not isinstance(value.get('checks'), list) or not value['checks']):
        raise ValueError('NATIVE_PREREQUISITE_IDENTITY')
    seen=set()
    for check in value['checks']:
        if (not check.get('id') or check['id'] in seen or check.get('observed') is not True
                or not check.get('evidence')):
            raise ValueError('NATIVE_PREREQUISITE_UNOBSERVED')
        seen.add(check['id'])
        for evidence in check['evidence']:
            path=(Path(root)/evidence['path']).resolve()
            if not path.is_relative_to(Path(root).resolve()) or sha256_file(path)!=evidence['sha256']:
                raise ValueError('NATIVE_PREREQUISITE_EVIDENCE_DRIFT')
    required=value.get('requiredChecks')
    if not isinstance(required,list) or not required or set(required)!=seen:
        raise ValueError('NATIVE_PREREQUISITE_COVERAGE')
    if profile is not None and set(required)!=PREREQUISITE_PROFILES.get(profile,{}).get(stage):
        raise ValueError('NATIVE_PREREQUISITE_PROFILE_MISMATCH')
    return value


def admission(action, hypotheses, attempts=(), *, root=None):
    contract = action.get('experiment')
    if not isinstance(contract, dict) or contract.get('schema') not in ('coapi.experiment-contract/v2','coapi.experiment-contract/v3'):
        return 'EXPERIMENT_CONTRACT_REQUIRED'
    identity = contract.get('identity', {})
    if not isinstance(identity, dict) or not IDENTITY_KEYS <= identity.keys() or any(not isinstance(identity[k], str) or not identity[k] for k in IDENTITY_KEYS):
        return 'EXPERIMENT_IDENTITY_INCOMPLETE'
    if action.get('inputIdentity') != sha256_json(identity):
        return 'EXPERIMENT_IDENTITY_MISMATCH'
    if contract['schema']=='coapi.experiment-contract/v3':
        try:
            if root is None:raise ValueError('NATIVE_PREREQUISITE_ROOT_REQUIRED')
            profile=contract.get('prerequisiteProfile')
            if profile not in PREREQUISITE_PROFILES:raise ValueError('NATIVE_PREREQUISITE_PROFILE_REQUIRED')
            verified_prerequisites(root,contract['prerequisiteEvidence'],identity,'PRELAUNCH',profile=profile)
        except (ValueError,KeyError,OSError,TypeError) as error:
            return str(error) if isinstance(error,ValueError) else 'NATIVE_PREREQUISITE_EVIDENCE_UNAVAILABLE'
    if not all(isinstance(contract.get(k), str) and contract[k].strip() for k in
               ('question','requiredStage','observation','stopCondition')):
        return 'EXPERIMENT_QUESTION_OR_OBSERVATION_MISSING'
    if set(action.get('predictions', {})) != set(hypotheses):
        return 'EXPERIMENT_PREDICTIONS_INCOMPLETE'
    controls = contract.get('controls')
    if not isinstance(controls, dict) or set(controls) != {'positive', 'negative'} or any(v is not True for v in controls.values()):
        return 'DETECTOR_CONTROLS_UNQUALIFIED'
    preflight = contract.get('preflight')
    if not isinstance(preflight, dict) or set(preflight) != {'arguments', 'tool', 'dependencies', 'capacity'} or any(v is not True for v in preflight.values()):
        return 'EXPERIMENT_PREFLIGHT_INCOMPLETE'
    budget = contract.get('budget', {})
    if (not isinstance(budget, dict) or type(budget.get('nativeLaunches')) is not int or not 0 <= budget['nativeLaunches'] <= 12
            or type(budget.get('seconds')) is not int or not 1 <= budget['seconds'] <= 3600
            or type(budget.get('scratchBytes')) is not int or budget['scratchBytes'] < 0):
        return 'EXPERIMENT_BUDGET_INVALID'
    # Semantic identity excludes cosmetic action names. Changing the transaction
    # cannot alone make an unchanged failed experiment new.
    semantic = semantic_identity(action)
    runtime = runtime_identity(action)
    prior = [r for r in attempts if r.get('runtimeIdentity') == runtime or r.get('semanticIdentity') == semantic]
    repeat = contract.get('repeat', {})
    if prior:
        if (repeat.get('kind') != 'INTERMITTENCE' or not repeat.get('comparison')
                or type(repeat.get('count')) is not int or not 2 <= repeat['count'] <= 3
                or len(prior) >= repeat['count']):
            return 'UNCHANGED_EXPERIMENT_OR_REPEAT_BUDGET_EXHAUSTED'
    return None


def native_launch_reservation(operations):
    """Reserve at least one launch for every operation that can start the engine."""
    values = [op.get('nativeLaunchBudget', 1) for op in operations
              if op.get('recipe') in ('focused-native', 'asset-import')]
    if any(type(n) is not int or not 1 <= n <= 12 for n in values):
        raise ValueError('MINIMIZER_LAUNCH_BUDGET_INVALID')
    return sum(values)

def semantic_identity(action):
    contract = action['experiment']
    return sha256_json({k:v for k,v in contract['identity'].items() if k != 'transaction'} | {
        'observation': contract['observation'], 'requiredStage': contract['requiredStage']})

def distinguished_pairs(predictions):
    values = list(predictions.values())
    return sum(a != b for index,a in enumerate(values) for b in values[index+1:])


def runtime_identity(action):
    """Prose, transaction and run renaming cannot create another experiment."""
    return sha256_json({k:v for k,v in action['experiment']['identity'].items() if k!='transaction'})
