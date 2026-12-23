// Install in the spreadsheet's bound project. Keep webhook configuration separate.
// Set this list to the allowed tab IDs (gid), not the spreadsheet ID.
const ZALO_PICKER_TABS = [];
// One-based first posting column by gid in this workbook. Unlisted tabs use AB.
const ZALO_PICKER_STARTS = {};
const ZALO_MENU = 'Tùy chọn đăng bài';
const ZALO_CHOOSE = 'CHỌN GIỜ';
const ZALO_POST_HEADERS = ['Tiêu đề', 'CSBH', 'Ưu đãi', 'Mô tả', 'Liên hệ',
                           'ĐĂNG BÀI', 'TRẠNG THÁI ZALO', 'HẸN GIỜ ĐĂNG'];

function zaloAdRule_() {
  return SpreadsheetApp.newDataValidation().requireCheckbox(ZALO_CHOOSE)
    .setAllowInvalid(true).setHelpText('Bấm để chọn ngày và giờ. Tích ĐĂNG BÀI sau khi giờ hẹn hiện ra.').build();
}

function isZaloAdButton_(cell) {
  const rule = cell.getDataValidation();
  return !!rule && rule.getCriteriaType() === SpreadsheetApp.DataValidationCriteria.CHECKBOX &&
    rule.getCriteriaValues()[0] === ZALO_CHOOSE;
}

function restoreZaloAd_(cell) {
  if (!cell.getDataValidation() && cell.isBlank()) cell.setDataValidation(zaloAdRule_());
}

// Called only by the installed, file- and tab-checked postOnEdit trigger.
function zaloAdEdit_({sheet, index, when, code}) {
  if (when.isBlank()) {
    if (code) restoreZaloAd_(when);
    return false; // A user clearing a pending time must still cancel that plan.
  }
  if (!isZaloAdButton_(when)) return false;
  if (when.getValue() !== ZALO_CHOOSE || when.getFormula()) {
    when.clearDataValidations();
    return false;
  }
  when.clearContent();
  SpreadsheetApp.flush();
  try {
    openZaloPickerForRow_(sheet, index);
  } catch (err) {
    sheet.getParent().toast('Mở menu ' + ZALO_MENU + ' để thử lại. ' + err.message, 'Chưa chọn giờ', 10);
  }
  return true;
}

function onOpen() {
  const toggle = Object.keys(ZALO_PICKER_STARTS).length ? 'Ẩn/hiện cột đăng bài trên mọi tab'
                                                       : 'Ẩn/hiện cột AB–AI trên mọi tab đăng bài';
  SpreadsheetApp.getUi().createMenu(ZALO_MENU)
    .addItem('Chọn ngày và giờ đăng', 'showZaloPicker')
    .addItem(toggle, 'toggleZaloColumns').addToUi();
}

function zaloPickerBlock_(sheet) {
  if (!sheet || !ZALO_PICKER_TABS.includes(sheet.getSheetId()) || sheet.isSheetHidden()) return null;
  const first = ZALO_PICKER_STARTS[sheet.getSheetId()] ?? 28;
  const rows = sheet.getRange(1, first, 9, ZALO_POST_HEADERS.length).getDisplayValues();
  const header = rows.findIndex(r => ZALO_POST_HEADERS.every((title,i) => r[i] === title)) + 1;
  if (!header) throw new Error('Kiểm tra lại tiêu đề các cột đăng bài trên tab này.');
  return {sheet, first, header};
}

function toggleZaloColumns() {
  const file = SpreadsheetApp.getActiveSpreadsheet();
  const targets = [], errors = [];
  let allHidden = true;
  for (const sheet of file.getSheets()) {
    try {
      const block = zaloPickerBlock_(sheet);
      if (!block) continue;
      allHidden = allHidden && ZALO_POST_HEADERS.every((_,i) => sheet.isColumnHiddenByUser(block.first+i));
      targets.push(block);
    } catch (err) {
      errors.push(sheet.getName() + ' – ' + err.message);
    }
  }
  let updated = 0;
  for (const {sheet, first} of targets) {
    try {
      if (allHidden) sheet.showColumns(first, ZALO_POST_HEADERS.length);
      else sheet.hideColumns(first, ZALO_POST_HEADERS.length);
      updated++;
    } catch (err) {
      errors.push(sheet.getName() + ' – ' + err.message);
    }
  }
  const result = updated ? (allHidden ? 'Đã hiện' : 'Đã ẩn') + ' cột đăng bài trên ' + updated + ' tab cho mọi người.'
                         : 'Không có tab đăng bài nào được cập nhật.';
  file.toast([result, ...errors].join('\n'), ZALO_MENU, errors.length ? 10 : 5);
}

function zaloPickerRow_(sheet, row) {
  const block = zaloPickerBlock_(sheet);
  if (!block) throw new Error('Tab này chưa bật đăng bài Zalo.');
  const {first, header} = block;
  if (!Number.isInteger(row) || row <= header || row > sheet.getMaxRows())
    throw new Error('Chọn một ô trên dòng chứa mã căn cần đăng.');
  const unit = sheet.getRange(row, 3).getDisplayValue().trim();
  const box = sheet.getRange(row, first+5), status = sheet.getRange(row, first+6), when = sheet.getRange(row, first+7);
  if (!unit || box.getDataValidation()?.getCriteriaType() !== SpreadsheetApp.DataValidationCriteria.CHECKBOX)
    throw new Error('Dòng này thiếu mã căn hoặc ô Đăng bài.');
  if (box.getValue() === true || /^(Lịch |Webhook )/.test(status.getNote()))
    throw new Error('Căn đang hẹn hoặc đang xử lý. Để đổi lịch, bỏ tích ĐĂNG BÀI và chờ “Đã hủy lịch” trước.');
  if (when.getFormula() || when.isPartOfMerge() || !when.canEdit() || !box.canEdit())
    throw new Error('Kiểm tra quyền sửa ô đăng bài, giờ hẹn và công thức hoặc ô gộp ở cột hẹn giờ.');
  return {sheet, box, when, unit, previous:when.getDisplayValue(), row, first};
}

function zaloPickerTime_(text) {
  const parts = /^(\d{2})\/(\d{2})\/(\d{4}) (\d{2}):(\d{2})$/.exec(text);
  if (!parts) return 0;
  const [,day,month,year,hour,minute] = parts.map(Number);
  const utc = new Date(Date.UTC(year,month-1,day,hour,minute));
  if (utc.getUTCFullYear() !== year || utc.getUTCMonth() !== month-1 || utc.getUTCDate() !== day ||
      utc.getUTCHours() !== hour || utc.getUTCMinutes() !== minute) return 0;
  return utc.getTime() - 7 * 3600000;
}

function showZaloPicker() {
  const file = SpreadsheetApp.getActiveSpreadsheet();
  const ui = SpreadsheetApp.getUi();
  try {
    const ranges = file.getActiveRangeList()?.getRanges() || [];
    if (ranges.length !== 1 || ranges[0].getNumRows() !== 1)
      throw new Error('Chọn một dòng căn duy nhất để hẹn giờ.');
    openZaloPickerForRow_(ranges[0].getSheet(), ranges[0].getRow());
  } catch (err) {
    ui.alert(ZALO_MENU, err.message, ui.ButtonSet.OK);
    return;
  }
}

function openZaloPickerForRow_(sheet, index) {
  const {unit, previous, row} = zaloPickerRow_(sheet, index);
  const data = {gid:sheet.getSheetId(), tab:sheet.getName(), row, unit, previous,
                now:Date.now(), preset:zaloPickerTime_(previous)};
  SpreadsheetApp.getUi().showModalDialog(HtmlService.createHtmlOutput(zaloPickerHtml_(data)).setWidth(418).setHeight(528),
                     'Chọn ngày và giờ đăng');
}

function saveZaloPicker(data, text) {
  const time = typeof text === 'string' && zaloPickerTime_(text);
  if (!time || time <= Date.now()) throw new Error('Chọn thời gian trong tương lai theo giờ Việt Nam.');
  const lock = LockService.getDocumentLock();
  if (!lock.tryLock(5000)) throw new Error('Đang có người chỉnh sửa. Vui lòng thử lại.');
  try {
    const file = SpreadsheetApp.getActiveSpreadsheet();
    const sheet = file.getSheets().find(s => s.getSheetId() === data.gid);
    const ctx = zaloPickerRow_(sheet, data.row);
    if (ctx.unit !== data.unit || ctx.previous !== data.previous)
      throw new Error('Dòng căn hoặc giờ hẹn đã thay đổi. Đóng và chọn lại dòng.');
    // Only the user's subsequent checkbox edit arms a post.
    ctx.when.setNumberFormat('@').setValue(text);
    if (isZaloAdButton_(ctx.when)) ctx.when.clearDataValidations();
    SpreadsheetApp.flush();
    if (ctx.when.getDisplayValue() !== text) throw new Error('Kiểm tra lại giờ hẹn trước khi tích ĐĂNG BÀI.');
    file.setActiveRange(sheet.getRange(data.row, ctx.first+5, 1, 3));
    file.toast('Tích ĐĂNG BÀI ở dòng ' + data.row + ' để xác nhận lịch ' + text, 'Căn ' + ctx.unit, 12);
  } finally { lock.releaseLock(); }
}

function zaloPickerHtml_(data) {
  return `<!doctype html><html lang="vi"><head><meta charset="utf-8">
<style>
*{box-sizing:border-box}body{margin:0 6px;color:#182c30;font:14px Arial,sans-serif}
button,select{font:inherit;color:inherit;cursor:pointer;border-radius:8px;border:1px solid #cad6d5;background:white;height:34px}
button:hover:not(:disabled){background:#e4f6ee}button:disabled{cursor:default;color:#acb8b5}
button:focus-visible,select:focus-visible{outline:3px solid #0a887b;outline-offset:1px}
.row{display:flex;align-items:center;gap:8px}#context{background:#e9f6f1;color:#0b614e;padding:10px 12px;border-radius:9px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.quick{margin:12px 0 8px}.quick button{flex:1;font-weight:600;color:#116857;font-size:13px}
.month{justify-content:space-between;margin:4px 0}.month button{width:36px;font-size:22px;border:none}
.grid{display:grid;grid-template-columns:repeat(7,1fr);gap:2px;text-align:center;align-items:center}
.week{color:#647775;font-size:12px;padding:5px 0}#days{grid-template-rows:repeat(6,31px)}
#days button{border:none;height:31px}#days .today{box-shadow:inset 0 0 0 1px #08806a}
#days [aria-pressed=true],#save{color:white;background:#096957;font-weight:bold}
.time{margin:9px 0;border-top:1px solid #dfebe7;padding-top:10px}.time b{flex:1}select{width:72px;padding:0 6px}
#message{min-height:45px;font-size:13px;line-height:19px;color:#425857}
#message.error{color:#ac2a20}#save:disabled{background:#aab9b5}#save:enabled:hover{background:#055344}
.footer{justify-content:flex-end}.footer button{height:38px;padding:0 17px}
</style></head><body>
<div id="context"></div>
<div class="row quick"><button id="today">Hôm nay</button><button id="tomorrow">Ngày mai</button><button id="later">Sau 30 phút</button></div>
<div class="row month"><button id="prev" aria-label="Tháng trước">‹</button><b id="month" aria-live="polite"></b><button id="next" aria-label="Tháng sau">›</button></div>
<div class="grid week"><span>T2</span><span>T3</span><span>T4</span><span>T5</span><span>T6</span><span>T7</span><span>CN</span></div>
<div class="grid" id="days"></div>
<div class="row time"><b>Giờ Việt Nam</b><select id="hour" aria-label="Giờ"></select> : <select id="minute" aria-label="Phút"></select></div>
<div id="message" role="status"></div>
<div class="row footer"><button id="cancel">Đóng</button><button id="save">Điền giờ hẹn</button></div>
<script>
const data = ${JSON.stringify(data).replace(/</g, "\\u003c")};
const $ = id => document.getElementById(id);
const pad = n => String(n).padStart(2,'0');
const dayMs = 86400000;
const now = data.now + 7 * 3600000;
const today = Math.floor(now / dayMs) * dayMs;
const start = data.preset > data.now ? data.preset + 7 * 3600000 : Math.ceil((now+15*60000)/900000)*900000;
let day = Math.floor(start/dayMs)*dayMs, month, busy=false;
const dateText = stamp => new Date(stamp).toISOString().slice(0,10).split('-').reverse().join('/');
const chosen = () => day + (+$('hour').value*60 + +$('minute').value)*60000;
const formatted = () => dateText(day)+' '+$('hour').value+':'+$('minute').value;
$('context').textContent = 'Căn '+data.unit+'  ·  '+data.tab+'  ·  Dòng '+data.row;
for(const [id, size] of [['hour',24],['minute',60]]) {
  for(let i=0;i<size;i++) $(id).add(new Option(pad(i),pad(i)));
  $(id).onchange=summary;
}
function summary(){
  const valid = chosen()>now;
  $('save').disabled=busy||!valid;
  $('message').className=valid?'':'error';
  $('message').textContent=valid ? formatted()+' · Tích ĐĂNG BÀI ở dòng '+data.row+' để xác nhận lịch đăng.' : 'Giờ này đã qua. Chọn giờ muộn hơn hoặc ngày mai.';
}
function pick(time){
  day=Math.floor(time/dayMs)*dayMs;
  const d=new Date(time);
  $('hour').value=pad(d.getUTCHours());
  $('minute').value=pad(d.getUTCMinutes());
  showMonth(Date.UTC(d.getUTCFullYear(),d.getUTCMonth(),1));
}
function showMonth(stamp){
  month=stamp;
  const d=new Date(stamp), y=d.getUTCFullYear(), m=d.getUTCMonth();
  $('month').textContent='Tháng '+(m+1)+' năm '+y;
  $('prev').disabled=stamp<=today;
  $('prev').onclick=()=>showMonth(Date.UTC(y,m-1,1));
  $('next').onclick=()=>showMonth(Date.UTC(y,m+1,1));
  $('days').replaceChildren();
  for(let t=stamp; t<Date.UTC(y,m+1,1); t+=dayMs){
    const b=document.createElement('button');
    if(t===stamp)b.style.gridColumn=(d.getUTCDay()+6)%7+1;
    b.textContent=new Date(t).getUTCDate();
    b.setAttribute('aria-label',dateText(t));
    b.setAttribute('aria-pressed',t===day);
    if(t===today)b.className='today';
    b.disabled=t<today;
    b.onclick=()=>pick(t+chosen()-day);
    $('days').appendChild(b);
  }
  summary();
}
$('today').onclick=()=>pick(today+chosen()-day);
$('tomorrow').onclick=()=>pick(today+dayMs+chosen()-day);
$('later').onclick=()=>pick(Math.ceil(now/60000)*60000+30*60000);
$('cancel').onclick=()=>google.script.host.close();
$('save').onclick=()=>{
  if(busy || chosen()<=now)return;
  busy=true;
  const text=formatted();
  $('save').textContent='Đang lưu…';
  document.querySelectorAll('button,select').forEach(b=>b.disabled=true);
  google.script.run.withSuccessHandler(()=>google.script.host.close()).withFailureHandler(err=>{
    busy=false;
    document.querySelectorAll('button,select').forEach(b=>b.disabled=false);
    $('save').textContent='Điền giờ hẹn';
    showMonth(month);
    $('message').className='error';
    $('message').textContent=err.message;
  }).saveZaloPicker(data,text);
};
pick(start);
</script></body></html>`;
}
