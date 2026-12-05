"""monash connect：接进 Codex、Cursor、VS Code、Windsurf、Gemini CLI。只动 monash 这一项。"""
import json

import pytest

from monash_study_kit import cli, clients

CMD = ["/opt/bin/monash", "mcp"]


@pytest.mark.parametrize("fmt,key", [("json", "mcpServers"), ("vscode", "servers")])
def test_json_keeps_other_content_and_backs_up(tmp_path, fmt, key):
    cfg = tmp_path / "mcp.json"
    cfg.write_text(json.dumps({key: {"other": {"command": "x"}}, "theme": "dark"}), encoding="utf-8")
    backup = clients.write_json(cfg, fmt, CMD)
    data = json.loads(cfg.read_text(encoding="utf-8"))
    want = {"command": "/opt/bin/monash", "args": ["mcp"]}
    if fmt == "vscode":
        want = {"type": "stdio", **want}
    assert data[key]["monash"] == want
    assert data[key]["other"] == {"command": "x"} and data["theme"] == "dark"
    assert "monash" not in json.loads(backup.read_text(encoding="utf-8"))[key]
    assert clients.remove_json(cfg, fmt)
    assert json.loads(cfg.read_text(encoding="utf-8"))[key] == {"other": {"command": "x"}}
    assert not clients.remove_json(cfg, fmt)


def test_json_with_comments_is_left_alone(tmp_path):
    cfg = tmp_path / "mcp.json"
    original = '{\n  // my servers\n  "servers": {}\n}\n'
    cfg.write_text(original, encoding="utf-8")
    with pytest.raises(ValueError):
        clients.write_json(cfg, "vscode", CMD)
    assert cfg.read_text(encoding="utf-8") == original
    assert not clients.remove_json(cfg, "vscode")


def test_json_created_with_folders(tmp_path):
    cfg = tmp_path / ".cursor" / "mcp.json"
    assert clients.write_json(cfg, "json", CMD) is None
    assert json.loads(cfg.read_text(encoding="utf-8"))["mcpServers"]["monash"]["args"] == ["mcp"]


def test_toml_replaces_only_our_table(tmp_path):
    cfg = tmp_path / "config.toml"
    cfg.write_text(
        'model = "o3"\n\n[mcp_servers.monash]\ncommand = "old"\nargs = []\n\n'
        '[mcp_servers.monash.env]\nX = "1"\n\n[mcp_servers.other]\ncommand = "y"\n',
        encoding="utf-8")
    clients.write_toml(cfg, [r"C:\Users\me\monash.exe", "mcp"])
    text = cfg.read_text(encoding="utf-8")
    assert 'model = "o3"' in text and '[mcp_servers.other]\ncommand = "y"' in text
    assert '"old"' not in text and "[mcp_servers.monash.env]" not in text
    assert text.count("[mcp_servers.monash]") == 1
    assert 'command = "C:\\\\Users\\\\me\\\\monash.exe"\nargs = ["mcp"]' in text
    assert clients.remove_toml(cfg)
    assert "monash" not in cfg.read_text(encoding="utf-8")
    assert "[mcp_servers.other]" in cfg.read_text(encoding="utf-8")


def test_toml_new_file(tmp_path):
    cfg = tmp_path / ".codex" / "config.toml"
    assert clients.write_toml(cfg, CMD) is None
    assert cfg.read_text(encoding="utf-8") == '[mcp_servers.monash]\ncommand = "/opt/bin/monash"\nargs = ["mcp"]\n'


def test_connect_falls_back_to_file_and_prints_snippet_on_bad_json(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(clients, "server_command", lambda: CMD)
    monkeypatch.setattr(clients.shutil, "which", lambda name: None)
    monkeypatch.setitem(clients.CLIENTS, "cursor",
                        clients.Client("cursor", "Cursor", lambda: tmp_path / "mcp.json", "json", "重启"))
    assert clients.connect("cursor", log=lambda *a: None)
    assert clients.is_connected("cursor")
    (tmp_path / "mcp.json").write_text("{not json", encoding="utf-8")
    out = []
    assert not clients.connect("cursor", log=out.append)
    assert '"mcpServers"' in out[-1] and "/opt/bin/monash" in out[-1]


def test_cli_print_does_not_write(tmp_path, monkeypatch, capsys):
    path = tmp_path / "settings.json"
    monkeypatch.setitem(clients.CLIENTS, "gemini",
                        clients.Client("gemini", "Gemini CLI", lambda: path, "json", ""))
    assert cli.main(["connect", "gemini", "--print"]) == 0
    assert '"mcpServers"' in capsys.readouterr().out and not path.exists()
    with pytest.raises(SystemExit) as e:
        cli.main(["connect", "nope"])
    assert e.value.code == cli.EXIT_USAGE


# ---------------------------------------------------------------- Hermes（YAML）

HERMES_CMD = ["/opt/monash/bin/monash", "mcp"]


def test_yaml_new_file(tmp_path):
    p = tmp_path / ".hermes" / "config.yaml"
    clients.write_yaml(p, HERMES_CMD)
    text = p.read_text()
    assert text == 'mcp_servers:\n  monash:\n    command: "/opt/monash/bin/monash"\n    args: ["mcp"]\n'
    yaml = pytest.importorskip("yaml")
    assert yaml.safe_load(text)["mcp_servers"]["monash"] == {"command": HERMES_CMD[0], "args": ["mcp"]}


def test_yaml_appends_section_and_keeps_rest(tmp_path):
    p = tmp_path / "config.yaml"
    p.write_text("model:\n  default: gemini-3.7-flash\n  provider: gemini\n")
    backup = clients.write_yaml(p, HERMES_CMD)
    text = p.read_text()
    assert text.startswith("model:\n  default: gemini-3.7-flash\n  provider: gemini\n\nmcp_servers:\n")
    assert backup and backup.read_text().startswith("model:")


def test_yaml_replaces_only_our_server(tmp_path):
    p = tmp_path / "config.yaml"
    p.write_text(
        "model:\n  provider: gemini\n"
        "mcp_servers:\n"
        "    filesystem:\n"
        "        command: \"npx\"\n"
        "        args: [\"-y\", \"fs\"]\n"
        "    monash:\n"
        "        command: \"/old/monash\"\n"
        "        args: [\"mcp\"]\n"
        "        env:\n"
        "            A: \"1\"\n"
        "    github:\n"
        "        url: \"https://example.com/mcp\"\n"
        "terminal:\n  backend: local\n"
    )
    clients.write_yaml(p, HERMES_CMD)
    text = p.read_text()
    assert "/old/monash" not in text and text.count("monash:") == 1
    assert '    monash:\n      command: "/opt/monash/bin/monash"' in text
    for kept in ("filesystem:", "github:", "https://example.com/mcp", "terminal:\n  backend: local"):
        assert kept in text
    yaml = pytest.importorskip("yaml")
    cfg = yaml.safe_load(text)
    assert set(cfg["mcp_servers"]) == {"filesystem", "monash", "github"}
    assert cfg["mcp_servers"]["monash"]["command"] == HERMES_CMD[0]
    assert cfg["terminal"] == {"backend": "local"}


def test_yaml_empty_flow_mapping(tmp_path):
    p = tmp_path / "config.yaml"
    p.write_text("mcp_servers: {}\nother: 1\n")
    clients.write_yaml(p, HERMES_CMD)
    yaml = pytest.importorskip("yaml")
    cfg = yaml.safe_load(p.read_text())
    assert cfg["other"] == 1 and list(cfg["mcp_servers"]) == ["monash"]


def test_yaml_remove_and_detect(tmp_path, monkeypatch):
    monkeypatch.setenv("HERMES_HOME", str(tmp_path))
    p = tmp_path / "config.yaml"
    p.write_text("mcp_servers:\n  keep:\n    command: \"x\"\n")
    assert not clients.is_connected("hermes")
    clients.write_yaml(p, HERMES_CMD)
    assert clients.is_connected("hermes")
    assert clients.disconnect("hermes")
    assert not clients.is_connected("hermes")
    assert "keep:" in p.read_text() and "monash" not in p.read_text()
    clients.write_yaml(p, HERMES_CMD)
    p.write_text(p.read_text().replace('  keep:\n    command: "x"\n', ""))
    assert clients.disconnect("hermes")
    assert p.read_text().startswith("mcp_servers: {}\n")


def test_yaml_inline_or_tabs_left_alone(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("HERMES_HOME", str(tmp_path))
    monkeypatch.setattr(clients, "server_command", lambda: HERMES_CMD)
    p = tmp_path / "config.yaml"
    original = "mcp_servers: {fs: {command: npx}}\n"
    p.write_text(original)
    assert clients.connect("hermes") is False
    assert p.read_text() == original
    assert "mcp_servers:" in capsys.readouterr().out
    p.write_text("mcp_servers:\n\tfs:\n\t\tcommand: npx\n")
    with pytest.raises(ValueError):
        clients.write_yaml(p, HERMES_CMD)


def test_yaml_windows_path_round_trips(tmp_path):
    p = tmp_path / "config.yaml"
    cmd = [r"C:\Users\me\AppData\Roaming\uv\tools\monash\Scripts\monash.exe", "mcp"]
    clients.write_yaml(p, cmd)
    yaml = pytest.importorskip("yaml")
    assert yaml.safe_load(p.read_text())["mcp_servers"]["monash"]["command"] == cmd[0]


def test_json_with_bom_and_null_servers(tmp_path):
    p = tmp_path / "mcp.json"
    p.write_bytes(b"\xef\xbb\xbf" + b'{"mcpServers": null, "theme": "dark"}')
    clients.write_json(p, "json", ["monash", "mcp"])
    data = json.loads(p.read_text(encoding="utf-8"))
    assert data["theme"] == "dark" and data["mcpServers"]["monash"]["args"] == ["mcp"]


def test_yaml_similar_top_key_is_not_mcp_servers(tmp_path):
    p = tmp_path / "config.yaml"
    p.write_text("mcp_servers_disabled: true\nmodel: x\n", encoding="utf-8")
    clients.write_yaml(p, ["monash", "mcp"])
    text = p.read_text(encoding="utf-8")
    assert text.startswith("mcp_servers_disabled: true\nmodel: x\n")
    assert "\nmcp_servers:\n  monash:\n" in text
