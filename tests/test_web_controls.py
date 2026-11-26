"""Exercise the local mapping-file handler without a browser or private files."""
import json
from pathlib import Path
import shutil
import subprocess

import pytest

NODE = shutil.which('node')


@pytest.mark.skipif(NODE is None, reason='Node.js is optional for frontend control tests')
@pytest.mark.parametrize('text,size,success', [
    ('{"projects":{"p":"Example Garden"},"source_projects":{}}', 60, True),
    ('{', 1, False),
    ('[]', 2, False),
    ('{}', 17000, False),
])
def test_mapping_file_control(text, size, success):
    source = Path(__file__).parents[1] / 'src/ctxsplice/web/app.js'
    script = r'''
import fs from 'node:fs';
import vm from 'node:vm';
import assert from 'node:assert/strict';
const elements = new Map();
function element(id) {
  if (!elements.has(id)) elements.set(id, {
    listeners: {}, value: '', textContent: '', hidden: true,
    addEventListener(event, fn) {this.listeners[event] = fn;},
    setAttribute() {}, removeAttribute() {},
    classList: {add(){}, remove(){}, toggle(){}}
  });
  return elements.get(id);
}
const context = {document: {
  getElementById: element,
  querySelector() {return {content:'synthetic-token'};}
}};
vm.runInNewContext(fs.readFileSync(process.argv[2], 'utf8'), context);
const payload = JSON.parse(process.argv[3]);
await element('mapping-file').listeners.change({target:{
  files:[{size:payload.size, text:async()=>payload.text}],value:'synthetic.json'
}});
if (payload.success) {
  assert.match(element('mapping-input').value, /Example Garden/);
  assert.match(element('map-status').textContent, /Project map loaded/);
  assert.equal(element('error-box').hidden, true);
} else {
  assert.equal(element('error-box').hidden, false);
  assert.ok(element('error-box').textContent.length > 0);
  assert.equal(element('mapping-input').value, '');
}
'''
    result = subprocess.run([NODE, '--input-type=module', '-', str(source),
                             json.dumps({'text':text, 'size':size, 'success':success})],
                            input=script, text=True, capture_output=True, timeout=10)
    assert result.returncode == 0, result.stderr
