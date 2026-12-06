# -*- coding: utf-8 -*-
"""把听 -> 想 -> 说 串起来，并把每一轮落成一行 JSONL。

这一层的两个设计重点（也是对外承诺的接口）：
1. 版本切换只由 profile 决定（提示词文件 + 音色 + 是否注入情绪），
   代码里没有 "if 优化版" 这种东西；
2. 每轮都记下 prompt 的 sha1、模型名、temperature 和分阶段耗时，
   这样"两版只差提示词"是可被第三方验证的，而不是靠口头声明。
"""
import json
import os
import time
from datetime import datetime
from pathlib import Path

import asr
import config as appconfig
import llm
import tts

EMOTION_ZH = {
    "surprised": "惊讶",
    "neutral": "平静",
    "happy": "开心",
    "sad": "低落",
    "disgusted": "烦躁",
    "angry": "生气",
    "fearful": "害怕",
}


def play_audio(path):
    """用系统默认播放器放一段音频（Windows 下 os.startfile 即可，无需第三方库）。"""
    try:
        if os.name == "nt":
            os.startfile(path)  # noqa: S606
        else:
            print("  音频已生成：%s" % path)
    except Exception as e:
        print("  播放失败（不影响流程）：%s；文件在 %s" % (e, path))


class Pipeline:
    def __init__(self, cfg=None, mock=False, run_tag="run"):
        self.cfg = cfg or appconfig.load_config()
        self.mock = mock
        self.key = appconfig.api_key()
        appconfig.ensure_dirs()
        now = datetime.now()
        self.run_id = "%s_%s" % (now.strftime("%Y%m%d_%H%M%S"), run_tag)
        self.short_id = now.strftime("%H%M%S")
        self.jsonl_path = appconfig.RUNS_DIR / ("%s.jsonl" % self.run_id)
        self._turn = 0
        self._seq = 0
        self._mock_idx = 0

    # ------------------------------------------------------------ 内部
    def profile(self, mode):
        profiles = self.cfg["profiles"]
        if mode not in profiles:
            raise KeyError(
                "没有名为 %r 的版本，可选：%s" % (mode, ", ".join(profiles))
            )
        return profiles[mode]

    def system_prompt(self, mode, emotion=None):
        prof = self.profile(mode)
        prompt_path = appconfig.resolve(prof["prompt"])
        text = prompt_path.read_text(encoding="utf-8").strip()
        meta = {
            "file": str(prof["prompt"]),
            "sha1": appconfig.sha1_of_file(prompt_path),
            "inject_emotion": bool(prof.get("inject_emotion")),
            "voice": prof.get("voice", "Cherry"),
        }
        if prof.get("inject_emotion") and emotion:
            # 格式必须与成员3提示词的输入契约一致：【语音情绪：低落】
            text += "\n\n【语音情绪：%s】" % EMOTION_ZH.get(emotion, emotion)
            meta["emotion_injected"] = emotion
        return text, meta

    def _tts_out_path(self, item_id, mode, turn):
        # 必须带自增序号：只按 turn_id 命名的话，同一个进程里不同会话的
        # "第 1 轮"会写到同一个文件，历史记录里的音频就会互相覆盖。
        self._seq += 1
        name = item_id if item_id else "t%02d" % turn
        safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in str(name))
        return appconfig.AUDIO_OUT / (
            "%s_%03d_%s_%s" % (self.short_id, self._seq, safe, mode)
        )

    def listen(self, audio_path):
        """只做识别。对比演示时先用它识别一次，两版共用同一段识别结果，
        避免"两版输入其实不一样"这种自己给自己挖的坑。"""
        if self.mock:
            self._mock_idx += 1
            return asr.transcribe_mock(audio_path, self._mock_idx - 1)
        if not self.key:
            raise RuntimeError(
                "没读到 DASHSCOPE_API_KEY：请在项目根目录建 .env，或先加 --mock"
            )
        return asr.transcribe(audio_path, self.cfg, self.key)

    # ------------------------------------------------------------ 主流程
    def run_turn(
        self,
        mode,
        text=None,
        audio_path=None,
        item_id=None,
        repeat=1,
        history=None,
        do_tts=True,
        session_id="S01",
        play=False,
        input_override=None,
        turn_id=None,
        meta=None,
    ):
        """跑一轮。text 与 audio_path 二选一：给 text 就跳过 ASR。

        input_override：把 listen() 的结果直接灌进来，用于"同一段录音跑两版"。
        返回记录 dict，同时追加到 self.jsonl_path。失败不抛异常，
        错误写进 record["error"] 并返回——批量跑不能因为一条挂掉全批中断。
        """
        self._turn += 1
        # 同一句输入跑两版时，两个记录应该是同一个 turn_id，否则后期按轮对齐会错位
        turn = turn_id if turn_id is not None else self._turn
        history = history or []
        record = {
            "run_id": self.run_id,
            "item_id": item_id,
            "repeat": repeat,
            "session_id": session_id,
            "turn_id": turn,
            "mode": mode,
            "scenario": self.cfg.get("scenario"),
            "mock": self.mock,
            "input": {},
            "prompt": {},
            "llm": None,
            "tts": None,
            "latency_ms": {},
            "history_len": len(history),
            "meta": meta or {},
            "error": None,
            "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        }

        try:
            # ---- 听
            if text:
                record["input"] = {
                    "source": "text",
                    "audio_path": None,
                    "asr_text": text,
                    "asr_emotion": None,
                    "asr_language": None,
                    "asr_protocol": "skipped",
                }
                asr_ms = 0
                emotion = None
                user_text = text
            else:
                if input_override is not None:
                    res = input_override
                elif not audio_path:
                    raise ValueError("必须给 text、audio_path 或 input_override 之一")
                else:
                    audio_path = str(audio_path)
                    res = self.listen(audio_path)
                user_text = res["text"]
                emotion = res["emotion"]
                asr_ms = res["latency_ms"]
                record["input"] = {
                    "source": "audio",
                    "audio_path": audio_path,
                    "asr_text": user_text,
                    "asr_emotion": emotion,
                    "asr_language": res.get("language"),
                    "asr_protocol": res.get("protocol"),
                }

            # ---- 想
            system_prompt, prompt_meta = self.system_prompt(mode, emotion)
            record["prompt"] = prompt_meta
            messages = llm.build_messages(system_prompt, history, user_text)
            if self.mock:
                reply = llm.chat_mock(user_text, mode, history, emotion)
            else:
                reply = llm.chat(messages, self.cfg, self.key)
            record["llm"] = {
                "model": reply["model"],
                "temperature": reply["temperature"],
                "reply_text": reply["text"],
                "reply_chars": len(reply["text"]),
                "tokens_in": reply.get("tokens_in"),
                "tokens_out": reply.get("tokens_out"),
            }

            # ---- 说（批量评测默认关掉，省时省钱；演示再开）
            tts_ms = 0
            if do_tts and reply["text"]:
                out_path = self._tts_out_path(item_id, mode, turn)
                voice = self.profile(mode).get("voice", "Cherry")
                if self.mock:
                    tts_res = tts.synthesize_mock(reply["text"], out_path, voice)
                else:
                    tts_res = tts.synthesize(
                        reply["text"], self.cfg, self.key, out_path, voice
                    )
                record["tts"] = tts_res
                tts_ms = (tts_res.get("latency_synth_ms") or 0) + (
                    tts_res.get("latency_download_ms") or 0
                )
                if play:
                    play_audio(tts_res["audio_path"])

            record["latency_ms"] = {
                "asr": asr_ms,
                "llm": reply.get("latency_ms") or 0,
                "tts_synth": (record["tts"] or {}).get("latency_synth_ms") or 0,
                "tts_download": (record["tts"] or {}).get("latency_download_ms") or 0,
                "total": asr_ms + (reply.get("latency_ms") or 0) + tts_ms,
            }

        except Exception as e:
            record["error"] = "%s: %s" % (type(e).__name__, e)

        self._append(record)
        return record

    def _append(self, record):
        with self.jsonl_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")

    # ------------------------------------------------------------ 展示
    @staticmethod
    def describe(record):
        if record.get("error"):
            return "  [失败] %s" % record["error"]
        inp = record["input"]
        out = [
            "  识别：%s" % inp["asr_text"],
            "  情绪：%s" % (inp.get("asr_emotion") or "—"),
            "  回复：%s" % record["llm"]["reply_text"],
            "  耗时：总 %d ms（听 %d / 想 %d / 说 %d）"
            % (
                record["latency_ms"]["total"],
                record["latency_ms"]["asr"],
                record["latency_ms"]["llm"],
                record["latency_ms"]["tts_synth"] + record["latency_ms"]["tts_download"],
            ),
        ]
        if record.get("tts"):
            out.append("  音频：%s" % record["tts"]["audio_path"])
        return "\n".join(out)
