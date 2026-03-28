from decision_twin.app.utils.serialization import extract_json_object


def test_extract_json_object_accepts_raw_json() -> None:
    raw = '{"role":{"title":"VP","base_role_summary":"xxxxxxxxxxxxxxxxxxxx"}}'
    assert extract_json_object(raw) == raw


def test_extract_json_object_accepts_fenced_json() -> None:
    fenced = """```json
{"hello":"world"}
```"""
    assert extract_json_object(fenced) == '{"hello":"world"}'
