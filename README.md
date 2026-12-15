# live-captions

Локальная real-time транскрипция речи (русский): текст появляется в плавающем
оверлее поверх окон. 100% локально — звук не покидает Mac.

**Конвейер:** микрофон (+ звук системы) → `whisper-stream` (whisper.cpp, Metal, VAD)
→ файл подписей → tkinter-оверлей. Без pip-зависимостей, без сети.

## Быстрый старт

```bash
git clone https://github.com/Alejandro-Vas/live-captions.git && cd live-captions
./setup.sh    # brew-зависимости (whisper.cpp, python-tk) + модель ggml-small (~487 MB) в ./models
./capt.py
```

- `setup.sh` идемпотентен, после обрыва докачивает модель с места.
- Модель и runtime-файлы в репо не попадают (`.gitignore`).

## Остановка

- Esc или правый клик по оверлею; в терминале — Ctrl+C.

## Флаги

```
--model PATH          модель (по умолчанию <репо>/models/ggml-small.bin)
--lang ru             язык (по умолчанию ru)
--capture ID          микрофон (-1 = устройство по умолчанию)
--capture-sys ID      второй поток: звук системы (ID BlackHole 2ch); пусто = выкл
--mode vad|window     vad (по умолчанию) | window (скользящее окно)
--vth 0.6             порог VAD (выше — меньше ложных срабатываний в тишине)
--lines N / --alpha   сколько строк / прозрачность (6 / 0.92)
--list-devices        список ID устройств и выход
--step/--length/--keep  параметры режима window (дефолты работают)
```

## ⚠️ Python: только Homebrew

Системный `/usr/bin/python3` тянет Tk 8.5.9 — на macOS 26 он рисует окно,
но не текст (оверлей виден, текста нет).

- `./setup.sh` сам проверяет и ставит `python-tk`, ничего делать не нужно.
- Если текста всё равно нет: `$(brew --prefix)/bin/python3 capt.py`.

## Звук системы (опционально)

1. `brew install --cask blackhole-2ch` (macOS может попросить разрешить кекс
   в «Конфиденциальность и безопасность»).
2. Звук → Выход → «+» → «Мульти-выход»: отметить динамики **и** BlackHole 2ch,
   сделать устройством по умолчанию.
3. `./capt.py --capture-sys <ID>` — ID: `./capt.py --list-devices`.

Каждый поток пишет в свой файл (`captions.txt` / `captions-sys.txt`),
оверлей показывает последние строки из обоих.

## Модели

- `ggml-small` (по умолчанию) — реал-тайм в запасе, ошибается на сложных фразах.
- `ggml-large-v3-turbo` — точнее, ~3× тяжелее; на M2 Pro ожидается реал-тайм
  (не проверялось).

```bash
curl -L -C - -o models/ggml-large-v3-turbo.bin \
  https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-large-v3-turbo.bin
./capt.py --model models/ggml-large-v3-turbo.bin
```

## Ограничения

- VAD-режим молчит в паузах (так и задумано); тихий голос — понижи `--vth` (0.5).
- Два потока (микрофон + система) распознаются независимо.
