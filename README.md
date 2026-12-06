# 高情商语音对话 Demo（场景：考前焦虑疏导）

> 说一句话 → 系统听出你在说什么、语气怎样 → 用合适的**内容**和**语气**回你一句。

本项目是小组实践的**基础链路**部分（分工第 2 项），由成员 2 维护。
代码只做一件事：把「听 → 想 → 说」串起来，并且把每一轮的证据（文本、情绪、耗时、版本）落盘，供成员 3/4/5 使用。

---

## 0. 谁改哪个文件（改错地方会互相踩）

| 谁 | 负责 | 可以动 | 不要动 |
|---|---|---|---|
| 成员 2 | 基础链路 | `src/`、`README.md`、`config.json` 的 `models`/`endpoints` | `prompts/` 的内容 |
| 成员 3 | 回复优化 | `prompts/optimized.txt`（改完直接复跑，不用找成员 2 发版） | `prompts/baseline.txt`（对照组，定版后冻结） |
| 成员 4 | 评测 | `testset/`、`config.json` 的 `eval` | `src/` |
| 成员 1 / 5 | 统筹 / 演示 | 读 `runs/*.jsonl`、`docs/链路说明.md` | — |

**基线文件一旦冻结就不要改了**，否则前面跑的数据和后面跑的数据不是同一个对照组，报告里会被问住。

---

## 1. 环境要求

- Python **3.8 以上**（Windows 装 Python 时勾选 Add to PATH）
- **不需要 `pip install` 任何东西**：听、想、说、批处理、盲评导出全部只用标准库

可选（想要更好的录音质量）：`pip install sounddevice numpy`

---

## 2. 拿 API Key（全组只需要一个人做）

1. 注册阿里云账号并完成**实名认证**。
2. 打开百炼控制台：<https://bailian.console.aliyun.com>，右上角地域选 **「华北2（北京）」**。
   地域选错会导致 Key 调不通（新加坡和北京的 Key 不通用）。
3. 在控制台的 **API-KEY 管理**里点「创建我的 API-KEY」，复制出来（形如 `sk-xxxxxxxx`）。
4. **打开「免费额度用完即停」**（在控制台的费用/额度设置里；入口位置各版本可能不同，找不到就问助教）。
   不做这一步，额度用完后可能继续扣费。
5. 新人账号各模型都有免费额度，跑完这个 Demo 基本用不完。

> ⚠️ Key 等于密码：**只在组内用**，不要发班级群、不要写进 PPT、不要传到 GitHub。
> `.env` 已被 `.gitignore` 忽略。

拿到 Key 后有两种填法：

1. **推荐**：启动平台后点右上角「Key 未设置」，粘贴进去。不勾"记住"就只存在于本次运行；勾了会写进本机 `.env`（该文件不提交）。
2. 直接编辑项目根目录的 `.env`：`DASHSCOPE_API_KEY=sk-...`，启动时自动读取。

项目里现在**没有内置任何 Key**，`.env` 是空的。

---

## 3. 三条命令跑起来

### 第一步：不花钱，先确认代码是通的（离线模拟）

```bat
python src\run_one.py --mock --text "这次高数又没及格，我是不是特别没用" --mode both
```

会看到基线版和优化版两条不同的回复 —— 这一步**不联网**，只是验证流程，回复是预设的假数据。

### 第二步：Key 到位后，先体检

```bat
python src\probe.py
```

它逐个试三个接口，告诉你哪个通了。注意：`probe.py` 测的是 ASR 的文本结果；
**系统里真正用来判情绪的是 `qwen3-omni-flash`（见 `src/emotion.py`）**，它直接听音频判断，
比 ASR 自带的 emotion 字段可靠——后者在低信噪比录音上会稳定返回 sad。

### 第三步：真实链路

```bat
python src\record.py --out audio\input\demo.wav --interactive
python src\run_one.py --audio audio\input\demo.wav --mode both --play
```

---

## 3.5 交互平台（答辩用这个）

**最省事的方式：双击项目根目录的 `启动平台.exe`。**
它会自己找 Python、挑空闲端口起服务，然后用 **Edge 的应用模式开一个独立窗口**——
没有地址栏、没有标签页，任务栏上是自己的图标，看起来就是个桌面应用。**关掉窗口，服务会自动停止。**

- 如果机器上没有 Edge/Chrome，会自动退回默认浏览器打开
- 已经有实例在跑时，再双击只会把窗口拉起来，不会叠出第二个服务

- 它只是个启动器（6 KB），**需要本机装有 Python**；没装会弹窗提示
- 启动失败时会在同目录写 `启动日志.txt`，记录找到的解释器路径和报错
- 想重新编译（Windows 自带 C# 编译器即可，不用装任何东西）：

```bat
csc /target:winexe /r:System.Windows.Forms.dll /out:启动平台.exe tools\launcher.cs
```

> 想要**不依赖 Python 的单文件 exe**，用 PyInstaller：
> `pip install pyinstaller`，然后
> `pyinstaller --onefile --noconsole --add-data "src;src" --add-data "web;web" --add-data "prompts;prompts" --add-data "config.json;." app.py`
> 打包产物在 `dist\`（约 15–25 MB）。`app.py` 已写好在根目录，`config.py` 会自动判断是从包里还是从 exe 同级目录读资源。

另一个备选：双击 `启动平台.bat`（会保留一个黑窗口，方便看报错）。

习惯命令行的话：

```bat
python src\server.py
```

然后浏览器打开**黑窗口里打印的地址**（默认 `http://127.0.0.1:8765`，端口被占用会自动顺延）。

能做什么：

- **首屏**：白色柔和渐变 + 三块灰色光斑缓慢漂移，标题带解码动画（乱码 → 逐字锁定）；回车或点麦克风后淡入对话界面
- **对话界面**：悬浮圆角窗口 + 左侧会话历史（按今天 / 昨天 / 日期分组，存在浏览器本地，点开可回看）
- **填 Key**：首屏右上角或对话界面左下角的「Key 未设置」，粘贴百炼 Key；不填也能用离线模拟
- **麦克风录音**：点一下开始，再点结束，自动走「听→想→说」
- **每轮可查证据**：识别文本、情绪标签、分听/想/说三段耗时、提示词指纹（sha1）
- **断网兜底**：点状态胶囊可在「真实调用 / 离线模拟」间切换，模拟模式回复是预设的
- **界面只展示一个版本**（优化版）；`baseline` / `optimized` 仍保留在配置里，供批量评测做对照组

几个注意点：

- 录音用的是**运行 `server.py` 那台电脑**的麦克风（不是浏览器所在设备的），所以平台适合在本机演示
- 端口默认 8765，**被占用会自动顺延到 8766、8767…**，以黑窗口里打印的地址为准
- 平台只在 `127.0.0.1` 上监听，没有登录鉴权，**不要暴露到公网**
- 关掉终端窗口服务就停了，重开时命令同上

---

## 4. 五个命令行入口

### `run_one.py` —— 单条演示（不想开网页时用这个）

```bat
:: 文字输入，两版对比
python src\run_one.py --text "明天就考试了，我一个字都没看进去" --mode both

:: 现场录音，边录边说
python src\run_one.py --record --mode both --play

:: 多轮对话（进阶⑦）
python src\run_one.py --text "这次高数没及格" --turns 3
```

`--mode` 可选：`baseline` / `optimized` / `optimized_emo` / `both`。

### `run_batch.py` —— 批量跑测试集（成员 4 用）

```bat
python src\run_batch.py --testset testset\testset_v2_30.csv --modes baseline,optimized
```

- 默认**不合成语音**（`--tts` 才开）：评测看的是回复文本，合成几十条音频又慢又费额度。
- `--repeat 3`：每句每版跑 3 次，用来观察回复稳定性。
- `--limit 4`：只跑前 4 条，调试用。

### `export_blind.py` —— 生成盲评打分表（成员 4 用）

```bat
python src\export_blind.py --runs runs\xxx.jsonl
```

产出两个文件：

- `eval/blind_xxx/blind_sheet.csv` —— 发给评分人的表，里面只有「回复A / 回复B」，**看不到哪条是优化版**
- `eval/blind_xxx/blind_key.json` —— 版本映射，**评完分之前不要给评分人看**

A/B 顺序按 `(seed, 条目号)` 随机打乱，可复现但不能被猜出规律。

### `record.py` —— 录音

```bat
python src\record.py --out audio\input\demo.wav --interactive
```

Windows 下用系统接口录音，自动降级试格式（本机可能只支持 22.05k），录完统一转成 16kHz/16bit 单声道再送去识别。

### `voice_audition.py` —— 音色试听（服务进阶⑥）

```bat
python src\voice_audition.py
```

同一句安慰话用 6 个音色各合成一遍，wav 落在 `audio\output\audition\`，听完把选定的音色写进 `config.json` 对应 profile 的 `voice` 字段。
某个音色报错就是名字不在当前模型的音色表里，删掉它重跑。

---

## 5. 数据契约（每一轮一行 JSON）

`runs/<run_id>.jsonl`：

```json
{
  "run_id": "20261210_153012_batch",
  "item_id": "T03",
  "repeat": 1,
  "turn_id": 1,
  "mode": "optimized",
  "input": {
    "source": "audio",
    "asr_text": "我复习了好几天了，还是感觉什么都不会",
    "asr_emotion": "sad",
    "audio_emotion": "happy",
    "emotion_source": "omni"
  },
  "prompt": { "file": "prompts/optimized.txt", "sha1": "9f2c1d3a7b04",
              "inject_emotion": false, "voice": "Cherry" },
  "llm": { "model": "qwen-plus", "temperature": 0.7,
           "reply_text": "……", "reply_chars": 42 },
  "tts": null,
  "latency_ms": { "asr": 820, "emotion": 690, "llm": 1430,
                  "tts_synth": 0, "tts_download": 0, "total": 2250 },
  "meta": { "category": "学业挫败", "note": "习得性无助" },
  "error": null
}
```

`meta` 来自测试集的 `category` / `note` 列，成员 5 可以按类别分组出图（哪类情绪上系统表现最好、哪类最差）。
测试集多写几列不会报错，都会原样进 `meta`。

几个字段为什么必须有：

| 字段 | 给谁用 | 少了会怎样 |
|---|---|---|
| `prompt.sha1` | 全组 | 报告里没法证明"两版只差提示词"，公平性只能靠嘴说 |
| `mode` | 成员 4 | 没法自动配对生成盲评表 |
| `input.audio_emotion` | 成员 3（进阶⑤） | 想按语气调整回应，但没有语气数据 |
| `input.asr_emotion` | 对照组证据 | ASR 自带的情绪标签；实测在低信噪比录音上会退化成常数（总返回 sad），只作为"为什么弃用它"的对照保留 |
| `latency_ms` 分四段 | 成员 5 | 只能画一根总耗时的柱子，答辩被问"为什么慢"答不上 |
| `error` | 成员 4 | 一条失败就整批重跑 |

---

## 6. 公平性：控制变量清单

这是评测能不能站住的地基。**主对比（baseline vs optimized）必须保证下表全部一致**：

| 控制项 | 在哪控制 | 两版是否相同 |
|---|---|---|
| 输入文本 | 同一份 `testset` | ✅ 相同 |
| 模型 | `config.json` → `models.llm` | ✅ 相同 |
| temperature | `config.json` → `llm.temperature` | ✅ 相同 |
| max_tokens | `config.json` → `llm.max_tokens` | ✅ 相同 |
| 音色 | 各 profile 的 `voice` | ✅ 都是 Cherry |
| 是否注入情绪 | 各 profile 的 `inject_emotion` | ✅ 都是 false |
| 系统提示词 | `prompts/*.txt` | ❌ **只有这一项不同** |

**进阶⑤的对比要单独做**：用 `optimized` vs `optimized_emo`，这两者只有 `inject_emotion` 一项不同。
不要拿 `baseline` 直接和 `optimized_emo` 比，那样同时变了两个变量，说不清是谁的功劳。

⚠️ `optimized_emo` 必须从**音频**进来才有情绪标签（`--audio` 或 `--record`）。
用 `--text` 时没有识别环节，情绪是空的，这一版和 `optimized` 会完全一样——这不是 bug。

报告里可以直接贴：

```
两版仅 system prompt 不同：
  baseline.txt  sha1=9f2c1d...
  optimized.txt sha1=4a7e02...
模型 qwen-plus，temperature=0.7，max_tokens=300，音色 Cherry，测试集 testset_v2_30.csv（30 条）
```

---

## 7. 常见问题

| 现象 | 原因 / 处理 |
|---|---|
| `HTTP 401` | Key 错或没读到：确认 `.env` 在**项目根目录**、没有多余空格和引号 |
| `HTTP 400` + `Model not exist` | 地域选错了：控制台必须选「华北2（北京）」 |
| 情绪标签一直是 sad | 别用 ASR 自带的 emotion 字段（实测会退化），系统的情绪走 `src/emotion.py` 的 `qwen3-omni-flash` |
| `RuntimeError: 没有可用的录音方式` | 声音设置里没选到麦克风；或改用系统录音机录好放进 `audio/input` 直接 `--audio` |
| 中文显示成乱码 | 终端编码问题：先执行 `chcp 65001`，或用 Windows Terminal |
| 音频超过 10MB | 说话太长，控制在 60 秒内；或降采样 |
| TTS 返回地址过期 | 代码会自动下载到 `audio/output/`，别只存链接 |

---

## 8. 目录结构

```
├─ 启动平台.bat          双击启动交互平台（自己找 Python、开浏览器）
├─ config.json           模型名、音色、评测维度、两版 profile
├─ .env                  可选：Key（网页端勾"记住"才会写入，默认空）
├─ prompts\
│   ├─ baseline.txt      对照组默认提示词（冻结）
│   ├─ optimized.txt     实验组：成员3 v2 + 五条修订（规则 3/8/10，新增 15/16）
│   └─ optimized_v2_original.txt  成员3 原始 v2，留作溯源与对比
├─ src\
│   ├─ asr.py            听：音频 -> 文本
│   ├─ emotion.py        情绪：多模态模型直接听音频判断
│   ├─ llm.py            想：文本 -> 回复
│   ├─ tts.py            说：回复 -> 音频
│   ├─ pipeline.py       串联 + 落 JSONL（核心）
│   ├─ net.py            HTTP 重试封装
│   ├─ record.py         录音
│   ├─ run_one.py        单条演示
│   ├─ run_batch.py      批量
│   ├─ export_blind.py   盲评导出
│   ├─ voice_audition.py 音色试听
│   ├─ server.py         交互平台后端（零依赖，端口 8765）
│   └─ probe.py          接口体检
├─ web\                  交互平台前端
│   ├─ index.html
│   ├─ style.css
│   └─ app.js
├─ testset\
│   ├─ testset_v1.csv    8 条速测（跑通流程用）
│   └─ testset_v2_30.csv 30 条分层测试集（正式评测用，成员 4 维护）
├─ runs\                 对话记录 JSONL
├─ audio\input|output\   录音与合成音频
├─ eval\                 盲评表与映射
└─ docs\
    ├─ 链路说明.md        答辩用的系统说明（系统组成、选型、耗时、局限）
    └─ 演示脚本.md        上台操作卡（流程、翻车兜底、问答准备）
```

---

## 9. 验收标准（做完这几条算完成分工）

- [ ] 没 Key 时 `run_one --mock` 能出两版不同回复
- [ ] 平台启动后右上角显示「Key 未设置」，填入 Key 后变成「Key 已设置」并自动切到真实调用
- [ ] 填错格式的 Key 会被拒绝并提示；清除 Key 后回到离线模拟
- [ ] `probe.py` 三项全 OK（重点看 ASR 有没有情绪标签）
- [ ] 浏览器能打开平台；首屏回车能进入对话界面，左侧历史能记录并按日期分组
- [ ] 平台上录音能出结果；录到静音时会提示而不是送出乱码
- [ ] `run_one --record --mode both --play` 现场能说能听
- [ ] `run_batch --testset testset\testset_v2_30.csv` 跑完 60 条无失败
- [ ] 记录里有 `meta.category`，能按情绪类别分组
- [ ] `export_blind` 产出的打分表里看不到版本名
- [ ] README 里这几条命令，别人照抄能跑通
