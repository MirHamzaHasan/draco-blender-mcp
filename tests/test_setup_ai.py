"""setup-ai: optional AI engines (Pixal3D, SkinTokens) are only downloaded after a yes."""

from pathlib import Path

from draco_blender_mcp import cli


def _fake_installers(home):
    """Stand-ins for AssetFurnace's installer and bootstrap scripts: they create what each would."""
    calls = []

    def run(cmd, cwd=None, env=None, check=False):
        calls.append((cmd, env))
        text = " ".join(map(str, cmd))
        if "install.ps1" in text or "install.sh" in text:
            py = cli._venv_python(home)
            py.parent.mkdir(parents=True)
            py.write_text("")
            (home / "scripts").mkdir()
            (home / "scripts" / "pixal3d_generate.py").write_text("")
        elif "bootstrap_pixal3d.py" in text:
            pix = home / "vendor" / "pixal3d-cpp"
            (pix / "build").mkdir(parents=True)
            (pix / "build" / "trellis-cli.exe").write_text("")
            (pix / "models" / "pixal3d-sv").mkdir(parents=True)
        elif "bootstrap_autorig.py" in text:
            skin = home / "vendor" / "SkinTokens"
            py = cli._venv_python(skin)
            py.parent.mkdir(parents=True)
            py.write_text("")
            (skin / "demo.py").write_text("")
    return run, calls


def test_nothing_is_downloaded_without_a_yes(tmp_path, monkeypatch):
    monkeypatch.delenv("SKINTOKENS_HOME", raising=False)
    run, calls = _fake_installers(tmp_path)
    said = []
    assert cli.setup_ai(home=tmp_path, run=run, say=said.append, interactive=False) is False
    assert calls == [] and "Nothing downloaded: nobody here to answer" in said[-1]
    assert any("about 14.4 GB" in s for s in said), said  # app + Pixal3D + SkinTokens, named before asking
    said.clear()
    assert cli.setup_ai(home=tmp_path, run=run, say=said.append, interactive=True, ask=lambda q: "n") is False
    assert calls == [] and said[-1] == "Nothing downloaded."

    def no_answer(q):
        raise EOFError
    assert cli.setup_ai(home=tmp_path, run=run, say=said.append, interactive=True, ask=no_answer) is False
    assert calls == []


def test_a_yes_installs_assetfurnace_then_the_engines(tmp_path, monkeypatch):
    monkeypatch.delenv("SKINTOKENS_HOME", raising=False)
    run, calls = _fake_installers(tmp_path)
    said = []
    assert cli.setup_ai(home=tmp_path, run=run, say=said.append, interactive=True, ask=lambda q: "y") is True
    texts = [" ".join(map(str, c)) for c, _ in calls]
    assert "install." in texts[0] and "bootstrap_pixal3d.py --yes" in texts[1] and "bootstrap_autorig.py --yes" in texts[2]
    assert all(env["DO_NOT_TRACK"] == "1" and env["I3D_YES"] == "1" and env["I3D_DIR"] == str(tmp_path) for _, env in calls)
    assert said[-1] == "Done: everything is set up."
    calls.clear()
    assert cli.setup_ai(home=tmp_path, run=run, say=said.append, yes=True) is True and calls == []  # already there


def test_only_one_engine(tmp_path, monkeypatch):
    monkeypatch.delenv("SKINTOKENS_HOME", raising=False)
    run, calls = _fake_installers(tmp_path)
    assert cli.setup_ai(only="autorig", home=tmp_path, run=run, say=lambda s: None, yes=True) is True
    texts = [" ".join(map(str, c)) for c, _ in calls]
    assert len(texts) == 2 and "bootstrap_autorig.py" in texts[1] and not any("pixal3d" in t for t in texts)
    assert cli.ai_status(tmp_path) == {"app": True, "pixal3d": False, "autorig": True}
