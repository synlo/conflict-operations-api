"""Versioned measurement semantics and bounded, read-only calibration admission.

Raw evidence remains immutable. A calibration is re-evaluated, never accepted
from its claimed status. These results confer no execution/release authority.
"""
from pathlib import Path
import hashlib
import json
import math
import re

ROOT = Path(__file__).resolve().parents[3]
REGISTRY = Path(__file__).with_suffix('')
EVALUATOR = 'measurement-controls/2'
IDENTITIES = ('engine', 'providers', 'configuration', 'fixture', 'instrument')
SHA = re.compile(r'^[0-9a-f]{64}$')
CONTROL_KINDS = ('positive', 'absent', 'unrelated', 'duplicate', 'wrong-session')


def digest(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def bound(root, reference, limit=4 * 1024 * 1024):
    if not isinstance(reference, dict) or set(reference) != {'path', 'sha256'}:
        raise ValueError('MEASUREMENT_REFERENCE_INVALID')
    relative = Path(reference['path'])
    if not str(reference['path']) or ':' in str(reference['path']) or '..' in relative.parts:
        raise ValueError('MEASUREMENT_PATH_ESCAPE')
    root = Path(root).resolve()
    path = (root / relative).resolve(strict=True)
    if relative.is_absolute() or not path.is_relative_to(root) or not path.is_file():
        raise ValueError('MEASUREMENT_PATH_ESCAPE')
    if not SHA.fullmatch(str(reference['sha256'])) or path.stat().st_size > limit:
        raise ValueError('MEASUREMENT_REFERENCE_BOUND')
    if digest(path) != reference['sha256']:
        raise ValueError('MEASUREMENT_SOURCE_CHANGED')
    return path


def identity(value):
    if not isinstance(value, dict) or set(value) != set(IDENTITIES):
        raise ValueError('MEASUREMENT_IDENTITY_REQUIRED')
    if any(not SHA.fullmatch(str(v)) for v in value.values()):
        raise ValueError('MEASUREMENT_IDENTITY_INVALID')
    return value


def load(name):
    if not re.fullmatch(r'[a-z][a-z0-9-]{0,63}', name):
        raise ValueError('MEASUREMENT_CONTRACT_ID_INVALID')
    path = REGISTRY / (name + '.json')
    value = json.loads(path.read_text(encoding='utf-8'))
    from jsonschema import Draft202012Validator
    schema = json.loads((ROOT / '.coapi/schemas/measurement-contract.schema.json').read_text())
    Draft202012Validator(schema).validate(value)
    if value['id'] != name or value['evaluator'] != EVALUATOR:
        raise ValueError('MEASUREMENT_CONTRACT_VERSION')
    return value, digest(path)


def number(value):
    return type(value) in (int, float) and math.isfinite(value)


def observe(kind, values):
    """Evaluate observations, never requests; missing values remain unknown."""
    if not isinstance(values, dict):
        return None
    if kind == 'population':
        keys = ('soldiers', 'activeSoldiers', 'vehicleAgents', 'activeVehicleAgents',
                'groupAgents', 'totalAgents', 'nativeActive', 'unknownAgents')
        if any(k not in values for k in keys):
            return None
        if any(type(values[k]) is not int or not 0 <= values[k] <= 512 for k in keys):
            return False
        return (values['unknownAgents'] == 0
                and values['soldiers'] + values['vehicleAgents'] > 0
                and values['activeSoldiers'] <= values['soldiers']
                and values['activeVehicleAgents'] <= values['vehicleAgents']
                and values['totalAgents'] == values['soldiers'] + values['vehicleAgents'] + values['groupAgents']
                and values['nativeActive'] == values['activeSoldiers'] + values['activeVehicleAgents'])
    if kind == 'damage':
        keys = ('healthBefore', 'healthAfter', 'effectiveRouteObserved', 'attributedImpact')
        if any(k not in values for k in keys):
            return None
        return (all(number(values[k]) for k in keys[:2])
                and values['healthAfter'] < values['healthBefore']
                and values['effectiveRouteObserved'] is True and values['attributedImpact'] is True)
    if kind == 'firing':
        if any(k not in values for k in ('ammunitionConsumed', 'attributedImpacts', 'weaponIdentityStable')):
            return None
        return (type(values['ammunitionConsumed']) is int and 0 < values['ammunitionConsumed'] <= 100000
                and type(values['attributedImpacts']) is int and 0 < values['attributedImpacts'] <= 100000
                and values['weaponIdentityStable'] is True)
    if kind == 'occupancy':
        if any(k not in values for k in ('expectedOccupant', 'observedOccupant', 'seatReadback')):
            return None
        return (isinstance(values['expectedOccupant'], str) and bool(values['expectedOccupant'])
                and values['expectedOccupant'] == values['observedOccupant']
                and values['seatReadback'] is True)
    if kind == 'movement':
        if any(k not in values for k in ('distanceMetres', 'durationSeconds', 'positionReadback')):
            return None
        return (number(values['distanceMetres']) and values['distanceMetres'] > 1
                and number(values['durationSeconds']) and values['durationSeconds'] > 0
                and values['positionReadback'] is True)
    if kind == 'performance':
        if any(k not in values for k in ('source', 'quantity', 'units', 'value', 'intervalSeconds')):
            return None
        allowed = {'server-fps': ('native-logStats', 'frames/s'),
                   'client-fps': ('client-renderer', 'frames/s'),
                   'estimated-frame-duration': ('reciprocal-fps', 'ms'),
                   'individual-frame-duration': ('per-frame-observer', 'ms'),
                   'process-cpu': ('process-counter', 'percent'),
                   'thread-ready-duration': ('wpa-ready-thread', 'ms')}
        return (allowed.get(values['quantity']) == (values['source'], values['units'])
                and number(values['value']) and values['value'] >= 0
                and number(values['intervalSeconds']) and values['intervalSeconds'] > 0)
    raise ValueError('MEASUREMENT_KIND_UNSUPPORTED')


def evaluate_case(kind, case, session):
    if not isinstance(case.get('target'), str) or not case['target']:
        return 'INVALID'
    rows = case.get('rows')
    if not isinstance(rows, list) or len(rows) > 512:
        return 'INVALID'
    ids = set()
    for row in rows:
        if (not isinstance(row, dict) or not isinstance(row.get('id'), str)
                or not row['id'] or row['id'] in ids or row.get('session') != session
                or not isinstance(row.get('target'), str)):
            return 'INVALID'
        ids.add(row['id'])
    relevant = [r for r in rows if r.get('target') == case.get('target')]
    results = [observe(kind, r.get('values')) for r in relevant]
    if any(r is True for r in results):
        return 'DETECTED'
    if any(r is None for r in results) or case.get('coverageComplete') is not True:
        return 'UNKNOWN'
    return 'NOT_DETECTED'


def assess_controls(contract, document, expected, *, native=False):
    identity(expected)
    if (document.get('schema') != 'coapi.measurement-controls/v1'
            or document.get('identity') != expected or not document.get('session')
            or document.get('terminalComplete') is not True
            or document.get('cleanupComplete') is not True):
        return {'status': 'INVALID', 'reason': 'CONTROL_IDENTITY_OR_COMPLETENESS'}
    cases = document.get('cases', [])
    if (not isinstance(cases, list) or any(not isinstance(c, dict) for c in cases)
            or len(cases) != len(CONTROL_KINDS)
            or {c.get('kind') for c in cases} != set(CONTROL_KINDS)):
        return {'status': 'UNKNOWN', 'reason': 'POSITIVE_AND_NEGATIVE_CONTROLS_REQUIRED'}
    expected_results = dict(positive='DETECTED', absent='NOT_DETECTED',
                            unrelated='NOT_DETECTED', duplicate='INVALID', **{'wrong-session': 'INVALID'})
    outcomes = {c['kind']: evaluate_case(contract['kind'], c, document['session']) for c in cases}
    ok = outcomes == expected_results
    calibrated = {f['name'] for f in contract['fields']} if ok else set()
    if ok and contract['kind'] == 'performance':
        positive = next(c for c in cases if c['kind'] == 'positive')
        calibrated = {r['values']['quantity'] for r in positive['rows']
                      if r['target'] == positive['target'] and observe('performance', r.get('values')) is True}
    return dict(status='VALID' if ok else 'INVALID', controls=outcomes,
                calibratedFields=sorted(calibrated),
                scope='NATIVE_CONTROL' if native else 'FRAMEWORK_CONTROL',
                nativeCalibrationProved=bool(ok and native), grantsAuthority=False)


def assess_native(root, contract, reference, expected, witness_scope=None):
    """A formatted log marker alone cannot establish a native execution."""
    path = bound(root, reference, limit=32 * 1024 * 1024)
    if path.stat().st_size > 262144:
        return dict(status='UNKNOWN', reason='BOUNDED_NATIVE_CALIBRATION_REFERENCE_REQUIRED')
    try:
        document = json.loads(path.read_text(encoding='utf-8-sig'))
    except (ValueError, UnicodeError):
        return dict(status='UNKNOWN', reason='NATIVE_CONTROLLER_RECEIPT_REQUIRED')
    if contract['id']=='rifle-projectile':
        from .rifle_calibration import assess
        return assess(root,contract,document,expected,witness_scope)
    from .population_calibration import assess
    return assess(root, contract, document, expected)


def preflight(root, request):
    if request.get('schema') != 'coapi.measurement-admission/v1':
        raise ValueError('MEASUREMENT_ADMISSION_SCHEMA')
    expected = identity(request.get('identity'))
    requirements = request.get('requirements')
    if not isinstance(requirements, list) or not 1 <= len(requirements) <= 16:
        raise ValueError('MEASUREMENT_REQUIREMENTS_BOUND')
    results, dependencies = {}, {'evaluator': digest(__file__),
                                'populationAdapter': digest(Path(__file__).with_name('population_calibration.py'))}
    if request.get('evaluatorSha256') != dependencies['evaluator']:
        return dict(schema='coapi.measurement-admission-result/v1', status='BLOCKED',
                    reason='MEASUREMENT_EVALUATOR_CHANGED', dependencies=dependencies,
                    grantsAuthority=False, releaseReady=False)
    for row in requirements:
        contract, sha = load(row['contract'])
        if contract['id'] in results:
            raise ValueError('MEASUREMENT_REQUIREMENT_DUPLICATE')
        dependencies[contract['id']] = sha
        fields = row.get('fields', [f['name'] for f in contract['fields']])
        if (not isinstance(fields, list) or not fields or any(not isinstance(f, str) for f in fields)
                or len(set(fields)) != len(fields)
                or not set(fields) <= {f['name'] for f in contract['fields']}):
            raise ValueError('MEASUREMENT_FIELDS_INVALID')
        if row.get('contractSha256') != sha or row.get('evaluator') != EVALUATOR:
            result = dict(status='INVALID', reason='MEASUREMENT_CONTRACT_CHANGED')
        elif not row.get('calibration'):
            result = dict(status='UNKNOWN', reason='CALIBRATION_REQUIRED')
        else:
            result = assess_native(root, contract, row['calibration'], expected,request.get('witnessScope'))
            dependencies[contract['id'] + ':calibration'] = row['calibration']['sha256']
            dependencies.update({contract['id']+':'+key: value
                                 for key,value in result.get('evaluatorDependencies',{}).items()})
            if result['status'] == 'VALID' and not set(fields) <= set(result['calibratedFields']):
                result = dict(result, status='UNKNOWN', nativeCalibrationProved=False,
                              reason='FIELD_CALIBRATION_REQUIRED')
        result['requiredFields'] = fields
        results[contract['id']] = result
    return dict(schema='coapi.measurement-admission-result/v1', evaluator=EVALUATOR,
                status='PASS' if all(r['status'] == 'VALID' for r in results.values()) else 'BLOCKED',
                measurements=results, dependencies=dependencies, identity=expected,
                grantsAuthority=False, releaseReady=False)


def command(args):
    if args.request:
        path = Path(args.request)
        if path.stat().st_size > 262144:
            raise ValueError('MEASUREMENT_REQUEST_BOUND')
        return preflight(ROOT, json.loads(path.read_text(encoding='utf-8')))
    contracts = [load(p.stem) for p in sorted(REGISTRY.glob('*.json'))]
    return dict(status='PASS', schema='coapi.measurement-registry/v1', evaluator=EVALUATOR,
                evaluatorSha256=digest(__file__), contracts=[dict(id=c['id'], sha256=sha,
                fields=c['fields'], calibration='NOT_ASSESSED') for c, sha in contracts],
                grantsAuthority=False)
