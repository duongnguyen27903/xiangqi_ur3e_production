"""Audit and conservative retry eligibility. No command replay/checkpoint resume."""
PRE_COMMAND_STAGES=frozenset(('device_snapshot','offline_planning','native_validation','scene_recheck','physical_assessment'))

def can_retry(result):
    return (isinstance(result,dict) and result.get('status')=='blocked'
            and result.get('error_kind')=='RTDE_TRANSIENT'
            and result.get('stage') in PRE_COMMAND_STAGES
            and result.get('motion_command_attempted') is False
            and result.get('gripper_command_attempted') is False
            and result.get('events')==[] and result.get('completed') is False
            and result.get('home_reached') is False)

def checkpoint(result):
    return {key:result.get(key) for key in ('cycle_id','stage','status','error','error_kind','motion_command_attempted','gripper_command_attempted','completed','home_reached')}
