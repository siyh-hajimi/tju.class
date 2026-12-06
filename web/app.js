/* ============================================================
   高情商语音对话 · 前端交互
   ============================================================ */
const $ = (id) => document.getElementById(id);

const STATE = {
  mode: "optimized",
  compare: false,
  session: "web-" + Math.random().toString(36).slice(2, 8),
  status: null,
  busy: false,
  recording: false,
  recTimer: null,
  recStart: 0,
  audio: null,
  welcomeHTML: "",
};

const MODE_LABEL = {
  baseline: "基线版",
  optimized: "规则 v2 版",
  optimized_emo: "优化版",
};
const MODE_TAG = {
  baseline: "默认提示词",
  optimized: "仅提示词",
  optimized_emo: "规则 v2 + 语音情绪",
};

const SAMPLES = [
  "这次高数又没及格，我是不是特别没用",
  "明天就考试了，我一个字都没看进去",
  "室友都复习完了，就我还在原地踏步",
  "算了不说了，反正也考不好",
];

const AI_ICON = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">
  <path d="M12 20s-7-4.6-7-9.2A4.2 4.2 0 0 1 12 8a4.2 4.2 0 0 1 7 2.8C19 15.4 12 20 12 20z"/></svg>`;

function fillSamples() {
  const box = $("samples");
  if (!box) return;
  box.innerHTML = SAMPLES.map(
    (s) => '<button type="button" class="sample">' + escapeHtml(s) + "</button>"
  ).join("");
}

/* ---------------------------------------------------------- 基础 */
async function api(path, body) {
  const opt = body
    ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }
    : {};
  const res = await fetch(path, opt);
  let data = {};
  try {
    data = await res.json();
  } catch (e) {
    throw new Error("后端返回异常（HTTP " + res.status + "）");
  }
  if (!res.ok || data.error) throw new Error(data.error || "HTTP " + res.status);
  return data;
}

function escapeHtml(s) {
  return String(s == null ? "" : s)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

let toastTimer = null;
function toast(msg) {
  const el = $("toast");
  el.textContent = msg;
  el.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove("show"), 3200);
}

function scrollDown() {
  const chat = $("chat");
  chat.scrollTop = chat.scrollHeight;
}

function showHint(text) {
  const h = $("hint");
  h.textContent = text || "";
  h.classList.toggle("show", !!text);
}

/* ---------------------------------------------------------- 渲染 */
function renderStatus() {
  const s = STATE.status;
  const pill = $("statusPill");
  pill.classList.toggle("is-live", !s.mock);
  pill.classList.toggle("is-mock", s.mock);
  $("statusText").textContent = s.mock ? "离线模拟" : "真实调用";
  pill.title = s.mock
    ? "当前是离线模拟（回复为预设）。点击切回真实调用"
    : "当前真实调用百炼。点击可切到离线模拟（断网兜底）";
  renderKeyBtn();
}

function renderKeyBtn() {
  const s = STATE.status;
  const btn = $("keyBtn");
  btn.classList.toggle("is-warn", !s.has_key);
  $("keyText").textContent = s.has_key ? "Key 已设置" : "Key 未设置";
  btn.title = s.has_key
    ? "已填 Key（" + (s.key_hint || "") + "），点此更换"
    : "点此填写百炼 API Key";

  // 首屏也有一个入口，两处状态保持一致
  const hero = $("heroKey");
  if (hero) {
    hero.textContent = s.has_key ? "Key 已设置" : "Key 未设置";
    hero.classList.toggle("is-warn", !s.has_key);
    hero.title = s.has_key
      ? "已填 Key（" + (s.key_hint || "") + "），点此更换"
      : "点此填写百炼 API Key";
  }
}

/* ---------------------------------------------------------- API Key */
function openKeyModal() {
  $("keyModal").hidden = false;
  $("keyInput").value = "";
  $("keyRemember").checked = false;
  setTimeout(() => $("keyInput").focus(), 40);
}

function closeKeyModal() {
  $("keyModal").hidden = true;
}

function applyKeyResult(r) {
  STATE.status.has_key = r.has_key;
  STATE.status.key_hint = r.key_hint;
  STATE.status.mock = r.mock;
  renderStatus();
}

async function saveKey() {
  const key = $("keyInput").value.trim();
  if (!key) {
    toast("先把 Key 粘贴进来");
    return;
  }
  try {
    const r = await api("/api/key", { key, remember: $("keyRemember").checked });
    applyKeyResult(r);
    closeKeyModal();
    toast("Key 已保存，已切到真实调用");
  } catch (e) {
    toast(e.message);
  }
}

async function clearKey() {
  try {
    const r = await api("/api/key/clear", {});
    applyKeyResult(r);
    closeKeyModal();
    toast("已清除 Key，回到离线模拟");
  } catch (e) {
    toast(e.message);
  }
}

function visibleModes() {
  const p = STATE.status.ui_profiles;
  return p && p.length ? p : Object.keys(STATE.status.profiles);
}

function renderModes() {
  const list = $("modeList");
  list.innerHTML = "";
  const keys = visibleModes();
  // 先把当前模式对齐到可见列表，再渲染，否则会出现"一张卡都没选中"
  if (!keys.includes(STATE.mode) && keys.length) STATE.mode = keys[0];
  keys.forEach((key) => {
    const p = STATE.status.profiles[key];
    if (!p) return;
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "mode" + (!STATE.compare && STATE.mode === key ? " active" : "");
    btn.dataset.mode = key;
    btn.innerHTML =
      '<span class="mode-main"><b>' + (MODE_LABEL[key] || key) + "</b><small>" +
      escapeHtml(MODE_TAG[key] || (p.desc || "")) +
      '</small></span><i class="tick">✓</i>';
    btn.onclick = () => {
      STATE.mode = key;
      STATE.compare = false;
      $("compareToggle").checked = false;
      renderModes();
    };
    list.appendChild(btn);
  });

  // 只剩一个版本时，"双版本对比"没有意义，整行藏掉
  const row = $("compareToggle").closest(".switch-row");
  if (row) row.style.display = keys.length > 1 ? "" : "none";
  if (keys.length < 2) {
    STATE.compare = false;
    $("compareToggle").checked = false;
  }
}

function renderConfig() {
  const s = STATE.status;
  const rows = [
    ["场景", s.scenario],
    ["识别", s.models.asr],
    ["情绪", s.models.emotion || "qwen3-omni-flash"],
    ["对话", s.models.llm],
    ["合成", s.models.tts],
    ["temperature", s.temperature],
    ["max_tokens", s.max_tokens],
  ];
  $("configList").innerHTML = rows
    .map(([k, v]) => "<dt>" + k + "</dt><dd><code>" + escapeHtml(v) + "</code></dd>")
    .join("");
}

function asrLine(r) {
  let emo;
  if (r.emotion) {
    const tip = r.asr_emotion && r.asr_emotion !== r.emotion
      ? "多模态模型听音频判断；ASR 自带标签为 " + r.asr_emotion + "（已弃用）"
      : "情绪由多模态模型听音频判断";
    emo = '<span class="emo" title="' + escapeHtml(tip) + '">' +
      escapeHtml(r.emotion) +
      (r.emotion_zh ? " " + escapeHtml(r.emotion_zh) : "") + "</span>";
  } else {
    emo = '<span class="emo is-none">无情绪标签</span>';
  }
  return (
    '<div class="asr">听到 <b>' + escapeHtml(r.asr_text || "—") + "</b> " + emo + "</div>"
  );
}

function playBtn(url) {
  const b = document.createElement("button");
  b.type = "button";
  b.className = "play-btn";
  b.innerHTML =
    '<svg viewBox="0 0 24 24" fill="currentColor"><path d="M8 5v14l11-7z"/></svg>播放';
  b.onclick = () => {
    if (!STATE.audio) STATE.audio = new Audio();
    STATE.audio.pause();
    STATE.audio.src = url;
    STATE.audio.play().catch(() => toast("播放失败，浏览器可能拦截了自动播放"));
    STATE.audio.onended = () => b.classList.remove("is-playing");
    document.querySelectorAll(".play-btn.is-playing").forEach((x) => x.classList.remove("is-playing"));
    b.classList.add("is-playing");
  };
  return b;
}

function variantEl(r) {
  const wrap = document.createElement("div");
  wrap.className = "variant " + (r.mode === "baseline" ? "is-base" : "is-opt");

  const head = document.createElement("div");
  head.className = "variant-head";
  head.innerHTML =
    "<b>" + (MODE_LABEL[r.mode] || r.mode) + "</b>" +
    '<span class="tag">' + escapeHtml(MODE_TAG[r.mode] || "") + "</span>";
  wrap.appendChild(head);

  if (r.error) {
    const err = document.createElement("div");
    err.className = "msg-error";
    err.textContent = "出错了：" + r.error;
    wrap.appendChild(err);
    return wrap;
  }

  const p = document.createElement("p");
  p.className = "reply";
  p.textContent = r.display_text || r.reply || "";
  wrap.appendChild(p);

  const foot = document.createElement("div");
  foot.className = "foot";
  if (r.audio_url) foot.appendChild(playBtn(r.audio_url));

  const lat = r.latency || {};
  const span = document.createElement("span");
  span.innerHTML =
    "<span>" + (lat.total || 0) + " ms</span>" +
    '<span class="sep">·</span>' +
    "<span>" + (r.chars || 0) + " 字</span>" +
    '<span class="sep">·</span>' +
    '<span class="hash" title="系统提示词指纹">' + escapeHtml(r.prompt_sha1 || "") + "</span>";
  foot.appendChild(span);
  wrap.appendChild(foot);
  return wrap;
}

/* ---------------------------------------------------------- 消息 */
function hideWelcome() {
  const w = $("welcome");
  if (w) w.remove();
}

function appendUser(text) {
  hideWelcome();
  const el = document.createElement("div");
  el.className = "msg user";
  el.innerHTML =
    '<div class="avatar">我</div>' +
    '<div class="bubble"><p class="reply">' + escapeHtml(text) + "</p></div>";
  $("chat").appendChild(el);
  scrollDown();
}

function appendPending() {
  hideWelcome();
  const el = document.createElement("div");
  el.className = "msg ai";
  el.innerHTML =
    '<div class="avatar">' + AI_ICON + "</div>" +
    '<div class="bubble"><div class="typing"><i></i><i></i><i></i></div></div>';
  $("chat").appendChild(el);
  scrollDown();
  return el;
}

function renderResults(holder, results, isAudio) {
  const bubble = holder.querySelector(".bubble");
  bubble.innerHTML = "";
  bubble.classList.toggle("is-duo", results.length > 1);
  if (isAudio && results[0] && results[0].asr_text) {
    bubble.insertAdjacentHTML("beforeend", asrLine(results[0]));
  }
  if (results.length === 1) {
    bubble.appendChild(variantEl(results[0]));
  } else {
    const duo = document.createElement("div");
    duo.className = "duo";
    results.forEach((r) => duo.appendChild(variantEl(r)));
    bubble.appendChild(duo);
  }
  scrollDown();
}

function renderError(holder, msg) {
  const bubble = holder.querySelector(".bubble");
  bubble.innerHTML = "";
  const err = document.createElement("div");
  err.className = "msg-error";
  err.textContent = "⚠ " + msg;
  bubble.appendChild(err);
  scrollDown();
}

function updateLatency(r) {
  if (!r || r.error) return;
  const l = r.latency || {};
  const asr = l.asr || 0;
  const llm = l.llm || 0;
  const tts = (l.tts_synth || 0) + (l.tts_download || 0);
  const total = asr + llm + tts || 1;

  $("latEmpty").hidden = true;
  $("latBody").hidden = false;
  const bar = $("latBar");
  bar.children[0].style.width = (asr / total) * 100 + "%";
  bar.children[1].style.width = (llm / total) * 100 + "%";
  bar.children[2].style.width = (tts / total) * 100 + "%";

  $("latLegend").innerHTML =
    '<li><i style="background:var(--seg-asr)"></i>听 · 识别<em>' + asr + " ms</em></li>" +
    '<li><i style="background:var(--seg-llm)"></i>想 · 大模型<em>' + llm + " ms</em></li>" +
    '<li><i style="background:var(--seg-tts)"></i>说 · 合成+下载<em>' + tts + " ms</em></li>" +
    '<li style="border-top:1px dashed var(--line);padding-top:6px;margin-top:2px">' +
    '<i style="background:transparent;border:1px solid var(--line-2)"></i>合计<em>' +
    total + " ms</em></li>";
}

/* ---------------------------------------------------------- 提交 */
function setBusy(busy) {
  $("sendBtn").disabled = busy;
  $("micBtn").disabled = busy;
  $("sendBtn").style.opacity = busy ? 0.5 : 1;
}

async function submit(payload) {
  if (STATE.busy) return;
  if (STATE.recording) {
    toast("还在录音，先结束录音");
    return;
  }
  STATE.busy = true;
  setBusy(true);

  const isAudio = !!payload.audio_path;
  appendUser(payload.text || "🎤 语音输入");
  const holder = appendPending();

  try {
    const data = await api("/api/turn", {
      mode: STATE.compare ? "both" : STATE.mode,
      text: payload.text || null,
      audio_path: payload.audio_path || null,
      session: STATE.session,
    });
    renderResults(holder, data.results, isAudio);
    updateLatency(data.results[data.results.length - 1]);
    const first = data.results[0] || {};
    const userText = payload.text || first.asr_text || "";
    const aiText = first.display_text || first.reply || "";
    recordTurn(userText, aiText);
  } catch (e) {
    renderError(holder, e.message);
  } finally {
    STATE.busy = false;
    setBusy(false);
    $("input").focus();
  }
}

/* ---------------------------------------------------------- 录音 */
async function toggleMic() {
  const btn = $("micBtn");
  if (!STATE.recording) {
    try {
      await api("/api/record/start", {});
      STATE.recording = true;
      btn.classList.add("recording");
      STATE.recStart = Date.now();
      STATE.recTimer = setInterval(() => {
        const s = ((Date.now() - STATE.recStart) / 1000).toFixed(1);
        showHint("录音中 " + s + "s —— 再点一下结束");
      }, 100);
      showHint("录音中 0.0s —— 再点一下结束");
    } catch (e) {
      toast("录音启动失败：" + e.message);
    }
  } else {
    clearInterval(STATE.recTimer);
    STATE.recording = false;
    btn.classList.remove("recording");
    showHint("");
    try {
      const r = await api("/api/record/stop", {});
      await submit({ audio_path: r.audio_path });
    } catch (e) {
      toast("录音结束失败：" + e.message);
    }
  }
}


/* ---------------------------------------------------------- 磁吸按钮 */
function initMagneticButton(btn) {
  if (!btn) return;
  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  if (!window.matchMedia("(hover: hover) and (pointer: fine)").matches) return;

  const RADIUS = 80;   // 鼠标进入按钮外 80px 就开始吸
  const RATIO = 0.3;   // 偏移量 = 距离的 30%
  const MAX = 12;      // 最多偏 12px

  let cur = { x: 0, y: 0 };
  let press = false;
  let active = false;
  let raf = null;

  const apply = (spring) => {
    btn.style.transition = spring
      ? "transform 0.62s cubic-bezier(0.34, 1.56, 0.64, 1)"
      : "transform 0.14s ease-out";
    btn.style.transform =
      "translate3d(" + cur.x.toFixed(2) + "px," + cur.y.toFixed(2) + "px,0) scale(" +
      (press ? 0.94 : 1) + ")";
  };

  const release = () => {
    if (!active && cur.x === 0 && cur.y === 0) return;
    active = false;
    cur = { x: 0, y: 0 };
    apply(true);
  };

  const onMove = (e) => {
    const r = btn.getBoundingClientRect();
    // 抵消当前位移，拿到未变形的原始位置，避免自我反馈抖动
    const left = r.left - cur.x;
    const top = r.top - cur.y;
    const cx = left + r.width / 2;
    const cy = top + r.height / 2;
    const nx = Math.max(left, Math.min(e.clientX, left + r.width));
    const ny = Math.max(top, Math.min(e.clientY, top + r.height));
    const edge = Math.hypot(e.clientX - nx, e.clientY - ny);

    if (edge > RADIUS) {
      release();
      return;
    }

    const dx = e.clientX - cx;
    const dy = e.clientY - cy;
    const dist = Math.hypot(dx, dy) || 1;
    const mag = Math.min(dist * RATIO, MAX);
    cur = { x: (dx / dist) * mag, y: (dy / dist) * mag };
    active = true;
    apply(false);
  };

  window.addEventListener("mousemove", (e) => {
    if (raf) cancelAnimationFrame(raf);
    raf = requestAnimationFrame(() => onMove(e));
  }, { passive: true });
  window.addEventListener("scroll", release, { passive: true });
  window.addEventListener("resize", release);
  document.addEventListener("mouseleave", release);

  btn.addEventListener("pointerdown", () => { press = true; apply(false); });
  btn.addEventListener("pointerup", () => { press = false; apply(false); });
  btn.addEventListener("pointerleave", () => { press = false; });
}

/* ---------------------------------------------------------- 首屏 */
const HERO = { recording: false, timer: null, start: 0, leaving: false };

function setHeroHint(text) {
  const h = $("heroHint");
  if (!h) return;
  h.textContent = text || "";
  h.classList.toggle("show", !!text);
}

function heroEnter(payload) {
  if (HERO.leaving) return;
  HERO.leaving = true;
  const hero = $("heroLanding");
  hero.classList.add("is-leaving");
  // 立刻开始淡入对话界面，形成交叉淡化；请求也立刻发出，不等动画
  document.body.classList.remove("is-landing");
  if (payload) submit(payload);
  setTimeout(() => {
    hero.hidden = true;
    if (!payload) $("input").focus();
  }, 420);
}

function heroSubmit() {
  const v = $("heroInput").value.trim();
  if (!v) {
    $("heroInput").focus();
    return;
  }
  heroEnter({ text: v });
}

async function heroMicClick() {
  const btn = $("heroMic");
  if (!HERO.recording) {
    try {
      await api("/api/record/start", {});
      HERO.recording = true;
      btn.classList.add("recording");
      HERO.start = Date.now();
      HERO.timer = setInterval(() => {
        const s = ((Date.now() - HERO.start) / 1000).toFixed(1);
        setHeroHint("正在录音 " + s + "s —— 再点一次结束");
      }, 100);
      setHeroHint("正在录音 0.0s —— 再点一次结束");
    } catch (e) {
      toast("麦克风启动失败：" + e.message);
    }
    return;
  }
  clearInterval(HERO.timer);
  HERO.recording = false;
  btn.classList.remove("recording");
  setHeroHint("");
  try {
    const r = await api("/api/record/stop", {});
    heroEnter({ audio_path: r.audio_path });
  } catch (e) {
    toast("录音失败：" + e.message);
  }
}

function bindHero() {
  $("heroForm").addEventListener("submit", (e) => {
    e.preventDefault();
    heroSubmit();
  });
  initMagneticButton($("heroCta"));
  $("heroCta").onclick = () => {
    const v = $("heroInput").value.trim();
    // 输入框有内容就直接发出去；空的就直接进入对话界面
    heroEnter(v ? { text: v } : null);
  };
  $("heroKey").onclick = openKeyModal;
  $("heroMic").onclick = heroMicClick;
  $("heroChips").addEventListener("click", (e) => {
    const chip = e.target.closest(".chip");
    if (!chip) return;
    $("heroInput").value = chip.dataset.text || chip.textContent.trim();
    heroSubmit();
  });
  $("heroInput").focus();
}



/* ---------------------------------------------------------- 标题解码动画 */
const DECODE_POOL = "ABCDEFGHIJKLMNOPQRSTUVWXYZ!<>-_\\/[]{}=+*^?#$%&@";
const DECODE_SCRAMBLE_MS = 55;   // 乱跳的刷新间隔
const DECODE_START = 420;        // 先纯乱跳多久，再开始锁定
const DECODE_STEP = 45;          // 每 45ms 锁定一个字符（想更快就调小）

function initTitleDecode() {
  const el = $("heroTitle");
  if (!el) return;
  if (window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;

  const build = () => {
    const parts = [{ t: "To Say" }, { orb: true }, { t: "Anything" }];
    el.innerHTML = "";
    const slots = [];
    const textIdx = [];

    parts.forEach((part) => {
      if (part.orb) {
        const s = document.createElement("span");
        s.className = "tchar tchar-orb";
        s.innerHTML = '<span class="hero-orb" aria-hidden="true"></span>';
        el.appendChild(s);
        slots.push(s);
        return;
      }
      Array.from(part.t).forEach((ch) => {
        const s = document.createElement("span");
        s.className = "tchar";
        s.textContent = ch;
        s.dataset.ch = ch;
        el.appendChild(s);
        textIdx.push(slots.length);
        slots.push(s);
      });
    });

    // 量一次自然宽度，换算成 em：字号随窗口变，宽度跟着缩放，不会跳
    const fs = parseFloat(getComputedStyle(el).fontSize) || 16;
    const widths = slots.map((s) => s.getBoundingClientRect().width / fs);
    slots.forEach((s, i) => {
      s.style.width = widths[i].toFixed(4) + "em";
      s.style.textAlign = "center";
    });

    const pick = () => DECODE_POOL[Math.floor(Math.random() * DECODE_POOL.length)];
    textIdx.forEach((i) => { slots[i].textContent = pick(); });

    let locked = 0;
    const scramble = setInterval(() => {
      for (let k = locked; k < textIdx.length; k++) {
        slots[textIdx[k]].textContent = pick();
      }
    }, DECODE_SCRAMBLE_MS);

    setTimeout(() => {
      const lock = setInterval(() => {
        if (locked >= textIdx.length) {
          clearInterval(lock);
          clearInterval(scramble);
          el.classList.add("decoded");
          return;
        }
        const s = slots[textIdx[locked]];
        s.textContent = s.dataset.ch;
        s.classList.add("locked");
        locked++;
      }, DECODE_STEP);
    }, DECODE_START);
  };

  if (document.fonts && document.fonts.ready) {
    document.fonts.ready.then(build).catch(build);
  } else {
    build();
  }
}

/* ---------------------------------------------------------- 会话历史（本地） */
const HIST = { items: [], key: "eq-history-v1" };

function loadHistory() {
  try {
    const raw = JSON.parse(localStorage.getItem(HIST.key) || "[]");
    HIST.items = Array.isArray(raw) ? raw : [];
  } catch (e) {
    HIST.items = [];
  }
}

function saveHistory() {
  try {
    localStorage.setItem(HIST.key, JSON.stringify(HIST.items.slice(0, 40)));
  } catch (e) {
    /* 存不下就算了，不影响对话 */
  }
}

function currentEntry() {
  return HIST.items.find((x) => x.id === STATE.session);
}

function recordTurn(userText, aiText) {
  let e = currentEntry();
  if (!e) {
    e = { id: STATE.session, ts: Date.now(), title: String(userText || "新对话").slice(0, 26), msgs: [] };
    HIST.items.unshift(e);
  }
  if (userText) e.msgs.push({ r: "user", t: userText });
  if (aiText) e.msgs.push({ r: "ai", t: aiText });
  e.ts = Date.now();
  saveHistory();
  renderHistory();
}

function dayLabel(ts) {
  const d = new Date(ts);
  const now = new Date();
  const same = (a, b) => a.toDateString() === b.toDateString();
  if (same(d, now)) return "今天";
  const y = new Date(now);
  y.setDate(now.getDate() - 1);
  if (same(d, y)) return "昨天";
  const p2 = (n) => String(n).padStart(2, "0");
  return d.getFullYear() + "-" + p2(d.getMonth() + 1) + "-" + p2(d.getDate());
}

function renderHistory() {
  const box = $("history");
  if (!box) return;
  if (!HIST.items.length) {
    box.innerHTML = '<div class="history-empty">还没有对话记录。<br>说第一句话就会出现在这里。</div>';
    return;
  }
  const sorted = HIST.items.slice().sort((a, b) => b.ts - a.ts);
  let html = "";
  let last = "";
  sorted.forEach((it) => {
    const g = dayLabel(it.ts);
    if (g !== last) {
      html += '<div class="hgroup">' + g + "</div>";
      last = g;
    }
    html +=
      '<button class="hitem' + (it.id === STATE.session ? " active" : "") +
      '" data-id="' + escapeHtml(it.id) + '">' + escapeHtml(it.title || "未命名对话") + "</button>";
  });
  box.innerHTML = html;
}

function appendSimpleAI(text) {
  const el = document.createElement("div");
  el.className = "msg ai";
  el.innerHTML =
    '<div class="avatar">' + AI_ICON + "</div>" +
    '<div class="bubble"><p class="reply">' + escapeHtml(text) + "</p></div>";
  $("chat").appendChild(el);
}

function openSession(id) {
  const e = HIST.items.find((x) => x.id === id);
  if (!e) return;
  if (STATE.busy) return;
  STATE.session = id;
  renderHistory();
  const chat = $("chat");
  chat.innerHTML = "";
  e.msgs.forEach((m) => {
    if (m.r === "user") {
      const el = document.createElement("div");
      el.className = "msg user";
      el.innerHTML = '<div class="avatar">我</div><div class="bubble"><p class="reply">' + escapeHtml(m.t) + "</p></div>";
      chat.appendChild(el);
    } else {
      appendSimpleAI(m.t);
    }
  });
  scrollDown();
}

function newChat() {
  if (STATE.busy) return;
  STATE.session = "web-" + Math.random().toString(36).slice(2, 8);
  $("chat").innerHTML = STATE.welcomeHTML;
  fillSamples();
  $("latEmpty").hidden = false;
  $("latBody").hidden = true;
  renderHistory();
  $("input").focus();
}

/* ---------------------------------------------------------- 初始化 */
function bind() {
  $("sendBtn").onclick = () => {
    const v = $("input").value.trim();
    if (!v) return;
    $("input").value = "";
    $("input").style.height = "auto";
    submit({ text: v });
  };

  $("input").addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      $("sendBtn").click();
    }
  });

  $("input").addEventListener("input", () => {
    const t = $("input");
    t.style.height = "auto";
    t.style.height = Math.min(t.scrollHeight, 132) + "px";
  });

  $("micBtn").onclick = toggleMic;

  $("chat").addEventListener("click", (e) => {
    const s = e.target.closest(".sample");
    if (s) submit({ text: s.textContent.trim() });
  });

  $("compareToggle").addEventListener("change", (e) => {
    STATE.compare = e.target.checked;
    renderModes();
  });

  $("statusPill").onclick = async () => {
    const next = !STATE.status.mock;
    if (next && !STATE.status.has_key) {
      toast("要先填写 API Key 才能切到真实调用");
      openKeyModal();
      return;
    }
    try {
      const r = await api("/api/mock", { mock: next });
      STATE.status.mock = r.mock;
      renderStatus();
      toast(next ? "已切到离线模拟：回复是预设的，仅用于演示兜底" : "已切回真实调用");
    } catch (e) {
      toast(e.message);
    }
  };

  $("keyBtn").onclick = openKeyModal;
  $("keyClose").onclick = closeKeyModal;
  $("keySave").onclick = saveKey;
  $("keyClear").onclick = clearKey;
  $("keyInput").addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      saveKey();
    }
  });
  $("keyModal").addEventListener("click", (e) => {
    if (e.target.id === "keyModal") closeKeyModal();
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !$("keyModal").hidden) closeKeyModal();
  });

  $("newChat").onclick = newChat;
  $("history").addEventListener("click", (e) => {
    const item = e.target.closest(".hitem");
    if (item && item.dataset.id) openSession(item.dataset.id);
  });

  $("resetBtn").onclick = async () => {
    try {
      await api("/api/reset", {});
    } catch (e) {
      /* 后端没响应也照样清界面 */
    }
    STATE.session = "web-" + Math.random().toString(36).slice(2, 8);
    $("chat").innerHTML = STATE.welcomeHTML;
    fillSamples();
    $("latEmpty").hidden = false;
    $("latBody").hidden = true;
    toast("已清空当前会话");
  };

  $("themeBtn").onclick = () => {
    const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    localStorage.setItem("eq-theme", next);
  };
}

(async function init() {
  const saved = localStorage.getItem("eq-theme");
  if (saved) document.documentElement.dataset.theme = saved;

  fillSamples();
  STATE.welcomeHTML = $("chat").innerHTML; // 连示例句子一起存，清空后能还原
  bind();
  bindHero();
  loadHistory();
  renderHistory();
  initTitleDecode();

  try {
    STATE.status = await api("/api/status");
    renderStatus();
    renderModes();
    renderConfig();
    if (!STATE.status.has_key) {
      setTimeout(
        () => toast("首次使用：点右上角「Key 未设置」填入百炼 API Key"),
        700
      );
    }
  } catch (e) {
    toast("连不上后端：" + e.message + "（确认 python src\\server.py 还在运行）");
  }
})();
