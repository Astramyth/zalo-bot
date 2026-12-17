// Dán vào dự án riêng tại script.google.com. Bật dịch vụ Google Sheets API (Sheets).
const FILE_ID = 'YOUR_SPREADSHEET_ID';
const TAB_ID = 'YOUR_GID';
const OTHER_TABS = [];
const TARGETS = [[FILE_ID, TAB_ID], ...OTHER_TABS];
const POST_FIELDS = ['Tiêu đề', 'CSBH', 'Ưu đãi', 'Mô tả', 'Liên hệ'];
const FIRST_FIELD = 28, CHECK = FIRST_FIELD + POST_FIELDS.length, STATUS = CHECK + 1, WHEN = CHECK + 2;
const TITLE = ['ĐĂNG BÀI', 'TRẠNG THÁI ZALO'];
const WHEN_TITLE = 'HẸN GIỜ ĐĂNG', VN = 'Asia/Ho_Chi_Minh';

function target_([fileId, gid]) {
  const sheet = SpreadsheetApp.openById(fileId).getSheets().find(s => String(s.getSheetId()) === gid);
  if (!sheet || sheet.isSheetHidden()) throw new Error('Kiểm tra lại file và gid của tab đang hiện.');
  return {sheet, fileId, layout: layout_(sheet)};
}

function layout_(sheet) {
  const rows = sheet.getRange('A1:AA10').getDisplayValues();
  for (const header of [4, 8, 9]) {
    const names = rows[header - 1].map(v => v.normalize('NFC').trim().replace(/\s+/g, ' ').toLowerCase());
    if (names[1] !== 'phân khu' || names[2] !== 'mã căn') continue;
    const col = re => names.findIndex(name => re.test(name));
    const kind = col(/^loại căn$/), area = col(/^dt (đất|tim)$/);
    const price = col(/^giá bán chưa vat\b/), photo = col(/^hình căn\b/), stock = col(/^giỏ$/);
    const areaType = names[area] === 'dt tim' ? 'tim' : 'land';
    const building = col(/^dt xd$/), net = col(/^dt (tt|thông thủy|thông thuỷ)$/);
    if ([kind, area, price, photo, stock].includes(-1) || (areaType === 'land' ? building < 0 : net < 0)) break;
    return {header, kind, area, areaType, building, price, photo, stock, net};
  }
  throw new Error('Kiểm tra tiêu đề giỏ hàng tại hàng 4, 8 hoặc 9.');
}

function settings_() {
  const p = PropertiesService.getScriptProperties().getProperties();
  const url = (p.WEBHOOK_URL || '').trim(), key = (p.WEBHOOK_SECRET || '').trim();
  if (!/^https:\/\/[a-z0-9.-]+\/webhook\/post$/i.test(url) || !/^[0-9a-f]{64}$/.test(key))
    throw new Error('Kiểm tra WEBHOOK_URL và WEBHOOK_SECRET trong Script Properties.');
  return {url, key, live: p.SEND_LIVE === 'YES'};
}

function callBot_(cfg, action, requestId, row) {
  const {spreadsheetId, gid} = cfg;
  const body = JSON.stringify({action, requestId, spreadsheetId, gid, planDue: cfg.planDue,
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
      ' · ' + action + ' · gid ' + gid + ' · ' + (cfg.live ? 'GỬI THẬT' : 'CHẠY THỬ'));
  }
  if (code === 409) throw new Error('Trùng yêu cầu hoặc dữ liệu đã thay đổi.');
  if (![200, 202].includes(code)) throw new Error('Webhook HTTP ' + code);
  return JSON.parse(res.getContentText());
}

function testWebhook() {
  return checkTargets_(settings_());
}

function checkTargets_(cfg) {
  return TARGETS.map(([spreadsheetId, gid]) => {
    const res = callBot_({...cfg, spreadsheetId, gid}, 'PING');
    if (res.state !== 'OK' || res.live !== cfg.live) throw new Error('Webhook chưa sẵn sàng.');
    const target = target_([spreadsheetId, gid]);
    console.log('Kết nối OK · ' + (cfg.live ? 'GỬI THẬT' : 'Chạy thử') + ' · ' + target.sheet.getName());
    return target;
  });
}

// Run manually after enabling live sending in the desktop app.
function enableTestBot() {
  checkTargets_({...settings_(), live: true});
  const edits = ScriptApp.getProjectTriggers().filter(t => t.getHandlerFunction() === 'postOnEdit');
  for (const fileId of new Set(TARGETS.map(t => t[0]))) {
    if (edits.filter(t => t.getTriggerSourceId() === fileId).length !== 1)
      throw new Error('Cần đúng một trigger postOnEdit cho mỗi file.');
  }
  PropertiesService.getScriptProperties().setProperty('SEND_LIVE', 'YES');
  console.log('Đã bật SEND_LIVE · ' + TARGETS.length + ' tab');
}

function setup() {
  if (typeof Sheets === 'undefined') throw new Error('Thêm Google Sheets API trong mục Services.');
  const targets = testWebhook();
  for (const target of targets) setupTab_(target);
  const triggers = ScriptApp.getProjectTriggers().filter(t => t.getHandlerFunction() === 'postOnEdit');
  for (const id of new Set(targets.map(t => t.fileId))) {
    if (!triggers.some(t => t.getTriggerSourceId() === id))
      ScriptApp.newTrigger('postOnEdit').forSpreadsheet(id).onEdit().create();
  }
  installClock_();
}

function installClock_() {
  if (!ScriptApp.getProjectTriggers().some(t => t.getHandlerFunction() === 'processSchedules'))
    ScriptApp.newTrigger('processSchedules').timeBased().everyMinutes(1).create();
}

function setupSchedules() {
  for (const pair of TARGETS) {
    const {sheet, layout} = target_(pair);
    if (sheet.getRange(layout.header, CHECK, 1, 2).getDisplayValues()[0].join('|') !== TITLE.join('|'))
      throw new Error('Chưa cài AG–AH tại ' + sheet.getName());
    setupTime_(sheet, layout.header);
  }
  installClock_();
}

function setupTime_(sheet, header) {
  if (sheet.getMaxColumns() < WHEN) sheet.insertColumnAfter(STATUS);
  const size = sheet.getMaxRows() - header;
  const range = sheet.getRange(header, WHEN, size + 1, 1);
  if (sheet.getRange(header, WHEN).getDisplayValue() !== WHEN_TITLE) {
    if (!range.isBlank() || range.isPartOfMerge() || range.getNotes().some(r => r[0]) ||
        range.getDataValidations().some(r => r[0])) sheet.insertColumnBefore(WHEN);
    if (!sheet.getRange(header, WHEN, size + 1, 1).isBlank()) throw new Error('AI đang có dữ liệu.');
    sheet.getRange(header, WHEN).setValue(WHEN_TITLE).setBackground('#096757').setFontColor('#ffffff')
      .setFontWeight('bold').setHorizontalAlignment('center').setFontSize(11).setWrap(true)
      .setNote('Giờ Việt Nam · dd/MM/yyyy HH:mm. Để trống rồi tích AG để đăng ngay. Bỏ tích AG để hủy lịch.');
  }
  sheet.showColumns(WHEN);
  sheet.setColumnWidth(WHEN, 195);
  sheet.getRange(header + 1, WHEN, size, 1).setNumberFormat('@').setFontSize(11).setHorizontalAlignment('center');
  console.log(sheet.getName() + ' · AI' + (header + 1));
}

// Insert once, preserving existing checkboxes, notes, times and columns to the right.
function setupPostFields() {
  locked_(() => {
    const targets = TARGETS.map(target_);
    for (const {sheet, layout} of targets) {
      const h = layout.header;
      const current = sheet.getRange(h, FIRST_FIELD, 1, 3).getDisplayValues()[0];
      if (current.join('|') === [...TITLE, WHEN_TITLE].join('|')) {
        const range = sheet.getRange(h+1, FIRST_FIELD, sheet.getMaxRows()-h, 2);
        if (range.getValues().some(r => r[0] === true) ||
            range.getNotes().some(r => /^(Webhook |Lịch )/.test(r[1])))
          throw new Error('Còn lệnh đăng hoặc lịch chờ tại ' + sheet.getName());
      } else if (!hasPostFields_(sheet, h) ||
          sheet.getRange(h, CHECK, 1, 3).getDisplayValues()[0].join('|') !== [...TITLE, WHEN_TITLE].join('|')) {
        throw new Error('Kiểm tra cột đăng bài tại ' + sheet.getName());
      }
    }
    for (const {sheet, layout} of targets) {
      setupFields_(sheet, layout.header);
      console.log(sheet.getName() + ' · ' + sheet.getRange(layout.header, FIRST_FIELD, 1, 8).getDisplayValues()[0].join(' | '));
    }
  });
}

function hasPostFields_(sheet, h) {
  return sheet.getMaxColumns() >= CHECK-1 &&
    sheet.getRange(h, FIRST_FIELD, 1, POST_FIELDS.length).getDisplayValues()[0].join('|') === POST_FIELDS.join('|');
}

function setupFields_(sheet, h) {
  if (hasPostFields_(sheet, h)) return;
  if (sheet.getMaxColumns() < FIRST_FIELD) sheet.insertColumnsAfter(sheet.getMaxColumns(), FIRST_FIELD-sheet.getMaxColumns());
  const existing = sheet.getRange(h, FIRST_FIELD).getDisplayValue();
  if (existing && existing !== TITLE[0]) throw new Error('Kiểm tra cột AB tại ' + sheet.getName());
  sheet.insertColumnsBefore(FIRST_FIELD, POST_FIELDS.length);
  const n = sheet.getMaxRows() - h;
  const fields = sheet.getRange(h, FIRST_FIELD, n+1, POST_FIELDS.length);
  // Newly inserted columns can inherit FALSE values from the adjacent checkboxes.
  fields.clearDataValidations().clearContent().setNumberFormat('@').setWrap(true);
  sheet.showColumns(FIRST_FIELD, POST_FIELDS.length);
  [220,220,200,280,200].forEach((w,i) => sheet.setColumnWidth(FIRST_FIELD+i,w));
  sheet.getRange(h+1, FIRST_FIELD, n, POST_FIELDS.length).setHorizontalAlignment('left')
    .setVerticalAlignment('middle').setFontWeight('normal').setFontColor('#172f46').setBackground('#f2f8fc');
  sheet.getRange(h, FIRST_FIELD, 1, POST_FIELDS.length).setValues([POST_FIELDS])
    .setBackground('#215578').setFontColor('#ffffff').setFontWeight('bold').setHorizontalAlignment('center')
    .setNotes([POST_FIELDS.map(name => name === 'Tiêu đề' ? 'Để trống để bot tự tạo tiêu đề 🔥 SIÊU HOT theo loại căn và phân khu.'
      : (name === 'CSBH' ? 'Chính sách bán hàng' : name) + ' · Không bắt buộc. Bỏ trống để ẩn trong tin Zalo.')]);
  if (sheet.getMaxColumns() >= WHEN && sheet.getRange(h, WHEN).getDisplayValue() === WHEN_TITLE) {
    sheet.getRange(h, WHEN).setNote('Giờ Việt Nam · dd/MM/yyyy HH:mm. Để trống rồi tích AG để đăng ngay. Bỏ tích AG để hủy lịch.');
    if (typeof zaloAdRule_ === 'function') {
      const times = sheet.getRange(h+1, WHEN, n, 1);
      const rules = times.getDataValidations(), rule = zaloAdRule_();
      for (const row of rules) {
        if (row[0]?.getCriteriaType() === SpreadsheetApp.DataValidationCriteria.CHECKBOX &&
            row[0].getCriteriaValues()[0] === ZALO_CHOOSE) row[0] = rule;
      }
      times.setDataValidations(rules);
    }
  }
}

function setupTab_({sheet, layout}) {
  setupFields_(sheet, layout.header);
  if (sheet.getMaxColumns() < WHEN) sheet.insertColumnsAfter(sheet.getMaxColumns(), WHEN-sheet.getMaxColumns());
  const first = layout.header + 1;
  const header = sheet.getRange(layout.header, CHECK, 1, 2);
  const existing = header.getDisplayValues()[0];
  const size = sheet.getMaxRows() - layout.header;
  const fresh = sheet.getRange(layout.header, CHECK, size + 1, 2).isBlank();
  if (!fresh && existing.join('|') !== TITLE.join('|')) throw new Error('AG hoặc AH có dữ liệu. Dừng để tránh ghi đè.');
  if (fresh) {
    sheet.showColumns(CHECK, 2);
    header.setValues([TITLE]).setBackground('#096757').setFontColor('#ffffff')
      .setFontWeight('bold').setHorizontalAlignment('center');
    sheet.setColumnWidth(CHECK, 116);
    sheet.setColumnWidth(STATUS, 285);
  }
  const range = sheet.getRange(first, CHECK, size, 1);
  range.setDataValidation(SpreadsheetApp.newDataValidation().requireCheckbox().setAllowInvalid(false).build());
  sheet.getRange(first, STATUS, size, 1).setWrap(true);
  setupTime_(sheet, layout.header);
  console.log('Đã cài tại ' + sheet.getName() + ' · AG' + first + ' trở đi.');
}

function postFields_(sheet, span) {
  const keys = ['title', 'policy', 'promotion', 'description', 'contact'];
  const values = span.getDisplayValues()[0].slice(FIRST_FIELD-1, CHECK-1);
  const fields = Object.fromEntries(keys.map((key, i) => [key, values[i]]));
  if (!values.some(v => v.trim())) return fields;

  const rich = span.getRichTextValues()[0].slice(FIRST_FIELD-1, CHECK-1);
  const styles = {};
  let theme, cellStyles;
  function segment(text, style) {
    let color = style.getForegroundColorObject();
    if (color && String(color.getColorType()) === 'THEME') {
      theme = theme || sheet.getParent().getSpreadsheetTheme();
      color = theme && theme.getConcreteColor(color.asThemeColor().getThemeColorType());
    }
    const hex = color && String(color.getColorType()) === 'RGB'
      ? color.asRgbColor().asHexString().toLowerCase() : '';
    // Python slices count Unicode code points, including emoji.
    return [Array.from(text).length, !!style.isBold(), hex === '#000000' ? '' : hex];
  }
  rich.forEach((cell, i) => {
    if (!values[i].trim()) return;
    let runs;
    if (cell && cell.getText() === values[i]) {
      runs = cell.getRuns().map(run => segment(run.getText(), run.getTextStyle()));
    } else {
      // Preserve display formatting (such as leading zeros) for numeric cells.
      cellStyles = cellStyles || span.getTextStyles()[0];
      runs = [segment(values[i], cellStyles[FIRST_FIELD-1+i])];
    }
    if (runs.some(([, bold, color]) => bold || color)) styles[keys[i]] = runs;
  });
  if (Object.keys(styles).length) fields.styles = styles;
  return fields;
}

function snapshot_(sheet, index, layout = layout_(sheet)) {
  const span = sheet.getRange(index, 1, 1, CHECK - 1);
  const cells = span.getValues()[0];
  const colors = span.getBackgrounds()[0];
  const text = n => String(cells[n] ?? '').trim();
  const unit = text(2);
  if (!unit || sheet.getRange('C' + (layout.header + 1) + ':C').createTextFinder(unit).matchEntireCell(true).findAll().length !== 1)
    throw new Error('Mã căn trống hoặc trùng.');
  const flags = [colors[2], colors[layout.stock]].map(c => c.toLowerCase());
  const blocked = flags.some(c => ['#ff0000', '#feff66', '#ffff00'].includes(c));
  let stock = text(layout.stock);
  if (layout.areaType === 'tim') {
    // VHGP uses a stock date on colored rows. White means "Check Admin".
    if (flags.includes('#ffffff') && !/^(còn hàng|còn trống|đang bán)$/i.test(stock)) stock = 'Check Admin';
    else if (flags.every(c => ['#fbe3d5', '#fce5cd', '#00ff00'].includes(c)) &&
             (cells[layout.stock] instanceof Date || /^\d{1,2}\/\d{1,2}\/\d{2,4}$/.test(stock))) stock = '';
  }
  const image = sheet.getRange(index, layout.photo + 1);
  const rich = image.getRichTextValue();
  let photo = rich && rich.getLinkUrl();
  if (!photo && /^https:\/\//.test(text(layout.photo))) photo = text(layout.photo);
  if (!photo) {
    // Drive smart chips do not always expose a RichTextValue link.
    const a1 = "'" + sheet.getName().replace(/'/g, "''") + "'!" + image.getA1Notation();
    const result = Sheets.Spreadsheets.get(sheet.getParent().getId(), {ranges: [a1],
      fields: 'sheets(data(rowData(values(hyperlink,chipRuns))))'});
    const cell = result.sheets[0].data?.[0]?.rowData?.[0]?.values?.[0] || {};
    const links = (cell.chipRuns || []).map(run => run.chip?.richLinkProperties?.uri).filter(Boolean);
    if (links.length > 1) throw new Error('Cần đúng một link Drive ở cột Hình căn.');
    photo = links[0] || cell.hyperlink || '';
  }
  if (!hasPostFields_(sheet, layout.header)) throw new Error('Kiểm tra tiêu đề AB–AF.');
  return {unit, project: text(1), kind: text(layout.kind), area: text(layout.area), areaType: layout.areaType,
    building: text(layout.building), net: text(layout.net), price: text(layout.price),
    ...postFields_(sheet, span), photo, stock,
    loans: layout.areaType === 'tim' || /VHHVB/i.test(sheet.getParent().getName()) ? 'yes' : 'no',
    blocked: blocked ? 'yes' : 'no'};
}

function vietnamTime_(seconds) {
  return Utilities.formatDate(new Date(seconds * 1000), VN, 'dd/MM/yyyy HH:mm');
}

function readTime_(cell) {
  if (cell.isBlank()) return 0;
  const raw = cell.getDisplayValue().trim();
  const parts = /^(\d{1,2})\/(\d{1,2})\/(\d{4})\s+(\d{1,2}):(\d{2})$/.exec(raw);
  if (parts && !cell.getFormula()) {
    const [,d,m,y,h,min] = parts.map(Number);
    const date = new Date(Date.UTC(y,m-1,d,h,min));
    if (date.getUTCFullYear() === y && date.getUTCMonth() === m-1 && date.getUTCDate() === d &&
        date.getUTCHours() === h && date.getUTCMinutes() === min) return date.getTime()/1000 - 7*3600;
  }
  throw new Error('Nhập AI theo dd/MM/yyyy HH:mm (giờ Việt Nam).');
}

function locked_(fn) {
  const lock = LockService.getScriptLock();
  lock.waitLock(25000);
  try { return fn(); }
  finally {
    try { SpreadsheetApp.flush(); }
    finally { lock.releaseLock(); }
  }
}

function controls_(sheet, index, layout, cfg) {
  const titles = sheet.getRange(layout.header, CHECK, 1, 3).getDisplayValues()[0];
  if (index <= layout.header || titles.join('|') !== [...TITLE, WHEN_TITLE].join('|')) return null;
  return {sheet, index, layout, cfg, box: sheet.getRange(index, CHECK), status: sheet.getRange(index, STATUS),
    when: sheet.getRange(index, WHEN), code: sheet.getRange(index, 3).getDisplayValue().trim()};
}

function closePlan_(cfg, id, state, detail) {
  callBot_(cfg, 'CLOSE_PLAN', id, {state, detail});
}

function schedule_(ctx, id, due) {
  const {sheet, index, code, cfg, status} = ctx;
  if (due <= Date.now()/1000) throw new Error('Quá hạn · Chọn thời gian trong tương lai.');
  const props = PropertiesService.getScriptProperties();
  props.setProperty('SCHEDULE_ACTIVE', Utilities.getUuid());
  const res = callBot_(cfg, 'PLAN', id, {unit:code, index, tab:sheet.getName(), due});
  if (res.state !== 'PLANNED') throw new Error(res.detail || 'Không lưu được lịch.');
  status.setNote('Lịch ' + id + ' ' + due).setValue('🕒 Đã lên lịch · ' + vietnamTime_(due));
}

// AI is a launcher only while empty. The custom checked value can never be
// parsed as a date or mistaken for a blank immediate-send request.
function setupZaloButtons() {
  if (typeof openZaloPickerForRow_ !== 'function')
    throw new Error('Thêm ZaloPicker.gs vào dự án xử lý postOnEdit trước.');
  for (const pair of TARGETS) {
    const {sheet, layout:{header}} = target_(pair);
    const title = sheet.getRange(header, WHEN);
    if (title.getValue() !== WHEN_TITLE) throw new Error('Kiểm tra AI tại ' + sheet.getName());
    const count = sheet.getLastRow() - header;
    if (count < 1) continue;
    const cells = sheet.getRange(header+1, WHEN, count, 1);
    const codes = sheet.getRange(header+1, 3, count, 1).getDisplayValues();
    const values = cells.getValues(), formulas = cells.getFormulas(), rules = cells.getDataValidations();
    const button = zaloAdRule_();
    let added = 0;
    for (let i=0; i<count; i++) {
      if (codes[i][0].trim() && !rules[i][0] && !formulas[i][0] && values[i][0] === '') {
        rules[i][0] = button;
        added++;
      }
    }
    if (added) cells.setDataValidations(rules);
    title.setNote('Bấm ô vuông bên dưới để chọn ngày và giờ Việt Nam. Chờ AI hiện giờ rồi tích AG để hẹn. Để trống AI và tích AG để đăng ngay.');
    console.log(sheet.getName() + ' · Thêm ' + added + ' nút AI');
  }
}

function postOnEdit(e) {
  const cell = e.range, sheet = cell.getSheet(), index = cell.getRow(), column = cell.getColumn();
  const spreadsheetId = e.source.getId(), gid = String(sheet.getSheetId());
  if (!TARGETS.some(([id, tab]) => id === spreadsheetId && tab === gid) ||
      ![CHECK, WHEN].includes(column) || cell.getNumRows() !== 1 || cell.getNumColumns() !== 1) return;
  const ctx = controls_(sheet, index, layout_(sheet), {...settings_(), spreadsheetId, gid});
  if (!ctx) return;
  if (column === WHEN && typeof zaloAdEdit_ === 'function' && zaloAdEdit_(ctx)) return;
  const job = locked_(() => {
    const {box, status, when, cfg} = ctx;
    const note = status.getNote();
    const scheduled = note.match(/^Lịch ([\da-f-]+) (\d+)$/);
    const id = scheduled ? scheduled[1] : Utilities.getUuid();
    const active = note.match(/^Webhook [\da-f-]+ (\d+)$/);
    if (active && Date.now() - Number(active[1]) < 360000) return;
    if (column === WHEN && !scheduled) return;
    const checked = box.isChecked() === true;
    if (column === CHECK && (e.value === 'TRUE') !== checked) return;
    if (!checked && !scheduled) return;
    if (column === CHECK && checked && (scheduled || e.oldValue === 'TRUE')) return;
    try {
      if (!checked || (scheduled && when.isBlank())) {
        box.uncheck();
        closePlan_(cfg, id, 'CANCELLED', 'Đã hủy trên Sheet.');
        status.clearNote().setValue('Đã hủy lịch');
        return;
      }
      const due = readTime_(when);
      if (due) {
        schedule_(ctx, id, due);
        return;
      }
      return claim_(ctx, id, 0);
    } catch (err) {
      box.uncheck();
      status.setValue('Lỗi · ' + err.message.slice(0,150));
      if (scheduled) {
        closePlan_(cfg, id, 'ERROR', err.message);
        status.clearNote();
      }
    }
  });
  if (job) deliver_(job);
}

function claim_(ctx, id, due) {
  const marker = 'Webhook ' + id + ' ' + Date.now();
  ctx.status.setNote(marker).setValue('Đang tiếp nhận…');
  return {...ctx, id, marker, due};
}

function processSchedules() {
  const props = PropertiesService.getScriptProperties();
  const token = props.getProperty('SCHEDULE_ACTIVE');
  if (!token) return;
  const start = Date.now();
  const lease = locked_(() => {
    if (Number(props.getProperty('SCHEDULE_BUSY')) > start) return false;
    props.setProperty('SCHEDULE_BUSY', String(start + 360000));
    return true;
  });
  if (!lease) return;
  try {
    const cfg = {...settings_(), spreadsheetId:FILE_ID, gid:TAB_ID};
    const batch = callBot_(cfg, 'POLL', Utilities.getUuid());
    if (batch.active === 0) locked_(() => {
      if (props.getProperty('SCHEDULE_ACTIVE') === token) props.deleteProperty('SCHEDULE_ACTIVE');
    });
    for (const plan of batch.plans) {
      if (Date.now() - start > 90000) break;
      try {
        const job = locked_(() => scheduledRow_(plan, cfg));
        if (job) deliver_(job);
      } catch (err) { console.warn(plan.unit + ' · ' + err.message); }
    }
  } finally { props.deleteProperty('SCHEDULE_BUSY'); }
}

function scheduledRow_(plan, settings) {
  const pair = TARGETS.find(t => t.join('/') === plan.source);
  if (!pair) return;
  const cfg = {...settings, spreadsheetId:pair[0], gid:pair[1]};
  const {sheet, layout} = target_(pair);
  const prefix = 'Lịch ' + plan.id + ' ';
  const note = prefix + plan.due;
  if (!hasPostFields_(sheet, layout.header)) return;
  let index = plan.idx;
  if (index > sheet.getMaxRows() || sheet.getRange(index, STATUS).getNote() !== note) {
    const notes = sheet.getRange(layout.header+1, STATUS, sheet.getMaxRows()-layout.header, 1).getNotes();
    const offset = notes.findIndex(r => r[0].startsWith(prefix));
    if (offset < 0) return closePlan_(cfg, plan.id, 'CANCELLED', 'Dòng đã đổi hoặc hủy lịch.');
    index = layout.header + 1 + offset;
  }
  const ctx = controls_(sheet, index, layout, cfg);
  if (!ctx || ctx.status.getNote() !== note) return;
  const {box, status, when, code} = ctx;
  const finish = (state, detail) => {
    closePlan_(cfg, plan.id, state, detail);
    box.uncheck();
    status.clearNote().setValue(detail);
  };
  if (!box.isChecked() || plan.wanted === 0) return finish('CANCELLED', 'Đã hủy lịch');
  if (code !== plan.unit) return finish('ERROR', 'Mã căn đã thay đổi. Không gửi.');
  let due;
  try { due = readTime_(when); }
  catch (err) { return finish('ERROR', err.message); }
  if (due !== plan.due) return finish('CANCELLED', 'Giờ hẹn đã thay đổi. Tích lại để đặt lịch.');
  if (plan.state === 'EXPIRED') return finish('MISSED', 'Quá hạn · Chưa gửi. Vui lòng đặt lại giờ.');
  if (plan.wanted !== null) {
    if (plan.wanted <= Date.now()/1000) return finish('MISSED', 'Quá hạn · Chọn lại giờ.');
    schedule_(ctx, plan.id, plan.wanted);
    when.setValue(vietnamTime_(plan.wanted));
    return;
  }
  if (plan.state === 'DUE' && due <= Date.now()/1000) return claim_(ctx, plan.id, due);
}

function deliver_({sheet, index, layout, box, status, when, code, marker, cfg, id, due}) {
  const ownsRow = () => status.getNote() === marker && sheet.getRange(index, 3).getDisplayValue().trim() === code;
  const current = () => ownsRow() && box.isChecked() && readTime_(when) === due;
  if (due) cfg.planDue = due;
  let accepted = false, sent = false;
  let result = 'Chưa có kết quả. Kiểm tra bot.', confirmed = false;
  try {
    const row = snapshot_(sheet, index, layout);
    if (!ownsRow() || row.unit !== code.trim()) throw new Error('Dòng vừa thay đổi.');
    const deadline = Date.now() + 240000;
    let action = 'POST_UNIT', failures = 0;
    while (Date.now() < deadline) {
      if (!confirmed && !current()) throw new Error('Đã hủy trước khi gửi.');
      let response;
      try {
        response = callBot_(cfg, action, id, action === 'STATUS' ? undefined : row);
        if (response.state !== 'ERROR') accepted = true;
        failures = 0;
      } catch (err) {
        if (++failures >= 3 || !/kết nối|HTTP 5/.test(err.message)) throw err;
        Utilities.sleep(3000 * failures);
        continue;
      }
      if (['TESTED', 'SENT', 'ERROR', 'REVIEW'].includes(response.state)) {
        sent = response.state === 'SENT';
        result = (sent ? '✅ ' : '') + response.detail;
        break;
      }
      action = 'STATUS';
      if (response.state === 'READY' && !confirmed) {
        if (JSON.stringify(snapshot_(sheet, index)) !== JSON.stringify(row) || !current())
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
      status.setValue(result + ' · ' + Utilities.formatDate(new Date(), VN, 'HH:mm dd/MM'));
      box.uncheck();
      if (sent && due) {
        try {
          if (readTime_(when) === due) {
            when.clearContent();
            if (typeof restoreZaloAd_ === 'function') restoreZaloAd_(when);
          }
        } catch (_) { /* Keep a newer edit. */ }
      }
      status.clearNote();
    }
    if (due && !accepted) closePlan_(cfg, id, 'ERROR', result);
  }
}
