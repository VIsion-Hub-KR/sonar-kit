"""가짜 Codex·Claude CLI. 첫 인수가 provider(codex|claude)다.

- FAKE_AI_LOG: 받은 인수와 프롬프트를 한 줄 JSON으로 남긴다.
- FAKE_AI_RESPONSES: 응답 목록(JSON 배열) 파일. 앞에서부터 하나씩 쓴다.
- FAKE_AI_LOGGED_OUT=1: 로그인 안 된 상태.
"""
import json
import os
import sys

MODELS = [{"model": "gpt-6.1-terra", "displayName": "GPT-6.1 Terra"},
          {"model": "gpt-6.1-sol", "displayName": "GPT-6.1-Sol"},
          {"model": "gpt-6.2-astra", "displayName": "GPT-6.2-Astra"}]
CLAUDE_MODELS = [{"value": "sonnet", "displayName": "Sonnet"}, {"value": "opus", "displayName": "Opus"}]


def log(entry):
    path = os.environ.get("FAKE_AI_LOG")
    if path:
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry, ensure_ascii=False) + "\n")


def next_response(default):
    path = os.environ.get("FAKE_AI_RESPONSES")
    if not path or not os.path.exists(path):
        return default
    with open(path, encoding="utf-8") as handle:
        items = json.load(handle)
    if not items:
        return default
    first, rest = items[0], items[1:]
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(rest, handle, ensure_ascii=False)
    return first if isinstance(first, str) else json.dumps(first, ensure_ascii=False)


SMART_DOC = "## 개요\n\n강의 내용입니다.\n\n## 주요 학습 포인트\n\n- **핵심**: 있음\n\n## 요약\n\n### 1. 첫 주제\n\n- **가**: 나\n"


def smart_reply(prompt: str) -> str:
    """FAKE_AI_SMART=1: 요청 종류를 보고 형식에 맞는 답을 만든다(구간 번호를 그대로 돌려준다)."""
    if "기록 제목" in prompt:
        return json.dumps({"title": "가짜 AI가 정한 내용 제목"}, ensure_ascii=False)
    if "<Transcript>" in prompt and "## 개요" in prompt:
        return SMART_DOC
    if "입력:" in prompt:
        payload = json.loads(prompt.split("입력:\n", 1)[1])
        windows = [{"id": w["id"], "topic": f"{w['id']} 구간의 핵심 주제",
                    "bullets": ["첫째 요약입니다", "둘째 요약입니다", "셋째 요약입니다"]} for w in payload.get("windows", [])]
        return json.dumps({"windows": windows, "summary": ["강의의 핵심입니다"],
                           "cumulative_topic_updates": [{"id": "t1", "title": "강의 전체 주제", "bullets": ["새 근거입니다"],
                                                         "window_ids": [w["id"] for w in windows]}] if windows else [],
                           "questions": []}, ensure_ascii=False)
    return '{"ok": true}'


def send(value):
    sys.stdout.write(json.dumps(value, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def codex(args):
    logged_out = os.environ.get("FAKE_AI_LOGGED_OUT") == "1"
    if args and args[0] == "app-server":
        for line in sys.stdin:
            message = json.loads(line)
            method, mid = message.get("method"), message.get("id")
            if mid is None:
                continue
            if method == "account/read":
                send({"id": mid, "result": {"account": None if logged_out else {"type": "chatgpt", "planType": "plus"}}})
            elif method == "model/list":
                send({"id": mid, "result": {"data": MODELS, "nextCursor": None}})
            elif method == "account/login/start":
                send({"id": mid, "result": {"authUrl": "https://auth.openai.com/fake-login"}})
                send({"method": "account/login/completed", "params": {"success": True}})
            else:
                send({"id": mid, "result": {}})
        return 0
    if args and args[0] == "exec":
        prompt = sys.stdin.read()
        log({"provider": "codex", "args": args, "prompt": prompt})
        text = smart_reply(prompt) if os.environ.get("FAKE_AI_SMART") == "1" else next_response('{"ok": true}')
        send({"type": "item.completed", "item": {"id": "item_0", "type": "agent_message", "text": text}})
        send({"type": "turn.completed", "usage": {"input_tokens": 10, "output_tokens": 5}})
        return 0
    return 2


def claude(args):
    logged_out = os.environ.get("FAKE_AI_LOGGED_OUT") == "1"
    if args[:2] == ["auth", "status"]:
        print(json.dumps({"loggedIn": not logged_out, "authMethod": "claude.ai"}))
        return 0
    if "--input-format" in args and "stream-json" in args:
        for line in sys.stdin:
            message = json.loads(line)
            if message.get("type") == "control_request":
                send({"type": "control_response", "response": {"subtype": "success", "request_id": message.get("request_id"),
                                                               "response": {"models": CLAUDE_MODELS}}})
                return 0
            if message.get("type") == "user":
                text = next_response('{"ok": true}')
                log({"provider": "claude", "args": args, "prompt": json.dumps(message, ensure_ascii=False)})
                send({"type": "result", "subtype": "success", "result": text})
                return 0
        return 0
    if "-p" in args:
        prompt = sys.stdin.read()
        log({"provider": "claude", "args": args, "prompt": prompt})
        send({"type": "result", "subtype": "success", "result": next_response('{"ok": true}')})
        return 0
    return 2


if __name__ == "__main__":
    sys.stdin.reconfigure(encoding="utf-8")  # 실제 CLI처럼 UTF-8로 주고받는다(한국어 Windows의 cp949 기본값과 무관하게)
    sys.stdout.reconfigure(encoding="utf-8")
    provider, rest = sys.argv[1], sys.argv[2:]
    sys.exit(codex(rest) if provider == "codex" else claude(rest))
