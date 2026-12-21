/** @OnlyCurrentDoc */
// Install in Extensions → Apps Script of each inventory. No webhook key belongs here.
const ZALO_SIDEBAR_URL = 'YOUR_WEB_APP_EXEC_URL';

function onOpen() {
  SpreadsheetApp.getUi().createMenu('Zalo').addItem('Đăng bài từ dòng đã chọn', 'openZaloSidebar').addToUi();
}

function zaloSelection_() {
  const file = SpreadsheetApp.getActiveSpreadsheet();
  const ranges = file.getActiveRangeList()?.getRanges() || [];
  if (ranges.length !== 1 || ranges[0].getNumRows() !== 1)
    throw new Error('Chọn một ô trên dòng căn cần đăng.');
  const cell = ranges[0].getCell(1,1), sheet = cell.getSheet(), index = cell.getRow();
  if (sheet.isSheetHidden() || !cell.canEdit())
    throw new Error('Cần quyền Editor. Chọn một ô được phép sửa trên dòng căn.');
  const unit = sheet.getRange(index,3).getDisplayValue().trim();
  if (!unit || !/\d/.test(unit)) throw new Error('Chọn dòng có mã căn tại cột C.');
  return {sheet, row:{spreadsheetId:file.getId(), gid:String(sheet.getSheetId()), index, unit}};
}

function openZaloSidebar() {
  const ui = SpreadsheetApp.getUi();
  try {
    zaloSelection_();
    ui.showSidebar(HtmlService.createHtmlOutput(zaloSidebarHtml_()).setTitle('Đăng bài Zalo'));
  } catch (err) { ui.alert(err.message); }
}

function requestZaloSidebar(input) {
  const {sheet, row} = zaloSelection_();
  if (input.action !== 'load' && (row.gid !== input.gid || row.index !== input.index || row.unit !== input.unit))
    throw new Error('Dòng đang chọn đã đổi. Bấm “Tải dòng chọn” để kiểm tra lại.');
  if (!/^https:\/\/script\.google\.com\/macros\/s\/[\w-]+\/exec$/.test(ZALO_SIDEBAR_URL))
    throw new Error('Kiểm tra ZALO_SIDEBAR_URL trong ZaloSidebar.gs.');
  const body = JSON.stringify({...row, action:input.action, revision:input.revision, time:input.time,
    fields:input.fields, timestamp:Date.now(), nonce:Utilities.getUuid()});
  const digest = Utilities.base64EncodeWebSafe(Utilities.computeDigest(Utilities.DigestAlgorithm.SHA_256, body, Utilities.Charset.UTF_8));
  // Only a writer can publish this proof. The nonce and the draft stay out of the workbook.
  sheet.addDeveloperMetadata('ZALO_EDITOR', digest, SpreadsheetApp.DeveloperMetadataVisibility.DOCUMENT);
  SpreadsheetApp.flush();
  let result;
  try {
    const response = UrlFetchApp.fetch(ZALO_SIDEBAR_URL, {method:'post', contentType:'application/json; charset=utf-8',
      payload:body, muteHttpExceptions:true});
    result = JSON.parse(response.getContentText());
  } catch (_) {
    throw new Error('Mất kết nối. Kiểm tra nhật ký và nhóm trước khi thử lại.');
  } finally {
    if (!result || result.error) {
      for (const item of sheet.createDeveloperMetadataFinder().withKey('ZALO_EDITOR').withValue(digest).find())
        item.remove();
    }
  }
  if (result.error) throw new Error(result.error);
  return {...row, tab:sheet.getName(), ...result};
}

function zaloSidebarHtml_() {
  return `<!doctype html>
<html lang="vi"><head><meta charset="utf-8">
<style>
*{box-sizing:border-box}
body{margin:0;font:14px/1.4 "Segoe UI",Arial,sans-serif;color:#19263b;background:white}
header,footer{position:sticky;background:white;z-index:1}
header{top:0;padding:12px 14px;background:#f7f9fc;border-bottom:1px solid #dce3ed}
.row{display:flex;align-items:center;justify-content:space-between;gap:8px}
#unit{font-size:19px;line-height:1.25;overflow-wrap:anywhere}
#mode{color:#56667c;font-size:12px;font-weight:600;white-space:nowrap}
#mode.live{color:#935510}
#location{font-size:12px;color:#56667c;overflow-wrap:anywhere}
button,input,textarea{font:inherit;border:1px solid #b9c6d7;border-radius:7px;background:white;color:inherit}
button{min-height:35px;padding:0 10px;cursor:pointer;font-weight:600;font-size:13px}
button:hover{background:#f0f5fc}
button:disabled{opacity:.55;cursor:default}
button:focus-visible,input:focus,textarea:focus{outline:2px solid #175bd3;outline-offset:1px}
#load,#cancel{padding:0;background:none;color:#175bd3;border:0;flex-shrink:0}
#cancel,.error{color:#b42936}
#message{margin:8px 0 0;font-size:13px;overflow-wrap:anywhere}
fieldset{padding:12px 14px;margin:0;border:0;min-width:0}
h2{font-size:14px;margin:0}
small{color:#56667c;font-size:12px}
label{display:block;margin-top:8px;font-weight:600;font-size:13px}
textarea,input{display:block;font-size:14px;width:100%;padding:7px 8px;margin-top:4px;font-weight:400;resize:vertical}
textarea{min-height:36px}
textarea::placeholder{color:#66768d}
#schedule{border-top:1px solid #dce3ed;margin-top:14px;padding-top:10px}
#schedule label{margin:0}
footer{bottom:0;padding:10px 14px 12px;border-top:1px solid #dce3ed}
#submit{flex:1;background:#175bd3;color:white;border-color:#175bd3}
#submit:hover{background:#1249b1}
#result{margin-top:7px;overflow-wrap:anywhere;font-size:12px;color:#56667c}
#result:empty,#message:empty{display:none}
</style></head>
<body>
<header>
  <div class="row"><strong id="unit">Đang đọc căn…</strong><span id="mode"></span></div>
  <div class="row"><span id="location"></span><button id="load" type="button">Tải dòng chọn</button></div>
  <div id="message" role="status" aria-live="polite"></div>
</header>
<fieldset id="editor" disabled>
  <div class="row"><h2>Nội dung bài đăng</h2><small>Tùy chọn</small></div>
  <label>Tiêu đề<textarea id="title" rows="1" maxlength="1000" placeholder="Tự tạo theo loại căn"></textarea></label>
  <label>CSBH<textarea id="policy" rows="2" maxlength="1000"></textarea></label>
  <label>Ưu đãi<textarea id="promotion" rows="1" maxlength="1000"></textarea></label>
  <label>Mô tả<textarea id="description" rows="3" maxlength="1000"></textarea></label>
  <label>Liên hệ<textarea id="contact" rows="1" maxlength="1000"></textarea></label>
  <small id="styles" hidden>Trường đã sửa sẽ dùng chữ thường. Các trường giữ nguyên vẫn giữ màu và chữ đậm.</small>
  <div id="schedule">
    <div class="row">
      <label for="time">Hẹn giờ đăng</label>
      <small>Giờ Việt Nam</small>
    </div>
    <input id="time" type="datetime-local">
    <button type="button" id="cancel" hidden>Hủy lịch</button>
  </div>
</fieldset>
<footer>
  <div class="row"><button id="save" disabled>Lưu nội dung</button><button id="submit" disabled>Đăng ngay</button></div>
  <div id="result" role="status"></div>
</footer>
<script>
const $ = id => document.getElementById(id);
const fields = [...document.querySelectorAll('textarea')];
let current, waiting=false, dirty=false;
function update() {
  $('load').disabled=waiting;
  $('editor').disabled=$('save').disabled=waiting || !current || current.busy;
  $('submit').disabled=$('editor').disabled || !$('time').validity.valid || (current.scheduled && !$('time').value);
  $('submit').textContent=current?.scheduled ? 'Cập nhật lịch' :
    $('time').value ? 'Đặt lịch' : current?.live ? 'Đăng ngay' : 'Chạy thử';
}
function message(text, error=false) {
  $('message').textContent=text;
  $('message').className=error?'error':'';
}
function fail(err){
  waiting=false;
  message(err.message || 'Không đọc được kết quả. Kiểm tra nhật ký.', true);
  if(!current) $('unit').textContent='Chưa chọn căn';
  update();
}
function run(action){
  if(waiting) return;
  if((action==='post' || action==='plan') && !$('time').reportValidity()) return;
  if(action==='load' && dirty && !confirm('Bỏ thay đổi chưa lưu và đọc dòng đang chọn?')) return;
  if(action==='cancel' && !confirm('Hủy lịch của '+current.unit+' và bỏ thay đổi chưa lưu?')) return;
  if(action==='post' && current.live && !confirm('Đăng ngay căn '+current.unit+' vào nhóm Zalo đã cấu hình?')) return;
  const [date,clock] = $('time').value.split('T');
  const data = action==='load' ? {action} : {action, gid:current.gid, index:current.index, unit:current.unit,
    revision:current?.revision, time:date ? date.split('-').reverse().join('/')+' '+clock : '',
    fields:Object.fromEntries(fields.map(el=>[el.id,el.value]))};
  waiting=true;
  update();
  message(action==='load'?'Đang đọc dòng…':'Đang xử lý…');
  google.script.run.withFailureHandler(fail).withSuccessHandler(state=>{
    const keepTime=action==='save' && !state.scheduled;
    current=state;
    $('unit').textContent=state.unit;
    $('location').textContent=state.tab+' · Dòng '+state.index;
    $('mode').textContent=state.live?'Gửi thật':'Chạy thử';
    $('mode').className=state.live?'live':'';
    fields.forEach(el=>el.value=state.fields[el.id]||'');
    $('styles').hidden=!state.fields.styles;
    if(!keepTime){
      const [day,hour] = state.time.split(' ');
      $('time').value=day ? day.split('/').reverse().join('-')+'T'+hour : '';
    }
    $('cancel').hidden=!state.scheduled;
    $('result').textContent=state.status;
    message(action==='save'?'Đã lưu nội dung.':state.busy?'Đang gửi. Tải lại để xem kết quả.':'');
    waiting=dirty=false;
    update();
  }).requestZaloSidebar(data);
}
$('editor').oninput=()=>{dirty=true;update()};
$('load').onclick=()=>run('load');
$('save').onclick=()=>run('save');
$('cancel').onclick=()=>run('cancel');
$('submit').onclick=()=>run($('time').value?'plan':'post');
run('load');
</script></body></html>`;
}
