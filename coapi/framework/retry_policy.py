"""One bounded retry owner for classified, repeat-safe development steps.

No native process, write, authentication attempt or arbitrary command is retried
by this helper. Such operations require reconciliation or a new scoped experiment.
The existing parent operation owns deadline, cancellation and durable evidence.
"""
import errno
import random
import socket
import time

TRANSIENT = {errno.ETIMEDOUT, errno.ECONNRESET, errno.ECONNREFUSED,
             errno.EHOSTUNREACH, errno.ENETUNREACH, errno.EAGAIN}
PROFILES = {'connection-before-auth', 'readonly-health'}


def classify(error):
    if isinstance(error,PermissionError):return 'DENIED'
    if isinstance(error,(TimeoutError,ConnectionError)) or (isinstance(error,OSError) and error.errno in TRANSIENT):
        return 'TRANSIENT'
    if isinstance(error,socket.gaierror) and error.errno==socket.EAI_AGAIN:return 'TRANSIENT'
    return 'UNKNOWN'


def decision(kind, *, failures=1, safe=False, readiness=None, changed=False,
             remaining=900, retry_after=0, jitter=1):
    if kind in ('RUNNING','UNKNOWN_COMPLETION'):
        return dict(action='RECONCILE',reason='OWNED_RESULT_REQUIRED')
    if kind=='DENIED':return dict(action='STOP_OPERATION',reason='PERMISSION_DENIED')
    if changed:return dict(action='NEW_EXPERIMENT',reason='RELEVANT_INPUT_CHANGED')
    if kind in ('DETERMINISTIC','HARNESS_FAILURE'):
        return dict(action='PIVOT',reason='CORRECTION_OR_DISTINGUISHING_OBSERVATION_REQUIRED')
    if kind!='TRANSIENT' or safe is not True:
        return dict(action='INSPECT',reason='RETRY_SAFETY_UNPROVED')
    if remaining<=0:return dict(action='DEADLINE',reason='OPERATION_DEADLINE')
    probe=failures>=3
    delay=max(retry_after,min(120,5*(2**min(max(0,failures-1),5))*max(.8,min(1.2,jitter))))
    if probe and readiness is not True:delay=max(delay,60)
    if delay>=remaining:return dict(action='DEADLINE',reason='OPERATION_DEADLINE')
    return dict(action='PROBE' if probe and readiness is not True else 'RETRY',
                reason='READINESS_REQUIRED' if probe and readiness is not True else 'TRANSIENT_SAFE_STEP',
                retryAfterSeconds=delay)


def run_step(operation, *, profile, seconds, readiness=None, checkpoint=lambda:None,
             record=lambda row:None, clock=time.monotonic, sleep=time.sleep,
             jitter=lambda:random.uniform(.8,1.2)):
    if profile not in PROFILES or type(seconds) not in (int,float) or not 0<seconds<=900:
        raise ValueError('RETRY_PROFILE_OR_DEADLINE')
    deadline=clock()+seconds; failures=0; gate=False; last=None
    def wait(delay):
        until=min(deadline,clock()+delay)
        while clock()<until:
            checkpoint();sleep(min(1,until-clock()))
        checkpoint()
    while clock()<deadline:
        checkpoint()
        if gate:
            if readiness is None:
                record(dict(action='INSPECT',reason='READINESS_PROBE_UNAVAILABLE',failures=failures))
                raise last
            try:ready=readiness(min(15,max(0,deadline-clock()))) is True
            except OSError as error:
                if classify(error)!='TRANSIENT':raise
                ready=False
            record(dict(action='READINESS',ready=ready,failures=failures))
            if not ready:wait(min(120,max(0,deadline-clock())));continue
            gate=False
        if clock()>=deadline:break
        try:return operation(min(15,max(0,deadline-clock())))
        except Exception as error:
            last=error;failures+=1
            plan=decision(classify(error),failures=failures,safe=True,remaining=deadline-clock(),jitter=jitter())
            record(dict(plan,failures=failures,errorType=type(error).__name__))
            if plan['action'] not in ('RETRY','PROBE'):raise
            gate=plan['action']=='PROBE';wait(plan['retryAfterSeconds'])
    if last:raise last
    raise TimeoutError('RETRY_OPERATION_DEADLINE')
