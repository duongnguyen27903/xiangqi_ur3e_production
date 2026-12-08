'use strict';

const crypto = require('crypto');
const Xiangqi = require('../public/js/xiangqi.js');
const { SimulatedRobotAdapter } = require('../simulation/robot_adapter');

const SIDES = new Set([Xiangqi.RED, Xiangqi.BLACK]);
const DIFFICULTIES = new Set(['easy', 'medium', 'hard']);
const AI_DEPTH = { easy: 1, medium: 2, hard: 3 };
// Match-level protocol; no per-move approval at Workbench.
const HARDWARE_PROTOCOL = 'game-server-cycle-v4';
const MAX_CAMERA_AGE = Number(process.env.CAMERA_SNAPSHOT_MAX_AGE_MS || 12000);
const TASK_TIMEOUT = 15 * 60 * 1000;
const VERIFY_TIMEOUT = 45000;

class GameManager {
  constructor({ broadcast, sendToRole, getRobotClient, getCameraClient }) {
    this.broadcast = broadcast;
    this.sendToRole = sendToRole;
    this.getRobotClient = getRobotClient;
    this.getCameraClient = getCameraClient;

    this.robotSimulator = new SimulatedRobotAdapter({
      stepDelayMs: Number(process.env.ROBOT_SIM_STEP_MS || 550)
    });

    this.executionMode = process.env.DEFAULT_EXECUTION_MODE === 'simulation' ? 'simulation' : 'hardware';
    this.cameraInputEnabled = true;
    this.humanSide = Xiangqi.RED;
    this.robotSide = Xiangqi.BLACK;
    this.firstTurn = Xiangqi.RED;
    this.difficulty = process.env.AI_DIFFICULTY || 'medium';

    this.pendingSimulationSync = null;
    this.pendingRobotMove = null;
    this.latestVisionBoard = null;
    this.latestVisionReceivedAt = 0;
    this.latestVisionSequence = null;
    this.cameraBaselineEstablished = false;
    this.latestVisionHardware = false;
    this.latestVisionYolo = false;
    this.latestVisionCapturedAt = 0;
    this.armState = 'DISARMED';
    this.robotArmPending = false;
    this.robotDisarmPending = false;
    this.robotClientReady = false;
    this.robotCapabilities = { rtde_motion_control: false, gripper_control: false, pick_place: false, capture: false };
    this.robotHealth = null;
    // Robot connection/readiness is independent of a chess-game reset.
    this.state = this.makeInitialState();
  }

  get hardwareArmed() { return this.armState === 'ARMED'; }
  get hardwareReserved() { return this.armState !== 'DISARMED' || this.robotArmPending || this.robotDisarmPending; }

  makeInitialState(board = Xiangqi.INITIAL_BOARD) {
    return {
      board: Xiangqi.cloneBoard(board),
      positionSource: 'STANDARD',
      importedVisionSequence: null,
      currentTurn: this.firstTurn,
      gameStatus: this.executionMode === 'hardware' ? 'WAITING_FOR_CAMERA' : (this.firstTurn === this.humanSide ? 'HUMAN_TURN' : 'ROBOT_THINKING'),
      robotStatus: this.executionMode === 'simulation' ? 'SIMULATOR_READY' : 'DISARMED',
      revision: 0,
      lastMove: null,
      moveHistory: [],
      winner: null,
      humanSide: this.humanSide,
      robotSide: this.robotSide,
      firstTurn: this.firstTurn,
      difficulty: this.difficulty,
      executionMode: this.executionMode,
      cameraInputEnabled: this.cameraInputEnabled,
      lastError: null
    };
  }

  snapshot() {
    return {
      type: 'BOARD_STATE',
      board: Xiangqi.cloneBoard(this.state.board),
      currentTurn: this.state.currentTurn,
      gameStatus: this.state.gameStatus,
      robotStatus: this.state.robotStatus,
      revision: this.state.revision,
      lastMove: this.state.lastMove,
      moveHistory: this.state.moveHistory.slice(-200),
      totalMoves: this.state.moveHistory.length,
      winner: this.state.winner,
      humanSide: this.humanSide,
      robotSide: this.robotSide,
      firstTurn: this.firstTurn,
      difficulty: this.difficulty,
      executionMode: this.executionMode,
      cameraInputEnabled: this.cameraInputEnabled,
      hardwareArmed: this.hardwareArmed,
      armState: this.armState,
      hardwareReserved: this.hardwareReserved,
      robotArmPending: this.robotArmPending,
      robotDisarmPending: this.robotDisarmPending,
      robotClientReady: this.robotClientReady,
      robotCapabilities: { ...this.robotCapabilities },
      robotHealth: this.robotHealth,
      lastError: this.state.lastError,
      positionSource: this.state.positionSource || 'STANDARD',
      importedVisionSequence: this.state.importedVisionSequence ?? null,
      latestVisionKnownCells: this.latestVisionBoard ? Xiangqi.knownCellCount(this.latestVisionBoard) : 0,
      latestVisionYolo: this.latestVisionYolo,
      latestVisionSequence: this.latestVisionSequence
    };
  }

  emitState() { this.broadcast(this.snapshot()); }

  hardwareBoardMatches(board = this.state.board) {
    return this.latestVisionHardware && Date.now() - this.latestVisionCapturedAt <= MAX_CAMERA_AGE &&
      Xiangqi.boardMatchesObservation(board, this.latestVisionBoard, 90);
  }

  verifiedTaskBoardMatches(board = this.state.board) {
    // v4: the physical cycle owns same-frame ONNX/YOLO checks before and after motion.
    // Server owns independent fresh stable logical-board verification after DONE.
    return this.hardwareBoardMatches(board);
  }

  tick() {
    const p = this.pendingRobotMove;
    if (this.executionMode !== 'hardware' || !p || this.state.gameStatus === 'ERROR') return;
    if (Date.now() > (p.robotDone ? p.doneAt + VERIFY_TIMEOUT : p.startedAt + TASK_TIMEOUT)) {
      this.failRobotMove(p.taskId, 'TASK_OR_CAMERA_VERIFY_TIMEOUT');
    }
  }

  sideName(side) { return side === Xiangqi.RED ? 'Đỏ' : 'Đen'; }

  setExecutionMode(mode) {
    if (!['simulation', 'hardware'].includes(mode)) throw new Error('executionMode must be simulation or hardware');
    if (mode === this.executionMode) return;
    if (this.pendingRobotMove || this.pendingSimulationSync || ['ROBOT_TASK_PENDING', 'ROBOT_MOVING', 'VERIFYING', 'SYNCING_BOARD'].includes(this.state.gameStatus)) {
      throw new Error('Không thể đổi chế độ khi còn robot task hoặc đồng bộ bàn cờ chưa hoàn tất');
    }
    const previousMode = this.executionMode;
    if (previousMode === 'hardware' && mode === 'simulation' && this.hardwareReserved) {
      throw new Error('Hãy DISARM UR3e và chờ robot xác nhận DISARMED trước khi chuyển về Simulation.');
    }

    this.executionMode = mode;
    if (mode === 'hardware') { this.cameraInputEnabled = true; this.state.cameraInputEnabled = true; this.cameraBaselineEstablished = false; }
    this.armState = 'DISARMED';
    this.robotArmPending = false;
    this.state.executionMode = mode;

    this.state.robotStatus = mode === 'simulation'
      ? 'SIMULATOR_READY'
      : (this.robotHealth?.ready ? 'READY_TO_ARM' : (this.robotHealth?.connected ? 'NOT_READY' : 'ROBOT_DISCONNECTED'));
    this.state.gameStatus = this.state.currentTurn === this.humanSide
      ? 'HUMAN_TURN'
      : (mode === 'simulation' ? 'ROBOT_THINKING' : 'WAITING_FOR_HARDWARE_ARM');
    this.state.lastError = null;

    this.broadcast({ type: 'EXECUTION_MODE_CHANGED', executionMode: mode, hardwareArmed: false });
    this.emitState();
    if (mode === 'simulation' && this.state.currentTurn === this.robotSide) this.startRobotTurn();
  }

  setCameraInputEnabled(enabled) {
    if (this.executionMode !== 'simulation') throw new Error('Camera input toggle chỉ áp dụng ở Simulation; Hardware luôn dùng camera.');
    if (this.pendingRobotMove || ['ROBOT_TASK_PENDING', 'ROBOT_MOVING', 'ROBOT_THINKING', 'VERIFYING'].includes(this.state.gameStatus)) {
      throw new Error('Không thể đổi nguồn nhập khi robot đang thực hiện lượt.');
    }

    this.cameraInputEnabled = enabled === true;
    this.state.lastError = null;

    if (!this.cameraInputEnabled) {
      this.pendingSimulationSync = null;
      this.state.gameStatus = this.state.currentTurn === this.humanSide ? 'HUMAN_TURN' : 'ROBOT_THINKING';
      this.state.robotStatus = 'SIMULATOR_READY';
      this.broadcast({ type: 'SIMULATION_SYNC_SKIPPED', message: 'Đã tắt camera input; dashboard sẽ điều khiển bàn cờ mô phỏng.' });
      this.broadcast({ type: 'CAMERA_INPUT_CHANGED', enabled: false });
      this.emitState();
      if (this.state.currentTurn === this.robotSide) this.startRobotTurn();
      return;
    }

    const camera = this.getCameraClient();
    if (camera) {
      this.cameraBaselineEstablished = false;
      this.pendingSimulationSync = {
        expectedBoard: Xiangqi.cloneBoard(this.state.board),
        reason: 'CAMERA_INPUT_ENABLED'
      };
      this.state.gameStatus = 'SYNCING_BOARD';
      this.state.robotStatus = 'WAITING_FOR_BOARD_SYNC';
      this.broadcast({ type: 'SIMULATION_SYNC_REQUIRED', reason: 'CAMERA_INPUT_ENABLED', message: 'Đưa bàn cờ vật lý về đúng trạng thái đang hiển thị trên dashboard để bắt đầu nhận diện.' });
    } else {
      this.cameraBaselineEstablished = false;
      this.pendingSimulationSync = null;
      this.state.gameStatus = this.state.currentTurn === this.humanSide ? 'HUMAN_TURN' : 'ROBOT_THINKING';
      this.state.robotStatus = 'SIMULATOR_READY';
    }
    this.broadcast({ type: 'CAMERA_INPUT_CHANGED', enabled: true });
    this.emitState();
    if (!camera && this.state.currentTurn === this.robotSide) this.startRobotTurn();
  }

  armHardware(approved) {
    if (this.executionMode !== 'hardware') throw new Error('Chỉ có thể ARM ở chế độ Hardware.');
    if (approved !== true) throw new Error('Cần xác nhận khu vực làm việc đã an toàn.');
    if (this.pendingRobotMove || ['ERROR','FINISHED'].includes(this.state.gameStatus)) throw new Error('Khôi phục task lỗi hoặc bắt đầu ván mới trước khi ARM.');
    if (this.hardwareArmed && !this.robotDisarmPending) return;
    if (this.armState === 'UNKNOWN') throw new Error('Trạng thái quyền robot chưa rõ; cần DISARM được xác nhận.');
    if (this.robotArmPending) throw new Error('Đang chờ robot xác nhận ARM.');
    if (this.robotDisarmPending) throw new Error('Đang chờ robot xác nhận DISARM.');
    if (!this.getRobotClient()) throw new Error('Robot client chưa kết nối.');
    if (!this.robotClientReady || !this.robotCapabilities.pick_place) {
      const reasons = this.robotHealth?.reasons || ['Robot chưa gửi trạng thái READY'];
      throw new Error('UR3e chưa đủ điều kiện ARM: ' + reasons.join('; '));
    }
    if (!this.getCameraClient()) throw new Error('Camera client chưa kết nối; Hardware cần camera để xác minh nước đi.');
    const cameraAgeMs = this.latestVisionReceivedAt ? Date.now() - this.latestVisionReceivedAt : Infinity;
    const cameraMaxAgeMs = Number(process.env.CAMERA_SNAPSHOT_MAX_AGE_MS || 12000);
    if (cameraAgeMs > cameraMaxAgeMs) {
      throw new Error(`Không thể ARM: snapshot camera đã cũ (${Math.round(cameraAgeMs / 1000)} giây). Chờ snapshot mới.`);
    }
    if (!this.verifiedTaskBoardMatches(this.state.board)) {
      throw new Error('Không thể ARM: snapshot camera chưa khớp bàn cờ trên dashboard. Hãy đồng bộ bàn vật lý trước.');
    }

    // Two-stage ARM: the local bridge reserves the device pair, then acknowledges
    // ROBOT_ARMED. This grants task admission, not RTDE motion or a route.
    this.cameraBaselineEstablished = true;
    this.robotArmPending = true;
    this.state.robotStatus = 'ARMING';
    this.state.gameStatus = 'WAITING_FOR_HARDWARE_ARM';
    this.sendToRole('robot', { type: 'ARM_ROBOT_CONTROLLER' });
    this.broadcast({ type: 'HARDWARE_ARMING', message: 'Đang xin quyền thực thi chu trình gắp đặt có giám sát; chưa gửi chuyển động.' });
    this.emitState();
  }

  handleRobotReady(data = {}) {
    this.robotClientReady = data.task_ready === true && data.executor_available === true && data.ready === true && data.connected === true && data.protocol === HARDWARE_PROTOCOL;
    const capabilities = data.capabilities || {};
    this.robotCapabilities = {
      rtde_motion_control: capabilities.rtde_motion_control === true,
      gripper_control: data.protocol === HARDWARE_PROTOCOL && capabilities.gripper_control === true,
      pick_place: data.protocol === HARDWARE_PROTOCOL && data.executor_available === true && capabilities.pick_place === true,
      capture: data.protocol === HARDWARE_PROTOCOL && data.executor_available === true && capabilities.pick_place === true && capabilities.capture === true
    };
    this.robotHealth = {
      ready: this.robotClientReady,
      device_ready: data.device_ready === true,
      application_ready: data.ready === true,
      executor_available: data.executor_available === true,
      executor_reason: typeof data.executor_reason === 'string' ? data.executor_reason : null,
      capture_reason: typeof data.capture_reason === 'string' ? data.capture_reason : null,
      connected: typeof data.connected === 'boolean' ? data.connected : null,
      robot_ip: data.robot_ip || null,
      backend: data.backend || 'ur_rtde',
      armed: typeof data.armed === 'boolean' ? data.armed : null,
      capabilities: { ...this.robotCapabilities },
      reasons: Array.isArray(data.reasons) ? data.reasons.slice(0, 20) : [],
      status: data.status || null
    };

    // The completed physical task is waiting for post-task camera evidence, not a new motion permit.
    if (this.executionMode === 'hardware' && this.pendingRobotMove?.robotDone && this.state.gameStatus === 'VERIFYING') {
      this.broadcast({ type: 'ROBOT_READY', ...this.robotHealth });
      this.emitState(); return;
    }
    if (!this.robotClientReady && this.executionMode === 'hardware') {
      if (this.robotArmPending) {
        this.robotArmPending = false;
        this.robotDisarmPending = true;
        this.armState = 'UNKNOWN';

        this.sendToRole('robot', { type: 'DISARM_ROBOT_CONTROLLER' });
        this.state.robotStatus = 'DISARMING_NOT_READY';
        if (this.state.gameStatus !== 'FINISHED') this.state.gameStatus = 'WAITING_FOR_HARDWARE_ARM';
        this.state.lastError = (this.robotHealth.reasons || []).join('; ') || 'Robot không còn READY trong lúc ARM';
      }
      if (this.pendingRobotMove) {
        this.failRobotMove(this.pendingRobotMove.taskId, 'ROBOT_NOT_READY_DURING_GAME');
      } else if (this.hardwareReserved && !this.robotDisarmPending) {
        this.robotDisarmPending = true;
        this.armState = 'UNKNOWN';
        this.sendToRole('robot', { type: 'DISARM_ROBOT_CONTROLLER' });
        this.state.robotStatus = 'DISARMING_NOT_READY';
        if (this.state.gameStatus !== 'FINISHED') this.state.gameStatus = 'WAITING_FOR_HARDWARE_ARM';
      }
    } else if (this.executionMode === 'hardware' && !this.hardwareReserved) {
      this.state.robotStatus = this.robotClientReady ? 'READY_TO_ARM' : 'NOT_READY';
    }

    this.broadcast({ type: 'ROBOT_READY', ...this.robotHealth });
    this.emitState();
  }

  handleRobotArmed(data = {}) {
    if (!this.robotArmPending || this.executionMode !== 'hardware') return;
    const cameraAgeMs = this.latestVisionReceivedAt ? Date.now() - this.latestVisionReceivedAt : Infinity;
    const cameraMaxAgeMs = Number(process.env.CAMERA_SNAPSHOT_MAX_AGE_MS || 12000);
    const handshakeStillValid = Boolean(
      data.armed === true && this.state.gameStatus !== 'FINISHED' && !this.robotDisarmPending && this.getRobotClient() && this.robotClientReady && this.getCameraClient() &&
      (!data.robot_ip || !this.robotHealth?.robot_ip || data.robot_ip === this.robotHealth.robot_ip) &&
      cameraAgeMs <= cameraMaxAgeMs &&
      this.verifiedTaskBoardMatches(this.state.board) && this.robotCapabilities.pick_place
    );
    if (!handshakeStillValid) {
      this.robotArmPending = false;
      this.robotDisarmPending = true;
      this.armState = 'UNKNOWN';

      this.state.robotStatus = 'ARM_REJECTED_DISARMING';
      if (this.state.gameStatus !== 'FINISHED') this.state.gameStatus = 'WAITING_FOR_HARDWARE_ARM';
      this.state.lastError = 'ARM ACK đến nhưng camera/robot readiness hoặc board snapshot không còn hợp lệ; chờ xác nhận DISARM.';
      this.sendToRole('robot', { type: 'DISARM_ROBOT_CONTROLLER' });
      this.broadcast({ type: 'HARDWARE_ARM_FAILED', message: this.state.lastError });
      this.emitState();
      return;
    }
    this.robotArmPending = false;
    this.robotDisarmPending = false;
    this.armState = 'ARMED';
    if (this.robotHealth) this.robotHealth.armed = true;

    this.state.robotStatus = this.robotCapabilities.pick_place ? 'READY' : 'COMMISSIONING_REQUIRED';
    this.broadcast({ type: 'HARDWARE_ARMED', armState: this.armState, hardwareReserved: this.hardwareReserved, hardwareArmed: true, robot_ip: data.robot_ip || this.robotHealth?.robot_ip, capabilities: { ...this.robotCapabilities } });
    if (this.state.currentTurn === this.robotSide) {
      this.state.gameStatus = 'ROBOT_THINKING';
      this.emitState();
      this.startRobotTurn();
    } else {
      this.state.gameStatus = 'HUMAN_TURN';
      this.emitState();
    }
  }

  handleRobotArmFailed(data = {}) {
    if (!this.robotArmPending || this.robotDisarmPending || this.armState === 'UNKNOWN') return;
    this.robotArmPending = false;
    this.armState = 'DISARMED';

    this.state.robotStatus = 'ARM_FAILED';
    if (this.state.gameStatus !== 'FINISHED') this.state.gameStatus = 'WAITING_FOR_HARDWARE_ARM';
    this.state.lastError = String(data.message || 'ROBOT_ARM_FAILED');
    this.broadcast({ type: 'HARDWARE_ARM_FAILED', message: this.state.lastError });
    this.emitState();
  }

  handleRobotDisarmed(data = {}) {
    if (data.armed !== false || !this.robotDisarmPending) return;
    this.robotArmPending = false;
    this.robotDisarmPending = false;
    this.armState = 'DISARMED';
    if (this.robotHealth) this.robotHealth.armed = false;

    if (this.executionMode === 'hardware' && !this.pendingRobotMove) {
      this.state.robotStatus = 'DISARMED';
      if (!['ERROR', 'FINISHED'].includes(this.state.gameStatus)) {
        if (!this.getCameraClient()) this.state.gameStatus = 'WAITING_FOR_CAMERA';
        else if (this.state.currentTurn === this.robotSide) this.state.gameStatus = 'WAITING_FOR_HARDWARE_ARM';
      }
    }
    this.broadcast({ type: 'HARDWARE_ARMED', armState: this.armState, hardwareReserved: this.hardwareReserved, hardwareArmed: false, acknowledged: true, message: data.message || '' });
    this.emitState();
  }

  handleRobotDisarmFailed(data = {}) {
    // A failed DISARM means we cannot claim the controller is safely disarmed.
    // Keep the hardware latch asserted and block all further moves until a
    // deliberate recovery/physical inspection is completed.
    this.armState = 'UNKNOWN';
    this.robotArmPending = false;
    this.robotDisarmPending = false;

    this.state.robotStatus = 'DISARM_FAILED';
    this.state.gameStatus = 'ERROR';
    this.state.lastError = String(data.message || 'ROBOT_DISARM_FAILED');
    this.robotClientReady = false;
    if (this.robotHealth) {
      this.robotHealth.ready = false;
      this.robotHealth.armed = null;
      this.robotHealth.reasons = [...(this.robotHealth.reasons || []), this.state.lastError].slice(0, 20);
    }
    this.broadcast({ type: 'HARDWARE_DISARM_FAILED', message: this.state.lastError });
    this.emitState();
  }

  disarmHardware() {
    if (this.executionMode === 'hardware' && ['ROBOT_TASK_PENDING', 'ROBOT_MOVING', 'VERIFYING'].includes(this.state.gameStatus)) {
      throw new Error('Robot đang trong task. Dùng nút Emergency Stop vật lý; DISARM không phải lệnh dừng chuyển động.');
    }
    if (this.executionMode !== 'hardware') return;
    if (this.robotDisarmPending) throw new Error('Đang chờ robot xác nhận DISARM.');
    if (!this.getRobotClient()) throw new Error('Robot client không kết nối; không thể xác nhận DISARM qua server. Kiểm tra robot trực tiếp.');
    if (!this.hardwareReserved) {
      this.state.robotStatus = 'DISARMED';
      this.emitState();
      return;
    }
    this.robotDisarmPending = true;
    this.armState = 'UNKNOWN';
    this.state.robotStatus = 'DISARMING';
    this.state.lastError = null;
    this.sendToRole('robot', { type: 'DISARM_ROBOT_CONTROLLER' });
    this.broadcast({ type: 'HARDWARE_DISARMING', message: 'Đang chờ xác nhận thu hồi quyền phiên game; không phải lệnh dừng chuyển động.' });
    this.emitState();
  }

  handleHardwareClientDisconnect(role) {
    const armWasPending = this.robotArmPending;
    if (role === 'camera') { this.cameraBaselineEstablished = false; this.latestVisionHardware = false; this.latestVisionYolo = false; this.latestVisionBoard = null; this.latestVisionReceivedAt = 0; this.latestVisionCapturedAt = 0; }
    if (role === 'robot') {
      this.robotClientReady = false;
      this.robotCapabilities = { rtde_motion_control: false, gripper_control: false, pick_place: false, capture: false };
      this.robotHealth = null;
      this.robotArmPending = false;
      // Lost ACK cannot remain pending forever; the armed/unknown latch remains.
      this.robotDisarmPending = false;
    }
    if (this.executionMode !== 'hardware') {
      if (role === 'camera' && this.pendingSimulationSync) {
        this.pendingSimulationSync = null;
        this.state.gameStatus = this.state.currentTurn === this.humanSide ? 'HUMAN_TURN' : 'ROBOT_THINKING';
        this.state.robotStatus = 'SIMULATOR_READY';
        this.broadcast({ type: 'SIMULATION_CAMERA_DISCONNECTED', message: 'Camera mất kết nối trong lúc đồng bộ. Có thể tắt Camera input để chơi bằng dashboard.' });
        this.emitState();
        if (this.state.currentTurn === this.robotSide) this.startRobotTurn();
      }
      return;
    }

    if (this.pendingRobotMove && (role === 'robot' || role === 'camera')) {
      this.pendingRobotMove.failedAt = Date.now();
      if (role === 'camera') this.sendToRole('robot', { type: 'STOP_ROBOT_MOTION', reason: 'CAMERA_DISCONNECTED' });
      this.armState = 'UNKNOWN';

      this.state.gameStatus = 'ERROR';
      this.state.lastError = `${role.toUpperCase()}_CLIENT_DISCONNECTED_DURING_TASK`;
      if (role === 'camera') {
        this.robotDisarmPending = true;
        this.armState = 'UNKNOWN';
        this.sendToRole('robot', { type: 'DISARM_ROBOT_CONTROLLER' });
      }
    } else if (role === 'camera') {
      this.state.gameStatus = 'WAITING_FOR_CAMERA';
      if (this.hardwareReserved && !this.robotDisarmPending && this.getRobotClient()) {
        this.robotDisarmPending = true;
        this.armState = 'UNKNOWN';
        this.sendToRole('robot', { type: 'DISARM_ROBOT_CONTROLLER' });
        this.state.robotStatus = 'DISARMING';
      } else if (!this.hardwareReserved) {
        this.state.robotStatus = 'DISARMED';
      }
    } else if (role === 'robot' && (this.hardwareReserved || armWasPending)) {
      // A lost command channel cannot prove the physical controller has stopped.
      this.armState = 'UNKNOWN';

      this.state.gameStatus = 'ERROR';
      this.state.robotStatus = 'ROBOT_CONNECTION_LOST_ARM_UNKNOWN';
      this.state.lastError = 'Robot client disconnected. Inspect the pendant and use the physical E-stop if motion is not safe.';
    }
    this.broadcast({ type: 'HARDWARE_ARMED', armState: this.armState, hardwareReserved: this.hardwareReserved, hardwareArmed: this.hardwareArmed, acknowledged: false });
    this.emitState();
  }

  reset(options = {}) {
    if (['ROBOT_TASK_PENDING', 'ROBOT_MOVING', 'VERIFYING'].includes(this.state.gameStatus)) {
      throw new Error('Không thể reset khi robot đang hoạt động hoặc chờ xác minh.');
    }
    if (this.pendingRobotMove) throw new Error('Vẫn còn robot task chưa kết thúc.');
    if (this.executionMode === 'hardware' && !this.hardwareBoardMatches(Xiangqi.INITIAL_BOARD)) {
      throw new Error('Hardware reset chỉ được phép khi camera xác nhận bàn cờ vật lý đã trở về trạng thái ban đầu.');
    }

    if (this.executionMode === 'hardware' && this.hardwareReserved) {
      throw new Error('Hãy DISARM UR3e trước khi reset.');
    }
    if (options.humanSide !== undefined) {
      if (!SIDES.has(options.humanSide)) throw new Error('humanSide phải là r hoặc b');
      this.humanSide = options.humanSide;
    }
    if (options.firstTurn !== undefined) {
      if (!SIDES.has(options.firstTurn)) throw new Error('firstTurn phải là r hoặc b');
      this.firstTurn = options.firstTurn;
    }
    if (options.difficulty !== undefined) {
      if (!DIFFICULTIES.has(options.difficulty)) throw new Error('difficulty phải là easy, medium hoặc hard');
      this.difficulty = options.difficulty;
    }
    this.robotSide = Xiangqi.otherSide(this.humanSide);
    this.latestVisionBoard = null;
    this.latestVisionReceivedAt = 0;
    this.latestVisionSequence = null;
    this.cameraBaselineEstablished = false;
    this.pendingRobotMove = null;
    this.pendingSimulationSync = null;
    if (this.executionMode === 'hardware' && this.hardwareReserved) {
      throw new Error('Hãy DISARM UR3e và chờ ROBOT_DISARMED trước khi reset ván Hardware.');
    }
    this.armState = 'DISARMED';
    this.robotArmPending = false;
    this.robotDisarmPending = false;
    // Robot connection/readiness is independent of a chess-game reset.
    this.state = this.makeInitialState();

    if (this.executionMode === 'hardware') {
      this.state.robotStatus = 'DISARMED';
      this.state.gameStatus = 'WAITING_FOR_CAMERA';
    } else if (this.cameraInputEnabled && this.getCameraClient()) {
      this.pendingSimulationSync = { expectedBoard: Xiangqi.cloneBoard(this.state.board), reason: 'NEW_GAME' };
      this.state.gameStatus = 'SYNCING_BOARD';
      this.state.robotStatus = 'WAITING_FOR_BOARD_SYNC';
      this.broadcast({ type: 'SIMULATION_SYNC_REQUIRED', reason: 'NEW_GAME', message: 'Ván mới: camera cần xác nhận bàn vật lý ở đúng vị trí ban đầu trước khi bắt đầu.' });
    }

    this.broadcast({
      type: 'GAME_SETTINGS', humanSide: this.humanSide, robotSide: this.robotSide,
      firstTurn: this.firstTurn, difficulty: this.difficulty
    });
    this.emitState();

    if (this.executionMode === 'simulation' && !this.pendingSimulationSync && this.state.currentTurn === this.robotSide) {
      this.startRobotTurn();
    }
  }

  startFromCamera(options = {}) {
    if (this.executionMode === 'hardware' && this.hardwareReserved) {
      throw new Error('Hãy DISARM UR3e và chờ xác nhận DISARMED trước khi nhập thế cờ mới từ camera.');
    }
    if (this.pendingRobotMove || ['ROBOT_TASK_PENDING', 'ROBOT_MOVING', 'VERIFYING'].includes(this.state.gameStatus)) {
      throw new Error('Không thể bắt đầu thế cờ mới khi robot đang thực hiện hoặc xác minh task.');
    }
    if (!this.getCameraClient()) {
      throw new Error('Camera chưa kết nối. Hãy chạy app.py và chờ camera gửi snapshot ổn định.');
    }
    if (!this.latestVisionBoard || !this.latestVisionReceivedAt) {
      throw new Error('Chưa nhận được snapshot camera. Kiểm tra D435i đã kết nối và chờ nhận diện bàn cờ.');
    }
    const ageMs = Date.now() - this.latestVisionReceivedAt;
    const maxAgeMs = Number(process.env.CAMERA_SNAPSHOT_MAX_AGE_MS || 12000);
    if (ageMs > maxAgeMs) {
      throw new Error(`Snapshot camera đã cũ (${Math.round(ageMs / 1000)} giây). Hãy chờ snapshot mới rồi thử lại.`);
    }

    const knownCells = Xiangqi.knownCellCount(this.latestVisionBoard);
    if (knownCells !== Xiangqi.ROWS * Xiangqi.COLS || !Xiangqi.isValidBoard(this.latestVisionBoard)) {
      throw new Error(`Không thể khởi tạo từ bàn camera: mới nhận diện rõ ${knownCells}/90 ô. Cần nhận diện đủ 90 ô, không còn UNKNOWN, trước khi bắt đầu.`);
    }

    const humanSide = options.humanSide ?? this.humanSide;
    const firstTurn = options.firstTurn ?? this.firstTurn;
    const difficulty = options.difficulty ?? this.difficulty;
    if (!SIDES.has(humanSide)) throw new Error('humanSide phải là r hoặc b');
    if (!SIDES.has(firstTurn)) throw new Error('firstTurn phải là r hoặc b (bên đang tới lượt đi)');
    if (!DIFFICULTIES.has(difficulty)) throw new Error('difficulty phải là easy, medium hoặc hard');

    if (this.executionMode === 'hardware' && !this.hardwareBoardMatches(this.latestVisionBoard)) throw new Error('Cần ảnh hardware đủ 90 ô mới và ổn định.');
    const importedBoard = Xiangqi.cloneBoard(this.latestVisionBoard);
    const validation = Xiangqi.validateStartingPosition(importedBoard, firstTurn);
    if (!validation.valid) throw new Error(`Thế cờ camera không hợp lệ: ${validation.message}`);

    // Apply all settings only after the camera position has passed validation.
    this.humanSide = humanSide;
    this.robotSide = Xiangqi.otherSide(humanSide);
    this.firstTurn = firstTurn;
    this.difficulty = difficulty;
    this.cameraInputEnabled = true;
    this.pendingSimulationSync = null;
    this.pendingRobotMove = null;
    this.cameraBaselineEstablished = true;
    this.armState = 'DISARMED';

    this.state = this.makeInitialState(importedBoard);
    this.state.positionSource = 'CAMERA';
    this.state.importedVisionSequence = this.latestVisionSequence;
    this.state.currentTurn = firstTurn;
    this.state.gameStatus = firstTurn === humanSide
      ? 'HUMAN_TURN'
      : (this.executionMode === 'hardware' ? 'WAITING_FOR_HARDWARE_ARM' : 'ROBOT_THINKING');
    this.state.robotStatus = this.executionMode === 'simulation' ? 'SIMULATOR_READY' : 'DISARMED';
    this.state.cameraInputEnabled = true;


    this.broadcast({
      type: 'GAME_STARTED_FROM_CAMERA',
      sequence: this.latestVisionSequence,
      knownCells,
      humanSide,
      robotSide: this.robotSide,
      firstTurn,
      difficulty,
      legalMoveCount: validation.legalMoveCount,
      terminal: validation.terminal === true,
      message: 'Đã lấy thế cờ hiện tại từ camera làm vị trí bắt đầu. Lịch sử trước thời điểm nhập thế cờ không có trong dữ liệu camera.'
    });
    this.broadcast({
      type: 'GAME_SETTINGS', humanSide, robotSide: this.robotSide,
      firstTurn, difficulty
    });
    this.emitState();

    if (validation.terminal) {
      this.finishGame(validation.winner);
      return;
    }

    if (this.executionMode === 'simulation' && firstTurn === this.robotSide) {
      this.startRobotTurn();
    }
  }

  handleVisionSnapshot(board, metadata = {}) {
    if (!Xiangqi.isValidObservedBoard(board) || Xiangqi.knownCellCount(board) < 72) {
      this.broadcast({ type: 'VISION_REJECTED', reason: 'INSUFFICIENT_OR_INVALID_BOARD', sequence: metadata.sequence ?? null, knownCells: Xiangqi.knownCellCount(board) });
      return;
    }
    if (this.executionMode === 'hardware' && (metadata.hardwareVerified !== true || !Number.isFinite(metadata.timestamp) || metadata.timestamp > Date.now()+1000 || metadata.timestamp <= this.latestVisionCapturedAt || Date.now()-metadata.timestamp > MAX_CAMERA_AGE || Xiangqi.knownCellCount(board) !== 90)) return;
    this.latestVisionHardware = metadata.hardwareVerified === true && Number.isFinite(metadata.timestamp) && Xiangqi.knownCellCount(board) === 90;
    this.latestVisionYolo = this.latestVisionHardware && metadata.yoloVerified === true;
    this.latestVisionCapturedAt = metadata.timestamp || 0;
    this.latestVisionBoard = Xiangqi.cloneBoard(board);
    this.latestVisionReceivedAt = Date.now();
    this.latestVisionSequence = metadata.sequence ?? null;
    this.broadcast({
      type: 'VISION_PREVIEW', board,
      sequence: metadata.sequence ?? null,
      timestamp: metadata.timestamp ?? Date.now(),
      stable: metadata.stable === true,
      knownCells: Xiangqi.knownCellCount(board),
      yoloVerified: this.latestVisionYolo,
      source: 'camera'
    });

    if (this.executionMode === 'hardware') {
      this.handleHardwareVision(board);
      return;
    }
    if (this.cameraInputEnabled) this.handleSimulationVision(board);
  }

  handleSimulationVision(observedBoard) {
    if (this.pendingSimulationSync) {
      const pendingMatches = this.pendingSimulationSync.move
        ? Xiangqi.boardMatchesMoveObservation(this.pendingSimulationSync.expectedBoard, observedBoard, this.pendingSimulationSync.move)
        : Xiangqi.boardMatchesObservation(this.pendingSimulationSync.expectedBoard, observedBoard);
      if (pendingMatches) {
        const reason = this.pendingSimulationSync.reason;
        this.pendingSimulationSync = null;
        this.cameraBaselineEstablished = true;
        this.state.lastError = null;
        this.broadcast({ type: 'SIMULATION_BOARD_SYNCED', reason, message: 'Camera xác nhận bàn vật lý khớp bàn mô phỏng.' });
        if (this.state.currentTurn === this.robotSide) {
          this.state.gameStatus = 'ROBOT_THINKING';
          this.state.robotStatus = 'SIMULATOR_READY';
          this.emitState();
          this.startRobotTurn();
        } else {
          this.state.gameStatus = 'HUMAN_TURN';
          this.state.robotStatus = 'SIMULATOR_READY';
          this.emitState();
        }
      } else {
        this.broadcast({ type: 'SIMULATION_SYNC_PENDING', message: 'Bàn thật chưa khớp bàn mô phỏng. Hãy kiểm tra hướng bàn cờ, quân bị ăn và vị trí các quân.' });
      }
      return;
    }

    if (!this.cameraBaselineEstablished) {
      if (Xiangqi.boardMatchesObservation(this.state.board, observedBoard)) {
        this.cameraBaselineEstablished = true;
        if (this.state.currentTurn === this.robotSide && this.state.gameStatus !== 'ROBOT_MOVING') {
          this.state.gameStatus = 'ROBOT_THINKING';
          this.emitState();
          this.startRobotTurn();
        }
      } else {
        this.pendingSimulationSync = { expectedBoard: Xiangqi.cloneBoard(this.state.board), reason: 'CAMERA_CONNECTED' };
        this.state.gameStatus = 'SYNCING_BOARD';
        this.state.robotStatus = 'WAITING_FOR_BOARD_SYNC';
        this.broadcast({ type: 'SIMULATION_SYNC_REQUIRED', reason: 'CAMERA_CONNECTED', message: 'Snapshot đầu tiên chưa khớp bàn mô phỏng. Hãy đồng bộ bàn vật lý hoặc bắt đầu ván mới sau khi xếp bàn đúng.' });
        this.emitState();
      }
      return;
    }

    if (this.state.gameStatus !== 'HUMAN_TURN' || this.state.currentTurn !== this.humanSide) return;
    if (Xiangqi.boardMatchesObservation(this.state.board, observedBoard)) return;

    const inferred = Xiangqi.inferSingleMoveObserved(this.state.board, observedBoard, this.humanSide, 72);
    if (inferred.status !== 'MATCH') {
      this.broadcast({
        type: 'VISION_MOVE_REJECTED', reason: inferred.status,
        candidateCount: inferred.candidates.length, knownCells: inferred.knownCells ?? Xiangqi.knownCellCount(observedBoard),
        message: inferred.status === 'AMBIGUOUS'
          ? 'Có nhiều nước đi phù hợp; tăng độ ổn định nhận diện hoặc kiểm tra các ô đang bị khuất.'
          : inferred.status === 'INSUFFICIENT_OBSERVATIONS'
            ? 'Chưa đủ ô được nhận diện rõ. Giữ camera thấy trọn bàn cờ và chờ thêm frame ổn định.'
            : 'Snapshot không khớp một nước đi hợp lệ. Kiểm tra hướng bàn cờ và nhãn quân.'
      });
      return;
    }
    this.commitHumanMove(inferred.move, 'camera-simulation');
  }

  handleHardwareVision(observedBoard) {
    if (this.state.gameStatus === 'ERROR' || this.state.gameStatus === 'FINISHED') return;
    const pending = this.pendingRobotMove;
    if (pending) {
      if (pending.robotDone && this.latestVisionCapturedAt > pending.doneAt && this.verifiedTaskBoardMatches(pending.expectedBoard)) {
        pending.cameraVerified = true;
        this.broadcast({ type: 'ROBOT_BOARD_VERIFIED', taskId: pending.taskId });
        if (pending.robotDone) this.commitRobotMove();
      }
      // Intermediate board states (piece lifted, captured piece removed, hand/gripper occlusion) are ignored.
      return;
    }

    if (!this.cameraBaselineEstablished) {
      if (this.hardwareBoardMatches()) {
        this.cameraBaselineEstablished = true;
        this.state.gameStatus = this.state.currentTurn === this.humanSide
          ? 'HUMAN_TURN'
          : (this.hardwareArmed ? 'ROBOT_THINKING' : 'WAITING_FOR_HARDWARE_ARM');
        this.state.robotStatus = this.hardwareArmed ? 'READY' : 'DISARMED';
        this.broadcast({ type: 'HARDWARE_BOARD_READY', message: 'Camera đã xác nhận trạng thái bàn cờ.' });
        this.emitState();
        if (this.state.currentTurn === this.robotSide && this.hardwareArmed) this.startRobotTurn();
      } else {
        this.broadcast({ type: 'HARDWARE_BOARD_MISMATCH', message: 'Bàn cờ camera chưa khớp trạng thái server. Cần đồng bộ trước khi ARM.' });
      }
      return;
    }

    if (this.state.gameStatus === 'WAITING_FOR_CAMERA' && this.state.currentTurn === this.robotSide && this.hardwareArmed && this.verifiedTaskBoardMatches(this.state.board)) { this.startRobotTurn(); return; }
    if (this.state.gameStatus !== 'HUMAN_TURN' || this.state.currentTurn !== this.humanSide) return;
    // Do not gate ingestion of the human's physical move on RTDE READY/ARM.
    // Robot readiness only gates the robot's own reply. Otherwise a missing
    // TCP/payload/workspace commissioning item would freeze Camera 1 -> Game
    // Manager synchronization, even though the human move is fully observable.
    if (Xiangqi.boardMatchesObservation(this.state.board, observedBoard)) return;

    const inferred = Xiangqi.inferSingleMoveObserved(this.state.board, observedBoard, this.humanSide, this.executionMode === 'hardware' ? 90 : 72);
    if (inferred.status !== 'MATCH') {
      this.broadcast({
        type: 'VISION_MOVE_REJECTED', reason: inferred.status,
        candidateCount: inferred.candidates.length,
        knownCells: inferred.knownCells ?? Xiangqi.knownCellCount(observedBoard),
        message: inferred.status === 'AMBIGUOUS'
          ? 'Có nhiều nước đi hợp lệ phù hợp với snapshot camera.'
          : inferred.status === 'INSUFFICIENT_OBSERVATIONS'
            ? 'Không đủ ô nhận diện rõ để xác nhận nước đi.'
            : 'Snapshot không tương ứng với một nước đi hợp lệ.'
      });
      return;
    }
    this.commitHumanMove(inferred.move, 'camera');
  }

  handleDashboardMove(from, to) {
    if (this.executionMode !== 'simulation') throw new Error('Dashboard move chỉ dùng trong Simulation; Hardware nhận nước đi từ camera.');
    if (this.cameraInputEnabled && this.getCameraClient()) throw new Error('Camera input đang bật. Hãy di chuyển quân trên bàn thật hoặc tắt Camera input.');
    if (this.pendingSimulationSync) throw new Error('Hãy đồng bộ bàn cờ vật lý với bàn mô phỏng trước khi đi tiếp.');
    if (this.state.gameStatus !== 'HUMAN_TURN' || this.state.currentTurn !== this.humanSide) throw new Error('Chưa đến lượt người chơi.');
    this.validateCoordinates(from, to);
    const selectedPiece = this.state.board[from.r][from.c];
    if (!selectedPiece || selectedPiece[0] !== this.humanSide) throw new Error('Ô nguồn không có quân thuộc phe người chơi.');
    const allowed = Xiangqi.legalMovesForPiece(this.state.board, from.r, from.c);
    if (!allowed.some(m => m.r === to.r && m.c === to.c)) throw new Error('Nước đi không hợp lệ.');
    this.commitHumanMove({ from, to }, 'dashboard');
  }

  validateCoordinates(from, to) {
    for (const p of [from, to]) {
      if (!p || !Number.isInteger(p.r) || !Number.isInteger(p.c) || p.r < 0 || p.r >= 10 || p.c < 0 || p.c >= 9) {
        throw new Error('Tọa độ from/to không hợp lệ.');
      }
    }
    if (from.r === to.r && from.c === to.c) throw new Error('Ô nguồn và ô đích phải khác nhau.');
  }

  commitHumanMove(move, source) {
    const piece = this.state.board[move.from.r][move.from.c];
    if (!piece || piece[0] !== this.humanSide) {
      throw new Error(`Từ chối nước đi người chơi: quân nguồn phải thuộc phe ${this.sideName(this.humanSide)}.`);
    }
    const legalMoves = Xiangqi.legalMovesForPiece(this.state.board, move.from.r, move.from.c);
    if (!legalMoves.some(item => item.r === move.to.r && item.c === move.to.c)) {
      throw new Error('Nước đi của người chơi không hợp lệ.');
    }
    const captured = this.state.board[move.to.r][move.to.c];
    this.state.board = Xiangqi.applyMove(this.state.board, move.from, move.to);
    this.state.lastMove = { from: move.from, to: move.to, piece, captured, by: 'HUMAN' };
    this.state.moveHistory.push({ ...this.state.lastMove, revision: this.state.revision + 1, source, timestamp: Date.now() });
    this.state.currentTurn = this.robotSide;
    this.state.revision += 1;
    this.state.lastError = null;

    if (Xiangqi.allLegalMoves(this.state.board, this.robotSide).length === 0) {
      this.finishGame(this.humanSide);
      return;
    }

    // Human-side camera moves must be committed independently of robot
    // readiness. A NOT_READY RTDE heartbeat is not a reason to discard the
    // player's valid move. Without a commissioned capability, record the human move but do not dispatch.
    if (this.executionMode === 'hardware' && !this.robotCapabilities.pick_place) {
      this.state.gameStatus = 'WAITING_FOR_PICK_PLACE_CAPABILITY';
      this.state.robotStatus = 'COMMISSIONING_REQUIRED';
      this.state.lastError = 'Đã ghi nhận nước đi của người chơi. ' + (this.robotHealth?.executor_reason || 'Chưa nhận được khả năng thực thi gắp đặt từ Game Bridge.');
      this.broadcast({
        type: 'HUMAN_MOVE_ACCEPTED',
        side: this.humanSide,
        move: this.state.lastMove,
        revision: this.state.revision,
        awaitingRobotCapability: true,
        message: this.state.lastError
      });
      this.broadcast({
        type: 'ROBOT_TASK_BLOCKED', reason: 'PICK_PLACE_DISABLED',
        humanSide: this.humanSide, robotSide: this.robotSide,
        message: this.state.lastError
      });
      this.emitState();
      return;
    }

    this.state.gameStatus = this.executionMode === 'hardware' && !this.hardwareArmed ? 'WAITING_FOR_HARDWARE_ARM' : 'ROBOT_THINKING';
    this.emitState();
    if (this.executionMode === 'simulation' || this.hardwareArmed) this.startRobotTurn();
  }

  chooseRobotMove() {
    if (this.difficulty === 'easy') {
      // Easy: evaluate one ply, then randomize among a small set of good moves.
      const ranked = Xiangqi.allLegalMoves(this.state.board, this.robotSide).map(move => {
        const next = Xiangqi.applyMove(this.state.board, move.from, move.to);
        const score = Xiangqi.evaluate(next) * (this.robotSide === Xiangqi.RED ? 1 : -1);
        return { move, score };
      }).sort((a, b) => b.score - a.score);
      if (!ranked.length) return null;
      const pool = ranked.slice(0, Math.min(6, ranked.length));
      return pool[Math.floor(Math.random() * pool.length)].move;
    }
    return Xiangqi.bestMove(this.state.board, this.robotSide, AI_DEPTH[this.difficulty] || 2);
  }

  validateRobotMoveSides(move) {
    if (this.robotSide !== Xiangqi.otherSide(this.humanSide)) {
      throw new Error('Cấu hình phe không hợp lệ: robot phải chơi phe đối diện người chơi.');
    }
    this.validateCoordinates(move.from, move.to);
    const piece = this.state.board[move.from.r][move.from.c];
    const captured = this.state.board[move.to.r][move.to.c];
    if (!piece || piece[0] !== this.robotSide) {
      throw new Error(`Từ chối robot task: quân nguồn không thuộc phe robot (${this.sideName(this.robotSide)}).`);
    }
    if (captured && captured[0] !== this.humanSide) {
      throw new Error('Từ chối robot task: quân bị ăn không thuộc phe người chơi.');
    }
    const legalMoves = Xiangqi.legalMovesForPiece(this.state.board, move.from.r, move.from.c);
    if (!legalMoves.some(item => item.r === move.to.r && item.c === move.to.c)) {
      throw new Error('Từ chối robot task: nước đi không hợp lệ.');
    }
    return { piece, captured };
  }

  async startRobotTurn() {
    if (this.state.currentTurn !== this.robotSide || ['FINISHED','ERROR'].includes(this.state.gameStatus) || this.pendingRobotMove) return;
    if (this.executionMode === 'hardware' && (!this.hardwareArmed || this.robotDisarmPending || this.robotArmPending || !this.robotClientReady)) {
      this.state.gameStatus = 'WAITING_FOR_HARDWARE_ARM';
      this.state.robotStatus = this.armState === 'UNKNOWN' ? 'ARM_UNKNOWN' : this.robotDisarmPending ? 'DISARMING' : this.armState;
      this.emitState();
      return;
    }
    if (this.executionMode === 'hardware' && (!this.robotCapabilities.pick_place)) {
      this.state.gameStatus = 'WAITING_FOR_PICK_PLACE_CAPABILITY';
      this.state.robotStatus = 'COMMISSIONING_REQUIRED';
      this.state.lastError = this.robotHealth?.executor_reason || 'Chưa nhận được khả năng thực thi gắp đặt từ Game Bridge.';
      this.broadcast({
        type: 'ROBOT_TASK_BLOCKED', reason: 'PICK_PLACE_DISABLED',
        humanSide: this.humanSide, robotSide: this.robotSide,
        message: this.state.lastError
      });
      this.emitState();
      return;
    }

    if (this.executionMode === 'hardware' && !this.verifiedTaskBoardMatches(this.state.board)) {
      this.state.gameStatus = 'WAITING_FOR_CAMERA';
      this.state.lastError = 'Cần snapshot ổn định đủ 90 ô khớp bàn trước khi gửi task.';
      this.emitState(); return;
    }
    this.state.gameStatus = 'ROBOT_THINKING';
    this.state.robotStatus = this.executionMode === 'simulation' ? 'SIMULATOR_READY' : 'CHOOSING_MOVE';
    this.emitState();

    const move = this.chooseRobotMove();
    if (!move) {
      this.finishGame(this.humanSide);
      return;
    }

    const { piece, captured } = this.validateRobotMoveSides(move);
    if (this.executionMode === 'hardware' && captured && !this.robotCapabilities.capture) {
      this.state.gameStatus = 'WAITING_FOR_PICK_PLACE_CAPABILITY';
      this.state.robotStatus = 'COMMISSIONING_REQUIRED';
      this.state.lastError = this.robotHealth?.capture_reason || 'Điểm thả/tuyến ăn quân chưa sẵn sàng; không gửi lệnh.';
      this.broadcast({type:'ROBOT_TASK_BLOCKED', reason:'CAPTURE_UNAVAILABLE', message:this.state.lastError});
      this.emitState();
      return;
    }
    const expectedBoard = Xiangqi.applyMove(this.state.board, move.from, move.to);
    const taskId = `robot_${Date.now()}_${crypto.randomBytes(3).toString('hex')}`;
    const command = {
      type: 'ROBOT_EXECUTE_MOVE', taskId,
      revision: this.state.revision,
      side: this.robotSide,
      humanSide: this.humanSide,
      robotSide: this.robotSide,
      difficulty: this.difficulty,
      from: move.from, to: move.to,
      piece, capturedPiece: captured,
      expectedBoard,
      beforeBoard: Xiangqi.cloneBoard(this.state.board),
      operation: captured ? 'CAPTURE_AND_MOVE' : 'PICK_AND_PLACE'
    };
    this.pendingRobotMove = { taskId, move, piece, captured, expectedBoard, robotDone: false, cameraVerified: false, startedAt: Date.now(), command };
    this.state.gameStatus = this.executionMode === 'simulation' ? 'ROBOT_MOVING' : 'ROBOT_TASK_PENDING';
    this.state.robotStatus = this.executionMode === 'simulation' ? 'EXECUTING' : 'TASK_CREATED';
    this.broadcast({ type: 'ROBOT_TASK_CREATED', taskId, from: move.from, to: move.to, piece, capturedPiece: captured, side: this.robotSide, humanSide: this.humanSide, robotSide: this.robotSide, operation: command.operation });
    this.emitState();

    if (this.executionMode === 'simulation') {
      try {
        await this.robotSimulator.executeMove(command, progress => {
          if (!this.pendingRobotMove || this.pendingRobotMove.taskId !== taskId) return;
          this.state.robotStatus = progress.phase;
          this.broadcast({ type: 'ROBOT_STATUS', taskId, ...progress });
          this.emitState();
        });
        if (!this.pendingRobotMove || this.pendingRobotMove.taskId !== taskId) return;
        this.pendingRobotMove.robotDone = true;
        this.broadcast({ type: 'ROBOT_EXECUTION_DONE', taskId, status: 'SUCCESS', simulated: true });
        this.commitRobotMove();
      } catch (error) {
        this.failRobotMove(taskId, error.message);
      }
      return;
    }

    const robot = this.getRobotClient();
    if (!robot || robot.readyState !== 1) {
      this.failRobotMove(taskId, 'ROBOT_CLIENT_DISCONNECTED');
      return;
    }
    try {
      robot.send(JSON.stringify(command), error => {
        if (error && this.pendingRobotMove?.taskId === taskId && this.state.gameStatus !== 'ERROR') this.failRobotMove(taskId, 'ROBOT_SEND_FAILED');
      });
    } catch (error) {
      this.failRobotMove(taskId, 'ROBOT_SEND_FAILED');
      return;
    }
    if (this.state.gameStatus === 'ERROR') return;
    this.state.robotStatus = 'COMMAND_SENT';
    this.broadcast({ type: 'ROBOT_STATUS', taskId, phase: 'COMMAND_SENT', message: 'Đã gửi yêu cầu; chưa xác nhận thiết bị chuyển động.' });
    this.emitState();
  }

  handleRobotStatus(data) {
    if (!this.pendingRobotMove || data.taskId !== this.pendingRobotMove.taskId || this.state.gameStatus === 'ERROR') return;
    if (this.executionMode === 'hardware') {
      if (data.revision !== this.pendingRobotMove.command.revision || this.pendingRobotMove.robotDone) return;
      // A phase is reported, not inferred from presence of a task.
      const phase = data.phase;
      if (typeof phase !== 'string' || !phase) return;
      if (phase === 'MOTION_STARTED') this.state.gameStatus = 'ROBOT_MOVING';
      this.state.robotStatus = phase;
    } else this.state.robotStatus = data.status || data.phase || 'UNKNOWN';
    this.broadcast({ type: 'ROBOT_STATUS', ...data });
    this.emitState();
  }

  handleRobotDone(data) {
    if (!this.pendingRobotMove || data.taskId !== this.pendingRobotMove.taskId) return;
    if (this.state.gameStatus === 'ERROR' || this.pendingRobotMove.robotDone) return;
    if (data.status !== 'SUCCESS' || data.revision !== this.pendingRobotMove.command.revision || data.cycleCompleted !== true || data.homeReached !== true) {
      this.failRobotMove(data.taskId, data.message || 'ROBOT_EXECUTION_FAILED');
      return;
    }
    this.pendingRobotMove.robotDone = true;
    this.pendingRobotMove.cameraVerified = false;
    this.pendingRobotMove.doneAt = Date.now();
    this.state.gameStatus = 'VERIFYING';
    this.state.robotStatus = 'WAITING_CAMERA_VERIFICATION';
    this.broadcast({ type: 'ROBOT_EXECUTION_DONE', taskId: data.taskId, status: 'SUCCESS', simulated: false });
    this.emitState();
    // Only a new full camera snapshot captured after this ACK can commit.
  }

  commitRobotMove() {
    const pending = this.pendingRobotMove;
    if (!pending) return;
    if (this.executionMode === 'hardware' && (this.state.gameStatus !== 'VERIFYING' || !(pending.robotDone && pending.cameraVerified))) return;

    this.state.board = Xiangqi.cloneBoard(pending.expectedBoard);
    this.state.lastMove = { from: pending.move.from, to: pending.move.to, piece: pending.piece, captured: pending.captured, by: 'ROBOT' };
    this.state.moveHistory.push({ ...this.state.lastMove, revision: this.state.revision + 1, source: this.executionMode, timestamp: Date.now() });
    this.state.revision += 1;
    this.pendingRobotMove = null;
    this.state.currentTurn = this.humanSide;
    this.state.lastError = null;

    // Xiangqi: the side with no legal reply loses. Winner is always the side
    // opposite currentTurn; keep wire values lowercase ('r'/'b') everywhere.
    if (Xiangqi.allLegalMoves(this.state.board, this.humanSide).length === 0) {
      this.finishGame(this.robotSide);
      return;
    }

    const cameraSyncEnabled = this.executionMode === 'simulation' && this.cameraInputEnabled && !!this.getCameraClient();
    const alreadyPhysicallyMirrored = cameraSyncEnabled && Xiangqi.boardMatchesMoveObservation(this.state.board, this.latestVisionBoard, this.state.lastMove);
    const waitForPhysicalMirror = cameraSyncEnabled && !alreadyPhysicallyMirrored;
    this.state.robotStatus = waitForPhysicalMirror ? 'WAITING_FOR_BOARD_SYNC' : (this.executionMode === 'simulation' ? 'SIMULATOR_READY' : 'READY');
    this.state.gameStatus = waitForPhysicalMirror ? 'SYNCING_BOARD' : 'HUMAN_TURN';
    if (waitForPhysicalMirror) {
      this.pendingSimulationSync = { expectedBoard: Xiangqi.cloneBoard(this.state.board), move: this.state.lastMove, reason: 'ROBOT_MOVE' };
      this.broadcast({
        type: 'SIMULATION_SYNC_REQUIRED', taskId: pending.taskId, move: this.state.lastMove,
        message: pending.captured
          ? 'Robot ảo vừa ăn quân. Lấy quân bị ăn ra khỏi bàn và di chuyển quân robot đến ô đích trên bàn thật để camera đồng bộ.'
          : 'Robot ảo đã đi xong. Di chuyển quân robot tương ứng trên bàn thật để camera đồng bộ.'
      });
    } else if (cameraSyncEnabled) {
      this.broadcast({ type: 'SIMULATION_BOARD_SYNCED', message: 'Camera đã xác nhận bàn thật khớp với nước đi robot ảo.' });
    }
    this.broadcast({ type: 'ROBOT_MOVE_COMMITTED', lastMove: this.state.lastMove, revision: this.state.revision, awaitingPhysicalSync: waitForPhysicalMirror });
    this.emitState();
  }

  failRobotMove(taskId, reason) {
    if (this.executionMode === 'hardware') {
      if (this.state.gameStatus === 'ERROR') return;
      if (this.pendingRobotMove) this.pendingRobotMove.failedAt = Date.now();
      // Request cancellation; transport success does not prove a physical stop.
      this.robotDisarmPending = true;
      this.armState = 'UNKNOWN'; // until ROBOT_DISARMED is acknowledged

    } else {
      this.armState = 'DISARMED';

    }
    this.robotArmPending = false;
    this.state.gameStatus = 'ERROR';
    this.state.robotStatus = 'ERROR';
    this.state.lastError = String(reason || 'ROBOT_ERROR');
    if (this.executionMode === 'hardware') {
      try { this.sendToRole('robot', { type: 'STOP_ROBOT_MOTION', reason: String(reason) }); } catch (_) {}
      if (!this.getRobotClient()) this.robotDisarmPending = false;
      else try { this.sendToRole('robot', { type: 'DISARM_ROBOT_CONTROLLER' }); } catch (_) { this.robotDisarmPending = false; }
    }
    this.broadcast({ type: 'ROBOT_EXECUTION_FAILED', taskId, reason: this.state.lastError });
    this.emitState();
  }

  stopGameTask() {
    if (this.executionMode !== 'hardware' || !this.pendingRobotMove) throw new Error('Không có hardware task đang chờ/chạy.');
    this.failRobotMove(this.pendingRobotMove.taskId, 'OPERATOR_STOP_REQUEST');
  }

  finishGame(winner) {
    const normalizedWinner = winner === 'RED' ? Xiangqi.RED : winner === 'BLACK' ? Xiangqi.BLACK : winner;
    if (!SIDES.has(normalizedWinner)) throw new Error(`Invalid winner side: ${winner}`);
    this.pendingSimulationSync = null;
    this.state.gameStatus = 'FINISHED';
    this.state.winner = normalizedWinner;
    this.state.lastError = null;
    this.broadcast({ type: 'GAME_OVER', winner: normalizedWinner });
    // Match completion revokes game admission through the existing ACK handshake.
    // Never claim hardware stopped/disconnected; a pending task uses its error path.
    if (this.executionMode === 'hardware' && !this.pendingRobotMove &&
        !this.robotDisarmPending && this.hardwareReserved &&
        this.getRobotClient()) {
      this.disarmHardware();
    }
    this.emitState();
  }

  recoverToHumanTurn(confirmed = false) {
    if (this.executionMode === 'hardware' && !confirmed) throw new Error('Cần xác nhận đã kiểm tra thiết bị thực tế.');
    if (this.executionMode === 'hardware' && this.hardwareReserved) throw new Error('Cần xác nhận DISARM trước khi khôi phục.');
    if (this.pendingRobotMove) {
      if (this.executionMode !== 'hardware' || this.state.gameStatus !== 'ERROR' || this.hardwareReserved || !this.getRobotClient() || !this.hardwareBoardMatches() || this.latestVisionCapturedAt <= (this.pendingRobotMove.failedAt || this.pendingRobotMove.startedAt)) throw new Error('Cần DISARM đã xác nhận, kiểm tra thiết bị và khôi phục toàn bộ bàn về trước task lỗi.');
      this.pendingRobotMove = null;
    }
    this.state.gameStatus = this.state.currentTurn === this.humanSide
      ? 'HUMAN_TURN'
      : (this.executionMode === 'hardware' && !this.hardwareArmed ? 'WAITING_FOR_HARDWARE_ARM' : 'ROBOT_THINKING');
    this.state.robotStatus = this.executionMode === 'simulation' ? 'SIMULATOR_READY' : (this.hardwareArmed ? 'READY' : 'DISARMED');
    this.state.lastError = null;
    this.emitState();
    if (this.executionMode === 'simulation' && this.state.currentTurn === this.robotSide) this.startRobotTurn();
  }
}

module.exports = { GameManager };
