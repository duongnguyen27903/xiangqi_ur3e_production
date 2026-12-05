"""Existing motion defaults; configuration consolidation is deferred to T04."""
import yaml

SPEED = .01  # m/s, commissioning cap, not a safety-rated limit
ACCEL = .03
# User-confirmed Installation > TCP: tool +Z 175 mm, other components zero.
DEFAULT_TCP = [0., 0., .175, 0., 0., 0.]
DIRECT_SPEED_DEFAULT = 0.1
DIRECT_SPEED_OPTIONS = (0.1, 0.25, 0.5, 1.0)

def direct_config_status(root):
    """Direct P test does not consume board-envelope or production config."""
    robot = yaml.safe_load((root/'config/ur3e_real.yaml').read_text(encoding='utf-8'))
    return {'robot_ip':str(robot['robot']['ip']), 'expected_tcp_offset_m_rad':DEFAULT_TCP,
            'speed_m_s':DIRECT_SPEED_DEFAULT,'speed_options_m_s':list(DIRECT_SPEED_OPTIONS),'acceleration_m_s2':ACCEL,
            'board_envelope_used':False,'native_controller_limits_used':True,
            'automatic_game_motion':False}
