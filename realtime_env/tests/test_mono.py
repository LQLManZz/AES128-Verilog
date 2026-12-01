"""--mono: key, IV and AAD stay the same for every image, in the menu and on the command line."""

from host import menu, packet_file
from host.cli import main
from host.image_io import make_sample

KEY = "00" * 16
IV = "cafebabefacedbaddecaf888"


def answers(*replies):
    queue = list(replies)

    def ask(prompt):
        if not queue:
            raise EOFError
        return queue.pop(0)
    return ask


def rounds(*replies, mono=True):
    ran = []
    menu.run_menu(answers(*replies), lambda arguments: ran.append(arguments) or 0, False, lambda: "COM12", mono=mono)
    return ran


def test_the_menu_asks_key_iv_and_aad_once(capsys):
    ran = rounds("2", "2", "a.png", "", KEY, IV, "AA BB", "", "2", "2", "b.png", "", "", "0")
    secrets = ["--mono", "--key", KEY, "--iv", IV, "--aad", "aabb"]
    assert ran == [["image", "a.png", "--link", "uart12m", "--sim", "model", *secrets],
                   ["image", "b.png", "--link", "uart12m", "--sim", "model", *secrets]]
    out = capsys.readouterr().out
    assert " · mono ─" in out and "Cipherkey, IV, AAD giữ từ vòng đầu (mono)" in out


def test_every_mode_shares_the_key_iv_and_empty_aad_of_the_first_round():
    ran = rounds("3", "2", "00ff", "", KEY, IV, "", "", "1", "2", "", "", "", "", "", "2", "2", "a.png", "", "", "0")
    assert [arguments[0] for arguments in ran] == ["raw", "camera", "image"]
    assert all(arguments[-5:] == ["--mono", "--key", KEY, "--iv", IV] for arguments in ran)


def test_a_wrong_aad_is_asked_again(capsys):
    ran = rounds("3", "2", "00ff", "", KEY, IV, "xyz", "aa", "", "0")
    assert ran[0][-2:] == ["--aad", "aa"]
    assert "AAD phải là hex" in capsys.readouterr().out


def test_no_mono_asks_every_round_and_guards_the_iv():
    ran = rounds("3", "2", "00ff", "", KEY, IV, "", "", "3", "2", "00ff", "", KEY, "11" * 12, "aa", "", "0", mono=False)
    assert all("--mono" not in arguments for arguments in ran)
    assert ran[1][-2:] == ["--aad", "aa"]


def test_the_menu_runs_mono_unless_told_otherwise(monkeypatch, tmp_path, capsys):
    from host import cli
    seen = []
    monkeypatch.setattr(cli.menu, "run_menu", lambda ask, execute, advanced, mono, link: seen.append(mono) or 0)
    assert main([]) == 0 and main(["--no-mono"]) == 0 and main(["--advanced"]) == 0
    assert seen == [True, False, True]
    assert main(["--no-mono", "raw", "--data", "00", "--key", KEY, "--iv", IV]) == 2
    assert "--no-mono chỉ dùng cho menu" in capsys.readouterr().out


def test_every_image_starts_at_the_same_iv(tmp_path, capsys):
    folder = tmp_path / "in"
    folder.mkdir()
    for name in ("a.png", "b.png"):
        make_sample(folder / name, (32, 24))
    assert main(["--mono", "--advanced", "image", str(folder), "--sim", "model", "--output-dir", str(tmp_path / "out"),
                 "--key", KEY, "--iv", IV]) == 0
    first_ivs = [next(payload for cmd, payload in packet_file.read_stream(tmp_path / "out" / name / "tx.bin")
                      if cmd == 0x02) for name in ("a.png", "b.png")]
    assert first_ivs == [bytes.fromhex(IV)] * 2
    assert "--mono, key, IV và AAD cố định" in capsys.readouterr().out


def test_without_mono_the_second_image_moves_on(tmp_path):
    folder = tmp_path / "in"
    folder.mkdir()
    for name in ("a.png", "b.png"):
        make_sample(folder / name, (32, 24))
    assert main(["--advanced", "image", str(folder), "--sim", "model", "--output-dir", str(tmp_path / "out"),
                 "--key", KEY, "--iv", IV]) == 0
    second = next(payload for cmd, payload in packet_file.read_stream(tmp_path / "out" / "b.png" / "tx.bin") if cmd == 0x02)
    assert second != bytes.fromhex(IV)


def test_mono_needs_no_advanced_and_fits_raw_image_and_camera(capsys, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert main(["--mono", "raw", "--sim", "model", "--data", "00" * 16, "--key", KEY, "--iv", IV]) == 0
    assert "--mono, key, IV và AAD cố định" in capsys.readouterr().out
    assert main(["--mono", "--advanced", "selftest", "--sim", "model"]) == 2
    assert "--mono chỉ dùng cho raw, image và camera" in capsys.readouterr().out
