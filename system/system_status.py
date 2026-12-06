"""Read-only independent providers; not a motion permit or a shared I/O lock."""


class SystemStatus:
    def __init__(self, arm_status, gripper_status, admission_status):
        self.arm_status = arm_status
        self.gripper_status = gripper_status
        self.admission_status = admission_status

    def collect(self):
        try:
            arm = self.arm_status()
        except Exception as exc:
            arm = {'connected': False, 'ready': False, 'error': str(exc)}
        try:
            grip = self.gripper_status()
        except Exception as exc:
            grip = {'connected': False, 'ready': False, 'error': str(exc)}
        try:
            admission = self.admission_status()
        except Exception as exc:
            admission = {'reasons': ['Application admission: '+str(exc)]}
        reasons = list(admission['reasons'])
        if not arm['ready']:
            reasons.append('UR3e: '+arm.get('error', arm.get('note', 'Chưa sẵn sàng.')))
        if not grip['ready']:
            reasons.append(grip.get('error', grip.get('note', 'SUSGRIP chưa sẵn sàng.')))
        busy = bool(arm.get('busy') or grip.get('busy') or admission.get('busy'))
        if busy:
            reasons.append('Đang có tác vụ hoặc dữ liệu trạng thái đang được cập nhật.')
        reasons = list(dict.fromkeys(reasons))
        ready = bool(not busy and not reasons and arm['ready'] and grip['ready'])
        return {'ready': ready, 'connected': arm['connected'], 'robot_ip': arm.get('robot_ip'),
                'busy': busy, 'reasons': reasons, 'status': {'arm': arm, 'gripper': grip, 'admission': admission},
                'capabilities': {'rtde_motion_control': arm['ready'],
                                 'gripper_control': grip['ready'], 'pick_place': ready}}
