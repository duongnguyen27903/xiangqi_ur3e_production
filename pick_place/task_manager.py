"""Retain logical task ID across bounded clean pre-command attempts."""
from datetime import datetime,timezone
from uuid import uuid4
import logging
from pick_place.task_checkpoint import can_retry,checkpoint

LOG=logging.getLogger(__name__)

class TaskManager:
    def __init__(self, *, max_attempts=3):
        if type(max_attempts) is not int or not 1<=max_attempts<=5: raise ValueError('Invalid max_attempts')
        self.max_attempts=max_attempts

    def run(self, attempt, recover, *, cancelled, progress, persist, task_id=None):
        logical_id=task_id or uuid4().hex
        audit={'task_id':logical_id,'recovery_id':uuid4().hex,'state':'PREPARING','attempts':[],
               'started_utc':datetime.now(timezone.utc).isoformat(),'automatic_motion_replay':False}
        persist(audit)
        for number in range(1,self.max_attempts+1):
            if cancelled(): raise RuntimeError('Task cancelled before preparation')
            audit['state']='PREPARING'; audit['attempt']=number; persist(audit)
            result=attempt(number,logical_id,audit['recovery_id'])
            if not isinstance(result,dict): raise RuntimeError('Invalid attempt result')
            audit['attempts'].append(checkpoint(result)); persist(audit)
            if not can_retry(result) or number==self.max_attempts or cancelled():
                audit['state']='COMPLETED' if result.get('completed') is True else 'FAILED'
                break
            audit['state']='RECOVERING'; persist(audit)
            LOG.warning('TASK_RECOVERING task=%s attempt=%s cycle=%s',logical_id,number,result.get('cycle_id'))
            try:
                progress('RECOVERING_RTDE')
                recover()
                if cancelled(): raise RuntimeError('Task cancelled during recovery')
                progress('PREPARING_RETRY')
            except Exception as exc:
                audit['state']='FAILED'; audit['recovery_error']=str(exc)
                result=dict(result,recovery_error=str(exc),error=str(result.get('error'))+'; recovery failed: '+str(exc))
                break
        audit['finished_utc']=datetime.now(timezone.utc).isoformat(); persist(audit)
        return dict(result,task_id=logical_id,recovery_id=audit['recovery_id'],recovery_attempts=list(audit['attempts']),recovery_state=audit['state'])
