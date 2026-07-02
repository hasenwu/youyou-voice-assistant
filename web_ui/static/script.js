/**
 * 优优 · 智能语音中控 — 前端交互 + 声纹可视化
 */

// ═══════════════════════════════════════
//  动态粒子背景
// ═══════════════════════════════════════
(function initParticles() {
    const canvas = document.getElementById('particleCanvas');
    if (!canvas) return;
    const ctx = canvas.getContext('2d');

    function resize() {
        canvas.width = window.innerWidth;
        canvas.height = window.innerHeight;
    }
    resize();
    window.addEventListener('resize', resize);

    const particles = [];
    const count = Math.min(50, Math.floor(window.innerWidth / 30));

    for (let i = 0; i < count; i++) {
        particles.push({
            x: Math.random() * canvas.width,
            y: Math.random() * canvas.height,
            r: Math.random() * 2 + 1,
            vx: (Math.random() - 0.5) * 0.3,
            vy: (Math.random() - 0.5) * 0.3,
            alpha: Math.random() * 0.4 + 0.1
        });
    }

    let _lastFrame = 0;
    const FRAME_INTERVAL = 1000 / 30; // 30fps 节流

    function animate(timestamp) {
        requestAnimationFrame(animate);

        // 页面不可见时暂停
        if (typeof _particlesPaused !== 'undefined' && _particlesPaused) return;

        // 30fps 节流
        if (timestamp - _lastFrame < FRAME_INTERVAL) return;
        _lastFrame = timestamp;

        ctx.clearRect(0, 0, canvas.width, canvas.height);

        for (let i = 0; i < particles.length; i++) {
            const p = particles[i];
            p.x += p.vx;
            p.y += p.vy;

            if (p.x < 0) p.x = canvas.width;
            if (p.x > canvas.width) p.x = 0;
            if (p.y < 0) p.y = canvas.height;
            if (p.y > canvas.height) p.y = 0;

            ctx.beginPath();
            ctx.arc(p.x, p.y, p.r, 0, Math.PI * 2);
            ctx.fillStyle = `rgba(100, 140, 180, ${p.alpha})`;
            ctx.fill();

            // 连接相近的粒子
            for (let j = i + 1; j < particles.length; j++) {
                const p2 = particles[j];
                const dx = p.x - p2.x;
                const dy = p.y - p2.y;
                const dist = Math.sqrt(dx * dx + dy * dy);
                if (dist < 120) {
                    ctx.beginPath();
                    ctx.moveTo(p.x, p.y);
                    ctx.lineTo(p2.x, p2.y);
                    ctx.strokeStyle = `rgba(100, 140, 180, ${0.15 * (1 - dist / 120)})`;
                    ctx.lineWidth = 0.5;
                    ctx.stroke();
                }
            }
        }
    }
    requestAnimationFrame(animate);
})();

// ═══════════════════════════════════════
//  声纹可视化
// ═══════════════════════════════════════
window.mouthSpeakingUntil = 0;

(function initVoiceprint() {
    const canvas = document.getElementById('voiceprintCanvas');
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    const W = canvas.width, H = canvas.height;
    const centerY = H / 2;

    // 声纹条参数
    const barCount = 24;
    const barWidth = 3;
    const gap = 5;
    const totalWidth = barCount * barWidth + (barCount - 1) * gap;
    const startX = (W - totalWidth) / 2;
    const maxBarH = 26;
    const minBarH = 3;

    let frame = 0;
    let energy = 0;      // 当前能量 0~1（平滑过渡）

    function animate() {
        ctx.clearRect(0, 0, W, H);
        frame++;

        const speaking = Date.now() < window.mouthSpeakingUntil;
        const targetEnergy = speaking ? 1 : 0;
        energy += (targetEnergy - energy) * 0.08;

        for (let i = 0; i < barCount; i++) {
            const x = startX + i * (barWidth + gap);
            const norm = (i - (barCount - 1) / 2) / ((barCount - 1) / 2); // -1 ~ 1
            const absNorm = Math.abs(norm);

            // 待机：平静波纹左右飘动
            const idlePhase = frame * 0.028 + i * 0.38;
            const idleH =
                Math.sin(idlePhase) * 4 * (1 - absNorm * 0.3) +
                Math.sin(idlePhase * 0.55 + 1.3) * 2.5 +
                minBarH;

            // 发声：活跃振动
            const speakPhase = frame * 0.11 + i * 0.48;
            const speakH =
                Math.sin(speakPhase) * maxBarH * 0.52 * (1 - absNorm * 0.35) +
                Math.sin(speakPhase * 2.1 + 0.6) * maxBarH * 0.26 +
                Math.sin(speakPhase * 0.65 + 2.0) * maxBarH * 0.16 +
                minBarH + 5;

            const h = Math.max(minBarH, idleH * (1 - energy) + speakH * energy);
            const y = centerY - h / 2;

            // 波纹颜色（浅色模式深色 / 深色模式白色）
            const alpha = 0.35 + energy * 0.50;
            const isDark = document.documentElement.getAttribute('data-theme') === 'dark';
            const barColor = isDark
                ? `rgba(255, 255, 255, ${alpha})`
                : `rgba(44, 44, 44, ${alpha})`;

            ctx.fillStyle = barColor;
            ctx.beginPath();
            const r = barWidth / 2;
            ctx.moveTo(x + r, y);
            ctx.lineTo(x + barWidth - r, y);
            ctx.arcTo(x + barWidth, y, x + barWidth, y + r, r);
            ctx.lineTo(x + barWidth, y + h - r);
            ctx.arcTo(x + barWidth, y + h, x + barWidth - r, y + h, r);
            ctx.lineTo(x + r, y + h);
            ctx.arcTo(x, y + h, x, y + h - r, r);
            ctx.lineTo(x, y + r);
            ctx.arcTo(x, y, x + r, y, r);
            ctx.closePath();
            ctx.fill();
        }

        requestAnimationFrame(animate);
    }

    animate();
})();

// ═══════════════════════════════════════
//  时间戳初始化
// ═══════════════════════════════════════
(function () {
    const el = document.getElementById('initTime');
    if (el) el.textContent = new Date().toLocaleTimeString('zh-CN', {hour:'2-digit',minute:'2-digit'});
})();

// ════════════════════════════════════
//  发送消息
// ════════════════════════════════════
async function sendMessage() {
    const input = document.getElementById('chatInput');
    const text = input.value.trim();
    if (!text) return;
    input.value = '';

    addMessage('user', text);
    input.disabled = true;
    showTypingIndicator();

    try {
        const res = await fetch('/api/execute', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({text})
        });
        const data = await res.json();
        hideTypingIndicator();
        // 后端说没连接 → 同步前端状态
        if (data.type === 'no_connect' && _connected) {
            _connected = false;
            const btn = document.getElementById('connectBtn');
            btn.textContent = '连接'; btn.classList.remove('connected');
            document.getElementById('connStatus').innerHTML = '<span class="dot dot-red"></span> 未连接';
            const hdr = document.getElementById('headerConnStatus');
            if (hdr) hdr.innerHTML = '<span class="dot dot-gray"></span><span class="header-status-label">待连接</span>';
        }
        addMessage('bot', data.msg);
        if (data.type === 'command') refreshMirrorNow();
    } catch (e) {
        hideTypingIndicator();
        addMessage('bot', '网络错误，请检查后端是否启动');
    }
    input.disabled = false;
    input.focus();
}

// ════════════════════════════════════
//  打字指示器
// ════════════════════════════════════
function showTypingIndicator() {
    const container = document.getElementById('chatMessages');
    if (document.getElementById('typingIndicator')) return;

    const row = document.createElement('div');
    row.id = 'typingIndicator';
    row.className = 'typing-indicator';
    row.innerHTML = `
        <img src="/static/icon_youyou_image.jpg" class="msg-avatar">
        <div class="typing-dots">
            <span></span><span></span><span></span>
        </div>`;
    container.appendChild(row);
    container.scrollTop = container.scrollHeight;
}

function hideTypingIndicator() {
    const el = document.getElementById('typingIndicator');
    if (el) el.remove();
}

// ════════════════════════════════════
//  添加消息气泡
// ════════════════════════════════════
function addMessage(type, text) {
    const container = document.getElementById('chatMessages');
    const now = new Date().toLocaleTimeString('zh-CN', {hour:'2-digit', minute:'2-digit'});

    const row = document.createElement('div');
    row.className = `msg-row ${type}`;

    if (type === 'bot') {
        row.innerHTML = `
            <img src="/static/icon_youyou_image.jpg" class="msg-avatar">
            <div class="msg-content">
                <div class="msg-bubble bot-bubble">${escapeHtml(text)}</div>
                <div class="msg-time">${now}</div>
            </div>`;
        // 触发嘴部说话动画（时长根据文字长度）
        const duration = Math.min(Math.max(text.length * 80, 800), 4000);
        window.mouthSpeakingUntil = Date.now() + duration;
        // 触发侧边栏头像呼吸光环
        const sidebarAvatar = document.querySelector('.avatar-img');
        if (sidebarAvatar) {
            sidebarAvatar.classList.add('speaking');
            setTimeout(() => sidebarAvatar.classList.remove('speaking'), duration);
        }
    } else {
        row.innerHTML = `
            <div class="msg-content">
                <div class="msg-bubble user-bubble">${escapeHtml(text)}</div>
                <div class="msg-time">${now}</div>
            </div>`;
    }

    container.appendChild(row);

    // 如果用户在底部，自动滚动；否则显示"新消息"提示
    if (_scrolledUp && type === 'bot') {
        _hasNewMsg = true;
        showNewMsgIndicator();
    } else {
        container.scrollTop = container.scrollHeight;
    }
}

function escapeHtml(s) {
    const d = document.createElement('div');
    d.textContent = s;
    return d.innerHTML.replace(/\n/g, '<br>');
}

// ════════════════════════════════════
//  连接设备
// ════════════════════════════════════
let _connected = false;

async function connectDevice() {
    const ip = document.getElementById('ipInput').value.trim();
    if (!ip) return;
    const btn = document.getElementById('connectBtn');

    // 已连接 → 断开
    if (_connected) {
        await disconnectDevice();
        return;
    }

    btn.innerHTML = '<span class="btn-spinner"></span> 连接中'; btn.disabled = true;
    try {
        const res = await fetch('/api/connect', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({ip})
        });
        const data = await res.json();
        if (data.ok) {
            _connected = true;
            document.getElementById('connStatus').innerHTML = '<span class="dot dot-green"></span> 已连接';
            const hdr = document.getElementById('headerConnStatus');
            if (hdr) hdr.innerHTML = '<span class="dot dot-green"></span><span class="header-status-label">已连接</span>';
            btn.textContent = '已连接 ✓'; btn.disabled = false;
            btn.classList.add('connected');
            showToast(data.msg, 'success');
        } else {
            btn.textContent = '连接设备'; btn.disabled = false;
            showToast(data.msg, 'error');
        }
    } catch (e) {
        btn.textContent = '连接设备'; btn.disabled = false;
        showToast('连接失败', 'error');
    }
}

async function disconnectDevice() {
    const btn = document.getElementById('connectBtn');
    btn.innerHTML = '<span class="btn-spinner"></span> 断开中'; btn.disabled = true;
    try {
        await fetch('/api/disconnect', {method: 'POST'});
    } catch (e) {}
    _connected = false;
    document.getElementById('connStatus').innerHTML = '<span class="dot dot-red"></span> 未连接';
    const hdr = document.getElementById('headerConnStatus');
    if (hdr) hdr.innerHTML = '<span class="dot dot-gray"></span><span class="header-status-label">待连接</span>';
    btn.textContent = '连接';
    btn.disabled = false;
    btn.classList.remove('connected');
    // 如果镜像开着，也停掉
    if (typeof mirrorActive !== 'undefined' && mirrorActive) {
        mirrorStop();
    }
    showToast('已断开连接', 'info');
}

// ════════════════════════════════════
//  PTT 按 V 说话
// ════════════════════════════════════
let pttPressed = false;

// 键盘监听：按下 V 开始，松开 V 结束
document.addEventListener('keydown', (e) => {
    if (e.key === 'v' && !e.repeat && !pttPressed) {
        const tag = document.activeElement?.tagName;
        if (tag === 'INPUT' || tag === 'TEXTAREA') return;
        e.preventDefault();
        pttStart();
    }
    if (e.key === 'Escape') {
        e.preventDefault();
        pttAbort();
        return;
    }
});
document.addEventListener('keyup', (e) => {
    if (e.key === 'v' && pttPressed) {
        const tag = document.activeElement?.tagName;
        if (tag === 'INPUT' || tag === 'TEXTAREA') return;
        pttStop();
    }
});

function pttStart() {
    if (pttPressed) return;
    pttPressed = true;

    const btn = document.getElementById('pttBtn');
    const abortBtn = document.getElementById('pttAbortBtn');
    const status = document.getElementById('pttStatus');
    btn.classList.add('recording');
    abortBtn.style.display = 'inline-block';
    status.innerHTML = '<span class="dot dot-green pulse"></span> 录音中…松开 V 结束';

    fetch('/api/ptt_start', {method: 'POST'})
        .then(res => res.json())
        .then(data => { if (!data.ok) { addMessage('bot', data.msg); resetPttBtn(); }})
        .catch(() => { addMessage('bot', '启动录音失败'); resetPttBtn(); });

    // 开启波形可视化
    startWaveform();
}

function pttStop(retryCount) {
    retryCount = retryCount || 0;
    if (!pttPressed) return;
    pttPressed = false;

    const btn = document.getElementById('pttBtn');
    const abortBtn = document.getElementById('pttAbortBtn');
    const status = document.getElementById('pttStatus');
    btn.disabled = true;
    abortBtn.style.display = 'none';
    status.innerHTML = '<span class="dot dot-orange"></span> 识别中…';

    fetch('/api/ptt_stop', {method: 'POST'})
        .then(res => res.json())
        .then(data => {
            // 松手太快，服务端还没开始录音 → 等一会重试
            if (!data.ok && data.msg === '未在录音' && retryCount < 5) {
                pttPressed = true;
                setTimeout(() => pttStop(retryCount + 1), 200);
                return;
            }
            if (data.user) addMessage('user', '[语音] ' + data.user);
            if (data.bot) addMessage('bot', data.bot);
            if (data.bot) refreshMirrorNow();  // PTT 执行了指令，立即刷新镜像
            resetPttBtn();
        })
        .catch(() => { addMessage('bot', '识别失败'); resetPttBtn(); });
}

function pttAbort() {
    pttPressed = false;
    fetch('/api/ptt_abort', {method: 'POST'}).catch(() => {});
    resetPttBtn();
    showToast('已强制停止录音', 'info');
}

function resetPttBtn() {
    pttPressed = false;
    const btn = document.getElementById('pttBtn');
    const abortBtn = document.getElementById('pttAbortBtn');
    const status = document.getElementById('pttStatus');
    btn.classList.remove('recording');
    btn.disabled = false;
    abortBtn.style.display = 'none';
    status.innerHTML = '<span class="dot dot-gray"></span> 按下键盘 <kbd>V</kbd> 说话，<kbd>Esc</kbd> 取消';
    stopWaveform();
}

// ════════════════════════════════════
//  实时波形可视化
// ════════════════════════════════════
let waveAudioCtx = null;
let waveAnalyser = null;
let waveAnimId = null;
let waveStream = null;

async function startWaveform() {
    const canvas = document.getElementById('waveCanvas');
    if (!canvas) return;
    canvas.style.display = 'block';

    try {
        if (!waveAudioCtx) {
            waveAudioCtx = new (window.AudioContext || window.webkitAudioContext)();
        }
        if (waveAudioCtx.state === 'suspended') {
            await waveAudioCtx.resume();
        }
        waveStream = await navigator.mediaDevices.getUserMedia({ audio: true });
        const source = waveAudioCtx.createMediaStreamSource(waveStream);
        waveAnalyser = waveAudioCtx.createAnalyser();
        waveAnalyser.fftSize = 256;
        waveAnalyser.smoothingTimeConstant = 0.7;
        source.connect(waveAnalyser);
        // 不连接到扬声器（仅可视化）
        drawWaveform(canvas);
    } catch (e) {
        console.warn('麦克风可视化失败:', e);
        canvas.style.display = 'none';
    }
}

function stopWaveform() {
    const canvas = document.getElementById('waveCanvas');
    if (canvas) canvas.style.display = 'none';
    if (waveAnimId) { cancelAnimationFrame(waveAnimId); waveAnimId = null; }
    if (waveStream) {
        waveStream.getTracks().forEach(t => t.stop());
        waveStream = null;
    }
}

function drawWaveform(canvas) {
    if (!waveAnalyser) return;
    const ctx = canvas.getContext('2d');
    const W = canvas.width, H = canvas.height;
    const bufferLength = waveAnalyser.frequencyBinCount;
    const dataArray = new Uint8Array(bufferLength);

    function draw() {
        waveAnimId = requestAnimationFrame(draw);
        waveAnalyser.getByteTimeDomainData(dataArray);

        ctx.clearRect(0, 0, W, H);

        // 背景渐变
        const bg = ctx.createLinearGradient(0, 0, 0, H);
        bg.addColorStop(0, 'rgba(0,120,255,0.10)');
        bg.addColorStop(1, 'rgba(0,120,255,0.02)');
        ctx.fillStyle = bg;
        ctx.fillRect(0, 0, W, H);

        // 波形线
        ctx.lineWidth = 2;
        ctx.strokeStyle = '#0078FF';
        ctx.beginPath();
        const sliceWidth = W / bufferLength;
        let x = 0;
        for (let i = 0; i < bufferLength; i++) {
            const v = dataArray[i] / 128.0;
            const y = (v * H) / 2;
            if (i === 0) ctx.moveTo(x, y);
            else ctx.lineTo(x, y);
            x += sliceWidth;
        }
        ctx.stroke();

        // 填充区域
        ctx.lineTo(W, H / 2);
        ctx.lineTo(0, H / 2);
        ctx.closePath();
        const fill = ctx.createLinearGradient(0, 0, 0, H);
        fill.addColorStop(0, 'rgba(0,120,255,0.25)');
        fill.addColorStop(1, 'rgba(0,120,255,0.02)');
        ctx.fillStyle = fill;
        ctx.fill();
    }
    draw();
}

// ════════════════════════════════════
//  指令说明
// ════════════════════════════════════
const _helpCats = [
    ['屏幕控制', ['lock_screen','unlock_screen','go_home','go_back']],
    ['声音', ['mute','unmute','volume_up','volume_down']],
    ['亮度', ['brightness_up','brightness_down']],
    ['快捷开关', ['toggle_bluetooth','open_bluetooth','close_bluetooth',
                  'toggle_eye_care','open_eye_care','close_eye_care',
                  'toggle_night_mode','open_night_mode','close_night_mode']],
    ['打开应用', ['open_bilibili','open_qq','open_kugou','open_camera','open_settings','open_control_center']],
    ['滑动操作', ['swipe_up','swipe_down','swipe_left','swipe_right']],
    ['媒体控制', ['media_play','media_pause','media_next','media_previous']],
    ['相机', ['camera_shoot']],
    ['唤醒词', ['wake_youyou','wake_heyyou']],
];
let _helpData = null;

async function showCommands() {
    const modal = document.getElementById('helpModal');
    const content = document.getElementById('helpContent');
    modal.classList.add('show');
    // 隐藏最小化部件
    document.getElementById('helpMini')?.classList.remove('show');

    try {
        const res = await fetch('/api/commands');
        _helpData = await res.json();
        const data = _helpData;
        content.innerHTML = _helpCats.map(([cat, acts]) =>
            `<div class="help-category">${cat}</div>` +
            acts.map(a => {
                const label = data.labels[a] || a;
                const aliases = (data.aliases[a] || []).slice(0,3).join('、');
                return `<div class="help-item"><span class="help-label">${label}</span><span class="help-aliases">${aliases}</span></div>`;
            }).join('')
        ).join('');
    } catch (e) {
        content.innerHTML = '<div style="color:#333">加载失败</div>';
    }
}

function closeHelp() {
    document.getElementById('helpModal').classList.remove('show');
    document.getElementById('helpMini')?.classList.remove('show');
}

function minimizeHelp() {
    // 关闭弹窗
    document.getElementById('helpModal').classList.remove('show');
    // 渲染最小化部件（仅指令名称）
    const miniContent = document.getElementById('helpMiniContent');
    if (miniContent && _helpData) {
        const data = _helpData;
        miniContent.innerHTML = _helpCats.map(([cat, acts]) =>
            `<div class="help-mini-cat">${cat}</div>` +
            acts.map(a => {
                const label = data.labels[a] || a;
                return `<div class="help-mini-item">${label}</div>`;
            }).join('')
        ).join('');
    }
    document.getElementById('helpMini')?.classList.add('show');
}

function expandHelp() {
    document.getElementById('helpMini')?.classList.remove('show');
    showCommands();
}

function closeMinimizedHelp() {
    document.getElementById('helpMini')?.classList.remove('show');
}

// ════════════════════════════════════
//  屏幕镜像
// ════════════════════════════════════
let mirrorActive = false;
let mirrorTimer = null;

async function toggleMirror() {
    if (mirrorActive) {
        mirrorStop();
    } else {
        mirrorStart();
    }
}

async function mirrorStart() {
    const panel = document.getElementById('mirrorPanel');
    const chat  = document.querySelector('.chat-area');
    const btn   = document.getElementById('mirrorBtn');

    // 显示面板（带加载动画）
    panel.classList.add('connecting');
    panel.classList.add('active');
    chat.classList.add('shrink');

    try {
        const res  = await fetch('/api/mirror_start', {method: 'POST'});
        const data = await res.json();
        if (!data.ok) {
            panel.classList.remove('active', 'connecting');
            chat.classList.remove('shrink');
            return;
        }
    } catch (e) {
        addMessage('bot', '屏幕镜像启动失败');
        panel.classList.remove('active', 'connecting');
        chat.classList.remove('shrink');
        return;
    }

    mirrorActive = true;
    panel.classList.remove('connecting');
    btn.innerHTML = '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg> 关闭镜像';
    btn.classList.add('active');
    // 定时刷新截图（加时间戳避免缓存）
    mirrorTimer = setInterval(() => {
        document.getElementById('mirrorImg').src = '/static/mirror.png?t=' + Date.now();
    }, 300);
}

// 命令执行后立即刷新镜像（不等下一个轮询周期）
function refreshMirrorNow() {
    if (!mirrorActive) return;
    // 后端立即启动截图线程(PNG优先~0.5-0.8s)，双次刷新覆盖
    setTimeout(() => {
        document.getElementById('mirrorImg').src = '/static/mirror.png?t=' + Date.now();
    }, 250);
    setTimeout(() => {
        document.getElementById('mirrorImg').src = '/static/mirror.png?t=' + Date.now();
    }, 650);
}

async function mirrorStop() {
    mirrorActive = false;
    clearInterval(mirrorTimer);
    mirrorTimer = null;
    fetch('/api/mirror_stop', {method: 'POST'}).catch(() => {});

    const panel = document.getElementById('mirrorPanel');
    const chat  = document.querySelector('.chat-area');
    const btn   = document.getElementById('mirrorBtn');

    panel.classList.remove('active');
    chat.classList.remove('shrink');
    btn.innerHTML = '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="3" width="20" height="14" rx="2"/><line x1="8" y1="21" x2="16" y2="21"/><line x1="12" y1="17" x2="12" y2="21"/></svg> 屏幕镜像';
    btn.classList.remove('active');

    // 等动画结束后再清理
    setTimeout(() => {
        if (!mirrorActive) {
            panel.classList.remove('connecting');
        }
    }, 500);
}

// ════════════════════════════════════
//  底部菜单
// ════════════════════════════════════
function toggleFooterMenu() {
    const menu = document.getElementById('footerMenu');
    const btn = document.querySelector('.footer-menu-btn');
    const isOpen = menu.classList.toggle('show');
    if (btn) btn.setAttribute('aria-expanded', isOpen);
    if (isOpen) {
        // 聚焦第一个菜单项
        const firstItem = menu.querySelector('.footer-menu-item');
        if (firstItem) firstItem.focus();
    }
}

// 菜单键盘导航
document.addEventListener('keydown', (e) => {
    const menu = document.getElementById('footerMenu');
    if (!menu || !menu.classList.contains('show')) return;

    const items = Array.from(menu.querySelectorAll('.footer-menu-item'));
    const currentIndex = items.indexOf(document.activeElement);

    if (e.key === 'Escape') {
        menu.classList.remove('show');
        document.querySelector('.footer-menu-btn')?.focus();
        e.preventDefault();
    } else if (e.key === 'ArrowDown') {
        const next = (currentIndex + 1) % items.length;
        items[next].focus();
        e.preventDefault();
    } else if (e.key === 'ArrowUp') {
        const prev = (currentIndex - 1 + items.length) % items.length;
        items[prev].focus();
        e.preventDefault();
    }
});

// 菜单项回车触发
document.querySelectorAll('.footer-menu-item').forEach(item => {
    item.addEventListener('keydown', (e) => {
        if (e.key === 'Enter' || e.key === ' ') {
            e.preventDefault();
            item.click();
        }
    });
});

// 点击外部关闭菜单
document.addEventListener('click', (e) => {
    const menu = document.getElementById('footerMenu');
    const btn = document.querySelector('.footer-menu-btn');
    if (menu && menu.classList.contains('show') &&
        !e.target.closest('.sidebar-footer')) {
        menu.classList.remove('show');
        if (btn) btn.setAttribute('aria-expanded', 'false');
    }
});

// Ctrl+K 打开指令面板
document.addEventListener('keydown', (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key === 'k') {
        e.preventDefault();
        openCmdPalette();
    }
    // Esc 关闭弹窗
    if (e.key === 'Escape') {
        if (document.getElementById('cmdPaletteOverlay')?.classList.contains('show')) { closeCmdPalette(); return; }
        if (document.getElementById('helpModal')?.classList.contains('show')) closeHelp();
        if (document.getElementById('debugModal')?.classList.contains('show')) closeDebug();
        if (document.getElementById('asrTestModal')?.classList.contains('show')) closeAsrTest();
        if (document.getElementById('recordingsModal')?.classList.contains('show')) closeRecordings();
    }
});

// ════════════════════════════════════
//  深色模式
// ════════════════════════════════════
function _updateLogo(isDark) {
    const logo = document.getElementById('headerLogo');
    if (logo) {
        logo.src = isDark
            ? '/static/icon_youyou_logo_inverted.png'
            : '/static/icon_youyou_logo.png';
    }
}

(function initDarkMode() {
    const saved = localStorage.getItem('uu_dark_mode');
    if (saved === '1') {
        document.documentElement.setAttribute('data-theme', 'dark');
        const tgl = document.getElementById('darkModeToggle');
        if (tgl) tgl.innerHTML = '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="5"/><line x1="12" y1="1" x2="12" y2="3"/><line x1="12" y1="21" x2="12" y2="23"/><line x1="4.22" y1="4.22" x2="5.64" y2="5.64"/><line x1="18.36" y1="18.36" x2="19.78" y2="19.78"/><line x1="1" y1="12" x2="3" y2="12"/><line x1="21" y1="12" x2="23" y2="12"/><line x1="4.22" y1="19.78" x2="5.64" y2="18.36"/><line x1="18.36" y1="5.64" x2="19.78" y2="4.22"/></svg>';
        _updateLogo(true);
    }
})();

function toggleDarkMode() {
    const isDark = document.documentElement.getAttribute('data-theme') === 'dark';
    if (isDark) {
        document.documentElement.removeAttribute('data-theme');
        localStorage.setItem('uu_dark_mode', '0');
        const tgl = document.getElementById('darkModeToggle');
        if (tgl) tgl.textContent = '';
        _updateLogo(false);
    } else {
        document.documentElement.setAttribute('data-theme', 'dark');
        localStorage.setItem('uu_dark_mode', '1');
        const tgl = document.getElementById('darkModeToggle');
        if (tgl) tgl.innerHTML = '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="5"/><line x1="12" y1="1" x2="12" y2="3"/><line x1="12" y1="21" x2="12" y2="23"/><line x1="4.22" y1="4.22" x2="5.64" y2="5.64"/><line x1="18.36" y1="18.36" x2="19.78" y2="19.78"/><line x1="1" y1="12" x2="3" y2="12"/><line x1="21" y1="12" x2="23" y2="12"/><line x1="4.22" y1="19.78" x2="5.64" y2="18.36"/><line x1="18.36" y1="5.64" x2="19.78" y2="4.22"/></svg>';
        _updateLogo(true);
    }
    // 关闭菜单
    document.getElementById('footerMenu').classList.remove('show');
}

// ════════════════════════════════════
//  调试面板
// ════════════════════════════════════
let debugTimer = null;

async function showDebugPanel() {
    document.getElementById('footerMenu').classList.remove('show');
    document.getElementById('debugModal').classList.add('show');
    refreshDebug();
    // 每 2s 自动刷新
    debugTimer = setInterval(refreshDebug, 2000);
}

function closeDebug() {
    document.getElementById('debugModal').classList.remove('show');
    clearInterval(debugTimer);
    debugTimer = null;
}

async function refreshDebug() {
    const el = document.getElementById('debugContent');
    try {
        const res = await fetch('/api/debug_state');
        const data = await res.json();
        const rows = [
            ['蓝牙', data.bluetooth?.parsed || 'unknown'],
            ['夜间模式', data.night_mode?.parsed || 'unknown'],
            ['护眼模式', data.eye_care?.parsed || 'unknown'],
            ['屏幕状态', data.screen?.parsed || 'unknown'],
        ];
        el.innerHTML = rows.map(([name, val]) =>
            `<div class="debug-row">
                <span class="debug-row-name">${name}</span>
                <span class="debug-row-val ${val}">${val}</span>
            </div>`
        ).join('');
    } catch (e) {
        el.innerHTML = '<div class="debug-loading">加载失败</div>';
    }
}

// ════════════════════════════════════
//  ASR 测试
// ════════════════════════════════════
//  ASR 测试 — Web Audio API 直采 PCM → 标准 WAV
// ════════════════════════════════════
let asrAudioCtx = null;
let asrSource = null;
let asrProcessor = null;
let asrStream = null;
let asrSamples = [];
let asrRecording = false;
let asrAutoStopTimer = null;
let asrActualSR = 16000;

function showAsrTest() {
    document.getElementById('footerMenu').classList.remove('show');
    document.getElementById('asrTestModal').classList.add('show');
}

function closeAsrTest() {
    document.getElementById('asrTestModal').classList.remove('show');
    stopAsrCapture();
    resetAsrTestUI();
    document.getElementById('asrTestResult').style.display = 'none';
}

function resetAsrTestUI() {
    const btn = document.getElementById('asrTestRecBtn');
    btn.innerHTML = '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round" style="vertical-align:-2px"><path d="M12 1a3 3 0 0 0-3 3v8a3 3 0 0 0 6 0V4a3 3 0 0 0-3-3z"/><path d="M19 10v2a7 7 0 0 1-14 0v-2"/><line x1="12" y1="19" x2="12" y2="23"/><line x1="8" y1="23" x2="16" y2="23"/></svg> 开始录制';
    btn.disabled = false;
    document.getElementById('asrTestStatus').textContent = '';
}

/**
 * 将 Float32 PCM 采样降采样到 16kHz 并构建 WAV Blob
 */
function buildWavBlob(samples, inputSampleRate) {
    const TARGET_SR = 16000;
    // 降采样
    let pcm;
    if (inputSampleRate === TARGET_SR) {
        pcm = samples;
    } else {
        const ratio = inputSampleRate / TARGET_SR;
        const newLen = Math.round(samples.length / ratio);
        pcm = new Float32Array(newLen);
        for (let i = 0; i < newLen; i++) {
            const srcIdx = i * ratio;
            const lo = Math.floor(srcIdx);
            const hi = Math.min(lo + 1, samples.length - 1);
            const frac = srcIdx - lo;
            pcm[i] = samples[lo] * (1 - frac) + samples[hi] * frac;
        }
    }
    // Float32 → Int16
    const int16 = new Int16Array(pcm.length);
    for (let i = 0; i < pcm.length; i++) {
        const s = Math.max(-1, Math.min(1, pcm[i]));
        int16[i] = s < 0 ? s * 0x8000 : s * 0x7FFF;
    }
    // 构建 WAV 头（44 字节）
    const wavBuf = new ArrayBuffer(44 + int16.length * 2);
    const view = new DataView(wavBuf);
    const writeStr = (off, str) => { for (let i = 0; i < str.length; i++) view.setUint8(off + i, str.charCodeAt(i)); };
    writeStr(0, 'RIFF');
    view.setUint32(4, 36 + int16.length * 2, true);
    writeStr(8, 'WAVE');
    writeStr(12, 'fmt ');
    view.setUint32(16, 16, true);       // fmt chunk size
    view.setUint16(20, 1, true);        // PCM
    view.setUint16(22, 1, true);        // mono
    view.setUint32(24, TARGET_SR, true); // sample rate
    view.setUint32(28, TARGET_SR * 2, true); // byte rate
    view.setUint16(32, 2, true);        // block align
    view.setUint16(34, 16, true);       // bits per sample
    writeStr(36, 'data');
    view.setUint32(40, int16.length * 2, true);
    // 写入 PCM 数据
    const pcmBytes = new Uint8Array(wavBuf, 44);
    const pcmView = new DataView(wavBuf, 44);
    for (let i = 0; i < int16.length; i++) {
        pcmView.setInt16(i * 2, int16[i], true);
    }
    return new Blob([wavBuf], { type: 'audio/wav' });
}

function stopAsrCapture(keepMicOpen) {
    asrRecording = false;
    if (asrAutoStopTimer) { clearTimeout(asrAutoStopTimer); asrAutoStopTimer = null; }
    if (asrProcessor) { try { asrProcessor.disconnect(); } catch(e){} asrProcessor = null; }
    if (asrSource) { try { asrSource.disconnect(); } catch(e){} asrSource = null; }
    if (!keepMicOpen) {
        if (asrStream) { asrStream.getTracks().forEach(t => t.stop()); asrStream = null; }
        if (asrAudioCtx && asrAudioCtx.state !== 'closed') { try { asrAudioCtx.close(); } catch(e){} asrAudioCtx = null; }
    }
}

async function sendAsrWav(wavBlob, expected = '') {
    const form = new FormData();
    form.append('audio', wavBlob, 'recording.wav');
    if (expected) form.append('expected', expected);
    resetAsrTestUI(); // 先重置按钮为“开始录制”
    try {
        const res = await fetch('/api/asr_test', { method: 'POST', body: form });
        const data = await res.json();
        if (data.ok) {
            document.getElementById('asrTestText').textContent = data.text || '(空)';
            document.getElementById('asrTestConf').textContent = data.confidence?.toFixed(4) || '-';
            // 显示原始解码和纠错信息
            if (data.raw_text && data.raw_text !== data.text) {
                document.getElementById('asrTestRaw').textContent = data.raw_text + ' (' + data.raw_conf?.toFixed(4) + ')';
                document.getElementById('asrRawRow').style.display = 'block';
            } else {
                document.getElementById('asrRawRow').style.display = 'none';
            }
            if (data.corrected) {
                document.getElementById('asrTestCorr').textContent = '是 (编辑距离 ' + data.edit_dist + ')';
                document.getElementById('asrCorrRow').style.display = 'block';
            } else {
                document.getElementById('asrCorrRow').style.display = 'none';
            }
            document.getElementById('asrTestResult').style.display = 'block';
            return data; // 返回给批量测试使用
        } else {
            document.getElementById('asrTestStatus').textContent = data.msg || '识别失败';
            return null;
        }
    } catch (e) {
        document.getElementById('asrTestStatus').textContent = '请求失败';
        return null;
    }
}

async function asrTestRecord() {
    // 如果正在录制 → 停止并发送
    if (asrRecording) {
        stopAsrCapture();
        document.getElementById('asrTestStatus').textContent = '识别中…';
        if (asrSamples.length > asrActualSR * 0.1) {
            const blob = buildWavBlob(new Float32Array(asrSamples), asrActualSR);
            await sendAsrWav(blob);
        } else {
            document.getElementById('asrTestStatus').textContent = '录音太短';
            resetAsrTestUI();
        }
        return;
    }

    // 开始录制
    asrSamples = [];
    document.getElementById('asrTestResult').style.display = 'none';
    document.getElementById('asrTestStatus').textContent = '初始化麦克风…';
    try {
        asrStream = await navigator.mediaDevices.getUserMedia({ audio: { sampleRate: 16000, channelCount: 1, echoCancellation: true } });
        asrAudioCtx = new (window.AudioContext || window.webkitAudioContext)();
        if (asrAudioCtx.state === 'suspended') await asrAudioCtx.resume();
        asrSource = asrAudioCtx.createMediaStreamSource(asrStream);
        // ScriptProcessorNode: 2048 samples per buffer（更低延迟），mono input, mono output
        asrProcessor = asrAudioCtx.createScriptProcessor(2048, 1, 1);
        const actualSR = asrAudioCtx.sampleRate; // 浏览器实际采样率（通常 48kHz）
        asrActualSR = actualSR;

        asrProcessor.onaudioprocess = (ev) => {
            if (!asrRecording) return;
            const input = ev.inputBuffer.getChannelData(0);
            // 如果浏览器采样率不是 16kHz，需要后续降采样
            for (let i = 0; i < input.length; i++) {
                asrSamples.push(input[i]);
            }
        };
        asrSource.connect(asrProcessor);
        // ScriptProcessorNode 必须连接音频图才能触发 onaudioprocess
        // 通过 gain=0 的 GainNode 连接 destination，触发回调但无声音输出
        const _silentGain = asrAudioCtx.createGain();
        _silentGain.gain.value = 0;
        asrProcessor.connect(_silentGain);
        _silentGain.connect(asrAudioCtx.destination);
        asrRecording = true;

        document.getElementById('asrTestRecBtn').innerHTML = '<svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor" style="vertical-align:-2px"><rect x="4" y="4" width="16" height="16" rx="2"/></svg> 停止录制';
        document.getElementById('asrTestStatus').textContent = '录制中…';
        document.getElementById('asrTestResult').style.display = 'none';

        // 5 秒自动停止
        asrAutoStopTimer = setTimeout(async () => {
            if (asrRecording) {
                const sr = actualSR;
                stopAsrCapture();
                document.getElementById('asrTestStatus').textContent = '识别中…';
                if (asrSamples.length > sr * 0.1) {
                    const blob = buildWavBlob(new Float32Array(asrSamples), sr);
                    await sendAsrWav(blob);
                } else {
                    document.getElementById('asrTestStatus').textContent = '录音太短';
                    resetAsrTestUI();
                }
            }
        }, 5000);
    } catch (e) {
        document.getElementById('asrTestStatus').textContent = '麦克风权限未授权';
        stopAsrCapture();
    }
}

// ════════════════════════════════════
//  录音回放
// ════════════════════════════════════
function showRecordings() {
    document.getElementById('footerMenu').classList.remove('show');
    document.getElementById('recordingsModal').classList.add('show');
    loadRecordings();
}

function closeRecordings() {
    document.getElementById('recordingsModal').classList.remove('show');
}

async function loadRecordings() {
    const el = document.getElementById('recordingsContent');
    try {
        const res = await fetch('/api/recordings');
        const data = await res.json();
        if (!data.files || data.files.length === 0) {
            el.innerHTML = `<div class="empty-state">
                <svg width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">
                    <path d="M9 18V5l12-2v13"/>
                    <circle cx="6" cy="18" r="3"/>
                    <circle cx="18" cy="16" r="3"/>
                </svg>
                <span>暂无录音</span>
            </div>`;
            return;
        }
        el.innerHTML = data.files.map(f => {
            const sizeKB = (f.size / 1024).toFixed(1);
            return `<div class="rec-item-wrapper">
                <div class="rec-item" data-filename="${f.name}">
                    <span class="rec-time">${f.time}</span>
                    <span class="rec-name">${f.name}</span>
                    <span class="rec-size">${sizeKB}KB</span>
                    <button class="rec-play" onclick="event.stopPropagation(); playRecording(this, '${f.name}')" title="播放">
                        <svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor"><polygon points="5 3 19 12 5 21 5 3"/></svg>
                    </button>
                </div>
            </div>`;
        }).join('');
    } catch (e) {
        el.innerHTML = `<div class="empty-state error">
            <svg width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">
                <circle cx="12" cy="12" r="10"/>
                <line x1="12" y1="8" x2="12" y2="12"/>
                <line x1="12" y1="16" x2="12.01" y2="16"/>
            </svg>
            <span>加载失败</span>
        </div>`;
    }
}

let currentPlayingAudio = null;
let currentPlayingBtn = null;

const ICON_PLAY = '<svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor"><polygon points="5 3 19 12 5 21 5 3"/></svg>';
const ICON_PAUSE = '<svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor"><rect x="5" y="3" width="4" height="18"/><rect x="15" y="3" width="4" height="18"/></svg>';

function playRecording(btn, filename) {
    // 如果点击的是正在播放的按钮 → 暂停
    if (btn === currentPlayingBtn && currentPlayingAudio && !currentPlayingAudio.paused) {
        currentPlayingAudio.pause();
        btn.innerHTML = ICON_PLAY;
        btn.classList.remove('playing');
        btn.title = '播放';
        return;
    }
    // 停止之前正在播放的
    if (currentPlayingAudio) {
        currentPlayingAudio.pause();
        currentPlayingAudio.currentTime = 0;
        if (currentPlayingBtn) {
            currentPlayingBtn.innerHTML = ICON_PLAY;
            currentPlayingBtn.classList.remove('playing');
            currentPlayingBtn.title = '播放';
        }
    }
    // 开始新播放
    const audio = new Audio('/api/recording/' + filename);
    currentPlayingAudio = audio;
    currentPlayingBtn = btn;
    btn.innerHTML = ICON_PAUSE;
    btn.classList.add('playing');
    btn.title = '暂停';
    audio.play().catch(() => {
        btn.innerHTML = ICON_PLAY;
        btn.classList.remove('playing');
        btn.title = '播放';
        currentPlayingAudio = null;
        currentPlayingBtn = null;
    });
    audio.addEventListener('ended', () => {
        btn.innerHTML = ICON_PLAY;
        btn.classList.remove('playing');
        btn.title = '播放';
        if (currentPlayingAudio === audio) {
            currentPlayingAudio = null;
            currentPlayingBtn = null;
        }
    });
}

// ════════════════════════════════════
//  Toast 通知系统
// ════════════════════════════════════
function showToast(message, type) {
    type = type || 'info';
    const container = document.getElementById('toastContainer');
    if (!container) return;

    const toast = document.createElement('div');
    toast.className = 'toast toast-' + type;

    const icons = {
        success: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg>',
        error: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><line x1="15" y1="9" x2="9" y2="15"/><line x1="9" y1="9" x2="15" y2="15"/></svg>',
        info: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><line x1="12" y1="16" x2="12" y2="12"/><line x1="12" y1="8" x2="12.01" y2="8"/></svg>'
    };
    toast.innerHTML = (icons[type] || icons.info) + ' ' + escapeHtml(message);
    container.appendChild(toast);

    setTimeout(() => {
        toast.classList.add('toast-out');
        setTimeout(() => toast.remove(), 300);
    }, 2800);
}


// ════════════════════════════════════
//  新消息滚动指示器
// ════════════════════════════════════
let _scrolledUp = false;
let _hasNewMsg = false;

(function initScrollTracking() {
    const chatMessages = document.getElementById('chatMessages');
    if (!chatMessages) return;

    chatMessages.addEventListener('scroll', () => {
        const threshold = 60;
        const atBottom = chatMessages.scrollHeight - chatMessages.scrollTop - chatMessages.clientHeight < threshold;
        if (atBottom) {
            _scrolledUp = false;
            _hasNewMsg = false;
            hideNewMsgIndicator();
        } else {
            _scrolledUp = true;
        }
    });
})();

function showNewMsgIndicator() {
    const el = document.getElementById('newMsgIndicator');
    if (el) el.classList.add('show');
}

function hideNewMsgIndicator() {
    const el = document.getElementById('newMsgIndicator');
    if (el) el.classList.remove('show');
}

function scrollToBottom() {
    const chatMessages = document.getElementById('chatMessages');
    if (chatMessages) {
        chatMessages.scrollTo({ top: chatMessages.scrollHeight, behavior: 'smooth' });
    }
    _scrolledUp = false;
    _hasNewMsg = false;
    hideNewMsgIndicator();
}


// ════════════════════════════════════
//  消息右键菜单
// ════════════════════════════════════
let _contextMsgText = '';
let _contextMsgBubble = null;

document.addEventListener('contextmenu', (e) => {
    const bubble = e.target.closest('.msg-bubble');
    if (bubble) {
        // 消息气泡右键 → 显示 msgContextMenu
        e.preventDefault();
        _contextMsgText = bubble.textContent.trim();
        _contextMsgBubble = bubble;
        const menu = document.getElementById('msgContextMenu');
        if (!menu) return;

        // 判断是否为用户消息（控制"重新发送"的可见性）
        const isUser = bubble.classList.contains('user-bubble');
        const resendItem = menu.querySelectorAll('.msg-context-item')[1];
        if (resendItem) resendItem.style.display = isUser ? 'flex' : 'none';

        // 定位
        const x = Math.min(e.clientX, window.innerWidth - 160);
        const y = Math.min(e.clientY, window.innerHeight - 100);
        menu.style.left = x + 'px';
        menu.style.top = y + 'px';
        menu.classList.add('show');
        document.getElementById('bgContextMenu')?.classList.remove('show');
        return;
    }

    // 聊天区域背景右键 → 显示 bgContextMenu
    const chatArea = e.target.closest('#chatMessages');
    if (chatArea) {
        e.preventDefault();
        const menu = document.getElementById('bgContextMenu');
        if (!menu) return;
        const x = Math.min(e.clientX, window.innerWidth - 160);
        const y = Math.min(e.clientY, window.innerHeight - 50);
        menu.style.left = x + 'px';
        menu.style.top = y + 'px';
        menu.classList.add('show');
        document.getElementById('msgContextMenu')?.classList.remove('show');
    }
});

document.addEventListener('click', () => {
    document.getElementById('msgContextMenu')?.classList.remove('show');
    document.getElementById('bgContextMenu')?.classList.remove('show');
});

function copyMessageText() {
    if (!_contextMsgText) return;
    navigator.clipboard.writeText(_contextMsgText).then(() => {
        showToast('已复制到剪贴板', 'success');
    }).catch(() => {
        // fallback
        const ta = document.createElement('textarea');
        ta.value = _contextMsgText;
        document.body.appendChild(ta);
        ta.select();
        document.execCommand('copy');
        ta.remove();
        showToast('已复制到剪贴板', 'success');
    });
    document.getElementById('msgContextMenu')?.classList.remove('show');
}

function resendMessage() {
    if (!_contextMsgText) return;
    document.getElementById('msgContextMenu')?.classList.remove('show');
    const input = document.getElementById('chatInput');
    if (input) {
        input.value = _contextMsgText;
        sendMessage();
    }
}

function deleteMessage() {
    if (!_contextMsgBubble) return;
    document.getElementById('msgContextMenu')?.classList.remove('show');
    const row = _contextMsgBubble.closest('.msg-row');
    if (row) {
        row.style.transition = 'opacity 0.2s ease, transform 0.2s ease';
        row.style.opacity = '0';
        row.style.transform = 'scale(0.95)';
        setTimeout(() => row.remove(), 200);
    }
    _contextMsgBubble = null;
    _contextMsgText = '';
    showToast('消息已删除', 'success');
}

function clearChatHistory() {
    document.getElementById('bgContextMenu')?.classList.remove('show');
    const container = document.getElementById('chatMessages');
    if (!container) return;
    container.innerHTML = '<div class="msg-row bot">' +
        '<img src="/static/icon_youyou_image.jpg" class="msg-avatar" alt="优优">' +
        '<div class="msg-bubble bot-bubble">你好！我是优优，你的智能语音中控。先点击左侧连接设备，就可以语音或文字控制平板啦！</div>' +
    '</div>';
    showToast('聊天记录已清空', 'success');
}


// ════════════════════════════════════
//  侧边栏折叠
// ════════════════════════════════════
function toggleSidebar() {
    const sidebar = document.querySelector('.sidebar');
    if (!sidebar) return;
    const collapsed = sidebar.classList.toggle('collapsed');
    localStorage.setItem('uu_sidebar_collapsed', collapsed ? '1' : '0');
}

(function initSidebarCollapse() {
    const saved = localStorage.getItem('uu_sidebar_collapsed');
    if (saved === '1') {
        const sidebar = document.querySelector('.sidebar');
        if (sidebar) sidebar.classList.add('collapsed');
    }
})();


// ════════════════════════════════════
//  指令面板 (Ctrl+K)
// ════════════════════════════════════
const CMD_PALETTE_ITEMS = [
    { group: '设备' },
    { label: '连接设备', icon: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="5" y="2" width="14" height="20" rx="2"/><line x1="12" y1="18" x2="12" y2="18.01"/></svg>', action: () => { document.getElementById('ipInput')?.focus(); } },
    { label: '屏幕镜像', icon: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="3" width="20" height="14" rx="2"/><line x1="8" y1="21" x2="16" y2="21"/><line x1="12" y1="17" x2="12" y2="21"/></svg>', action: toggleMirror },
    { group: '界面' },
    { label: '切换深色模式', icon: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/></svg>', action: toggleDarkMode, shortcut: '' },
    { label: '折叠/展开侧边栏', icon: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="15 18 9 12 15 6"/></svg>', action: toggleSidebar },
    { group: '工具' },
    { label: '指令说明', icon: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><path d="M9.09 9a3 3 0 0 1 5.83 1c0 2-3 3-3 3"/><line x1="12" y1="17" x2="12.01" y2="17"/></svg>', action: showCommands },
    { label: '调试面板', icon: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="18" y1="20" x2="18" y2="10"/><line x1="12" y1="20" x2="12" y2="4"/><line x1="6" y1="20" x2="6" y2="14"/></svg>', action: showDebugPanel },
    { label: 'ASR 测试', icon: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><circle cx="12" cy="12" r="6"/><circle cx="12" cy="12" r="2"/></svg>', action: showAsrTest },
    { label: '录音回放', icon: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 18V5l12-2v13"/><circle cx="6" cy="18" r="3"/><circle cx="18" cy="16" r="3"/></svg>', action: showRecordings },
];

let _cmdActiveIndex = 0;

function openCmdPalette() {
    const overlay = document.getElementById('cmdPaletteOverlay');
    const input = document.getElementById('cmdPaletteInput');
    if (!overlay) return;
    overlay.classList.add('show');
    if (input) { input.value = ''; setTimeout(() => input.focus(), 80); }
    renderCmdPalette(CMD_PALETTE_ITEMS);
}

function closeCmdPalette() {
    const overlay = document.getElementById('cmdPaletteOverlay');
    if (overlay) overlay.classList.remove('show');
}

function filterCmdPalette() {
    const input = document.getElementById('cmdPaletteInput');
    const q = (input?.value || '').trim().toLowerCase();
    if (!q) { renderCmdPalette(CMD_PALETTE_ITEMS); return; }
    const filtered = CMD_PALETTE_ITEMS.filter(item => {
        if (item.group) return false;
        return item.label.toLowerCase().includes(q);
    });
    renderCmdPalette(filtered.length ? filtered : null);
}

function renderCmdPalette(items) {
    const list = document.getElementById('cmdPaletteList');
    if (!list) return;
    _cmdActiveIndex = 0;

    if (!items) {
        list.innerHTML = '<div class="cmd-palette-empty">没有匹配的指令</div>';
        return;
    }

    list.innerHTML = items.map((item, i) => {
        if (item.group) {
            return '<div class="cmd-palette-group">' + item.group + '</div>';
        }
        const isActive = i === _getFirstActionIndex(items) ? ' active' : '';
        return '<div class="cmd-palette-item' + isActive + '" data-index="' + i + '" onclick="execCmdItem(' + i + ')">' +
            (item.icon || '') +
            '<span class="cmd-palette-item-label">' + item.label + '</span>' +
            (item.shortcut ? '<span class="cmd-palette-item-shortcut">' + item.shortcut + '</span>' : '') +
        '</div>';
    }).join('');

    // Bind hover
    list.querySelectorAll('.cmd-palette-item').forEach(el => {
        el.addEventListener('mouseenter', () => {
            list.querySelectorAll('.cmd-palette-item').forEach(e => e.classList.remove('active'));
            el.classList.add('active');
            _cmdActiveIndex = parseInt(el.dataset.index);
        });
    });
}

function _getFirstActionIndex(items) {
    for (let i = 0; i < items.length; i++) {
        if (!items[i].group) return i;
    }
    return 0;
}

function execCmdItem(index) {
    const item = CMD_PALETTE_ITEMS[index];
    if (!item || item.group) return;
    closeCmdPalette();
    setTimeout(() => item.action && item.action(), 100);
}

// Keyboard navigation for command palette
document.addEventListener('keydown', (e) => {
    const overlay = document.getElementById('cmdPaletteOverlay');
    if (!overlay || !overlay.classList.contains('show')) return;

    const items = CMD_PALETTE_ITEMS;
    if (e.key === 'ArrowDown') {
        e.preventDefault();
        _cmdActiveIndex = (_cmdActiveIndex + 1) % items.length;
        if (items[_cmdActiveIndex]?.group) _cmdActiveIndex = (_cmdActiveIndex + 1) % items.length;
        _highlightCmdItem();
    } else if (e.key === 'ArrowUp') {
        e.preventDefault();
        _cmdActiveIndex = (_cmdActiveIndex - 1 + items.length) % items.length;
        if (items[_cmdActiveIndex]?.group) _cmdActiveIndex = (_cmdActiveIndex - 1 + items.length) % items.length;
        _highlightCmdItem();
    } else if (e.key === 'Enter') {
        e.preventDefault();
        execCmdItem(_cmdActiveIndex);
    }
});

function _highlightCmdItem() {
    const list = document.getElementById('cmdPaletteList');
    if (!list) return;
    list.querySelectorAll('.cmd-palette-item').forEach(el => {
        el.classList.toggle('active', parseInt(el.dataset.index) === _cmdActiveIndex);
    });
    const active = list.querySelector('.cmd-palette-item.active');
    if (active) active.scrollIntoView({ block: 'nearest' });
}


// ════════════════════════════════════
//  粒子动画节流
// ════════════════════════════════════
let _particlesPaused = false;

document.addEventListener('visibilitychange', () => {
    _particlesPaused = document.hidden;
});


// ════════════════════════════════════
//  ASR 批量测试（36 条指令）
// ════════════════════════════════════
const ASR_BATCH_LABELS = [
    "锁屏","亮屏","返回主页","返回","静音","取消静音",
    "调高亮度","调低亮度","调高音量","调低音量",
    "打开蓝牙","关闭蓝牙","蓝牙",
    "打开护眼模式","关闭护眼模式","护眼模式",
    "打开夜间模式","关闭夜间模式","夜间模式",
    "打开哔哩哔哩","打开QQ","打开酷狗",
    "打开相机","打开设置","打开控制中心",
    "上滑","下滑","左滑","右滑",
    "播放","暂停","下一首","上一首","拍照",
    "你好优优","嘿优优"
];
let batchIdx = 0;
let batchResults = [];  // {expected, text, raw_text, raw_conf, confidence, corrected, pass}
let batchRecording = false;

function startAsrBatchTest() {
    // 隐藏单次测试区域，显示批量测试面板
    document.getElementById('asrTestResult').style.display = 'none';
    document.getElementById('asrTestStatus').textContent = '';
    document.getElementById('asrBatchPanel').style.display = 'block';
    document.getElementById('asrBatchBtn').disabled = true;
    document.getElementById('asrBatchBtn').textContent = '测试中…';
    document.getElementById('asrBatchSummary').style.display = 'none';
    // 清空日志
    fetch('/api/asr_test_clear_log', { method: 'POST' });
    batchIdx = 0;
    batchResults = [];
    updateBatchUI();
    renderBatchList();
}

function updateBatchUI() {
    const total = ASR_BATCH_LABELS.length;
    const passed = batchResults.filter(r => r.pass).length;
    const done = batchResults.length;
    document.getElementById('asrBatchProgress').textContent = `${done} / ${total}`;
    const acc = done > 0 ? (passed / done * 100).toFixed(1) : '-';
    document.getElementById('asrBatchAcc').textContent = `准确率: ${acc}%`;
    document.getElementById('asrBatchBar').style.width = `${(done / total) * 100}%`;
    if (batchIdx < total) {
        document.getElementById('asrBatchCmd').textContent = ASR_BATCH_LABELS[batchIdx];
        document.getElementById('asrBatchStatus').textContent = `第 ${batchIdx + 1} / ${total} 条`;
        document.getElementById('asrBatchRecBtn').disabled = false;
        document.getElementById('asrBatchRecBtn').innerHTML = '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round" style="vertical-align:-2px"><path d="M12 1a3 3 0 0 0-3 3v8a3 3 0 0 0 6 0V4a3 3 0 0 0-3-3z"/><path d="M19 10v2a7 7 0 0 1-14 0v-2"/><line x1="12" y1="19" x2="12" y2="23"/><line x1="8" y1="23" x2="16" y2="23"/></svg> 开始录制';
    }
}

function renderBatchList() {
    const list = document.getElementById('asrBatchList');
    if (batchResults.length === 0) {
        list.innerHTML = '<div style="color:#555;text-align:center;padding:12px">尚未测试任何指令</div>';
        return;
    }
    let html = '<table style="width:100%;border-collapse:collapse">';
    html += '<tr style="color:#888;border-bottom:1px solid #333"><th style="text-align:left;padding:4px">#</th><th style="text-align:left;padding:4px">期望</th><th style="text-align:left;padding:4px">预测</th><th style="text-align:left;padding:4px">原始解码</th><th style="text-align:right;padding:4px">原始置信度</th><th style="text-align:center;padding:4px">结果</th></tr>';
    batchResults.forEach((r, i) => {
        const bg = r.pass ? '' : 'background:#2a1a1a';
        const icon = r.pass ? '✅' : '❌';
        html += `<tr style="${bg};border-bottom:1px solid #222">`;
        html += `<td style="padding:4px;color:#666">${i + 1}</td>`;
        html += `<td style="padding:4px;color:#aaa">${r.expected}</td>`;
        html += `<td style="padding:4px;color:${r.pass ? '#4ade80' : '#f87171'}">${r.text}</td>`;
        html += `<td style="padding:4px;color:#888">${r.raw_text || '-'}</td>`;
        html += `<td style="padding:4px;text-align:right;color:#888">${r.raw_conf?.toFixed(4) || '-'}</td>`;
        html += `<td style="padding:4px;text-align:center">${icon}</td>`;
        html += `</tr>`;
    });
    html += '</table>';
    list.innerHTML = html;
    list.scrollTop = list.scrollHeight;
}

async function asrBatchRecord() {
    if (batchIdx >= ASR_BATCH_LABELS.length) return;
    const expected = ASR_BATCH_LABELS[batchIdx];

    if (batchRecording) {
        // 停止录制并发送（保留麦克风，避免反复初始化）
        batchRecording = false;
        if (asrAutoStopTimer) { clearTimeout(asrAutoStopTimer); asrAutoStopTimer = null; }
        stopAsrCapture(true);  // keepMicOpen = true
        document.getElementById('asrBatchRecBtn').disabled = true;
        document.getElementById('asrBatchStatus').textContent = '识别中…';

        if (asrSamples.length > asrActualSR * 0.1) {
            const blob = buildWavBlob(new Float32Array(asrSamples), asrActualSR);
            const form = new FormData();
            form.append('audio', blob, 'recording.wav');
            form.append('expected', expected);
            try {
                const res = await fetch('/api/asr_test', { method: 'POST', body: form });
                const data = await res.json();
                if (data.ok) {
                    batchResults.push({
                        expected,
                        text: data.text,
                        raw_text: data.raw_text,
                        raw_conf: data.raw_conf,
                        confidence: data.confidence,
                        corrected: data.corrected,
                        pass: data.pass,
                    });
                    document.getElementById('asrBatchStatus').textContent = data.pass ? '✅ 通过' : `❌ 识别为: ${data.text}`;
                } else {
                    batchResults.push({ expected, text: '错误', raw_text: '-', raw_conf: 0, confidence: 0, corrected: false, pass: false });
                    document.getElementById('asrBatchStatus').textContent = '❌ ' + (data.msg || '识别失败');
                }
            } catch (e) {
                batchResults.push({ expected, text: '错误', raw_text: '-', raw_conf: 0, confidence: 0, corrected: false, pass: false });
                document.getElementById('asrBatchStatus').textContent = '❌ 请求失败';
            }
            renderBatchList();
            batchIdx++;
            if (batchIdx >= ASR_BATCH_LABELS.length) {
                showBatchSummary();
            } else {
                updateBatchUI();
            }
        } else {
            document.getElementById('asrBatchStatus').textContent = '录音太短，请重试';
            document.getElementById('asrBatchRecBtn').disabled = false;
        }
        return;
    }

    // 开始录制
    asrSamples = [];
    if (asrAutoStopTimer) { clearTimeout(asrAutoStopTimer); asrAutoStopTimer = null; }
    batchRecording = true;
    document.getElementById('asrBatchStatus').textContent = '初始化麦克风…';
    try {
        // 复用已有的麦克风和 AudioContext，避免反复初始化导致的卡顿
        if (!asrStream || !asrAudioCtx || asrAudioCtx.state === 'closed') {
            asrStream = await navigator.mediaDevices.getUserMedia({ audio: { sampleRate: 16000, channelCount: 1, echoCancellation: true } });
            asrAudioCtx = new (window.AudioContext || window.webkitAudioContext)();
            if (asrAudioCtx.state === 'suspended') await asrAudioCtx.resume();
        }
        asrSource = asrAudioCtx.createMediaStreamSource(asrStream);
        asrProcessor = asrAudioCtx.createScriptProcessor(2048, 1, 1);
        const actualSR = asrAudioCtx.sampleRate;
        asrActualSR = actualSR;
        asrProcessor.onaudioprocess = (ev) => {
            if (!batchRecording) return;
            const input = ev.inputBuffer.getChannelData(0);
            for (let i = 0; i < input.length; i++) asrSamples.push(input[i]);
        };
        asrSource.connect(asrProcessor);
        // ScriptProcessorNode 必须连接音频图才能触发 onaudioprocess
        const _silentGain = asrAudioCtx.createGain();
        _silentGain.gain.value = 0;
        asrProcessor.connect(_silentGain);
        _silentGain.connect(asrAudioCtx.destination);
        asrRecording = true; // 复用 asrRecording 标记，stopAsrCapture 需要

        document.getElementById('asrBatchRecBtn').innerHTML = '<svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor" style="vertical-align:-2px"><rect x="4" y="4" width="16" height="16" rx="2"/></svg> 停止录制';
        document.getElementById('asrBatchStatus').textContent = `录制中… 请说"${expected}"`;

        // 5 秒自动停止
        asrAutoStopTimer = setTimeout(() => {
            if (batchRecording) {
                asrBatchRecord(); // 触发停止逻辑
            }
        }, 5000);
    } catch (e) {
        document.getElementById('asrBatchStatus').textContent = '麦克风权限未授权';
    }
}

function showBatchSummary() {
    const total = batchResults.length;
    const passed = batchResults.filter(r => r.pass).length;
    const failed = batchResults.filter(r => !r.pass);
    const acc = (passed / total * 100).toFixed(1);

    document.getElementById('asrBatchSummary').style.display = 'block';
    document.getElementById('asrBatchSumText').innerHTML =
        `测试 ${total} 条，通过 ${passed} 条，失败 ${failed.length} 条，准确率 <b>${acc}%</b>`;

    if (failed.length > 0) {
        let html = '<div style="color:#f87171;font-size:12px;font-weight:600;margin-bottom:4px">失败列表：</div>';
        html += '<div style="font-size:12px">';
        failed.forEach(f => {
            html += `<div style="padding:3px 0;border-bottom:1px solid #333">`;
            html += `<span style="color:#aaa">期望“${f.expected}”</span>`;
            html += ` → <span style="color:#f87171">识别为“${f.text}”</span>`;
            if (f.raw_text && f.raw_text !== f.text) html += ` <span style="color:#666">[原始: ${f.raw_text}]</span>`;
            html += `</div>`;
        });
        html += '</div>';
        document.getElementById('asrBatchFailList').innerHTML = html;
    } else {
        document.getElementById('asrBatchFailList').innerHTML = '';
    }

    // 获取服务端汇总
    fetch('/api/asr_test_summary').then(r => r.json()).then(data => {
        if (data.ok) {
            console.log('[ASR批量测试汇总]', data);
        }
    });

    document.getElementById('asrBatchRecBtn').style.display = 'none';
    document.getElementById('asrBatchCmd').textContent = '全部完成';
    document.getElementById('asrBatchStatus').textContent = '';
    document.getElementById('asrBatchBtn').disabled = false;
    document.getElementById('asrBatchBtn').textContent = '重新测试';
}

// 批量测试时关闭面板要重置状态
const _origCloseAsrTest = closeAsrTest;
closeAsrTest = function() {
    batchRecording = false;
    stopAsrCapture();
    document.getElementById('asrBatchPanel').style.display = 'none';
    document.getElementById('asrBatchBtn').disabled = false;
    document.getElementById('asrBatchBtn').textContent = '批量测试 36 条';
    document.getElementById('asrBatchRecBtn').style.display = 'block';
    _origCloseAsrTest();
};


// ════════════════════════════════════
//  启动
// ════════════════════════════════════
document.getElementById('chatInput').focus();

// 页面加载时同步后端连接状态（解决 Flask 重载导致的状态不一致）
(async function syncConnectionState() {
    try {
        const res = await fetch('/api/status');
        const data = await res.json();
        if (data.connected) {
            _connected = true;
            const btn = document.getElementById('connectBtn');
            btn.textContent = '已连接 ✓';
            btn.classList.add('connected');
            document.getElementById('connStatus').innerHTML = '<span class="dot dot-green"></span> 已连接';
            const hdr = document.getElementById('headerConnStatus');
            if (hdr) hdr.innerHTML = '<span class="dot dot-green"></span><span class="header-status-label">已连接</span>';
        }
    } catch (e) {}
})();
