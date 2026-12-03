import pathlib
import pytest
from fearless_ledger.cli import main, validate_inputs

ROOT = pathlib.Path(__file__).resolve().parents[1]
DEMO_JSON = ROOT / "examples/demo_team.json"


def test_missing_file(monkeypatch, capsys, tmp_path):
    missing_file = tmp_path / "nonexistent.json"
    monkeypatch.setattr("sys.argv", ["cli", str(missing_file)])
    with pytest.raises(SystemExit) as exc_info:
        main()
    assert exc_info.value.code != 0
    captured = capsys.readouterr()
    assert "not found" in captured.err


def test_invalid_json(monkeypatch, capsys, tmp_path):
    bad_file = tmp_path / "bad.json"
    bad_file.write_text("invalid json { content")
    monkeypatch.setattr("sys.argv", ["cli", str(bad_file)])
    with pytest.raises(SystemExit) as exc_info:
        main()
    assert exc_info.value.code != 0
    captured = capsys.readouterr()
    assert "not valid JSON" in captured.err


def test_missing_or_empty_pools_key(monkeypatch, capsys, tmp_path):
    no_pools_file = tmp_path / "no_pools.json"
    no_pools_file.write_text('{"threats": {}}')
    monkeypatch.setattr("sys.argv", ["cli", str(no_pools_file)])
    with pytest.raises(SystemExit) as exc_info:
        main()
    assert exc_info.value.code != 0
    captured = capsys.readouterr()
    assert "missing or empty 'pools' key" in captured.err

    empty_pools_file = tmp_path / "empty_pools.json"
    empty_pools_file.write_text('{"pools": {}}')
    monkeypatch.setattr("sys.argv", ["cli", str(empty_pools_file)])
    with pytest.raises(SystemExit) as exc_info:
        main()
    assert exc_info.value.code != 0
    captured = capsys.readouterr()
    assert "missing or empty 'pools' key" in captured.err


def test_burned_unknown_champion(monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", ["cli", str(DEMO_JSON), "--burned", "Aatroxx"])
    with pytest.raises(SystemExit) as exc_info:
        main()
    assert exc_info.value.code != 0
    captured = capsys.readouterr()
    assert "Aatroxx" in captured.err
    assert "Aatrox" in captured.err


def test_burned_multiple_unknown_champions(monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", ["cli", str(DEMO_JSON), "--burned", "Aatroxx, Vii"])
    with pytest.raises(SystemExit) as exc_info:
        main()
    assert exc_info.value.code != 0
    captured = capsys.readouterr()
    assert "Aatroxx" in captured.err and "Aatrox" in captured.err
    assert "Vii" in captured.err and "Vi" in captured.err


@pytest.mark.parametrize("bad_best_of", [0, 2, 4, 7])
def test_invalid_best_of(monkeypatch, capsys, bad_best_of):
    monkeypatch.setattr("sys.argv", ["cli", str(DEMO_JSON), "--best-of", str(bad_best_of)])
    with pytest.raises(SystemExit) as exc_info:
        main()
    assert exc_info.value.code != 0
    captured = capsys.readouterr()
    assert "--best-of" in captured.err


@pytest.mark.parametrize("bad_p_win", [0.0, 1.0, -0.2, 1.5])
def test_invalid_p_win(monkeypatch, capsys, bad_p_win):
    monkeypatch.setattr("sys.argv", ["cli", str(DEMO_JSON), "--p-win", str(bad_p_win)])
    with pytest.raises(SystemExit) as exc_info:
        main()
    assert exc_info.value.code != 0
    captured = capsys.readouterr()
    assert "--p-win" in captured.err


@pytest.mark.parametrize("best_of,bad_next_game", [
    (5, 0),
    (5, 6),
    (3, 4),
    (1, 2),
])
def test_invalid_next_game(monkeypatch, capsys, best_of, bad_next_game):
    monkeypatch.setattr("sys.argv", [
        "cli", str(DEMO_JSON),
        "--best-of", str(best_of),
        "--next-game", str(bad_next_game),
    ])
    with pytest.raises(SystemExit) as exc_info:
        main()
    assert exc_info.value.code != 0
    captured = capsys.readouterr()
    assert "--next-game" in captured.err


def test_valid_input_default(monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", ["cli", str(DEMO_JSON)])
    main()
    captured = capsys.readouterr()
    assert "Expected series value:" in captured.out
    assert captured.err == ""


def test_valid_input_with_custom_flags(monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", [
        "cli", str(DEMO_JSON),
        "--best-of", "3",
        "--p-win", "0.6",
        "--next-game", "2",
        "--burned", "Aatrox, Vi",
    ])
    main()
    captured = capsys.readouterr()
    assert "Expected series value:" in captured.out
    assert captured.err == ""
