// Dán vào dự án riêng tại script.google.com. Bật dịch vụ Google Sheets API (Sheets).
const FILE_ID = 'YOUR_SPREADSHEET_ID';
const TAB_ID = 'YOUR_GID';
const FIRST = 5, CHECK = 28, STATUS = 29;
const TITLE = ['ĐĂNG BÀI', 'TRẠNG THÁI ZALO'];

function target_() {
  const sheet = SpreadsheetApp.openById(FILE_ID).getSheets().find(s => String(s.getSheetId()) === TAB_ID);
  if (!sheet || sheet.isSheetHidden()) throw new Error('Kiểm tra lại file và gid của tab đang hiện.');
  const headers = sheet.getRange('A4:AC4').getDisplayValues()[0];
  if (headers[2].trim() !== 'Mã căn' || !/giá bán chưa vat/i.test(headers[12]) ||
      !/hình căn/i.test(headers[22])) throw new Error('Sai cấu trúc giỏ HVB ở hàng 4.');
  return sheet;
}

function settings_() {
  const p = PropertiesService.getScriptProperties().getProperties();
  const url = (p.WEBHOOK_URL || '').trim(), key = (p.WEBHOOK_SECRET || '').trim();
  if (!/^https:\/\/[a-z0-9.-]+\/webhook\/post$/i.test(url) || !/^[0-9a-f]{64}$/.test(key))
    throw new Error('Kiểm tra WEBHOOK_URL và WEBHOOK_SECRET trong Script Properties.');
  return {url, key, live: p.SEND_LIVE === 'YES'};
}

function callBot_(cfg, action, requestId, row) {
  const body = JSON.stringify({action, requestId, spreadsheetId: FILE_ID, gid: TAB_ID,
    timestamp: Math.floor(Date.now() / 1000), live: cfg.live, row});
  const sig = Utilities.computeHmacSha256Signature(body, cfg.key, Utilities.Charset.UTF_8)
    .map(b => (b & 255).toString(16).padStart(2, '0')).join('');
  let res;
  try {
    res = UrlFetchApp.fetch(cfg.url, {method: 'post', contentType: 'application/json; charset=utf-8',
      headers: {'X-Bot-Signature': sig}, payload: body, followRedirects: false, muteHttpExceptions: true});
  } catch (_) { throw new Error('Không kết nối được webhook. Kiểm tra tunnel.'); }
  const code = res.getResponseCode();
  if (code === 401) throw new Error('Sai khóa hoặc lệch đồng hồ máy bot.');
  if (code === 403) {
    const atBot = /"detail"\s*:\s*"Forbidden"/.test(res.getContentText());
    throw new Error((atBot ? 'Bot từ chối' : 'HTTP 403 trước bot') +
      ' · ' + action + ' · gid ' + TAB_ID + ' · ' + (cfg.live ? 'GỬI THẬT' : 'CHẠY THỬ'));
  }
  if (code === 409) throw new Error('Trùng yêu cầu hoặc dữ liệu đã thay đổi.');
  if (![200, 202].includes(code)) throw new Error('Webhook HTTP ' + code);
  return JSON.parse(res.getContentText());
}

function testWebhook() {
  const cfg = settings_();
  const res = callBot_(cfg, 'PING');
  if (res.state !== 'OK') throw new Error('Webhook chưa sẵn sàng.');
  console.log('Kết nối OK · ' + (cfg.live ? 'GỬI THẬT' : 'Chạy thử') + ' · ' + target_().getName());
}

// Run manually after enabling live sending in the desktop app.
function enableTestBot() {
  const cfg = settings_();
  const check = callBot_({...cfg, live: true}, 'PING');
  if (check.state !== 'OK' || check.live !== true) throw new Error('Bot chưa bật gửi thật.');
  const sheet = target_();
  const edits = ScriptApp.getProjectTriggers().filter(t =>
    t.getHandlerFunction() === 'postOnEdit' && t.getTriggerSourceId() === FILE_ID);
  if (edits.length !== 1) throw new Error('Số trigger postOnEdit của dự án này là ' + edits.length);
  PropertiesService.getScriptProperties().setProperty('SEND_LIVE', 'YES');
  console.log('Đã bật SEND_LIVE · ' + sheet.getName() + ' · 1 trigger');
  testWebhook();
}

function setup() {
  testWebhook();
  if (typeof Sheets === 'undefined') throw new Error('Thêm Google Sheets API trong mục Services.');
  const sheet = target_();
  const header = sheet.getRange(4, CHECK, 1, 2);
  const existing = header.getDisplayValues()[0];
  const fresh = sheet.getRange(4, CHECK, sheet.getMaxRows() - 3, 2).isBlank();
  if (!fresh && existing.join('|') !== TITLE.join('|')) throw new Error('AB hoặc AC có dữ liệu. Dừng để tránh ghi đè.');
  if (fresh) {
    header.setValues([TITLE]).setBackground('#096757').setFontColor('#ffffff')
      .setFontWeight('bold').setHorizontalAlignment('center');
    sheet.setColumnWidth(CHECK, 116);
    sheet.setColumnWidth(STATUS, 285);
  }
  const size = sheet.getMaxRows() - FIRST + 1;
  const range = sheet.getRange(FIRST, CHECK, size, 1);
  range.setDataValidation(SpreadsheetApp.newDataValidation().requireCheckbox().setAllowInvalid(false).build());
  sheet.getRange(FIRST, STATUS, size, 1).setWrap(true);
  const triggers = ScriptApp.getProjectTriggers().filter(t => t.getHandlerFunction() === 'postOnEdit');
  if (!triggers.some(t => t.getTriggerSourceId() === FILE_ID))
    ScriptApp.newTrigger('postOnEdit').forSpreadsheet(FILE_ID).onEdit().create();
  console.log('Đã cài tại ' + sheet.getName() + ' · AB5 trở đi.');
}

function snapshot_(sheet, index) {
  const span = sheet.getRange(index, 1, 1, 24);
  const cells = span.getValues()[0];
  const colors = span.getBackgrounds()[0];
  const text = n => String(cells[n - 1] ?? '').trim();
  const unit = text(3);
  if (!unit || sheet.getRange('C5:C').createTextFinder(unit).matchEntireCell(true).findAll().length !== 1)
    throw new Error('Mã căn trống hoặc trùng.');
  const blocked = [colors[2], colors[23]].some(c => ['#ff0000', '#feff66', '#ffff00'].includes(c.toLowerCase()));
  const rich = sheet.getRange(index, 23).getRichTextValue();
  let photo = rich && rich.getLinkUrl();
  if (!photo && /^https:\/\//.test(text(23))) photo = text(23);
  if (!photo) {
    // Smart chips in column W do not always expose a RichTextValue link.
    const a1 = "'" + sheet.getName().replace(/'/g, "''") + "'!W" + index;
    const result = Sheets.Spreadsheets.get(FILE_ID, {ranges: [a1],
      fields: 'sheets(data(rowData(values(hyperlink,chipRuns))))'});
    const cell = result.sheets[0].data?.[0]?.rowData?.[0]?.values?.[0] || {};
    const links = (cell.chipRuns || []).map(run => run.chip?.richLinkProperties?.uri).filter(Boolean);
    if (links.length > 1) throw new Error('Cần đúng một link ảnh Drive ở W.');
    photo = links[0] || cell.hyperlink || '';
  }
  return {unit, project: text(2), kind: text(9), area: text(10), building: text(11),
    price: text(13), photo, stock: text(24), blocked: blocked ? 'yes' : 'no'};
}

function postOnEdit(e) {
  const box = e.range, sheet = box.getSheet(), index = box.getRow();
  if (e.source.getId() !== FILE_ID || String(sheet.getSheetId()) !== TAB_ID ||
      box.getColumn() !== CHECK || index < FIRST || box.getNumRows() !== 1 || box.getNumColumns() !== 1 ||
      e.value !== 'TRUE' || e.oldValue === 'TRUE' || box.isChecked() !== true) return;
  if (sheet.getRange(4, CHECK, 1, 2).getDisplayValues()[0].join('|') !== TITLE.join('|')) return;
  const status = sheet.getRange(index, STATUS);
  const id = Utilities.getUuid();
  const marker = 'Webhook ' + id + ' ' + Date.now();
  const code = sheet.getRange(index, 3).getDisplayValue();
  const ownsRow = () => status.getNote() === marker && sheet.getRange(index, 3).getDisplayValue() === code;
  const lock = LockService.getScriptLock();
  lock.waitLock(10000);
  try {
    const active = status.getNote().match(/^Webhook [\da-f-]+ (\d+)$/);
    if (!box.isChecked() || (active && Date.now() - Number(active[1]) < 360000)) return;
    status.setNote(marker).setValue('Đang tiếp nhận…');
    SpreadsheetApp.flush();
  } finally { lock.releaseLock(); }
  let result = 'Chưa có kết quả. Kiểm tra bot.', confirmed = false;
  try {
    const cfg = settings_();
    const row = snapshot_(sheet, index);
    if (!ownsRow() || row.unit !== code.trim()) throw new Error('Dòng vừa thay đổi.');
    const deadline = Date.now() + 240000;
    let action = 'POST_UNIT', failures = 0;
    while (Date.now() < deadline) {
      if (!confirmed && (!ownsRow() || !box.isChecked())) throw new Error('Đã hủy trước khi gửi.');
      let response;
      try {
        response = callBot_(cfg, action, id, action === 'STATUS' ? undefined : row);
        failures = 0;
      } catch (err) {
        if (++failures >= 3 || !/kết nối|HTTP 5/.test(err.message)) throw err;
        Utilities.sleep(3000 * failures);
        continue;
      }
      if (['TESTED', 'SENT', 'ERROR', 'REVIEW'].includes(response.state)) {
        result = response.detail;
        break;
      }
      action = 'STATUS';
      if (response.state === 'READY' && !confirmed) {
        if (JSON.stringify(snapshot_(sheet, index)) !== JSON.stringify(row) || !ownsRow() || !box.isChecked())
          throw new Error('Dòng thay đổi. Đã hủy gửi.');
        confirmed = true;
        action = 'CONFIRM';
        continue;
      }
      if (ownsRow()) {
        status.setValue(confirmed ? 'Đang gửi…' : 'Đang xử lý…');
        SpreadsheetApp.flush();
      }
      Utilities.sleep(2500);
    }
  } catch (err) {
    result = confirmed ? 'Chưa rõ kết quả. Kiểm tra nhóm trước khi thử lại.' : 'Lỗi · ' + err.message.slice(0, 150);
  } finally {
    if (ownsRow()) {
      status.setValue(result + ' · ' + Utilities.formatDate(new Date(), 'Asia/Ho_Chi_Minh', 'HH:mm dd/MM'));
      box.uncheck();
      status.clearNote();
    }
  }
}
