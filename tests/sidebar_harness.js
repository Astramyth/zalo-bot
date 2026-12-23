// Run after Code.gs and the bound sidebar in one Node context. Only the private script can open the store.
const assert = require('node:assert/strict');
const {randomUUID,createHash} = require('node:crypto');
const props = {WEBHOOK_URL:'https://example.org/webhook/post', WEBHOOK_SECRET:'a'.repeat(64)};
const PropertiesService = {getScriptProperties:()=>({
  getProperty:k=>props[k],setProperty:(k,v)=>props[k]=v,getProperties:()=>({...props}),deleteProperty:k=>delete props[k]
})};
const Utilities = {getUuid:randomUUID, DigestAlgorithm:{SHA_256:'sha256'}, Charset:{UTF_8:'utf8'},
  computeDigest:(kind,text)=>createHash(kind).update(text).digest(),base64EncodeWebSafe:b=>b.toString('base64url'),
  sleep(){}, formatDate:(d,z)=>{
    assert.equal(z,VN);
    const iso = new Date(d.getTime()+7*3600000).toISOString();
    return iso.slice(0,10).split('-').reverse().join('/')+' '+iso.slice(11,16);
  }};
let locked=false;
const LockService = {getScriptLock:()=>({waitLock(){assert.ok(!locked);locked=true},releaseLock(){locked=false}})};
const ContentService = {MimeType:{JSON:'json'},createTextOutput:s=>({setMimeType:()=>JSON.parse(s)})};

function cell(value){
  let note='';
  return {getValue:()=>value,getDisplayValue:()=>String(value),getFormula:()=>'',isBlank:()=>value==='',
    setValue(v){value=v;return this},getNote:()=>note,setNote(v){note=v;return this},clearNote(){note='';return this},
    setNumberFormat(){return this},clearContent(){value=''},isChecked:()=>value,check(){value=true},uncheck(){value=false},
    insertCheckboxes(){value=false}};
}
let editor=true, row=10, unit='BE601.S12', price=12000000000, gid=TAB_ID, metadata=new Set(), lastBody;
const hit = {getRow:()=>row,getDisplayValue:()=>unit,canEdit:()=>editor,getSheet:()=>source};
const finder = matches=>({createTextFinder:key=>({matchEntireCell:()=>({findAll:()=>matches(key)})})});
const source = {
  getName:()=>'Shop',getParent:()=>file,getSheetId:()=>Number(gid),isSheetHidden:()=>false,getMaxColumns:()=>27,
  getRange(r,c,h,w){
    if(r==='C10:C') return finder(key=>key===unit?[hit]:[]);
    assert.equal(r,row);
    if(c===3) return hit;
    if(c===20) return {getRichTextValue:()=>({getLinkUrl:()=>'https://drive.google.com/drive/folders/photo'})};
    assert.equal(c,1);
    assert.equal(w,27,'Sidebar must not read AB:AI');
    return {getValues:()=>[['','Beverly',unit,'Shop',95,87,price]],getBackgrounds:()=>[Array(27).fill('#00ff00')]};
  },
  addDeveloperMetadata(k,v,scope){
    assert.ok(editor);assert.equal(k,'ZALO_EDITOR');assert.equal(scope,'DOCUMENT');
    assert.ok(!v.includes(unit));metadata.add(v);
  },
  createDeveloperMetadataFinder:()=>({withKey:()=>({withValue:v=>({find:()=>metadata.has(v)?[{remove:()=>metadata.delete(v)}]:[]})})})
};
const file = {getId:()=>FILE_ID,getSheetById:id=>id===Number(TAB_ID)?source:null,getSheets:()=>[source],
  getActiveRangeList:()=>({getRanges:()=>[{getNumRows:()=>1,getCell:()=>hit}]})};
let saved, name;
const tab = {setName:v=>name=v,getMaxRows:()=>100,getLastRow:()=>saved?2:1,
  getRange(r,c){
    if(r==='A2:A') return finder(k=>saved && k===saved[0].getValue()?[{getRow:()=>2}]:[]);
    if(typeof r==='string') return {setValues(){},setNumberFormat(){},setDataValidation(){}};
    assert.equal(r,2);
    if(c===1) return {setValues:rows=>saved=rows[0].map(cell)};
    return saved[c-1];
  }};
const book = {getId:()=>'private',getUrl:()=>'private',insertSheet:()=>tab,getSheetByName:k=>k===name?tab:null};
const SpreadsheetApp = {getActiveSpreadsheet:()=>file,openById:id=>id===FILE_ID?file:book,create:()=>book,flush(){},
  DeveloperMetadataVisibility:{DOCUMENT:'DOCUMENT'},newDataValidation:()=>({requireCheckbox:()=>({build(){}})})};
const Sheets = {}, ScriptApp={getProjectTriggers:()=>[{getHandlerFunction:()=>'processSchedules'}]};
const invoke = contents=>doPost({postData:{contents}});
const UrlFetchApp = {fetch:(url,req)=>{
  assert.equal(url,ZALO_SIDEBAR_URL);
  lastBody=req.payload;
  assert.ok(!lastBody.includes(props.WEBHOOK_SECRET));
  const result = invoke(lastBody);
  return {getContentText:()=>JSON.stringify(result)};
}};
layout_=()=>({header:9,kind:3,area:4,net:5,price:6,photo:19,stock:18,areaType:'tim'});
let sent=0, plan, changePrice=false;
callBot_=(cfg,action,id,data)=>{
  if(action==='PING') return {state:'OK',live:cfg.live};
  if(action==='PLAN'){
    plan={...data,idx:data.index,id,source:FILE_ID+'/'+TAB_ID,wanted:null,state:'DUE'};
    return {state:'PLANNED'};
  }
  if(action==='CLOSE_PLAN'){plan=null;return {state:'OK'}}
  if(action==='POLL')return {active:1,plans:[plan]};
  assert.equal(data.unit,unit);
  assert.equal(data.kind,'Shop');
  assert.equal(data.contact,'0123456789');
  if(action==='POST_UNIT'){
    if(changePrice) price++;
    return cfg.live?{state:'READY'}:{state:'TESTED',detail:'Thử OK'};
  }
  assert.equal(action,'CONFIRM');
  if(plan) assert.equal(cfg.planDue,plan.due);
  sent++;
  return {state:'SENT',detail:'Đã gửi'};
};
const html=zaloSidebarHtml_();
new Function(html.split('<script>')[1].split('</script>')[0]);
assert.ok(!html.includes('WEBHOOK_SECRET'));
let pending=false;
const legacyHeader=[...POST_FIELDS,...TITLE,WHEN_TITLE];
const oldFields = Array(32).fill('');
oldFields[27]='🔥 Mới';oldFields[31]='0123456789';
const old = {...source,getMaxColumns:()=>35,getLastRow:()=>10,getRange(r,c,h,w){
  if(r===9) return {getDisplayValues:()=>[legacyHeader]};
  if(c===3) return {getDisplayValues:()=>[[unit]]};
  if(c===33) return {getValues:()=>[[pending]]};
  if(c===28) return {getDisplayValues:()=>[[...oldFields.slice(27),'FALSE','Thử OK','']],getNotes:()=>[Array(8).fill('')]};
  assert.equal(c,1);
  return {getDisplayValues:()=>[oldFields], getRichTextValues:()=>[Array(32).fill(null)],
    getTextStyles:()=>[oldFields.map((_,i)=>({isBold:()=>i===27,getForegroundColorObject:()=>null}))]};
}};
const archived=sidebarImport_(old,9)[0];
assert.equal(archived[0],unit);
assert.equal(archived[3],'Thử OK');
assert.equal(JSON.parse(archived[1]).contact,'0123456789');
assert.deepEqual(JSON.parse(archived[1]).styles.title,[[5,true,'']]);
pending=true;
assert.throws(()=>sidebarImport_(old,9),/hủy lịch/);
assert.throws(()=>sidebarImport_({...old,getRange:()=>({getDisplayValues:()=>[TITLE]})},9),/sai tiêu đề/);
const request=requestZaloSidebar;
const load=()=>request({action:'load'});
editor=false;
assert.throws(load,/Editor/);
editor=true;
assert.throws(load,/quyền sửa/);
setupSidebar();
assert.throws(setup,/bảng bên/);
assert.equal(name,FILE_ID+'_'+TAB_ID);
let state=load();
saved[1].setValue(archived[1]);
state=load();
state=request({...state,action:'save',fields:{...state.fields,description:'Mô tả mới'}});
assert.deepEqual(state.fields.styles.title,[[5,true,'']]);
assert.ok(!locked && !metadata.size);
assert.ok(invoke(lastBody).error,'no replay');
assert.ok(invoke(lastBody.replace('"load"','"post"')).error);
gid='555';
assert.throws(load,/quyền sửa/);
gid=TAB_ID;
let fields={title:'<b>🔥</b>',policy:'',promotion:'',description:'Hai\ndòng',contact:'0123456789'};
const submit = (action,time='')=>request({...state,action,time,fields});
editor=false;
assert.throws(()=>submit('save'),/Editor/);
editor=true;
row++;
assert.throws(()=>submit('post'),/Dòng đang chọn/);
row--;
submit('save');
assert.throws(()=>submit('save'),/đã đổi/);
state=load();
assert.deepEqual(state.fields,fields);
assert.match(submit('post').status,/Thử OK/);
state=load();
const cleanSource={...source};
Object.assign(source,old);
assert.throws(enableTestBot,/gỡ cột đăng cũ/);
assert.ok(!props.SEND_LIVE);
Object.assign(source,cleanSource);
enableTestBot();
assert.throws(()=>submit('post'),/chế độ gửi/);
state=load();
changePrice=true;
assert.match(submit('post').status,/thay đổi/);
assert.equal(sent,0);
changePrice=false;
state=load();
assert.match(submit('post').status,/Đã gửi/);
assert.equal(sent,1);
assert.throws(setupSidebar,/Tắt gửi thật/);
Date.now=()=>Date.UTC(2030,11,16,1,0);
state=load();
assert.throws(()=>submit('plan','31/02/2031 10:10'),/Nhập giờ/);
assert.throws(()=>submit('plan','01/01/1970 07:00'),/tương lai/);
state=submit('plan','16/12/2030 08:30');
assert.ok(state.scheduled);
assert.throws(()=>submit('post'),/không hợp lệ/);
state=submit('cancel');
assert.ok(!state.scheduled && !plan);
state=submit('plan','16/12/2030 08:30');
state=submit('plan','16/12/2030 08:45');
const planned=plan;
plan.wanted=plan.due+60;
processSchedules();
assert.equal(plan.due,planned.wanted);
assert.equal(load().time,'16/12/2030 08:46');
row++;
Date.now=()=>plan.due*1000;
processSchedules();
assert.equal(sent,2);
state=load();
assert.ok(!state.scheduled && !state.busy && !state.time);
assert.match(state.status,/Đã gửi/);
assert.ok(!metadata.size && !locked);
