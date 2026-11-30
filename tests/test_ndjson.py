"""Unicode record framing and explicit streaming budgets; no private data."""
from io import BytesIO
import json
import pytest
from ctxsplice.connectors.ndjson import iter_records
from ctxsplice.connectors.openwebui import ConnectorError


def test_unicode_boundaries_and_eof():
    values=[{'content':'A\u2028B\u2029C\u0085D\r\nE 🌿'}, {'id':'second'}]
    raw=b'\n'+b'\r\n'.join(json.dumps(v,ensure_ascii=False).encode() for v in values)
    for chunk in [1,2,3,7,64]:
        stats={}
        assert list(iter_records(BytesIO(raw),stats,chunk_bytes=chunk))==values
        assert stats=={'bytes':len(raw),'records':2}


@pytest.mark.parametrize('raw,limits',[
    (b'{"id":"long"}\n',{'max_bytes':4}),
    (b'{"id":"long"}\n',{'max_record_bytes':4}),
    (b'{"id":"long"}',{'max_record_bytes':4}),
    (b'{}\n{}\n',{'max_records':1}),
    (b'{"bad":',{}),(b'[]\n',{}),(b'{"x":"\xff"}\n',{}),
])
def test_malformed_or_bounded_exports_never_pass(raw,limits):
    with pytest.raises(ConnectorError):list(iter_records(BytesIO(raw),{},chunk_bytes=2,**limits))


@pytest.mark.parametrize('raw', [
    '{"id":"utf16"}'.encode('utf-16'),
    b'{"id":"first","id":"second"}\n',
    b'{"value":NaN}\n', b'{"value":1e9999}\n',
])
def test_export_rejects_ambiguous_or_non_utf8_json(raw):
    with pytest.raises(ConnectorError):
        list(iter_records(BytesIO(raw), {}, chunk_bytes=3))
