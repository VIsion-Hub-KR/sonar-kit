import json
import os
import subprocess
import sys

import pytest
from PySide6.QtWidgets import QComboBox, QLabel, QPushButton

from conftest import APP_ROOT
from helpers import fake_cli, make_services, read_log, use_fake_ai
from lecture_helper.ai import cli
from lecture_helper.ai.connections import Connections
from lecture_helper.ai.jobs import AIJobs
from lecture_helper.settings import Settings


def test_status_and_models_from_cli():
    codex = cli.CodexCli(fake_cli("codex"))
    status = codex.status()
    assert status.installed and status.logged_in
    assert codex.models() == ["gpt-6.1-terra", "gpt-6.1-sol", "gpt-6.2-astra"]


def test_logged_out_status(monkeypatch):
    monkeypatch.setenv("FAKE_AI_LOGGED_OUT", "1")
    assert cli.CodexCli(fake_cli("codex")).status().logged_in is False
    assert cli.ClaudeCli(fake_cli("claude")).status().logged_in is False


def test_default_model_terra_medium(monkeypatch, tmp_path):
    use_fake_ai(monkeypatch, tmp_path)
    connections = Connections(Settings())
    choice = connections.current()
    assert choice.provider == "codex" and choice.effort == "medium"
    assert connections.resolve_model("codex", ["gpt-6.2-sol", "gpt-6.1-terra"]) == "gpt-6.1-terra"


def test_run_passes_model_and_effort(monkeypatch, tmp_path):
    log = use_fake_ai(monkeypatch, tmp_path, responses=["안녕하세요"])
    image = tmp_path / "frame.jpg"
    image.write_bytes(b"\xff\xd8\xff\x00")
    text = cli.CodexCli(fake_cli("codex")).run("요약해 줘", model="gpt-6.1-terra", effort="medium", images=[image])
    assert text == "안녕하세요"
    entry = read_log(log)[-1]
    args = entry["args"]
    assert entry["prompt"] == "요약해 줘"
    assert args[args.index("--model") + 1] == "gpt-6.1-terra"
    assert 'model_reasoning_effort="medium"' in args
    assert args[args.index("--image") + 1] == str(image)
    assert "--ignore-user-config" in args and "--ephemeral" in args


def test_claude_run_and_models(monkeypatch, tmp_path):
    log = use_fake_ai(monkeypatch, tmp_path, responses=["클로드 답"])
    claude = cli.ClaudeCli(fake_cli("claude"))
    assert claude.status().logged_in
    assert claude.models() == ["sonnet", "opus"]
    assert claude.run("질문", model="sonnet", effort="medium") == "클로드 답"
    args = read_log(log)[-1]["args"]
    assert args[args.index("--model") + 1] == "sonnet" and args[args.index("--effort") + 1] == "medium"


def test_cli_missing_keeps_recording(monkeypatch, qtbot):
    monkeypatch.setattr("lecture_helper.ai.cli.find_command", lambda provider: None)
    errors, done = [], []
    jobs = AIJobs(Connections(Settings()), threaded=False)
    jobs.submit("live", "프롬프트", on_done=done.append, on_error=errors.append)
    assert done == [] and "Codex가 설치되어 있지 않습니다" in errors[0]


def test_jobs_deliver_result(monkeypatch, tmp_path, qtbot):
    use_fake_ai(monkeypatch, tmp_path, responses=["결과"])
    done = []
    jobs = AIJobs(Connections(Settings()), threaded=True)
    jobs.submit("live", "프롬프트", on_done=done.append, on_error=lambda e: None)
    qtbot.waitUntil(lambda: bool(done), timeout=10000)
    assert done == ["결과"]


def test_settings_ai_tab(monkeypatch, tmp_path, qtbot):
    use_fake_ai(monkeypatch, tmp_path)
    from lecture_helper.ui.settings_dialog import SettingsDialog
    services = make_services()
    dialog = SettingsDialog(services.settings, services)
    qtbot.addWidget(dialog)
    provider = dialog.findChild(QComboBox, "aiProviderCombo")
    assert [provider.itemText(i) for i in range(provider.count())] == ["Codex", "Claude Code"]
    dialog.refresh_ai()
    model = dialog.findChild(QComboBox, "aiModelCombo")
    qtbot.waitUntil(lambda: model.count() > 1, timeout=10000)
    assert model.findData("gpt-6.1-terra") >= 0
    assert "연결됨" in dialog.findChild(QLabel, "aiStatusLabel").text()
    assert dialog.findChild(QPushButton, "aiLoginButton") is not None
    assert dialog.findChild(QComboBox, "aiEffortCombo").currentData() == "medium"
    dialog.findChild(QPushButton, "settingsApplyButton").click()
    saved = Settings.path().read_text(encoding="utf-8").lower()
    for word in ("token", "password", "secret", "api_key"):
        assert word not in saved
    assert json.loads(saved)["ai"]["provider"] == "codex"


def test_login_updates_status_on_gui_thread(qtbot, monkeypatch, tmp_path):
    import threading
    use_fake_ai(monkeypatch, tmp_path)
    from lecture_helper.ui.settings_dialog import SettingsDialog

    class LoginClient:
        def login(self, on_url):
            return True  # 브라우저를 열지 않는 가짜 로그인

        def status(self):
            return cli.CliStatus(True, True, "plus")

        def models(self):
            return ["gpt-6.1-terra"]

    services = make_services()
    dialog = SettingsDialog(services.settings, services)
    qtbot.addWidget(dialog)
    monkeypatch.setattr(dialog.connections, "cli", lambda provider: LoginClient())
    threads = []
    label = dialog.findChild(QLabel, "aiStatusLabel")
    set_text = label.setText
    monkeypatch.setattr(label, "setText", lambda text: (threads.append(threading.current_thread()), set_text(text)))
    dialog.login_ai()
    qtbot.waitUntil(lambda: "연결됨" in label.text(), timeout=5000)
    assert threads and all(t is threading.main_thread() for t in threads)  # 화면 글자는 화면 스레드에서만 바꾼다


def test_cli_hides_console_window_on_windows(monkeypatch, tmp_path):
    import io
    calls = []

    class Done:
        returncode, stderr = 0, ""

        def __init__(self, stdout):
            self.stdout = stdout

    def fake_run(args, **kwargs):
        calls.append(kwargs)
        if "auth" in args:
            return Done('{"loggedIn": true}')
        if "exec" in args:
            return Done(json.dumps({"type": "item.completed", "item": {"type": "agent_message", "text": "답"}}))
        return Done(json.dumps({"type": "result", "subtype": "success", "result": "답"}))

    class Proc:
        def __init__(self, args, **kwargs):
            calls.append(kwargs)
            self.stdout, self.stdin = iter([]), io.StringIO()

        def poll(self):
            return 0

        def wait(self, timeout=None):
            return 0

    monkeypatch.setattr(cli.subprocess, "run", fake_run)
    monkeypatch.setattr(cli.subprocess, "Popen", Proc)
    monkeypatch.setattr(cli.sys, "platform", "win32")
    cli.ClaudeCli(["claude"]).status()
    cli.CodexCli(["codex"]).run("질문", model=None)
    cli.ClaudeCli(["claude"]).run("질문", model=None)
    cli.ClaudeCli(["claude"]).login(lambda url: None)
    cli._JsonLines(["codex", "app-server"], str(tmp_path)).close()
    assert len(calls) == 5 and all(c.get("creationflags") == 0x08000000 for c in calls)  # 검은 콘솔 창을 띄우지 않는다
    monkeypatch.setattr(cli.sys, "platform", "darwin")
    cli.ClaudeCli(["claude"]).status()
    assert "creationflags" not in calls[-1]


def test_windows_codex_app_found_via_install_location(monkeypatch, tmp_path):
    install = tmp_path / "OpenAI.Codex_26.1128.0_x64__2p2nqsd0c76g0"
    exe = install / "app" / "resources" / "codex.exe"
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"")
    asked = []

    class Done:
        returncode, stdout, stderr = 0, str(install) + "\r\n", ""

    monkeypatch.delenv("LECTURE_HELPER_CODEX", raising=False)
    monkeypatch.setattr(cli.subprocess, "run", lambda args, **kwargs: asked.append((args, kwargs)) or Done())
    monkeypatch.setattr(cli.sys, "platform", "win32")
    monkeypatch.setattr(cli.shutil, "which", lambda name: None)
    assert cli.find_command("codex") == [str(exe)]  # MSIX 앱 안의 CLI (WindowsApps 폴더는 목록을 볼 수 없다)
    args, kwargs = asked[0]
    assert args[0] == "powershell" and "(Get-AppxPackage -Name OpenAI.Codex).InstallLocation" in args[-1]
    assert kwargs.get("creationflags") == 0x08000000 and kwargs.get("timeout") and kwargs.get("errors") == "replace"
    exe.unlink()  # 앱이 없으면 예전 후보와 PATH로 찾는다
    monkeypatch.setattr(cli.shutil, "which", lambda name: "C:/tools/codex.exe")
    assert cli.find_command("codex") == ["C:/tools/codex.exe"]
    count = len(asked)
    cli.find_command("claude")
    assert len(asked) == count  # Claude는 PowerShell에 묻지 않는다


def mac_app(home, code):
    """Finder로 연 앱처럼 짧은 PATH와 새 홈 폴더로 실행한 결과."""
    done = subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, sys.argv[1])\n"
                           "from lecture_helper.ai import cli\n" + code, str(APP_ROOT)],
                          capture_output=True, text=True, encoding="utf-8", timeout=30,
                          env={"HOME": str(home), "SHELL": "/bin/zsh", "PATH": "/usr/bin:/bin:/usr/sbin:/sbin",
                               "PYTHONIOENCODING": "utf-8"})
    assert done.returncode == 0, done.stderr
    return done.stdout.strip()


def install(folder, name="claude", text="#!/bin/sh\necho '{\"loggedIn\": true}'\n"):
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / name
    path.write_text(text, encoding="utf-8")
    path.chmod(0o755)
    return path


mac_only = pytest.mark.skipif(sys.platform != "darwin", reason="Mac에서만 확인")
NVM = ".nvm/versions/node/v22.14.0/bin"


@mac_only
@pytest.mark.parametrize("folder", [
    ".local/bin", ".claude/local", ".npm-global/bin", ".volta/bin", ".bun/bin", "Library/pnpm", "Library/pnpm/bin",
    ".local/share/mise/shims", ".asdf/shims", NVM, ".local/share/fnm/node-versions/v22.14.0/installation/bin",
    "Library/Application Support/fnm/node-versions/v22.14.0/installation/bin"])
def test_mac_finds_claude_where_installers_put_it(tmp_path, folder):
    path = install(tmp_path / folder)
    assert mac_app(tmp_path, "print(cli.find_command('claude')[0])") == str(path)


@mac_only
def test_mac_prefers_newest_node_version(tmp_path):
    install(tmp_path / ".nvm/versions/node/v9.0.0/bin")
    path = install(tmp_path / NVM)
    assert mac_app(tmp_path, "print(cli.find_command('claude')[0])") == str(path)


@mac_only
@pytest.mark.parametrize("folder", [NVM, ".npm-global/bin"])
def test_mac_runs_claude_that_needs_node(tmp_path, folder):
    install(tmp_path / folder, text="#!/usr/bin/env node\n")  # npm으로 설치한 CLI는 node로 실행하는 파일이다
    install(tmp_path / NVM, name="node")
    assert mac_app(tmp_path, "print(cli.make_cli('claude').status().logged_in)") == "True"


system_claude = any(os.path.exists(f"{folder}/claude") for folder in ("/opt/homebrew/bin", "/usr/local/bin", "/opt/local/bin"))


@mac_only
@pytest.mark.skipif(system_claude, reason="컴퓨터에 설치된 Claude Code가 먼저 나온다")
def test_mac_asks_login_shell_last(tmp_path):
    path = install(tmp_path / "my tools")
    (tmp_path / ".zshrc").write_text('echo 안녕\nexport PATH="$HOME/my tools:$PATH"\n', encoding="utf-8")
    assert mac_app(tmp_path, "print(cli.find_command('claude')[0])") == str(path)


@mac_only
@pytest.mark.skipif(system_claude, reason="컴퓨터에 설치된 Claude Code가 먼저 나온다")
def test_mac_slow_login_shell_does_not_hang(tmp_path):
    (tmp_path / ".zshrc").write_text("sleep 60\n", encoding="utf-8")
    assert mac_app(tmp_path, "print(cli.find_command('claude'))") == "None"


def test_command_lookup_leaves_the_gui_thread(monkeypatch, qtbot):
    import threading
    threads, errors = [], []
    monkeypatch.setattr("lecture_helper.ai.cli.find_command", lambda provider: threads.append(threading.current_thread()))
    jobs = AIJobs(Connections(Settings()), threaded=True)
    jobs.submit("live", "프롬프트", on_error=errors.append)
    qtbot.waitUntil(lambda: bool(errors), timeout=5000)
    assert "설치되어 있지 않습니다" in errors[0] and threads[0] is not threading.main_thread()


@pytest.mark.real
def test_real_codex_status_models_run():
    codex = cli.make_cli("codex")
    status = codex.status()
    assert status.installed and status.logged_in
    models = codex.models()
    model = Connections.resolve_model("codex", models)
    assert model and "terra" in model
    assert "테스트" in codex.run('JSON만 출력해: {"topic": "테스트"}', model=model, effort="medium")


def test_late_result_for_deleted_receiver_is_dropped(monkeypatch, tmp_path, qtbot):
    from PySide6.QtCore import QObject, Signal

    class Receiver(QObject):
        got = Signal(str)

    use_fake_ai(monkeypatch, tmp_path, responses=["늦은 결과"])
    jobs = AIJobs(Connections(Settings()), threaded=False)
    receiver = Receiver()
    emit = receiver.got.emit
    import shiboken6
    shiboken6.delete(receiver)  # 결과가 오기 전에 받는 쪽이 사라졌다
    jobs.submit("live", "프롬프트", on_done=emit)  # 예외 없이 버린다


def test_cancel_all_on_close(monkeypatch, tmp_path, qtbot):
    use_fake_ai(monkeypatch, tmp_path, responses=["답"])
    jobs = AIJobs(Connections(Settings()), threaded=True)
    done = []
    jobs.submit("live", "프롬프트", on_done=done.append)
    jobs.cancel_all()
    qtbot.wait(1500)
    assert done == []


def test_cancelled_worker_does_not_emit(monkeypatch, tmp_path, qtbot):
    use_fake_ai(monkeypatch, tmp_path, responses=["답"])
    jobs = AIJobs(Connections(Settings()), threaded=True)
    emitted = []
    jobs._finished.connect(lambda *a: emitted.append(a))
    jobs.submit("live", "프롬프트", on_done=lambda t: None)
    jobs.cancel_all()
    qtbot.wait(1500)
    assert emitted == []  # 취소된 작업은 신호를 보내지 않는다(종료 중 충돌 방지)
