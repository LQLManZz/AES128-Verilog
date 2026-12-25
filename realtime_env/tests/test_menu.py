"""The menu builds the command lines you could type, so it is tested through what it builds."""

import pytest

from host import menu
from host.cli import main

KEY = "00" * 16
IV = "00" * 12
IV2 = "11" * 12


def answers(*replies):
    queue = list(replies)

    def ask(prompt):
        if not queue:
            raise EOFError
        return queue.pop(0)
    return ask


def one_round(*replies, advanced=False, port="COM12"):
    """Runs the menu on `replies` and returns the command lines it would have run."""
    ran = []
    menu.run_menu(answers(*replies), lambda arguments: ran.append(arguments) or 0, advanced, lambda: port)
    return ran


def test_header_names_the_link_and_the_kit_port(capsys):
    one_round("0")
    assert "AES-GCM · UART 12 Mbaud · COM12" in capsys.readouterr().out


def test_header_says_when_the_kit_is_missing(capsys):
    one_round("0", port=None)
    assert "chưa thấy kit" in capsys.readouterr().out


def test_plain_menu_offers_three_modes_and_exit(capsys):
    one_round("0")
    out = capsys.readouterr().out
    for item in ("1  Camera", "2  Ảnh", "3  Raw text", "4  Showcase", "0  Thoát"):
        assert item in out


def test_camera_keeps_the_defaults_on_enter():
    ran = one_round("1", "", "", "", "", "", KEY, IV, "", "")
    assert ran == [["camera", "--link", "uart12m", "-p", "COM12", "--key", KEY, "--iv", IV]]


def test_camera_options_and_the_sim():
    ran = one_round("1", "2", "1280x720", "50", "y", "15", KEY, IV, "aa" * 16, "")
    assert ran == [["camera", "--size", "1280x720", "--quality", "50", "--fpga-decrypt", "--fps", "15",
                    "--link", "uart12m", "--sim", "model", "--key", KEY, "--iv", IV, "--aad", "aa" * 16]]


def test_img_asks_path_and_size():
    ran = one_round("2", "2", "photo.png", "64x64", KEY, IV, "", "")
    assert ran == [["image", "photo.png", "--size", "64x64", "--link", "uart12m", "--sim", "model",
                    "--key", KEY, "--iv", IV]]


def test_raw_hex_with_a_tag_decrypts():
    ran = one_round("3", "2", "00 ff" * 8, "ab" * 16, KEY, IV, "", "")
    assert ran == [["raw", "--data", "00ff" * 8, "--op", "decrypt", "--tag", "ab" * 16, "--link", "uart12m",
                    "--sim", "model", "--key", KEY, "--iv", IV]]


def test_raw_that_is_not_hex_is_a_file():
    ran = one_round("3", "2", "notes.txt", KEY, IV, "", "")
    assert ran[0][:3] == ["raw", "--file", "notes.txt"]


def test_wrong_answers_are_asked_again(capsys):
    ran = one_round("9", "1", "3", "", "640x", "", "", "x", "", "", "", "ab", KEY, "00", IV, "zz", "", "")
    out = capsys.readouterr().out
    for complaint in ("Chọn một số", "Nhập số từ 1 đến 2", "WxH", "Nhập y hoặc n", "bắt buộc", "16 hoặc 32 byte",
                      "12 byte", "AAD phải là hex"):
        assert complaint in out
    assert ran == [["camera", "--link", "uart12m", "-p", "COM12", "--key", KEY, "--iv", IV]]


def test_the_port_is_asked_once_when_the_kit_is_missing():
    ran = one_round("3", "1", "00ff", "", "com7", KEY, IV, "", "", "3", "1", "00ff", "", KEY, IV2, "", "",
                    port=None)
    assert [arguments[arguments.index("-p") + 1] for arguments in ran] == ["COM7", "COM7"]


def test_the_sim_needs_no_port():
    assert "-p" not in one_round("3", "2", "00ff", "", KEY, IV, "", "", port=None)[0]


def test_the_menu_comes_back_after_each_run_and_refuses_a_reused_iv(capsys):
    ran = one_round("3", "2", "00ff", "", KEY, IV, "", "",
                    "3", "2", "00ff", "", KEY, "00" * 11 + "05", IV2, "", "", "0")
    assert len(ran) == 2 and ran[1][-1] == IV2
    assert "Đổi 8 byte đầu của IV" in capsys.readouterr().out


def test_advanced_unlocks_links_simulators_and_selftest(capsys):
    ran = one_round("3", "1", "3", "", "", "", "", "2", "clip.avi", "3", KEY, IV, "", "",
                    "5", "2", "1", "", advanced=True)
    assert "5  Self-test NIST" in capsys.readouterr().out
    assert ran[0] == ["camera", "--codec", "jpeg", "--source", "clip.avi", "--realtime", "--loop",
                      "--tamper-every", "3", "--link", "spi30", "--sim", "emu", "--key", KEY, "--iv", IV]
    assert ran[1] == ["selftest", "--aes", "128", "--link", "spi30", "--sim", "model"]


def test_advanced_offers_rtl_except_for_the_camera(capsys):
    ran = one_round("1", "2", "4", "", "", KEY, IV, "", "", advanced=True)
    assert ran[0][-6:-4] == ["--sim", "rtl"]


def test_no_arguments_opens_the_menu_and_runs_the_command(monkeypatch, tmp_path, capsys):
    replies = answers("3", "2", "00" * 16, "", KEY, IV, "", "", "0")  # --mono by default, AAD left empty
    monkeypatch.setattr("builtins.input", replies)
    monkeypatch.setattr(menu, "find_kit_port", lambda: None)
    monkeypatch.setattr(menu.run_menu, "__defaults__", (False, lambda: None, False))
    monkeypatch.chdir(tmp_path)
    assert main([]) == 0
    assert "0388dace 60b6a392" in capsys.readouterr().out


@pytest.mark.parametrize("arguments, locked", [
    (["camera", "--link", "fx2", "--key", KEY, "--iv", IV], "--link fx2"),
    (["camera", "--sim", "emu", "--key", KEY, "--iv", IV], "--sim emu"),
    (["camera", "--codec", "jpeg", "--key", KEY, "--iv", IV], "--codec"),
    (["camera", "--no-window", "--key", KEY, "--iv", IV], "--no-window"),
    (["raw", "--data", "00", "--output-dir", "x", "--key", KEY, "--iv", IV], "--output-dir"),
    (["selftest"], "Lệnh selftest"),
    (["sample"], "Lệnh sample"),
])
def test_the_command_line_is_locked_too(arguments, locked, capsys):
    assert main(arguments) == 2
    assert f"{locked} cần --advanced" in capsys.readouterr().out


def test_the_plain_command_line_runs_without_advanced(capsys, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert main(["raw", "--sim", "model", "--data", "00" * 16, "--key", KEY, "--iv", IV]) == 0
    assert "0388dace 60b6a392" in capsys.readouterr().out


def test_advanced_may_stand_after_the_command(capsys):
    assert main(["selftest", "--sim", "model", "--advanced"]) == 0
    assert "4/4 PASS" in capsys.readouterr().out


def test_showcase_asks_no_key():
    session = menu.Session(False)
    session.port = "COM12"
    answers = iter(["4", "1"])
    assert menu.ask_round(lambda prompt: next(answers), session) == (
        ["showcase", "--link", "uart12m", "-p", "COM12"], None)


def test_link_flag_opens_the_menu_on_that_link_without_asking(monkeypatch, capsys):
    opened = []
    monkeypatch.setattr(menu, "run_menu", lambda ask, execute, advanced, mono, link: opened.append(link) or 0)
    assert main(["--advanced", "--link", "spi30"]) == 0
    assert opened == ["spi30"]


def test_link_flag_skips_the_link_question():
    ran = []
    menu.run_menu(answers("4", "2", "0"), lambda arguments: ran.append(arguments) or 0, True, lambda: None,
                  link="spi30")
    assert ran == [["showcase", "--link", "spi30", "--sim", "model"]]


@pytest.mark.parametrize("arguments, complaint", [
    (["--link", "spi30"], "cần --advanced"),
    (["--advanced", "--link", "nope"], "phải là một trong"),
])
def test_link_flag_is_refused_without_advanced_or_when_unknown(arguments, complaint, capsys):
    assert main(arguments) == 2
    assert complaint in capsys.readouterr().out


def test_raw_testcase_file_loads_encrypt_decrypt_and_no_aad_in_one_mono_session(tmp_path, capsys):
    aad = "feedfacedeadbeeffeedfacedeadbeef"
    enc = tmp_path / "enc.txt"
    dec_ok = tmp_path / "dec_ok.txt"
    dec_fail = tmp_path / "dec_fail.txt"
    enc.write_text(f"op = encrypt\ndata = {'11' * 16}\nkey = {KEY}\niv = {IV}\naad = {aad}\n", encoding="utf-8")
    dec_ok.write_text(f"op = decrypt\ndata = {'22' * 16}\ntag = {'aa' * 16}\nkey = {KEY}\niv = {IV}\naad = {aad}\n",
                      encoding="utf-8")
    dec_fail.write_text(f"op = decrypt\ndata = {'22' * 16}\ntag = {'aa' * 16}\nkey = {KEY}\niv = {IV}\naad =\n",
                        encoding="utf-8")

    ran = []
    menu.run_menu(
        answers("3", "1", f'"{enc}"', "", "3", "2", str(dec_ok), "", "3", "2", str(dec_fail), "", "0"),
        lambda arguments: ran.append(arguments) or 0,
        False,
        lambda: "COM12",
        mono=True,
    )
    assert ran == [
        ["raw", "--data", "11" * 16, "--key", KEY, "--iv", IV, "--aad", aad, "--link", "uart12m", "-p", "COM12"],
        ["raw", "--data", "22" * 16, "--op", "decrypt", "--tag", "aa" * 16, "--key", KEY, "--iv", IV,
         "--aad", aad, "--link", "uart12m", "--sim", "model"],
        ["raw", "--data", "22" * 16, "--op", "decrypt", "--tag", "aa" * 16, "--key", KEY, "--iv", IV,
         "--link", "uart12m", "--sim", "model"],
    ]
    assert "Nạp test case từ enc.txt" in capsys.readouterr().out


def test_raw_invalid_testcase_file_reprompts_and_normal_file_uses_file_flag(tmp_path, capsys):
    bad = tmp_path / "bad.txt"
    bad.write_text(f"op = decrypt\ndata = {'11' * 16}\nkey = {KEY}\niv = {IV}\n", encoding="utf-8")
    normal = tmp_path / "payload.txt"
    normal.write_text("hello world", encoding="utf-8")

    ran = one_round("3", "2", str(bad), str(normal), KEY, IV, "", "")
    assert "giải mã cần có tag" in capsys.readouterr().out
    assert ran == [["raw", "--file", str(normal), "--link", "uart12m", "--sim", "model", "--key", KEY, "--iv", IV]]


def test_demo_testcase_files_resolve_from_app_root_and_run_on_sim(monkeypatch, tmp_path, capsys):
    replies = answers(
        "3", "2", "demo/aes128/aes128_enc_aad_pass.txt", "",
        "3", "2", "demo/aes128/aes128_dec_aad_pass.txt", "",
        "3", "2", "demo/aes128/aes128_dec_aad_fail.txt", "",
        "0",
    )
    monkeypatch.setenv("REALTIME_ENV_LOG_DIR", str(tmp_path))
    monkeypatch.setattr("builtins.input", replies)
    monkeypatch.setattr(menu, "find_kit_port", lambda: None)
    monkeypatch.setattr(menu.run_menu, "__defaults__", (False, lambda: None, False))
    monkeypatch.chdir(tmp_path)

    assert main([]) == 1
    out = capsys.readouterr().out
    assert "42831ec2 21777424" in out
    assert "VERIFY     PASS" in out
    assert "VERIFY     FAIL" in out
    assert "(IP không xuất dữ liệu)" in out


def test_soc_takes_key_and_iv_from_the_kit_trng(capsys):
    ran = []
    menu.run_menu(answers("3", "1", "notes.txt", "", ""), lambda arguments: ran.append(arguments) or 0, True,
                  lambda: None, link="soc")
    assert ran == [["raw", "--file", "notes.txt", "--link", "soc"]]
    assert "TRNG" in capsys.readouterr().out


def test_soc_mono_keeps_the_trng_key_and_leaves_the_iv_to_each_run(monkeypatch):
    from host import soc_link
    reads = []
    monkeypatch.setattr(soc_link, "trng", lambda host, count: reads.append(count) or bytes(range(count)))
    ran = []
    menu.run_menu(answers("3", "1", "notes.txt", "", "", "3", "1", "notes.txt", ""),
                  lambda arguments: ran.append(arguments) or 0, True, lambda: None, mono=True, link="soc")
    assert reads == [16]  # one key for the session; main.py reads every IV
    assert len(ran) == 2 and ran[0] == ran[1]
    assert ran[0][ran[0].index("--trng-key") + 1] == bytes(range(16)).hex()
    assert "--iv" not in ran[0] and "--mono" not in ran[0]


def test_soc_menu_raw_testcase_uses_file_key_iv_aad_instead_of_trng(tmp_path, monkeypatch):
    from host import soc_link
    called = []
    monkeypatch.setattr(soc_link, "trng", lambda host, count: called.append(count) or bytes(count))
    case = tmp_path / "case.txt"
    case.write_text(
        "op = decrypt\n"
        "data = 42831ec2217774244b7221b784d0d49c\n"
        "tag = 803a17709e281bcbd7e920f13cf41505\n"
        "key = feffe9928665731c6d6a8f9467308308\n"
        "iv = cafebabefacedbaddecaf888\n"
        "aad = feedfacedeadbeeffeedfacedeadbeef\n",
        encoding="utf-8",
    )
    ran = []
    menu.run_menu(answers("3", "1", str(case), ""), lambda arguments: ran.append(arguments) or 0, True,
                  lambda: None, mono=True, link="soc")
    assert called == []
    assert ran == [[
        "raw", "--data", "42831ec2217774244b7221b784d0d49c", "--op", "decrypt",
        "--tag", "803a17709e281bcbd7e920f13cf41505",
        "--key", "feffe9928665731c6d6a8f9467308308", "--iv", "cafebabefacedbaddecaf888",
        "--aad", "feedfacedeadbeeffeedfacedeadbeef", "--link", "soc",
    ]]
