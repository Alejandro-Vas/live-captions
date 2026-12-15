# live-captions

Локальная real-time транскрипция (русский) в плавающий оверлей поверх окон.
Всё работает на Mac, ничего никуда не отправляется.

## Как это устроено

```
микрофон / BlackHole 2ch (звук системы)
        │
        ▼
whisper-stream  (whisper.cpp, Metal, VAD-режим)
        │  пишет сегменты в файл
        ▼
captions.txt / captions-sys.txt
        │  читается по байтовому смещению каждые 400 мс
        ▼
capt.py — tkinter-плашка внизу по центру (последние N строк)
```

Один файл `capt.py`: запускает whisper-stream, следит за файлом подписей,
рисует оверлей. Без pip-зависимостей.

## Зависимости

| Что | Зачем | Установка |
| --- | --- | --- |
| Homebrew | пакетный менеджер | `/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"` (если уже есть — пропустить) |
| `whisper.cpp` (≥1.9) | бинарь `whisper-stream`: захват звука + стриминговая STT на Metal | `brew install whisper.cpp` |
| `python-tk@3.15` | tkinter с современным Tcl/Tk (9.1) | `brew install python-tk` |
| `blackhole-2ch` (опционально) | лупбек системного звука (видео/звонки/музыка) | `brew install --cask blackhole-2ch` |
| модель `ggml-small.bin` (~487 MB) | быстрая модель STT; **не в репо** — кладёт в `./models/` скрипт `./setup.sh` | — |
| модель `ggml-large-v3-turbo.bin` (~1.5 GB, опционально) | заметно точнее; тоже скачивается отдельно | см. «Модели» ниже |

### ⚠️ Какой Python — критично

Системный `/usr/bin/python3` тянет Tk **8.5.9** (2009 г.) — на macOS 26 он
рисует окно, но не текст (пустая тёмная плашка). Поэтому оверлей должен работать
на **homebrew python** (Tk 9.x).

Shebang в `capt.py` — `#!/usr/bin/env python3`, т.е. берётся `python3` из PATH.
После `./setup.sh` homebrew python в PATH есть (поставлен python-tk), поэтому
достаточно:

```
./capt.py
```

Если по какой-то причине в PATH первый — системный python, запускай явно:

```
/opt/homebrew/bin/python3 capt.py
```

## Быстрый старт

```bash
git clone https://github.com/Alejandro-Vas/live-captions.git && cd live-captions
./setup.sh        # brew-зависимости + ggml-small.bin в ./models (докачка при обрыве)
./capt.py
```

`setup.sh` идемпотентен: уже установленное не трогает, после обрыва докачает модель.
Скачиваемые артефакты (`models/*.bin`) и runtime-файлы — в `.gitignore`, в репозиторий не попадают.

## Установка вручную (то, что делает setup.sh)

```bash
brew install whisper.cpp
brew install python-tk

# модель (если models/ пустая):
mkdir -p models
curl -L -o models/ggml-small.bin \
  https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-small.bin

# (опционально) звук системы:
brew install --cask blackhole-2ch
```

## Запуск

```bash
~/WORK/live-captions/capt.py
```

Плашка появляется внизу по центру. Говори в микрофон — текст построчно.
Esc или правый клик — закрыть (whisper-stream завершится вместе с ней).

Полезные флаги:

```
--model PATH        другая ggml-модель (по умолчанию models/ggml-small.bin)
--lang ru           язык (по умолчанию ru)
--capture ID        устройство захвата, -1 = дефолтный микрофон
--capture-sys ID    второй захват: звук системы (ID BlackHole 2ch); пусто = выкл
--mode vad|window   vad (по умолчанию, чистые сегменты) | window (скользящее окно)
--vth 0.6           порог голосовой активности (выше — меньше «галлюцинаций» в паузах)
--lines 6           сколько строк хранить в оверлее
--alpha 0.92        прозрачность
--list-devices      показать ID доступных устройств захвата и выйти
```

## Звук системы (BlackHole)

1. `brew install --cask blackhole-2ch` (при установке macOS может попросить
   подтвердить кекс в Системных настройках → Конфиденциальность и безопасность).
2. Звук → Выход → «+» → «Создать устройство мульти-выхода»: отметить
   «Динамики MacBook Pro» **и** «BlackHole 2ch». Сделать его устройством по умолчанию.
   Теперь весь системный звук идёт и в динамики, и в BlackHole.
3. Узнать ID BlackHole: `~/WORK/live-captions/capt.py --list-devices`
4. Запуск с двумя потоками (микрофон + звук системы):

```bash
~/WORK/live-captions/capt.py --capture-sys <ID_BlackHole>
```

Каждый поток пишет в свой файл (`captions.txt` / `captions-sys.txt`),
оверлей читает оба и показывает последние строки из обоих.

## Модели

- `ggml-small.bin` — быстрый, реал-тайм в запасе, иногда ошибается на сложных фразах.
- `ggml-large-v3-turbo.bin` — точнее, в 2.5× тяжелее; на M2 Pro работает в реал-тайм.

```bash
# скачать:
curl -L -o models/ggml-large-v3-turbo.bin \
  https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-large-v3-turbo.bin

# докачать после обрыва (-C - = с места обрыва):
curl -L -C - -o models/ggml-large-v3-turbo.bin \
  https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-large-v3-turbo.bin

# запустить с ней:
~/WORK/live-captions/capt.py --model models/ggml-large-v3-turbo.bin
```

## Файлы при работе (создаются в каталоге проекта)

- `captions.txt`, `captions-sys.txt` — свежие подписи (пересоздаются при старте)
- `whisper-stream.log`, `whisper-stream-sys.log` — логи распознавания
- `capt.out` — stdout, если запускал с перенаправлением
- `overlay-debug.log` — служебный лог оверлея (новые строки, смещения)

## Известные ограничения

- VAD-режим молчит в паузах (как и положено); на очень тихом звуке может
  пропустить фразу — понижи `--vth` (0.5).
- Режим `window` (скользящее окно) на паузах галлюцинирует, поэтому по
  умолчанию стоит `vad`.
- Два потока (микрофон + система) распознаются независимо — порядок строк
  в оверлее «кто первый дописал в файл».
- Для системного звука нужен Multi-Output Device (шаг выше): пока он не
  создан, в BlackHole тишина.
