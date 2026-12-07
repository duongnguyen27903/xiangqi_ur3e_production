'use strict';

const $ = id => document.getElementById(id);
const els = {
  mode: $('executionMode'), cameraInput: $('cameraInputToggle'), newGame: $('newGameBtn'), startFromCamera: $('startFromCameraBtn'), arm: $('armBtn'), board: $('xiangqiBoard'),
  humanSide: $('humanSideSelect'), firstTurn: $('firstTurnSelect'), difficulty: $('difficultySelect'),
  humanLegend: $('humanLegend'), robotLegend: $('robotLegend'),
  pieces: $('pieceLayer'), hits: $('hitLayer'), turn: $('turnChip'), hint: $('boardHint'),
  revision: $('revisionValue'), moveCount: $('moveCount'), visionSeq: $('visionSequence'), positionSource: $('positionSource'),
  robotStatus: $('robotStatus'), robotTask: $('robotTask'), robotPhase: $('robotPhase'), robotMove: $('robotMove'),
  robotOverlay: $('robotTaskOverlay'), robotProgress: $('robotProgressBar'),
  serverStatus: $('serverStatus'),
  visionStatus: $('visionStatus'), visionTime: $('visionTime'), visionMiniBoard: $('visionMiniBoard'), log: $('eventLog'), clearLog: $('clearLogBtn'),
  history: $('historyList'), historyCount: $('historyCount'), toast: $('toast')
};

let socket = null;
let state = null;
let selected = null;
let lastVisionTime = null;
let cameraConnected = false;
let latestVisionKnownCells = 0;
let currentLogSource = "server";
let toastTimer = null;
// Read-only monitoring. No device commands or additional connections.
const monitor = (() => {
  const names = {server:'Game Server / WebSocket', dashboard:'Dashboard', bridge:'Robot client / Python', camera:'Camera client', vision:'ONNX / bàn cờ', snapshot:'Game / snapshot', yolo:'YOLO / tâm quân XY', arm:'UR3e / RTDE Receive', urdash:'UR Dashboard', grip:'SUSGRIP', calibration:'Hiệu chuẩn / tọa độ', safety:'Điều kiện vận hành', game:'Luật cờ / điều phối'};
  const records = new Map(), entries = [];
  let roles = {}, health = null, vision = null, observation = null, healthAt = 0, visionAt = 0, board = null, online = false, initialized = false;
  const staleMs = 15000, snapshotMs = 5000; // UI freshness only, not execution gates.
  const val = x => x == null ? 'chưa báo cáo' : String(x);
  const reasons = x => Array.isArray(x) ? x.join(' · ') : '';
  const detail = (...xs) => xs.filter(x => x !== null && x !== undefined && x !== '' && x !== false).join(' · ');
  const tri = (v, yes, no) => v === true ? yes : v === false ? no : 'CHƯA RÕ';
  function log(id, message, level = 'info') {
    entries.unshift({id, message: String(message), level, at: new Date()});
    if (entries.length > 300) entries.pop();
    drawLog();
  }
  function drawLog() {
    const root = $('eventLog'), filter = $('monitorFilter').value, severity = $('monitorLevel').value;
    root.replaceChildren();
    const rows = entries.filter(e => (!filter || e.id === filter) && (!severity || e.level === severity));
    for (const e of rows) {
      const row = document.createElement('div'); row.className = `log-entry ${e.level}`;
      const time = document.createElement('time'); time.textContent = e.at.toLocaleTimeString('vi-VN');
      const msg = document.createElement('span'); msg.textContent = `[${names[e.id] || e.id}] ${e.message}`;
      row.append(time, msg); root.append(row);
    }
    if (!rows.length) { const empty = document.createElement('div'); empty.className = 'log-empty'; empty.textContent = 'Chưa có sự kiện phù hợp.'; root.append(empty); }
  }
  function set(id, status, info = '', tone = 'neutral', signature = `${status}|${info}`) {
    const old = records.get(id);
    records.set(id, {status, info, tone, signature});
    const el = $(`mon-${id}`);
    el.querySelector('.monitor-state').textContent = status;
    el.querySelector('.monitor-state').dataset.tone = tone;
    el.querySelector('.monitor-info').textContent = info || '—';
    if (initialized && (!old || old.signature !== signature)) log(id, detail(status, info), tone === 'bad' ? 'error' : tone === 'warn' ? 'warn' : 'info');
  }
  function render() {
    const now = Date.now();
    set('server', online ? 'ONLINE' : 'OFFLINE', online ? 'Đã nhận WELCOME' : 'Chưa có phiên WebSocket', online ? 'good' : 'warn');
    for (const [id,role] of [['dashboard','dashboard'],['bridge','robot'],['camera','camera']]) {
      const v = online ? roles[role] : undefined;
      set(id, online ? tri(v,'ONLINE','OFFLINE') : 'MẤT LIÊN KẾT', 'WebSocket role: '+role, v === true ? 'good' : 'warn');
    }
    const vFresh = online && roles.camera === true && vision && now-visionAt <= snapshotMs;
    const fresh = online && roles.robot === true && health && now-healthAt <= staleMs;
    const vd = fresh ? health.status?.vision : null;
    const onnx = vd?.onnx, yolo = vd?.yolo;
    const diagFresh = x => x && (x.captured_ms == null || (now-x.captured_ms >= 0 && now-x.captured_ms <= snapshotMs));
    const rawFresh = online && roles.camera === true && observation && now-observation.timestamp >= -1000 && now-observation.timestamp <= snapshotMs;
    // Each card is assigned exactly once. Raw recognition is not a game snapshot.
    if (rawFresh) {
      const drift = Object.entries(observation.driftPx||{}).map(([k,v])=>`${k}=${v.toFixed(1)}px`).join(' · ');
      set('vision','NHẬN DIỆN',detail(`${observation.knownCells}/90 ô`,observation.lockOk?'Khóa vật lý đạt':'Chưa đạt khóa vật lý',observation.note,drift),
          observation.lockOk?'good':'warn',`raw|${observation.knownCells}|${observation.lockOk}|${observation.note}`);
    } else if (diagFresh(onnx)) {
      const recognized = onnx.state === 'recognized';
      set('vision',recognized?'NHẬN DIỆN (TELEMETRY)':onnx.state==='error'?'LỖI NHẬN DIỆN':'ĐANG CHỜ',
          detail(recognized&&`${val(onnx.known_cells)}/90 ô`,onnx.note,vd?.publisher),onnx.state==='error'?'bad':'warn');
    } else {
      set('vision','CHƯA CÓ KẾT QUẢ MỚI','Chờ nhận diện ONNX độc lập','warn');
    }
    if (vFresh) {
      set('snapshot',vision.stable===true?'SNAPSHOT ỔN ĐỊNH':'CHƯA ỔN ĐỊNH',`${val(vision.knownCells)}/90 ô · #${val(vision.sequence)}`,
          vision.stable===true?'good':'warn',`${vision.stable}|${vision.knownCells}`);
    } else {
      set('snapshot',vision?'DỮ LIỆU CŨ':'CHƯA CÓ SNAPSHOT','Game chưa nhận snapshot hợp lệ mới','warn');
    }
    $('visionStatus').textContent = vFresh ? `Snapshot nhận gần đây · ${val(vision.knownCells)}/90 ô rõ` : 'Chưa có snapshot mới (bàn bên dưới chỉ là dữ liệu đã nhận)';
    if (diagFresh(yolo)) {
      set('yolo', yolo.state === 'recognized' ? 'CÓ TÂM PIXEL' : yolo.state === 'error' ? 'LỖI' : 'ĐANG CHỜ',
          detail(yolo.state === 'recognized' && `${val(yolo.count)} quân`, yolo.note), yolo.state === 'error' ? 'bad' : yolo.state === 'recognized' ? 'good' : 'warn');
    } else {
      set('yolo','CHƯA CÓ DỮ LIỆU MỚI','Chờ YOLO độc lập / không phải Base XY','neutral');
    }
    if (!fresh) {
      for (const id of ['arm','urdash','grip','calibration','safety']) set(id, health ? 'DỮ LIỆU CŨ' : 'CHƯA RÕ', 'Chờ SYSTEM_TELEMETRY mới từ Python', 'warn');
    } else {
      const a = health.status?.arm, g = health.status?.gripper, d = health.status?.admission;
      set('arm', a?.error && !a.connected ? 'LỖI' : tri(a?.connected,'ĐÃ KẾT NỐI','CHƯA KẾT NỐI'), detail(a?.ready === true ? 'READY' : 'Chưa READY', a?.telemetry?.robot_mode != null && 'Robot mode '+a.telemetry.robot_mode, a?.telemetry?.safety_mode != null && 'Safety mode '+a.telemetry.safety_mode, a?.error || a?.note), a?.error ? 'bad' : a?.ready === true ? 'good' : 'warn');
      const dashKnown = a?.remote_control != null && a?.program_state != null;
      set('urdash', dashKnown ? 'CÓ PHẢN HỒI' : 'CHƯA XÁC NHẬN', detail('Remote: '+val(a?.remote_control),'Program: '+val(a?.program_state)), dashKnown ? 'good' : 'warn');
      set('grip', g?.error ? 'LỖI' : tri(g?.connected,'ĐÃ KẾT NỐI','CHƯA KẾT NỐI'), detail(g?.ready === true ? 'READY' : 'Chưa READY', g?.telemetry?.error != null && 'Mã lỗi '+g.telemetry.error, g?.error || g?.note), g?.error || (g?.telemetry?.error != null && g.telemetry.error !== 0) ? 'bad' : g?.ready === true ? 'good' : 'warn');
      const c = d?.calibration, cam = d?.camera;
      const cr = [...(Array.isArray(c?.reasons) ? c.reasons : []), ...(Array.isArray(cam?.reasons) ? cam.reasons : [])];
      set('calibration', !c || !cam ? 'CHƯA RÕ' : cam.registration_ok === true ? 'CÓ DỮ LIỆU CHUẨN' : 'CÓ ĐIỀU KIỆN CHẶN', detail(reasons(cr), 'Khóa ảnh trực tiếp: '+tri(cam?.live_camera_check,'ĐẠT','CHƯA ĐẠT'), cam?.live_camera_warning), !c || !cam || cr.length || cam?.live_camera_check !== true ? 'warn' : 'neutral');
      const flags = d?.safety_flags;
      const fs = flags ? Object.entries(flags).map(([k,v]) => `${k}: ${val(v)}`).join(' · ') : '';
      set('safety', flags && Object.keys(flags).length && Object.values(flags).every(v=>v===true) ? 'CỜ CẤU HÌNH ĐẠT' : 'CHƯA XÁC NHẬN', fs, 'neutral');
    }
    set('game', online && board ? val(board.gameStatus) : 'CHƯA RÕ', online && board ? detail(board.executionMode, 'Revision '+val(board.revision), board.lastError) : 'Chờ trạng thái game', online && board?.gameStatus === 'ERROR' ? 'bad' : 'neutral', `${online}|${board?.gameStatus}|${board?.executionMode}|${board?.lastError}`);
  }
  function receive(data) {
    if (data.type === 'WELCOME') { online = true; board = data.state; roles = {}; health = vision = observation = null; healthAt = visionAt = 0; }
    if (data.type === 'BOARD_STATE') board = data;
    if (data.type === 'CLIENT_STATUS') { roles[data.role] = data.online === true; if (!data.online && data.role === 'robot') { health = null; healthAt = 0; } if (!data.online && data.role === 'camera') { vision = observation = null; visionAt = 0; } }
    if (data.type === 'SYSTEM_TELEMETRY' || data.type === 'ROBOT_READY') { health = data; healthAt = Date.now(); }
    if (data.type === 'VISION_PREVIEW') { vision = data; visionAt = Date.now(); }
    if (data.type === 'VISION_OBSERVATION') observation = data;
    render();
  }
  function disconnect() { online = false; roles = {}; health = vision = observation = board = null; healthAt = visionAt = 0; render(); }
  function init() {
    for (const [id,name] of Object.entries(names)) {
      const option = document.createElement('option'); option.value = id; option.textContent = name; $('monitorFilter').append(option);
      const card = document.createElement('div'); card.id = `mon-${id}`; card.className = 'monitor-card';
      const title = document.createElement('strong'); title.textContent = name;
      const status = document.createElement('span'); status.className = 'monitor-state';
      const info = document.createElement('small'); info.className = 'monitor-info';
      card.append(title,status,info); $('monitorGrid').append(card);
    }
    $('monitorFilter').addEventListener('change', drawLog); $('monitorLevel').addEventListener('change', drawLog);
    render(); initialized = true; setInterval(render,1000);
  }
  function eventId(data) {
    const t = data.type || '';
    if (t === 'CLIENT_STATUS') return ({camera:'camera',robot:'bridge',dashboard:'dashboard'})[data.role] || 'server';
    if (/^VISION|^SIMULATION_(SYNC|BOARD|CAMERA)|^CAMERA_INPUT/.test(t)) return 'vision';
    if (/^ROBOT_BOARD_VERIFIED/.test(t)) return 'vision';
    if (/^ROBOT|^HARDWARE/.test(t)) return 'game';
    return /^(WELCOME|ERROR)$/.test(t) ? 'server' : 'game';
  }
  return {receive, disconnect, init, log, eventId, clear:()=>{entries.length=0;drawLog();}};
})();


function send(payload) {
  if (!socket || socket.readyState !== WebSocket.OPEN) { toast('Chưa kết nối WebSocket server.'); return false; }
  socket.send(JSON.stringify(payload));
  return true;
}
function addLog(message, level = "info") { monitor.log(currentLogSource, message, level); }
function toast(message) {
  els.toast.textContent = message;
  els.toast.classList.add('show');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => els.toast.classList.remove('show'), 3200);
}
function pieceGlyph(code) {
  const glyphs = { r_k:'帥',r_a:'仕',r_b:'相',r_n:'馬',r_r:'車',r_c:'砲',r_p:'兵',b_k:'將',b_a:'士',b_b:'象',b_n:'馬',b_r:'車',b_c:'砲',b_p:'卒' };
  return glyphs[code] || '?';
}
function sideName(side) { return side === 'r' || side === 'RED' ? 'Đỏ' : 'Đen'; }
function sideDotClass(side) { return side === 'r' ? 'red' : 'black'; }
function position(r, c) {
  const x = 26 + c * 51;
  const y = 26 + r * (456 / 9);
  return { left: `${(x / 460) * 100}%`, top: `${(y / 510) * 100}%` };
}
function updateStartFromCameraButton() {
  if (!els.startFromCamera) return;
  const busy = state && ['ROBOT_TASK_PENDING','ROBOT_MOVING', 'VERIFYING'].includes(state.gameStatus);
  const ready = cameraConnected && latestVisionKnownCells === 90 && !busy;
  els.startFromCamera.disabled = !ready;
  els.startFromCamera.textContent = !cameraConnected
    ? 'Chờ camera…'
    : latestVisionKnownCells < 90
      ? `Camera ${latestVisionKnownCells}/90 ô`
      : 'Bắt đầu từ camera';
  els.startFromCamera.title = ready
    ? 'Lấy đúng thế cờ hiện tại từ camera làm vị trí khởi tạo ván đấu'
    : 'Cần camera online, snapshot ổn định đủ 90/90 ô và robot không chạy task';
}

function renderBoard() {
  if (!state) return;
  els.pieces.innerHTML = '';
  els.hits.innerHTML = '';
  for (let r = 0; r < 10; r++) for (let c = 0; c < 9; c++) {
    const pos = position(r, c);
    const code = state.board[r][c];
    if (code) {
      const piece = document.createElement('div');
      piece.className = `piece ${code[0] === 'r' ? 'red' : 'black'}${selected && selected.r === r && selected.c === c ? ' selected' : ''}`;
      piece.style.left = pos.left; piece.style.top = pos.top;
      piece.textContent = pieceGlyph(code);
      piece.title = code;
      els.pieces.appendChild(piece);
    }
    const hit = document.createElement('button');
    hit.type = 'button'; hit.className = 'hit-cell';
    hit.style.left = pos.left; hit.style.top = pos.top;
    hit.setAttribute('aria-label', `Hàng ${r}, cột ${c}`);
    if (state.lastMove && ((state.lastMove.from.r === r && state.lastMove.from.c === c) || (state.lastMove.to.r === r && state.lastMove.to.c === c))) hit.classList.add('last');
    hit.addEventListener('click', () => onBoardCell(r, c));
    els.hits.appendChild(hit);
  }
  const humanSide = state.humanSide || 'r';
  const robotSide = state.robotSide || (humanSide === 'r' ? 'b' : 'r');
  const isHumanTurn = state.currentTurn === humanSide && state.gameStatus === 'HUMAN_TURN';
  els.humanLegend.innerHTML = `<i class="dot ${sideDotClass(humanSide)}"></i> Người chơi – ${sideName(humanSide)}`;
  els.robotLegend.innerHTML = `<i class="dot ${sideDotClass(robotSide)}"></i> Robot – ${sideName(robotSide)}`;
  els.turn.textContent = state.gameStatus === 'ROBOT_MOVING' ? `Robot (${sideName(robotSide)}) đang đi`
    : state.gameStatus === 'ROBOT_TASK_PENDING' ? 'Chờ phản hồi nhiệm vụ robot'
    : state.gameStatus === 'VERIFYING' ? 'Đang xác minh'
    : state.gameStatus === 'SYNCING_BOARD' ? 'Chờ đồng bộ bàn thật'
    : state.gameStatus === 'ROBOT_THINKING' ? `AI (${sideName(robotSide)}) đang tính`
    : state.gameStatus === 'WAITING_FOR_HARDWARE_ARM' ? 'Chờ ARM robot'
    : state.gameStatus === 'WAITING_FOR_PICK_PLACE_CAPABILITY' ? 'Chờ nghiệm thu gắp đặt'
    : state.gameStatus === 'WAITING_FOR_CAMERA' ? 'Chờ camera'
    : state.gameStatus === 'FINISHED' ? `Kết thúc – ${sideName(state.winner)} thắng`
    : state.gameStatus === 'ERROR' ? 'Có lỗi'
    : `${sideName(state.currentTurn)} đi`;
  if (state.executionMode === 'simulation') {
    if (state.gameStatus === 'SYNCING_BOARD') {
      els.hint.textContent = 'Camera đang đồng bộ bàn thật theo trạng thái mô phỏng. Hãy làm cho hai bàn trùng nhau.';
    } else if (state.cameraInputEnabled && cameraConnected) {
      els.hint.textContent = isHumanTurn ? `Camera input: di chuyển quân ${sideName(humanSide)} trên bàn thật; dashboard tự cập nhật.` : `Đang chờ robot ảo (${sideName(robotSide)}) hoàn thành.`;
    } else if (state.cameraInputEnabled && !cameraConnected) {
      els.hint.textContent = 'Camera input đang bật nhưng camera chưa kết nối. Kết nối Python Workbench (ui/workbench.py) hoặc tắt Camera input để chơi trên dashboard.';
    } else {
      els.hint.textContent = isHumanTurn ? `Simulation: chọn quân ${sideName(humanSide)} rồi chọn ô đích trên dashboard.` : `Đang chờ robot ảo (${sideName(robotSide)}) hoàn thành.`;
    }
  } else {
    els.hint.textContent = isHumanTurn
      ? `Hardware: bạn di chuyển quân ${sideName(humanSide)}; robot được phân công phe ${sideName(robotSide)}.`
      : state.gameStatus === 'WAITING_FOR_PICK_PLACE_CAPABILITY'
        ? `Đến lượt ${sideName(robotSide)} nhưng chu trình gắp đặt chưa đủ điều kiện nghiệm thu.`
        : `Game Server đang điều phối lượt robot; theo dõi trạng thái tại đây.`;
  }
  els.revision.textContent = state.revision;
  els.positionSource.textContent = state.positionSource === 'CAMERA' ? 'Camera hiện tại' : 'Thế chuẩn';
  els.moveCount.textContent = state.totalMoves ?? state.moveHistory.length;
  els.historyCount.textContent = state.totalMoves ?? state.moveHistory.length;
  els.mode.value = state.executionMode;
  els.cameraInput.checked = !!state.cameraInputEnabled;
  els.cameraInput.disabled = state.executionMode !== 'simulation' || ['ROBOT_TASK_PENDING','ROBOT_MOVING','ROBOT_THINKING','VERIFYING'].includes(state.gameStatus);
  els.cameraInput.parentElement.classList.toggle('is-disabled', els.cameraInput.disabled);
  els.arm.classList.toggle('hidden', state.executionMode !== 'hardware');
  els.arm.textContent = state.robotDisarmPending ? 'ĐANG DISARM…' : state.armState === 'UNKNOWN' ? 'XÁC NHẬN DISARM' : state.hardwareArmed ? 'DISARM ROBOT' : state.robotArmPending ? 'ĐANG ARM…' : 'ARM ROBOT';
  els.arm.disabled = state.robotArmPending || state.robotDisarmPending || ['ROBOT_TASK_PENDING','ROBOT_MOVING','VERIFYING'].includes(state.gameStatus) || (!state.hardwareReserved && !state.robotClientReady);
  els.arm.title = state.hardwareReserved ? 'Kết thúc quyền điều phối khi robot không chạy task' : state.robotClientReady ? 'Bắt đầu phiên điều phối Game Server' : (state.robotHealth?.reasons || ['Robot RTDE chưa READY']).join(' · ');
  $('stopTaskBtn').classList.toggle('hidden', state.executionMode !== 'hardware' || !['ROBOT_TASK_PENDING','ROBOT_MOVING','VERIFYING'].includes(state.gameStatus));
  $('recoverTaskBtn').classList.toggle('hidden', state.executionMode !== 'hardware' || state.gameStatus !== 'ERROR' || state.hardwareReserved || state.robotDisarmPending);
  els.arm.classList.toggle('btn-danger', !state.hardwareReserved);
  els.arm.classList.toggle('btn-secondary', state.hardwareReserved);
  renderHistory();
  updateStartFromCameraButton();
}
function onBoardCell(r, c) {
  const humanSide = state?.humanSide || 'r';
  if (!state || state.executionMode !== 'simulation' || state.gameStatus !== 'HUMAN_TURN' || state.currentTurn !== humanSide) return;
  if (state.cameraInputEnabled && cameraConnected) { toast('Camera input đang bật. Hãy di chuyển quân trên bàn thật, hoặc tắt Camera input để điều khiển tại đây.'); return; }
  const piece = state.board[r][c];
  if (!selected) {
    if (piece && piece[0] === humanSide) { selected = { r, c }; renderBoard(); }
    return;
  }
  if (piece && piece[0] === humanSide) { selected = { r, c }; renderBoard(); return; }
  const from = selected;
  selected = null;
  renderBoard();
  send({ type: 'DASHBOARD_MOVE_REQUEST', from, to: { r, c } });
}
function renderHistory() {
  const history = state.moveHistory || [];
  if (!history.length) { els.history.innerHTML = '<div class="log-empty">Ván đấu chưa bắt đầu.</div>'; return; }
  els.history.innerHTML = '';
  history.slice().reverse().forEach((item, idx) => {
    const row = document.createElement('div'); row.className = 'history-row';
    const num = document.createElement('span'); num.textContent = `#${(state.totalMoves ?? history.length) - idx}`;
    const who = document.createElement('span'); who.className = item.piece?.[0] === 'r' ? 'red-text' : 'black-text';
    who.textContent = `${item.by === 'ROBOT' ? 'Robot' : 'Người'} · ${pieceGlyph(item.piece)}`;
    const move = document.createElement('span'); move.textContent = `(${item.from.r},${item.from.c}) → (${item.to.r},${item.to.c})${item.captured ? ' ×' : ''}`;
    row.append(num, who, move); els.history.appendChild(row);
  });
}
function renderVisionBoard(board) {
  if (!Array.isArray(board) || board.length !== 10) return;
  els.visionMiniBoard.innerHTML = '';
  board.forEach(row => row.forEach(code => {
    const cell = document.createElement('div');
    cell.className = 'vision-cell';
    if (code === 'UNKNOWN') { cell.classList.add('unknown'); cell.textContent = '?'; }
    else if (code) { cell.classList.add(code[0] === 'r' ? 'red' : 'black'); cell.textContent = pieceGlyph(code); }
    else cell.textContent = '·';
    els.visionMiniBoard.appendChild(cell);
  }));
}
function updateRobotStatus(status, message) {
  els.robotStatus.textContent = String(status || 'UNKNOWN').replaceAll('_', ' ');
  els.robotStatus.className = 'status-pill ' + (/ERROR|FAIL/i.test(status) ? 'status-error' : /EXECUT|MOV|GRIP|LIFT|RELEAS|VERIFY/i.test(status) ? 'status-busy' : 'status-idle');
  if (message) els.robotOverlay.textContent = message;
}
function handleRobotTask(data) {
  els.robotTask.textContent = data.taskId || '—';
  els.robotMove.textContent = `(${data.from.r},${data.from.c}) → (${data.to.r},${data.to.c})`;
  els.robotProgress.style.width = '0%';
  const robotSide = data.robotSide || data.side || 'b';
  const capturedText = data.capturedPiece ? `; quân ${sideName(data.humanSide || (robotSide === 'r' ? 'b' : 'r'))} bị ăn: ${pieceGlyph(data.capturedPiece)}` : '';
  updateRobotStatus('TASK_CREATED', `Tạo nhiệm vụ chuyển quân ${sideName(robotSide)}: ${pieceGlyph(data.piece)}${capturedText}`);
  addLog(`Robot (${sideName(robotSide)}) đi quân ${pieceGlyph(data.piece)} ${els.robotMove.textContent}${capturedText}`);
}
function handleRobotProgress(data) {
  els.robotPhase.textContent = data.phase || '—';
  els.robotProgress.style.width = `${data.progress || 0}%`;
  updateRobotStatus(data.phase || 'UNKNOWN', data.message || 'Đang chờ phản hồi');
  addLog(`${data.phase || "UNKNOWN"}: ${data.message || ""} (${data.progress ?? "?"}%)`);
}
function handleMessage(data) {
  currentLogSource = monitor.eventId(data);
  monitor.receive(data);
  switch (data.type) {
    case 'WELCOME':
      state = data.state;
      latestVisionKnownCells = state.latestVisionKnownCells || 0;
      els.humanSide.value = state.humanSide || 'r';
      els.firstTurn.value = state.firstTurn || 'r';
      els.difficulty.value = state.difficulty || 'medium';
      els.serverStatus.textContent = 'CONNECTED'; els.serverStatus.className = 'status-pill status-online';
      updateRobotStatus(state.robotStatus, state.gameStatus); renderBoard(); addLog('Đã kết nối tới game server'); break;
    case 'BOARD_STATE':
      state = data; selected = null; renderBoard();
      updateRobotStatus(data.robotStatus, data.gameStatus);
      if (data.lastError) addLog(`Game error: ${data.lastError}`, 'error');
      break;
    case 'CLIENT_STATUS':
      if (data.role === 'camera') {
        cameraConnected = !!data.online;
        if (!cameraConnected) latestVisionKnownCells = 0;
        updateStartFromCameraButton();
        if (state) renderBoard();
      }
      addLog(`${data.role} ${data.online ? 'connected' : 'disconnected'}`); break;
    case 'VISION_PREVIEW':
      latestVisionKnownCells = data.knownCells ?? 0;
      renderVisionBoard(data.board);
      updateStartFromCameraButton();
      els.visionStatus.textContent = `Snapshot ổn định · ${data.knownCells ?? 90}/90 ô rõ`;
      els.visionSeq.textContent = data.sequence ?? '—';
      els.visionTime.textContent = new Date(data.timestamp || Date.now()).toLocaleTimeString('vi-VN');
      break;
    case 'VISION_MOVE_REJECTED':
      addLog(`Vision move rejected: ${data.reason} – ${data.message}`, 'warn'); toast(data.message || 'Nước đi từ camera chưa được xác nhận.'); break;
    case 'SIMULATION_SYNC_REQUIRED':
      addLog(data.message || 'Cần đồng bộ bàn cờ vật lý với bàn mô phỏng.', 'warn'); toast(data.message || 'Hãy đồng bộ bàn cờ vật lý.'); break;
    case 'SIMULATION_BOARD_SYNCED':
      addLog(data.message || 'Bàn cờ đã đồng bộ.', 'info'); toast('Đồng bộ thành công. Đến lượt bạn.'); break;
    case 'SIMULATION_SYNC_PENDING':
      addLog(data.message || 'Bàn thật chưa khớp bàn mô phỏng.', 'warn'); break;
    case 'SIMULATION_CAMERA_DISCONNECTED':
      addLog(data.message, 'warn'); toast(data.message); break;
    case 'CAMERA_INPUT_CHANGED':
      addLog(`Camera input ${data.enabled ? 'enabled' : 'disabled'}`); break;
    case 'GAME_SETTINGS':
      els.humanSide.value = data.humanSide || 'r';
      els.firstTurn.value = data.firstTurn || 'r';
      els.difficulty.value = data.difficulty || 'medium';
      addLog(`Game settings: người chơi ${sideName(data.humanSide)}, đi trước ${sideName(data.firstTurn)}, độ khó ${data.difficulty}`);
      break;
    case 'GAME_STARTED_FROM_CAMERA':
      addLog(`Đã nhập thế cờ từ camera · snapshot #${data.sequence ?? '?'} · ${data.knownCells}/90 ô · ${data.legalMoveCount ?? 0} nước hợp lệ`, 'info');
      toast(data.message || 'Đã bắt đầu từ bàn cờ camera.');
      break;
    case 'SIMULATION_SYNC_SKIPPED':
      addLog(data.message, 'warn'); toast(data.message); break;
    case 'VISION_REJECTED': addLog(`Vision snapshot rejected: ${data.reason}`, 'warn'); break;
    case 'VISION_OBSERVATION':
    case 'SYSTEM_TELEMETRY': break; // monitor only
    case 'ROBOT_READY':
      if (state) { state.robotClientReady = data.ready === true && data.connected === true; state.robotHealth = data; renderBoard(); }
      break;
    case 'HARDWARE_ARMING': updateRobotStatus('ARMING', data.message); toast('Đang yêu cầu ARM UR3e…'); addLog(data.message || 'UR3e ARM request'); break;
    case 'HARDWARE_DISARMING': updateRobotStatus('DISARMING', data.message); toast('Đang yêu cầu DISARM UR3e…'); addLog(data.message || 'UR3e DISARM request'); break;
    case 'HARDWARE_ARM_FAILED': updateRobotStatus('ARM_FAILED', data.message); toast(`ARM thất bại: ${data.message}`); addLog(`ARM failed: ${data.message}`, 'error'); break;
    case 'HARDWARE_DISARM_FAILED': updateRobotStatus('DISARM_FAILED', data.message); toast(`DISARM thất bại: ${data.message}`); addLog(`DISARM failed: ${data.message}`, 'error'); break;
    case 'HUMAN_MOVE_ACCEPTED':
      addLog(`Đã đồng bộ nước đi ${sideName(data.side)} · revision ${data.revision}. Robot đang chờ Pick & Place.`, 'info');
      break;
    case 'ROBOT_TASK_CREATED': handleRobotTask(data); break;
    case 'ROBOT_TASK_BLOCKED':
      updateRobotStatus('TASK_BLOCKED', data.message || 'Chưa nhận được khả năng thực thi gắp đặt');
      addLog(data.message || 'Robot task bị chặn vì chưa có Pick & Place', 'warn');
      toast(data.message || 'Robot hiện chỉ ở chế độ chưa nghiệm thu');
      break;
    case 'ROBOT_STATUS': handleRobotProgress(data); break;
    case 'ROBOT_EXECUTION_DONE':
      els.robotProgress.style.width = '100%'; updateRobotStatus('VERIFYING', data.simulated ? 'Robot ảo đã hoàn thành' : 'Chờ camera xác minh bàn cờ');
      addLog(`Robot task ${data.taskId} done`); break;
    case 'ROBOT_BOARD_VERIFIED': addLog(`Camera xác nhận robot task ${data.taskId}`, 'info'); break;
    case 'ROBOT_MOVE_COMMITTED': addLog('Nước đi của robot đã được commit', 'info'); break;
    case 'ROBOT_EXECUTION_FAILED': updateRobotStatus('ERROR', data.reason); addLog(`Robot failed: ${data.reason}`, 'error'); toast(`Robot lỗi: ${data.reason}`); break;
    case 'EXECUTION_MODE_CHANGED': toast(`Đã chuyển sang ${data.executionMode.toUpperCase()}`); addLog(`Mode changed: ${data.executionMode}`); break;
    case 'HARDWARE_ARMED': {
      const armState = data.armState || 'UNKNOWN';
      if (state) { state.armState = armState; state.hardwareArmed = armState === 'ARMED'; state.hardwareReserved = data.hardwareReserved !== false; renderBoard(); }
      const message = armState === 'ARMED' ? 'Quyền phiên game đã được xác nhận' : armState === 'DISARMED' ? 'Quyền phiên game đã hủy' : 'Trạng thái quyền phiên chưa rõ; cần xác nhận DISARM';
      toast(message); addLog(message, armState === 'UNKNOWN' ? 'warn' : 'info');
      break;
    }
    case 'COMMAND_REJECTED': if (state) els.mode.value = state.executionMode; toast(data.message); addLog(`Command rejected: ${data.message}`, 'warn'); break;
    case 'GAME_OVER': toast(`${sideName(data.winner)} thắng`); addLog(`Game over: ${sideName(data.winner)} wins`); break;
    default: if (data.type) addLog(`Event: ${data.type}`);
  }
}
function connect() {
  const proto = location.protocol === 'https:' ? 'wss:' : 'ws:';
  socket = new WebSocket(`${proto}//${location.host}/ws`);
  socket.addEventListener('open', () => { socket.send(JSON.stringify({ type: 'HELLO', role: 'dashboard' })); });
  socket.addEventListener('message', event => {
    try { handleMessage(JSON.parse(event.data)); } catch (error) { addLog(`Message parse error: ${error.message}`, 'error'); }
  });
  socket.addEventListener('close', () => {
    monitor.disconnect(); currentLogSource = 'server'; addLog('WebSocket disconnected', 'warn');
    cameraConnected = false; latestVisionKnownCells = 0;
    els.visionStatus.textContent = 'Chưa có dữ liệu mới'; els.visionTime.textContent = '—';
    updateRobotStatus('UNKNOWN', 'Mất liên kết server'); updateStartFromCameraButton();
    els.serverStatus.textContent = 'DISCONNECTED'; els.serverStatus.className = 'status-pill status-error';
    toast('Mất kết nối server. Đang thử kết nối lại…'); setTimeout(connect, 1800);
  });
  socket.addEventListener('error', () => monitor.log('server', 'WebSocket connection error', 'error'));
}

els.mode.addEventListener('change', () => send({ type: 'SET_EXECUTION_MODE', mode: els.mode.value }));
els.cameraInput.addEventListener('change', () => send({ type: 'SET_CAMERA_INPUT', enabled: els.cameraInput.checked }));
els.newGame.addEventListener('click', () => {
  if (state?.executionMode === 'hardware' && !confirm('Reset chỉ reset trạng thái phần mềm. Hãy bảo đảm bàn cờ vật lý đang ở vị trí ban đầu. Tiếp tục?')) return;
  send({
    type: 'RESET_GAME',
    humanSide: els.humanSide.value,
    firstTurn: els.firstTurn.value,
    difficulty: els.difficulty.value
  });
});
els.startFromCamera.addEventListener('click', () => {
  if (state?.totalMoves > 0 && !confirm('Bắt đầu ván mới từ thế cờ hiện tại trên camera? Lịch sử nước đi trước đó sẽ được xóa.')) return;
  send({
    type: 'START_FROM_CAMERA',
    humanSide: els.humanSide.value,
    firstTurn: els.firstTurn.value,
    difficulty: els.difficulty.value
  });
});
els.arm.addEventListener('click', () => {
  if (state?.hardwareReserved) send({ type: 'DISARM_HARDWARE' });
  else if (confirm('Xác nhận khu vực robot đã được kiểm tra an toàn, không có người/vật cản trong vùng làm việc và nút dừng khẩn cấp hoạt động?')) send({ type: 'ARM_HARDWARE', confirmed: true });
});
$('stopTaskBtn').addEventListener('click', () => send({type:'STOP_GAME_TASK'}));
$('recoverTaskBtn').addEventListener('click', () => { if (confirm('Đã kiểm tra robot đứng yên, tay gắp an toàn, DISARM và khôi phục bàn đúng trước task lỗi?')) send({type:'RECOVER_GAME',confirmed:true}); });
els.clearLog.addEventListener('click', monitor.clear);

monitor.init();
connect();
