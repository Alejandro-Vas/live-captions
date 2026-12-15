#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
live-captions — локальная real-time транскрипция речи (русский) в плавающий оверлей.

Стек (всё локально, без pip-зависимостей):
  whisper-stream (brew)  — захват звука + стриминговая STT (модель ggml, Metal)
  tkinter (homebrew python 3.15, brew install python-tk) — плавающий оверлей поверх окон
  BlackHole 2ch (brew cask, опционально) — лупбек системного звука (--capture-sys)

  ВАЖНО: системный /usr/bin/python3 тянет Tk 8.5.9 — на macOS 26 он рисует
  окно, но не текст (пустая плашка). python3 в PATH должен быть homebrew-овским
  (./setup.sh проверяет и при необходимости ставит python-tk).

Запуск:
    ./capt.py

Полезные флаги:
    --list-devices        показать список устройств захвата (ID микрофонов)
    --capture ID          устройство захвата (-1 = дефолтный микрофон)
    --capture-sys ID      второй захват: звук системы (ID BlackHole 2ch); пусто = выключено
    --mode vad|window     vad — сегменты по речевой активности; window — скользящее окно
    --model PATH          путь к ggml-модели
    --lang ru             язык распознавания
    --lines N             сколько строк хранить в оверлее
    --alpha 0.92          прозрачность оверлея

Управление оверлеем: Esc или правый клик — закрыть; Ctrl+C в терминале — тоже.
"""

import argparse
import os
import re
import signal
import subprocess
import sys
import time
from collections import deque

import tkinter as tk

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_MODEL = os.path.join(HERE, "models", "ggml-small.bin")
CAPFILE = os.path.join(HERE, "captions.txt")
CAPFILE_SYS = os.path.join(HERE, "captions-sys.txt")
LOGFILE = os.path.join(HERE, "whisper-stream.log")
LOGFILE_SYS = os.path.join(HERE, "whisper-stream-sys.log")

# --- очистка строки вывода whisper-stream ---
ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")          # ANSI-escape (затирание строки)
TS_RE = re.compile(r"^\s*\[[^\]]*?-->[^\]]*?\]\s*")          # [t0 --> t1]
SPK_RE = re.compile(r"\s*\[SPEAKER_TURN\]\s*")


def clean_line(raw):
    """Превращает строку whisper-stream в чистый текст captions (или '' ).

    В -f файл попадают только сегменты; в VAD-режиме каждый — '[t0 --> t1]  текст'.
    Снимаем таймкод и [SPEAKER_TURN]; '[музыка]' и прочий текст сохраняем.
    """
    line = ANSI_RE.sub("", raw)
    s = line.strip()
    if not s or s.startswith("###") or s.startswith("[Start speaking]"):
        return ""
    line = TS_RE.sub("", line)
    line = SPK_RE.sub("", line)
    return line.strip()


class Overlay:
    """Плавающее окно поверх всех окон: показывает последние строки транскрипции."""

    def __init__(self, root, capfiles, max_lines=6, alpha=0.92):
        self.root = root
        self.capfiles = capfiles
        self.buf = deque(maxlen=max_lines)
        # смещение в байтах на файл: читаем только новые полные строки
        self.offsets = {p: 0 for p in capfiles}
        self.debugfile = os.path.join(os.path.dirname(capfiles[0]), "overlay-debug.log")

        root.title("Live captions")
        root.attributes("-topmost", True)
        root.attributes("-alpha", alpha)
        root.configure(bg="#111111")

        self.txt = tk.Text(
            root, bg="#111111", fg="#f2f2f2", relief="flat", bd=0,
            font=("Menlo", 15), wrap="word", state="disabled",
            padx=14, pady=12, cursor="arrow", spacing1=2, spacing3=4,
        )
        self.txt.pack(fill="both", expand=True)
        self.txt.insert("end", "… прислушиваюсь …")

        self._place()
        root.lift()
        root.focus_force()
        root.bind("<Escape>", lambda e: root.destroy())
        root.bind("<Button-3>", lambda e: root.destroy())
        root.protocol("WM_DELETE_WINDOW", root.destroy)
        self._debug(f"overlay started capfiles={self.capfiles}")
        self._poll()

    def _place(self):
        self.root.update_idletasks()
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        w = int(sw * 0.8)
        h = 180
        x = (sw - w) // 2
        y = sh - h - 48
        self.root.geometry(f"{w}x{h}+{x}+{y}")

    def _read_new(self, path):
        """Новые полные строки файла после self.offsets[path] (и новый offset)."""
        off = self.offsets[path]
        try:
            with open(path, "rb") as f:
                f.seek(off)
                data = f.read()
                new_off = f.tell()
        except OSError:
            return [], off

        # обрабатываем только полные строки (хвост без \n дочитаем в следующий раз)
        if data and not data.endswith(b"\n"):
            idx = data.rfind(b"\n")
            if idx == -1:
                return [], off
            data = data[: idx + 1]
            new_off = off + len(data)

        self.offsets[path] = new_off
        lines = []
        for raw in data.decode("utf-8", errors="replace").splitlines():
            c = clean_line(raw)
            if c:
                lines.append(c)
        return lines, new_off

    def _poll(self):
        added = []
        for path in self.capfiles:
            new_lines, off = self._read_new(path)
            added += new_lines
        if added:
            self.buf.extend(added)
            self._debug(f"+{len(added)} buf={len(self.buf)} {added}")

        self.txt.configure(state="normal")
        self.txt.delete("1.0", "end")
        if self.buf:
            self.txt.insert("end", "\n".join(self.buf))
        else:
            self.txt.insert("end", "… прислушиваюсь …")
        self.txt.configure(state="disabled")
        self.txt.see("end")
        self.root.after(400, self._poll)

    def _debug(self, msg):
        try:
            with open(self.debugfile, "a", encoding="utf-8") as f:
                f.write(f"[{time.strftime('%H:%M:%S')}] {msg}\n")
        except OSError:
            pass


def build_cmd(args, capfile):
    cmd = [
        "whisper-stream", "-m", args.model, "-l", args.lang,
        "-c", str(args.capture), "-f", capfile,
    ]
    if args.mode == "vad":
        cmd += ["--step", "0", "--length", str(args.length), "--vad-thold", str(args.vth)]
    else:  # window (скользящее окно)
        cmd += ["--step", str(args.step), "--length", str(args.length),
                "--keep", str(args.keep), "-kc"]
    return cmd


def list_devices(args):
    """whisper-stream при старте печатает список устройств захвата; ловим его."""
    cmd = ["whisper-stream", "-m", args.model, "-c", "999"]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True)
    time.sleep(2.0)
    proc.terminate()
    try:
        out, _ = proc.communicate(timeout=3)
    except subprocess.TimeoutExpired:
        proc.kill()
        out = ""
    printed = False
    for line in (out or "").splitlines():
        if "Capture device #" in line or ("found" in line and "capture device" in line):
            print(line.strip())
            printed = True
    if not printed:
        print("Список устройств не найден в выводе. Смотри whisper-stream.log")


def main():
    ap = argparse.ArgumentParser(description="Локальная real-time транскрипция в оверлей")
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--lang", default="ru")
    ap.add_argument("--capture", default="-1", help="ID устройства захвата (-1 = дефолтный микрофон)")
    ap.add_argument("--capture-sys", default="", help="ID второго захвата: звук системы (BlackHole 2ch); пусто = выключено")
    ap.add_argument("--mode", default="vad", choices=["window", "vad"])
    ap.add_argument("--step", default="3000")
    ap.add_argument("--length", default="8000")
    ap.add_argument("--keep", default="200")
    ap.add_argument("--vth", default="0.6", help="порог голосовой активности (выше — меньше галлюцинаций в паузах)")
    ap.add_argument("--lines", default="6", type=int)
    ap.add_argument("--alpha", default="0.92", type=float)
    ap.add_argument("--list-devices", action="store_true")
    args = ap.parse_args()

    if args.list_devices:
        list_devices(args)
        return

    if not os.path.exists(args.model):
        sys.exit(f"Модель не найдена: {args.model}\nСкачай ggml-модель или укажи --model PATH")

    # Fresh файлы подписок
    open(CAPFILE, "w").close()
    procs, logs = [], []
    capfiles = [CAPFILE]

    if args.capture_sys:
        open(CAPFILE_SYS, "w").close()
        capfiles.append(CAPFILE_SYS)

    def spawn(capture, capfile, logfile):
        log = open(logfile, "w")
        ns = argparse.Namespace(**vars(args))
        ns.capture = capture
        cmd = build_cmd(ns, capfile)
        procs.append(subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT))
        logs.append(log)
        return cmd

    cmds = [spawn(args.capture, CAPFILE, LOGFILE)]
    if args.capture_sys:
        cmds.append(spawn(args.capture_sys, CAPFILE_SYS, LOGFILE_SYS))

    def stop_all():
        for p in procs:
            try:
                p.terminate()
            except Exception:
                pass
        for p in procs:
            try:
                p.wait(timeout=2)
            except Exception:
                try:
                    p.kill()
                except Exception:
                    pass
        for lg in logs:
            try:
                lg.close()
            except Exception:
                pass

    def shutdown(*_):
        stop_all()
        sys.exit(0)

    signal.signal(signal.SIGINT, shutdown)
    signal.signal(signal.SIGTERM, shutdown)

    root = tk.Tk()
    Overlay(root, capfiles, max_lines=args.lines, alpha=args.alpha)

    def on_close():
        stop_all()
        root.destroy()

    root.protocol("WM_DELETE_WINDOW", on_close)
    for c in cmds:
        print(f"Запущено: {' '.join(c)}")
    print(f"Оверлей открыт. Говори — текст появится внизу экрана. Esc/правый клик — выход.")
    try:
        root.mainloop()
    finally:
        shutdown()


if __name__ == "__main__":
    main()