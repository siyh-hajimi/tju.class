# -*- coding: utf-8 -*-
"""麦克风录音：Windows 下零依赖（winmm.dll 的 MCI 接口），装了 sounddevice 也能用。

踩过的坑（别改回去）：
- MCI 各台机器支持的录音格式不一样，直接写死 16000/16bit 会报 328
  "未安装可按当前格式记录文件的波形设备"；
- 所以按音质从高到低逐个试，谁先成功用谁，最后统一归一化成 16kHz/16bit 单声道
  （ASR 最稳的输入格式）。

用法：
  python src/record.py --out audio/input/demo.wav                # 录 5 秒
  python src/record.py --interactive --out audio/input/demo.wav  # 回车开始/回车结束
"""
import argparse
import ctypes
import sys
import time
import wave
from array import array
from pathlib import Path

RATE = 16000  # 归一化目标：16kHz

# (采样率, 位宽, 声道)，按音质从高到低
FORMATS = [
    (16000, 16, 1),
    (22050, 16, 1),
    (44100, 16, 1),
    (48000, 16, 1),
    (16000, 8, 1),
    (11025, 8, 1),
]


# ------------------------------------------------------------ 后端一：MCI
def _mci(winmm, cmd):
    buf = ctypes.create_unicode_buffer(1024)
    rc = winmm.mciSendStringW(cmd, buf, 1024, 0)
    if rc != 0:
        err = ctypes.create_unicode_buffer(512)
        winmm.mciGetErrorStringW(rc, err, 512)
        raise RuntimeError("MCI(%d)：%s -> %s" % (rc, cmd, err.value))
    return buf.value


def _normalize_wav(src, dst, target_rate=RATE):
    """任意格式 wav -> 16kHz/16bit/单声道 wav（纯标准库实现）。"""
    with wave.open(str(src), "rb") as r:
        channels, width, rate = r.getnchannels(), r.getsampwidth(), r.getframerate()
        raw = r.readframes(r.getnframes())

    if width == 2:
        samples = array("h")
        samples.frombytes(raw)
        if sys.byteorder == "big":
            samples.byteswap()
        if channels > 1:
            samples = array("h", samples[0::channels])
    elif width == 1:  # 8bit 是无符号
        if channels > 1:
            raw = raw[0::channels]
        samples = array("h", [((b - 128) << 8) for b in raw])
    else:
        raise RuntimeError("不支持的位宽：%s bit" % (width * 8))

    # 线性插值重采样
    if rate != target_rate and samples:
        ratio = rate / float(target_rate)
        n_out = int(len(samples) / ratio)
        out = array("h", bytes(2 * n_out))
        last = len(samples) - 1
        for i in range(n_out):
            pos = i * ratio
            j = int(pos)
            if j >= last:
                out[i] = samples[last]
            else:
                frac = pos - j
                v = samples[j] * (1 - frac) + samples[j + 1] * frac
                out[i] = -32768 if v < -32768 else (32767 if v > 32767 else int(v))
        samples = out

    with wave.open(str(dst), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(target_rate)
        w.writeframes(samples.tobytes())
    return dst


def record_mci(out_path, seconds=None, interactive=False):
    winmm = ctypes.WinDLL("winmm.dll")
    out_path = Path(out_path).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    alias = "dshrec"
    tmp = out_path.with_name(out_path.stem + "_raw.wav")

    for rate, bits, ch in FORMATS:
        _mci(winmm, "open new type waveaudio alias %s" % alias)
        try:
            _mci(
                winmm,
                "set %s bitspersample %d channels %d samplespersec %d"
                % (alias, bits, ch, rate),
            )
            try:
                _mci(winmm, "record %s" % alias)
            except RuntimeError:
                continue  # 这个格式本机不支持，换下一个
            if interactive:
                input("   >>> 正在录音，说完按回车结束 ...")
            else:
                print("   >>> 录音中（%dHz/%dbit），%s 秒 ..." % (rate, bits, seconds))
                time.sleep(seconds)
            _mci(winmm, "stop %s" % alias)
            _mci(winmm, 'save %s "%s"' % (alias, str(tmp)))
        finally:
            try:
                _mci(winmm, "close %s" % alias)
            except RuntimeError:
                pass
        _normalize_wav(tmp, out_path)
        try:
            tmp.unlink()
        except OSError:
            pass
        return out_path

    raise RuntimeError("本机没有可用的录音设备")


class MciRecorder:
    """可分步控制的录音器：start() 开始，stop() 结束并归一化。

    给 Web 平台用——它没法像命令行那样"录满 N 秒"或"等回车"。
    注意：MCI 命令必须在同一个线程里执行，所以平台侧要把 start/stop
    放在同一个工作线程里（见 server.py 的 Recorder）。
    """

    def __init__(self, out_path):
        self.out_path = Path(out_path).resolve()
        self.alias = "dshapi"
        self.tmp = self.out_path.with_name(self.out_path.stem + "_raw.wav")
        self.winmm = None
        self.format = None
        self._recording = False

    def start(self):
        self.out_path.parent.mkdir(parents=True, exist_ok=True)
        self.winmm = ctypes.WinDLL("winmm.dll")
        for rate, bits, ch in FORMATS:
            _mci(self.winmm, "open new type waveaudio alias %s" % self.alias)
            try:
                _mci(
                    self.winmm,
                    "set %s bitspersample %d channels %d samplespersec %d"
                    % (self.alias, bits, ch, rate),
                )
                _mci(self.winmm, "record %s" % self.alias)
            except RuntimeError:
                try:
                    _mci(self.winmm, "close %s" % self.alias)
                except RuntimeError:
                    pass
                continue
            self.format = (rate, bits, ch)
            self._recording = True
            return self.format
        raise RuntimeError("本机没有可用的录音设备（检查系统声音设置的输入设备）")

    def stop(self):
        if not self._recording:
            raise RuntimeError("没有正在进行的录音")
        _mci(self.winmm, "stop %s" % self.alias)
        _mci(self.winmm, 'save %s "%s"' % (self.alias, str(self.tmp)))
        _mci(self.winmm, "close %s" % self.alias)
        self._recording = False
        _normalize_wav(self.tmp, self.out_path)
        try:
            self.tmp.unlink()
        except OSError:
            pass
        return self.out_path


# ------------------------------------------------------------ 后端二：sounddevice
def record_sounddevice(out_path, seconds=5):
    import sounddevice as sd  # 可选依赖

    out_path = Path(out_path).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    frames = sd.rec(int(seconds * RATE), samplerate=RATE, channels=1, dtype="int16")
    sd.wait()
    with wave.open(str(out_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(RATE)
        wf.writeframes(frames.tobytes())
    return out_path


def wav_stats(path):
    """返回 (rms, peak)，用于判断"这段录音到底有没有人声"。

    设备没选对、麦克风静音时录到的是数字静音或底噪，ASR 会对着静音
    幻觉出"对对对对"这类内容——必须在送识别前挡住。
    """
    with wave.open(str(path), "rb") as w:
        raw = w.readframes(w.getnframes())
    samples = array("h")
    samples.frombytes(raw[: len(raw) // 2 * 2])
    if sys.byteorder == "big":
        samples.byteswap()
    n = len(samples)
    if n == 0:
        return 0, 0
    rms = int((sum(x * x for x in samples) / n) ** 0.5)
    peak = max(max(samples), -min(samples))
    return rms, int(peak)


def record(out_path, seconds=5, interactive=False):
    if sys.platform == "win32":
        try:
            return record_mci(out_path, seconds, interactive)
        except RuntimeError as e:
            print("MCI 录音不可用（%s），改用 sounddevice ..." % e)
    try:
        return record_sounddevice(out_path, seconds)
    except ImportError:
        raise RuntimeError(
            "没有可用的录音方式：Windows 下请检查\"声音设置-输入设备\"是否选择了麦克风；"
            "或者 pip install sounddevice numpy；再或者用系统录音机录好后放进 audio/input 直接跑 --audio"
        )


def main():
    ap = argparse.ArgumentParser(description="录一段麦克风音频")
    ap.add_argument("--out", default="audio/input/demo.wav")
    ap.add_argument("--seconds", type=float, default=5.0)
    ap.add_argument("--interactive", action="store_true", help="回车开始，回车结束")
    args = ap.parse_args()

    path = record(args.out, args.seconds, args.interactive)
    with wave.open(str(path), "rb") as w:
        secs = w.getnframes() / float(w.getframerate())
    print(
        "已保存：%s（%.1f KB，%.1f 秒，%dHz）"
        % (path, Path(path).stat().st_size / 1024, secs, w.getframerate())
    )


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    main()
