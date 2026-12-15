import shutil
import subprocess
import unittest

from zalo_bot.paths import SCRIPT_PATH


@unittest.skipUnless(shutil.which("node"), "Cần Node để chạy popup Apps Script giả lập")
class PickerTests(unittest.TestCase):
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
 getRange:(r,c)=>r===1?{getDisplayValues:()=>[[],[],[],['ĐĂNG BÀI','TRẠNG THÁI ZALO','HẸN GIỜ ĐĂNG']]}:
 ({3:{getDisplayValue:()=>code},28:box,29:{getNote:()=>note},30:cell})[c]};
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
