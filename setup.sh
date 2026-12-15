#!/usr/bin/env bash
# Установка зависимостей live-captions в ЭТУ папку (как npm install для node_modules):
#   - brew-пакеты: whisper.cpp (бинарь whisper-stream), python-tk (Tk 9.x)
#   - ggml-small.bin → ./models/ (с докачкой после обрыва)
# Повторный запуск идемпотентен: уже установленное не трогает.
set -euo pipefail
cd "$(dirname "$0")"

command -v brew >/dev/null 2>&1 || { echo "Нужен Homebrew: https://brew.sh"; exit 1; }
command -v curl  >/dev/null 2>&1 || { echo "Нужен curl"; exit 1; }

# 1) whisper-stream (whisper.cpp)
if command -v whisper-stream >/dev/null 2>&1; then
  echo "✓ whisper-stream уже установлен: $(command -v whisper-stream)"
else
  echo "→ brew install whisper.cpp"
  brew install whisper.cpp
fi

# 2) python3 с tkinter и свежим Tk.
#    Системный /usr/bin/python3 тянет Tk 8.5.9 — на macOS 26 он рисует окно, но не текст.
BREW_PREFIX="$(brew --prefix)"
PY="$(command -v python3 || true)"
if [ -z "$PY" ] || [ "${PY#"$BREW_PREFIX"/}" = "$PY" ]; then
  echo "→ python3 не homebrew-овский (='${PY:-нет}'), ставлю python-tk"
  brew install python-tk
  PY="$BREW_PREFIX/bin/python3"
fi
if ! "$PY" -c "import tkinter" 2>/dev/null; then
  echo "→ $PY без tkinter, ставлю python-tk"
  brew install python-tk
fi
echo "✓ python3: $PY (Tk $("$PY" -c "import tkinter; r=tkinter.Tk(); print(r.tk.call('info','patchlevel')); r.destroy()" 2>/dev/null))"

# 3) ggml-small.bin в ./models (ожидаемый размер файла upstream; если обновилась —
#    просто удали models/ggml-small.bin и повтори ./setup.sh)
MODEL="models/ggml-small.bin"
URL="https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-small.bin"
EXPECTED=487601967
mkdir -p models
if [ -f "$MODEL" ] && [ "$(stat -f%z "$MODEL")" -eq "$EXPECTED" ]; then
  echo "✓ модель на месте: $MODEL"
else
  echo "→ скачиваю ggml-small.bin (~487 MB) в $MODEL (при обрыве повтор ./setup.sh — докачает)"
  curl -L --retry 3 --retry-all-errors -C - -o "$MODEL" "$URL"
fi

echo
echo "Готово. Запуск: ./capt.py"
