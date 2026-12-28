"""테스트 공용 도우미: 가짜 장치로 서비스 묶음을 만든다."""
from fakes.fake_devices import two_mics
from fakes.fake_monitors import two_monitors
from lecture_helper.services import Services


def make_services(**overrides) -> Services:
    values = dict(list_monitors=two_monitors, list_input_devices=two_mics,
                  make_frame_capturer=lambda *args, **kwargs: None)  # 테스트는 실제 화면을 찍지 않는다
    values.update(overrides)
    return Services.create(**_accepted(values))


def _accepted(values: dict) -> dict:
    """앞 단계 앱에는 아직 없는 의존성(예: 화면 저장기)을 넘기지 않는다. 키트 단계 확인이 같은 테스트를 쓰기 때문이다."""
    import dataclasses
    if not dataclasses.is_dataclass(Services):
        return values
    names = {f.name for f in dataclasses.fields(Services)}
    return {key: value for key, value in values.items() if key in names}


import json
import sys
from pathlib import Path

FAKE_CLI = Path(__file__).resolve().parent / "fakes" / "fake_ai_cli.py"


def fake_cli(provider: str) -> list[str]:
    return [sys.executable, str(FAKE_CLI), provider]


def use_fake_ai(monkeypatch, tmp_path, responses=None):
    """가짜 CLI를 Codex·Claude 경로로 쓰고, 받은 요청 기록 파일을 돌려준다."""
    log = tmp_path / "ai-log.jsonl"
    monkeypatch.setenv("FAKE_AI_LOG", str(log))
    if responses is not None:
        path = tmp_path / "ai-responses.json"
        path.write_text(json.dumps(responses, ensure_ascii=False), encoding="utf-8")
        monkeypatch.setenv("FAKE_AI_RESPONSES", str(path))
    monkeypatch.setattr("lecture_helper.ai.cli.find_command", lambda provider: fake_cli(provider))
    return log


def read_log(log: Path) -> list[dict]:
    return [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()] if log.exists() else []
