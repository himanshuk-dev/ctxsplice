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


@pytest.mark.skipif(NODE is None, reason='Node.js is optional for frontend control tests')
def test_selection_controls_keep_filters_separate_from_download():
    source = Path(__file__).parents[1] / 'src/ctxsplice/web/app.js'
    script = r'''
import fs from 'node:fs';
import vm from 'node:vm';
import assert from 'node:assert/strict';
const elements = new Map();
function node() { return {listeners:{}, children:[], get lastChild(){return this.children.at(-1);}, value:'', textContent:'',
  addEventListener(event,fn){this.listeners[event]=fn;}, setAttribute(){}, removeAttribute(){},
  append(...children){this.children.push(...children);}, replaceChildren(){this.children=[];},
  focus(){}, scrollIntoView(){}, classList:{toggle(){},add(){},remove(){}}
}; }
function element(id) {if(!elements.has(id)) elements.set(id,node()); return elements.get(id);}
const context = {document:{getElementById:element,querySelector(){return {content:'test'};},createElement:node},
  window:{matchMedia(){return {matches:true};}}};
vm.createContext(context);
vm.runInContext(fs.readFileSync(process.argv[2],'utf8'),context);
element('project-filter').value='all';
context.renderPreview({report:{output_conversations:3,redactions:0,duplicates:0,excluded:0,warnings:[],unmapped:0},
  source_projects:[{id:'source-a',label:'Source project 01',name:'Garden',count:1},{id:'source-b',label:'Source project 02',name:'Workshop',count:1}],
  projects:[{id:'a',name:'Garden'},{id:'b',name:'Workshop'}],files:5,
  conversations:[{id:'1',title:'Planting',source_project:'source-a',project:'a',messages:1,branches:1},
                 {id:'2',title:'Repair',source_project:'source-b',project:'b',messages:1,branches:1},
                 {id:'3',title:'Loose chat',source_project:null,project:null,messages:1,branches:1}]});
assert.match(element('selection-summary').textContent,/3 selected/);
element('select-project-linked').listeners.click();
assert.match(element('selection-summary').textContent,/2 selected.*2 project-linked.*0 without/);
// Changing a view filter must never silently replace the export selection.
element('conversation-search').value='Planting';
element('conversation-search').listeners.input();
assert.match(element('result-count').textContent,/1 matching/);
assert.match(element('selection-summary').textContent,/2 selected/);
element('clear-filtered').listeners.click();
assert.match(element('selection-summary').textContent,/1 selected/);
element('select-filtered').listeners.click();
assert.match(element('selection-summary').textContent,/2 selected/);
// Individual checkbox removal changes the selection, not other pages.
const row=element('conversation-list').children[0];
const checkbox=row.children[0].children[0];
checkbox.checked=false; checkbox.listeners.change();
assert.match(element('selection-summary').textContent,/1 selected/);
element('clear-all').listeners.click();
assert.match(element('selection-summary').textContent,/0 selected/);
assert.equal(element('download-button').disabled,true);
'''
    result = subprocess.run([NODE, '--input-type=module', '-', str(source)], input=script,
                            text=True,capture_output=True,timeout=10)
    assert result.returncode == 0, result.stderr


@pytest.mark.skipif(NODE is None, reason='Node.js is optional for frontend control tests')
def test_connected_ui_is_opt_in_and_requires_review_without_reading_credential():
    source = Path(__file__).parents[1] / 'src/ctxsplice/web/app.js'
    script = r'''
import fs from 'node:fs';
import vm from 'node:vm';
import assert from 'node:assert/strict';
const elements=new Map(), calls=[], timers=[];
function node() {return {listeners:{},children:[],value:'',checked:false,hidden:true,disabled:false,textContent:'',
  addEventListener(e,f){this.listeners[e]=f;},setAttribute(){},removeAttribute(){},append(...v){this.children.push(...v);},
  replaceChildren(){this.children=[];},focus(){},scrollIntoView(){},classList:{toggle(){},add(){},remove(){}}};}
function element(id){if(!elements.has(id))elements.set(id,node());return elements.get(id);}
Object.defineProperty(element('destination-credential'),'value',{get(){throw Error('JS read a destination credential');},set(){}});
let currentStatus={connected:true,version:'0.13.4',identity:'synthetic-identity'};
const counts={projects:0,conversations:1,create_folders:0,reuse_folders:0,imports:1,already_migrated:0,conflicts:0,unassigned:1,unsupported:0,reimports:0};
const context={document:{getElementById:element,querySelector(){return {content:'test'};},createElement:node},window:{matchMedia(){return {matches:true};},scrollTo(){}},
  setTimeout(fn){timers.push(fn);},fetch:async(url)=>{calls.push(url);return {ok:true,json:async()=>url.endsWith('status')?
    currentStatus:{plan:{plan_id:'reviewed',ready:true,counts,folders:[],conversations:[]},available_folders:[]}};}};
vm.createContext(context);vm.runInContext(fs.readFileSync(process.argv[2],'utf8'),context);
assert.equal(calls.length,0,'Loading the studio must not connect automatically');
element('destination-form').listeners.submit();
assert.equal(calls.length,0,'Credential submission must be native rather than read into a fetch body');
await timers.shift()();
await context.refreshConnection();
element('project-filter').value='all';
context.renderPreview({report:{output_conversations:1,redactions:0,duplicates:0,excluded:0,warnings:[],unmapped:1},
  source_projects:[],projects:[],files:3,conversations:[{id:'one',title:'Synthetic',source_project:null,project:null,messages:1,branches:1}]});
await element('migration-preview').listeners.click();
assert.equal(element('migration-review').hidden,false);
assert.equal(element('migration-execute').disabled,true);
element('migration-approve').checked=true;element('migration-approve').listeners.change();
assert.equal(element('migration-execute').disabled,false);
element('clear-all').listeners.click();
assert.equal(element('migration-review').hidden,true);
assert.equal(element('migration-execute').disabled,true,'Changing the selection invalidates approval');
assert.ok(!calls.some(url=>url.endsWith('execute')));
const beforeGuide = calls.length;
element('connected-guide-button').listeners.click();
assert.equal(element('guide-view').hidden,false);
assert.equal(element('studio-view').hidden,true);
element('guide-return-button').listeners.click();
assert.equal(element('studio-view').hidden,false);
assert.equal(element('guide-view').hidden,true);
assert.equal(calls.length,beforeGuide,'Guide navigation must not connect or migrate');
const beforeEmptyAudit=calls.length;
await element('migration-audit').listeners.click();
assert.equal(calls.length,beforeEmptyAudit,'Empty selections must not trigger an audit');
element('select-all').listeners.click();
currentStatus={connected:true,running:false,audit_report:{status:'needs_review',summary:{selected:1,verified:1,folders_verified:0,missing_markers:null,duplicate_markers:null,lossy_conversations:0},errors:[{stage:'marker_export',message:'Export interrupted'}]}};
await element('migration-audit').listeners.click();
assert.match(element('audit-status').textContent,/duplicate markers: not established/);
assert.match(element('audit-status').textContent,/Export interrupted/);
assert.equal(element('migration-audit-report').disabled,false);
assert.ok(!calls.some(url=>url.endsWith('execute')),'Auditing must not trigger migration');

'''
    result = subprocess.run([NODE, '--input-type=module', '-', str(source)], input=script,
                            text=True, capture_output=True, timeout=10)
    assert result.returncode == 0, result.stderr
