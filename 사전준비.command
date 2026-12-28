#!/bin/bash
# P0 사전 준비 (Mac). 더블클릭하면 uv를 설치하고 prepare/prepare.py를 실행합니다.
cd "$(dirname "$0")" || exit 1
# 내려받은 키트의 격리 표시를 지웁니다. 그래야 앱열기.command가 다시 막히지 않습니다.
xattr -dr com.apple.quarantine . 2>/dev/null
UV="$(command -v uv)"
[ -z "$UV" ] && [ -x "$HOME/.local/bin/uv" ] && UV="$HOME/.local/bin/uv"
if [ -z "$UV" ]; then
  echo "uv(파이썬 도구)를 설치합니다."
  curl -LsSf https://astral.sh/uv/install.sh | sh
  UV="$HOME/.local/bin/uv"
fi
if [ ! -x "$UV" ]; then
  echo "uv 설치에 실패했습니다. 인터넷 연결을 확인하고 다시 실행해 주세요."
  read -r -p "Enter를 누르면 닫습니다." _
  exit 1
fi
"$UV" run --no-project --python 3.12 prepare/prepare.py "$@"
echo "끝나면 Codex 앱을 완전히 닫았다가 다시 여세요. 새로 설치한 uv를 Codex가 찾게 됩니다."
read -r -p "Enter를 누르면 닫습니다." _
