// Run after the real Code.gs in the same Node context.
const assert = require('node:assert/strict');
const {randomUUID} = require('node:crypto');
const props = new Map();
const PropertiesService = {getScriptProperties:()=>({
  getProperty:k=>props.get(k), setProperty:(k,v)=>props.set(k,v), deleteProperty:k=>props.delete(k)
})};
const Utilities = {getUuid:randomUUID, sleep(){}, formatDate:(d,z)=>{
  assert.equal(z, VN);
  const t = new Date(d.getTime()+7*3600000).toISOString();
  return t.slice(0,10).split('-').reverse().join('/')+' '+t.slice(11,16);
}};
const LockService = {getScriptLock:()=>({waitLock(){},releaseLock(){}})};
const SpreadsheetApp = {flush(){}};
let time = '16/12/2030 08:30', checked = true, note = '', value = '', unit = 'BE601.S12';
const when = {isBlank:()=>!time, getFormula:()=>'', getDisplayValue:()=>time,
              setValue:v=>time=v, clearContent:()=>time=''};
const status = {getNote:()=>note, setNote(v){note=v;return this},clearNote(){note='';return this},setValue:v=>value=v};
const box = {isChecked:()=>checked, uncheck:()=>checked=false};
const sheet = {getSheetId:()=>TAB_ID,getParent:()=>({getId:()=>FILE_ID}),getMaxRows:()=>20,getName:()=>'Shop',
  getRange:(i,c)=>i===9?{getDisplayValues:()=>[[...TITLE,WHEN_TITLE]]}:
    ({3:{getDisplayValue:()=>unit},33:box,34:status,35:when})[c]};
const {CHECK,WHEN}=postColumns_(sheet);
function edit(col, val) {
  postOnEdit({range:{getSheet:()=>sheet,getRow:()=>12,getColumn:()=>col,getNumRows:()=>1,getNumColumns:()=>1},
    source:{getId:()=>FILE_ID},value:val});
}
hasPostFields_=()=>true;
layout_=()=>({header:9});
target_=()=>({sheet,layout:layout_()});
settings_=()=>({live:true});
const date = Date.UTC(2030,11,16,1,30);
let now = date-120000;
Date.now=()=>now;
let currentPlan, sent=0, reading=0, changed=false;
snapshot_=()=>({unit,price:changed && ++reading>1?'999':'123',promotion:'Ưu đãi mới'});
callBot_=(cfg,action,id,row)=>{
  if (action==='PLAN'){
    currentPlan={...row,id,source:FILE_ID+'/'+TAB_ID,idx:row.index,wanted:null,state:'PLANNED'};
    return {state:'PLANNED'};
  }
  if (action==='CLOSE_PLAN') {currentPlan=null;return {state:'OK'};}
  if (action==='POLL') return {active:1, plans:[currentPlan]};
  assert.equal(id,currentPlan.id);
  assert.equal(cfg.planDue,currentPlan.due);
  assert.equal(row.promotion,'Ưu đãi mới');
  if (action==='POST_UNIT') return {state:'READY'};
  assert.equal(action,'CONFIRM');
  sent++;
  return {state:'SENT',detail:'Đã gửi'};
};
assert.equal(readTime_(when),date/1000);
time='31/02/2030 12:00';
edit(CHECK,'TRUE');
assert.ok(!checked && !sent && !currentPlan);
checked=true;
time='16/12/2030 08:30';
edit(CHECK,'TRUE');
assert.ok(checked && value.includes('Đã lên lịch') && note.includes(currentPlan.id));
time='16/12/2030 08:40';
edit(WHEN,time);
assert.equal(currentPlan.due,date/1000+600);
currentPlan.wanted=date/1000+120;
processSchedules();
assert.equal(time,'16/12/2030 08:32');
checked=false;
edit(CHECK,'FALSE');
assert.ok(!currentPlan && !note && !sent);
checked=true;
edit(CHECK,'TRUE');
currentPlan.wanted=0;
processSchedules();
assert.ok(!checked && !currentPlan && !sent);
checked=true;
edit(CHECK,'TRUE');
currentPlan.state='EXPIRED';
processSchedules();
assert.ok(!checked && !sent && value.includes('Quá hạn'));
function runDue(){
  now=date-120000;
  time='16/12/2030 8:30';
  checked=true;
  edit(CHECK,'TRUE');
  currentPlan.state='DUE';
  now=date;
  processSchedules();
}
changed=true;
runDue();
assert.ok(!sent && !checked && value.includes('thay đổi'));
changed=false;
runDue();
assert.ok(!checked && !note && !time && value.includes('Đã gửi'));
processSchedules();
assert.equal(sent,1);
