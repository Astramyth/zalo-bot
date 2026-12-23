import shutil
import subprocess
import unittest
from pathlib import Path

from zalo_bot.paths import SCRIPT_PATH, SIDEBAR_PATH


@unittest.skipUnless(shutil.which("node"), "Cần Node để chạy popup Apps Script giả lập")
class PickerTests(unittest.TestCase):
    def test_toggle_post_columns(self):
        source = SCRIPT_PATH.with_name("ZaloPicker.gs").read_text("utf-8")
        harness = r"""
const assert = require('node:assert/strict');
const items = {}, columns = [28,29,30,31,32,33,34,35];
const titles = ['Tiêu đề','CSBH','Ưu đãi','Mô tả','Liên hệ','ĐĂNG BÀI','TRẠNG THÁI ZALO','HẸN GIỜ ĐĂNG'];
let message = '';
const menu = {addItem(label,fn){items[label]=fn;return this},addToUi(){}};
function tab(gid, header, hiddenColumns=[], names=titles, tabHidden=false) {
  const hidden = new Set([27,36,...hiddenColumns]);
  return {
    hidden, changes:0, getName:()=>'Tab '+gid, getSheetId:()=>gid, isSheetHidden:()=>tabHidden,
    getRange:(r,c,h,w)=>({getDisplayValues:()=>Array.from({length:h},(_,i)=>
      (r+i===header ? names : Array(8).fill('')).slice(c-28,c-28+w))}),
    isColumnHiddenByUser:c=>hidden.has(c),
    hideColumns(first,n){this.changes++;for(let i=0;i<n;i++) hidden.add(first+i)},
    showColumns(first,n){this.changes++;for(let i=0;i<n;i++) hidden.delete(first+i)}
  };
}
const other=tab(99,4);
const skipped=[other,tab(4,4,[],titles,true),tab(5,4,[],['Cột khác',...titles.slice(1)]),
               tab(6,4,[],titles.slice(0,7))];
const targets=[tab(1,4,columns),tab(2,8,columns.slice(0,7)),tab(3,9)];
let sheets=[...skipped,...targets];
const file={getActiveSheet:()=>other,getSheets:()=>sheets,toast(text){message=text}};
const SpreadsheetApp = {getActiveSpreadsheet:()=>file,
  getUi:()=>({createMenu:name=>{assert.equal(name,'Tùy chọn đăng bài');return menu}})};
ZALO_PICKER_TABS.push(1,2,3,4,5,6);
onOpen();
assert.equal(items['Chọn ngày và giờ đăng'],'showZaloPicker');
assert.equal(items['Ẩn/hiện cột AB–AI trên mọi tab đăng bài'],'toggleZaloColumns');
assert.ok(sheets.every(s=>s.changes===0));
toggleZaloColumns();
assert.match(message,/Đã ẩn.*3 tab/);
for(const s of targets) assert.deepEqual(s.hidden,new Set([27,36,...columns]));
toggleZaloColumns();
assert.match(message,/Đã hiện.*3 tab/);
for(const s of targets) assert.deepEqual([...s.hidden],[27,36]);
targets[1].hideColumns=()=>{throw new Error('Thiếu quyền')};
toggleZaloColumns();
assert.match(message,/Đã ẩn.*2 tab/);
assert.match(message,/Tab 2.*Thiếu quyền/);
assert.ok(columns.every(c=>targets[2].hidden.has(c)));
sheets=skipped;
toggleZaloColumns();
assert.doesNotMatch(message,/Đã (ẩn|hiện)/);
assert.ok(skipped.every(s=>s.changes===0));
"""
        result = subprocess.run(["node", "-"], input=source + "\n" + harness, capture_output=True, encoding="utf-8")
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_appended_columns_follow_tab_and_file(self):
        picker = SCRIPT_PATH.with_name("ZaloPicker.gs").read_text("utf-8")
        harness = r"""
const assert = require('node:assert/strict');
const file = {getId:()=>FILE_ID, getSheets:()=>tabs, toast(){}};
const SpreadsheetApp = {getActiveSpreadsheet:()=>file};
const tabs = [61,58,56].map((first,i)=>{
  const id = 20+i, h = i ? 9 : 8, hidden = new Set([28,34]);
  ZALO_PICKER_TABS.push(id);
  ZALO_PICKER_STARTS[id]=POST_STARTS[FILE_ID+'/'+id]=first;
  TARGETS.push([FILE_ID,String(id)]);
  return {first, hidden, getSheetId:()=>id, getParent:()=>file, getMaxColumns:()=>first+7,
    getName:()=>String(id), isSheetHidden:()=>false, isColumnHiddenByUser:c=>hidden.has(c),
    hideColumns(c,n){for(let j=0;j<n;j++)hidden.add(c+j)},
    showColumns(c,n){for(let j=0;j<n;j++)hidden.delete(c+j)},
    getRange(r,c,n,w){
      if(c===3)return {getDisplayValue:()=>'X'};
      assert.ok(c>=first && c<first+8);
      return {col:c,getDisplayValues:()=>Array.from({length:n},(_,j)=>
        r+j===h ? ZALO_POST_HEADERS.slice(c-first,c-first+w) : [])};
    }};
});
toggleZaloColumns();
for(const s of tabs)assert.deepEqual([...s.hidden],[28,34,...Array.from({length:8},(_,i)=>s.first+i)]);
toggleZaloColumns();
for(const s of tabs){
  assert.deepEqual([...s.hidden],[28,34]);
  const {first,header} = zaloPickerBlock_(s);
  const ctx=controls_(s,11,{header},{});
  assert.deepEqual([ctx.box.col,ctx.status.col,ctx.when.col],[first+5,first+6,first+7]);
  assert.equal(postColumns_({...s,getParent:()=>({getId:()=>'another'})}).CHECK,33);
  const data = Array(first+4).fill('');
  data[27]='old'; data[first-1]='new';
  const fields=postFields_(s,{getDisplayValues:()=>[data],getRichTextValues:()=>[data.map(()=>null)],
    getTextStyles:()=>[data.map(()=>({isBold:()=>false,getForegroundColorObject:()=>null}))]});
  assert.equal(fields.title,'new');
  for(const c of [33,35])postOnEdit({source:file,triggerUid:1,range:{getSheet:()=>s,getColumn:()=>c,
    getNumRows:()=>1,getNumColumns:()=>1,getRow:()=>11}});
  setupTab_({sheet:s,layout:{header}});
  assert.throws(()=>setupTab_({sheet:s,layout:{header:4}}));
}
"""
        source = "\n".join((SCRIPT_PATH.read_text("utf-8"), picker, harness))
        result = subprocess.run(["node", "-"], input=source, capture_output=True, encoding="utf-8")
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_editor_sidebar(self):
        sidebar = SIDEBAR_PATH.read_text("utf-8")
        sidebar = sidebar.replace("YOUR_WEB_APP_EXEC_URL", "https://script.google.com/macros/s/test/exec")
        source = SCRIPT_PATH.read_text("utf-8").replace("YOUR_GID", "123")
        harness = Path(__file__).with_name("sidebar_harness.js").read_text("utf-8")
        result = subprocess.run(["node", "-"], input="\n".join((source, sidebar, harness)),
                                capture_output=True, encoding="utf-8")
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_picker_controls(self):
        source = SCRIPT_PATH.with_name("ZaloPicker.gs").read_text("utf-8")
        harness = r"""
const assert = require('node:assert/strict');
let code='SV6-32', tick=false, note='', text='', selected=false, locked=false;
const file={getSheets:()=>[sheet],setActiveRange:()=>selected=true, toast(){}};
const SpreadsheetApp={getActiveSpreadsheet:()=>file,flush(){},DataValidationCriteria:{CHECKBOX:1}};
const LockService={getDocumentLock:()=>({tryLock:()=>locked=true,releaseLock:()=>locked=false})};
const box={getDataValidation:()=>({getCriteriaType:()=>1}),getValue:()=>tick,canEdit:()=>true};
let rule={getCriteriaType:()=>1,getCriteriaValues:()=>[ZALO_CHOOSE]};
const cell={getDisplayValue:()=>text,canEdit:()=>true,isPartOfMerge:()=>false,getFormula:()=>'',
  getValue:()=>text,clearContent:()=>text='',isBlank:()=>text==='',
  getDataValidation:()=>rule,clearDataValidations:()=>rule=null,setDataValidation:r=>rule=r,
  setNumberFormat(v){assert.equal(v,'@');return this},setValue:v=>text=v};
const sheet={getSheetId:()=>123,isSheetHidden:()=>false,getMaxRows:()=>100,
 getRange:(r,c)=>r===1?{getDisplayValues:()=>[[],[],[],ZALO_POST_HEADERS]}:
 ({3:{getDisplayValue:()=>code},33:box,34:{getNote:()=>note},35:cell})[c]};
ZALO_PICKER_TABS.push(123);
const info={gid:123,unit:code,previous:'',row:9}, good='01/01/2031 00:05';
Date.now=()=>Date.UTC(2030,11,31,16,45);
assert.equal(zaloPickerTime_(good),Date.UTC(2030,11,31,17,5));
assert.equal(zaloPickerTime_('29/02/2030 12:00'),0);
assert.equal(zaloPickerTime_('31/12/2030 12:60'),0);
assert.throws(()=>saveZaloPicker(info,'31/12/2030 23:44'));
assert.throws(()=>saveZaloPicker({...info,gid:5},good));
assert.throws(()=>saveZaloPicker({...info,row:4},good));
assert.throws(()=>saveZaloPicker({...info,unit:'OTHER'},good));
assert.throws(()=>saveZaloPicker({...info,previous:'changed'},good));
tick=true;assert.throws(()=>saveZaloPicker(info,good));tick=false;
note='Lịch fake';assert.throws(()=>saveZaloPicker(info,good));note='';
assert.ok(!locked && !text && !selected);
let opened=0;
openZaloPickerForRow_=(s,r)=>{assert.equal(s,sheet);assert.equal(r,9);opened++};
const ctx={sheet,index:9,when:cell,code};
text=ZALO_CHOOSE;
assert.equal(zaloAdEdit_(ctx),true);
assert.ok(opened===1 && !text && !tick && rule);
saveZaloPicker(info,good);
assert.ok(!locked && !tick && selected && text===good && !rule);
zaloAdRule_=()=>({getCriteriaType:()=>1,getCriteriaValues:()=>[ZALO_CHOOSE]});
text='';
assert.equal(zaloAdEdit_(ctx),false);
assert.ok(isZaloAdButton_(cell));
text=good;
assert.equal(zaloAdEdit_(ctx),false);
assert.ok(!rule && text===good && opened===1);
const html=zaloPickerHtml_({...info,unit:'</script><b>bad</b>'});
assert.ok(!html.includes('<b>bad</b>'));
new Function(html.split('<script>')[1].split('</script>')[0]);
"""
        result = subprocess.run(["node", "-"], input=source + "\n" + harness, capture_output=True, encoding="utf-8")
        self.assertEqual(result.returncode, 0, result.stderr)
