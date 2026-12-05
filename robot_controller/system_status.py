"""Read-only system status aggregation, independent of UI, game and device imports.
Only the composition root supplies providers; this never admits physical motion.
"""


class SystemStatus:
    def __init__(self, work_lock, arm_status, gripper_status, admission_status):
        self.work_lock = work_lock
        self.arm_status = arm_status
        self.gripper_status = gripper_status
        self.admission_status = admission_status

    def collect(self):
        """Read separate module contracts; no direct driver/calibration access."""
        # A slow UR read must not hold work_lock. No hardware write here.
        try:
            arm = self.arm_status()
        except Exception as exc:
            arm = {'connected': False, 'ready': False, 'error': str(exc)}
        if not self.work_lock.acquire(blocking=False):
            return None
        try:
            try:
                admission = self.admission_status()
            except Exception as exc:
                admission = {'reasons': ['Application admission: '+str(exc)]}
            try:
                grip = self.gripper_status()
            except Exception as exc:
                grip = {'connected': False, 'ready': False, 'error': str(exc)}
            reasons = list(admission['reasons'])
            if not arm['ready']:
                reasons.append('UR3e: '+arm.get('error', arm.get('note', 'Chưa sẵn sàng.')))
            if not grip['ready']:
                reasons.append(grip.get('error', grip.get('note', 'SUSGRIP chưa sẵn sàng.')))
            reasons = list(dict.fromkeys(reasons))
            ready = bool(not reasons and arm['ready'] and grip['ready'])
            return {'ready': ready, 'connected': arm['connected'], 'robot_ip': arm.get('robot_ip'),
                    'reasons': reasons, 'status': {'arm': arm, 'gripper': grip, 'admission': admission},
                    'capabilities': {'rtde_motion_control': arm['ready'],
                                     'gripper_control': grip['ready'], 'pick_place': ready}}
        finally:
            self.work_lock.release()

