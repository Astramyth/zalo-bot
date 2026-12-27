'use strict';
const $ = selector => document.querySelector(selector);
const paths = {
  send: 'M21 3 3 10l8 3 3 8z M11 13 21 3',
  home: 'M3 3h7v10H3z M14 3h7v6h-7z M3 17h7v4H3z M14 13h7v8h-7z',
  calendar: 'M5 5h14q2 0 2 2v12q0 2-2 2H5q-2 0-2-2V7q0-2 2-2z M3 10h18 M8 3v4m8-4v4 M8 14h1m3 0h1m3 0h1m-9 3h1m3 0h1',
  history: 'M3 5v5h5 M3 10a9 9 0 1 1 2 8 M12 7v5l3 2',
  plug: 'M9 3v5m6-5v5M5 8h14M7 8v4a5 5 0 0 0 10 0V8M12 17v4',
  user: 'M16 7a4 4 0 1 1-8 0 4 4 0 1 1 8 0 M4 21v-2q0-5 8-5t8 5v2',
  exit: 'M10 4H4v16h6m-1-8h12m-5-5 5 5-5 5',
  refresh: 'M20 4v6h-6 M4 20v-6h6 M20 10a8 8 0 0 0-15-2 M4 14a8 8 0 0 0 15 2',
  sheet: 'M5 2h10l4 4v16H5z M14 2v5h5M8 11h8v7H8zM8 14.5h8M12 11v7',
  chat: 'M5 17a9 9 0 1 1 4 3l-6 1z M8 11h8m-8 4h5',
  next: 'M4 12h16m-6-6 6 6-6 6',
  plus: 'M12 4v16M4 12h16', x: 'M6 6l12 12m0-12L6 18',
  check: 'M4 12l6 6L20 6', alert: 'M12 8v5m0 3v.1M3 12a9 9 0 1 1 18 0 9 9 0 1 1-18 0',
  clock: 'M12 6v6l4 2M3 12a9 9 0 1 1 18 0 9 9 0 1 1-18 0',
};
const icon = name => `<svg width="19" height="19" viewBox="0 0 24 24" aria-hidden="true"><path d="${paths[name]}" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>`;
document.querySelectorAll('[data-icon]').forEach(el => el.innerHTML = icon(el.dataset.icon));
const esc = value => String(value ?? '').replace(/[&<>"']/g, c =>
  ({'&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'})[c]);
const labels = {
  SENT:'Đã gửi', ERROR:'Lỗi', REVIEW:'Cần kiểm tra', PLANNED:'Đã lên lịch', DUE:'Đến giờ',
  CANCELLED:'Đã hủy', TESTED:'Thử OK', SENDING:'Đang gửi', READY:'Chờ xác nhận',
  QUEUED:'Đang chờ', MISSED:'Quá hạn', EXPIRED:'Quá hạn', off:'Đã tắt', live:'Gửi thật',
  test:'Chạy thử', lost:'Mất kết nối', OK:'Đã xác minh', EDIT:'Chờ đổi giờ', CANCEL:'Chờ hủy',
};
const tones = {SENT:'mint', OK:'mint', ERROR:'red', REVIEW:'amber', PLANNED:'purple', DUE:'purple',
  TESTED:'blue', SENDING:'blue', QUEUED:'blue', READY:'blue', MISSED:'red', EXPIRED:'red',
  live:'mint', test:'blue', lost:'red', EDIT:'amber', CANCEL:'amber'};
const badge = (key, label=labels[key]) => `<span class="badge ${tones[key] || 'gray'}">${esc(label || key)}</span>`;
const iso = seconds => new Date((seconds + 7*3600)*1000).toISOString();
function stamp(seconds, full=false) {
  if (!seconds) return 'Chưa nhận';
  const s = iso(seconds);
  return `${s.slice(8,10)}/${s.slice(5,7)} ${s.slice(11, full ? 19 : 16)}`;
}
const sheet = (id,gid,range='') => `https://docs.google.com/spreadsheets/d/${encodeURIComponent(id)}/edit#gid=${encodeURIComponent(gid)}${range}`;
const groupNames = book => Array.isArray(book.group) ? book.group : [book.group || ''];
const lines = text => esc(text).replaceAll('\n','<br>');
const dialog = $('dialog');
let data, page, requestNumber = 0, toastTimer, onSubmit, onClose;
function notify(text) {
  clearTimeout(toastTimer);
  $('#toast').textContent = text;
  $('#toast').hidden = false;
  toastTimer = setTimeout(() => $('#toast').hidden = true, 4500);
}
function signedOut() {
  requestNumber++;
  data = null;
  dialog.close();
  $('#console').hidden = true;
  $('#content').replaceChildren();
  $('#content').html = null;
  $('#fields').replaceChildren();
  $('#welcome').hidden = false;
}
async function api(name, body, raw=false) {
  const response = await fetch('/api/' + name, body === undefined ? {} :
    {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)});
  if (!response.ok) {
    if (response.status === 401 && name !== 'login') signedOut();
    const detail = (await response.json().catch(() => ({}))).detail;
    throw new Error(detail || 'Không kết nối được máy bot. Kiểm tra tunnel rồi thử lại.');
  }
  return raw ? response : response.json();
}
async function refresh() {
  const id = ++requestNumber;
  try {
    const state = await api('state');
    if (id !== requestNumber) return;
    data = state;
    $('#offline').hidden = true;
    $('#welcome').hidden = true;
    $('#console').hidden = false;
    $('#manager').textContent = data.user;
    render();
  } catch (error) {
    if (id !== requestNumber) return;
    if (!data) {
      signedOut();
      $('#login-error').textContent = error.message;
    } else {
      $('#offline').hidden = false;
      $('#offline').textContent = 'Chưa cập nhật được trạng thái. ' + error.message;
    }
  }
}
$('#login').onsubmit = async e => {
  e.preventDefault();
  $('#login-error').textContent = '';
  $('#login button').disabled = true;
  try {
    await api('login', Object.fromEntries(new FormData(e.target)));
    e.target.reset();
    await refresh();
  } catch (error) {
    $('#login-error').textContent = error.message;
  } finally {
    $('#login button').disabled = false;
  }
};
$('#logout').onclick = async () => {
  try { await api('logout', {}); signedOut(); }
  catch (error) { notify(error.message); }
};
$('#reload').onclick = refresh;
const screens = {
  'tong-quan':['Tổng quan', 'Hoạt động hôm nay theo giờ Việt Nam'],
  lich:['Lịch đăng bài', 'Giờ Việt Nam · Lịch sử 7 ngày gần nhất'],
  'nhat-ky':['Nhật ký', '500 lượt đăng gần nhất và thao tác của người quản lý'],
  'ket-noi':['Kết nối', 'Quản lý phiên Zalo, giỏ hàng và nhóm nhận bài'],
};
const filters = {all:'Mọi trạng thái', pending:'Đang chờ', sent:'Đã gửi', errors:'Lỗi và quá hạn',
  review:'Cần kiểm tra', cancelled:'Đã hủy', tests:'Thử OK'};
function navigate() {
  const [slug, filter] = location.hash.slice(1).split('/');
  page = Object.hasOwn(screens, slug) ? slug : 'tong-quan';
  document.querySelectorAll('nav a').forEach(link => link.setAttribute('aria-current', link.hash === '#'+page ? 'page' : 'false'));
  [$('#title').textContent, $('#subtitle').textContent] = screens[page];
  $('#filters').hidden = !['lich','nhat-ky'].includes(page);
  $('#today').hidden = page !== 'nhat-ky';
  $('#today input').checked = Boolean(filter) && page === 'nhat-ky';
  $('#filter').replaceChildren(...Object.entries(filters).map(([key,name]) => new Option(name,key)));
  $('#filter').value = Object.hasOwn(filters,filter) ? filter : 'all';
  $('#search').value = '';
  render();
}
window.onhashchange = navigate;
$('#filters').oninput = () => render();
function matches(entry, state) {
  const filter = $('#filter').value;
  const states = {pending:['PLANNED','DUE'], sent:['SENT'], errors:['ERROR','MISSED','EXPIRED'],
    review:['REVIEW'], cancelled:['CANCELLED'], tests:['TESTED']};
  if (filter !== 'all' && !states[filter].includes(state)) return false;
  if (page === 'nhat-ky' && $('#today input').checked &&
    (!entry.live || iso(data.now).slice(0,10) !== iso(entry.created).slice(0,10))) return false;
  return [entry.unit,entry.target,entry.tab,entry.detail].join(' ').toLowerCase().includes($('#search').value.trim().toLowerCase());
}
function table(headers, rows, empty) {
  if (!rows.length) return `<p class="empty">${empty}</p>`;
  return `<div class="table"><table><thead><tr>${headers.map(h=>`<th>${h}</th>`).join('')}</tr></thead>
    <tbody>${rows.map(row=>`<tr>${row.map((cell,i)=>`<td data-label="${headers[i]}">${cell}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
}
function activity(limit) {
  const entries = limit ? data.recent.slice(0,limit) : data.recent.filter(e=>matches(e,e.state));
  return table(['Thời gian','Mã căn','Nguồn','Nhóm nhận','Trạng thái','Chi tiết'], entries.map(e=>[
    stamp(e.created,true), `<strong>${esc(e.unit || '—')}</strong>`, esc(e.channel),
    e.live ? lines(e.target) : 'Chạy thử', badge(e.state), lines(e.detail || '—'),
  ]), data.recent.length ? 'Không tìm thấy lượt đăng phù hợp.' : 'Chưa có lượt đăng từ Google Sheets.');
}
function plans() {
  return table(['Giờ Việt Nam','Mã căn','Sheet','Nhóm nhận','Trạng thái','Thao tác'],data.plans.filter(p=>matches(p,p.status)).map(p=>{
    const [key,gid] = p.source.split('/');
    const state = p.wanted === null ? p.status : p.wanted ? 'EDIT' : 'CANCEL';
    const editable = ['PLANNED','DUE'].includes(state);
    return [stamp(p.due), `<strong>${esc(p.unit)}</strong>`,
      `<a target="_blank" rel="noreferrer" href="${sheet(key,gid,'&range=C'+Number(p.row_number))}">${esc(p.tab)}</a>`,
      p.live ? lines(p.target) : 'Chạy thử', badge(state) + (p.wanted ? ' '+stamp(p.wanted) : ''),
      editable ? `<div class="row"><button data-action="time" data-id="${esc(p.id)}">Đổi giờ</button><button class="link danger" data-action="cancel" data-id="${esc(p.id)}">Hủy lịch</button></div>` : lines(p.message || 'Chờ đồng bộ')];
  }), data.plans.length ? 'Không có lịch phù hợp.' : 'Chọn một căn trong Google Sheets để hẹn giờ đăng.');
}
function metrics() {
  const items = [
    ['sent','Đã gửi',data.totals.SENT,'mint','check'], ['errors','Lỗi',data.totals.ERROR,'red','x'],
    ['review','Cần kiểm tra',data.totals.REVIEW,'amber','alert'], ['pending','Lịch đang chờ',data.pending,'purple','clock'],
  ];
  return `<div class="metrics">${items.map(([key,label,n,tone,symbol])=>
    `<a href="#${key==='pending'?'lich':'nhat-ky'}/${key}"><span class="tile ${tone}">${icon(symbol)}</span>
    <div>${label}<strong>${n || 0}</strong></div></a>`).join('')}</div>`;
}
function heading(title,extra='') {
  return `<div class="heading row spread"><h2>${title}</h2>${extra}</div>`;
}
function routes(controls) {
  const locked = data.mode !== 'off' || data.busy;
  const button = controls ? `<button data-action="add" ${locked?'disabled':''}>${icon('plus')}Thêm giỏ hàng</button>` : '<a href="#ket-noi">Quản lý</a>';
  const rows = Object.entries(data.books).map(([key,b])=>`<div class="route">
      <span class="tile mint">${icon('sheet')}</span><div><strong>${esc(b.title)}</strong>
      <small>${Object.keys(b.sheets).length} sheet${b.group ? ' · '+groupNames(b).length+' nhóm' : ''}</small></div>
      <span class="arrow">${icon('next')}</span>
      <div class="destinations">${groupNames(b).map(name =>
        `<div class="destination">${icon('chat')}<span>${esc(name || 'Chưa chọn nhóm')}</span></div>`).join('')}</div>
      ${controls ? `<button data-action="edit" data-id="${esc(key)}" ${locked?'disabled':''}>Chỉnh sửa</button>` : ''}
    </div>${controls ? `<div class="sheets">${Object.entries(b.sheets).map(([gid,title])=>
      `<div><a target="_blank" rel="noreferrer" href="${sheet(key,gid)}">${esc(title)}</a><small>${stamp(data.contacts[key+'/'+gid])}</small></div>`).join('')}</div>` : ''}`);
  return `<section>${heading('Giỏ hàng và nhóm nhận',button)}${rows.join('') || '<p class="empty">Thêm giỏ hàng và chọn các sheet được phép đăng trong Kết nối.</p>'}
    ${controls && rows.length ? '<div class="footnote"><a href="/api/script" download>Tải Code.gs</a> cho dự án riêng. <a href="/api/sidebar" download>Tải ZaloSidebar.gs</a> cho bảng bên trong Google Sheets.</div>':''}</section>`;
}

function connections() {
  const controls = page === 'ket-noi';
  const locked = data.mode !== 'off';
  const reason = {account:'Đang kiểm tra phiên…', group:'Đang tìm nhóm…', login:'Đang chờ đăng nhập…'}[data.busy];
  const disabled = data.busy || data.sending ? 'disabled' : '';
  const ready = !disabled && Object.keys(data.books).length;
  const live = ready && data.verified && Object.values(data.books).every(b=>b.group);
  return `<section class="connections">${heading('Trạng thái kết nối')}
    <div class="connection">
      <div class="row spread"><strong>Zalo dùng chung</strong>${data.verified ? badge('OK') : badge('off','Chưa xác minh')}</div>
      <p>${data.verified ? esc(data.account || 'Chưa đọc được tên')+' · '+stamp(data.verified) : 'Kiểm tra phiên đã lưu trên máy bot.'}</p>
      ${controls ? `<div class="row"><button data-action="account" ${disabled}>Kiểm tra phiên</button>
         <button data-action="login" ${disabled || (locked?'disabled':'')}>Đăng nhập QR</button></div>` : ''}
      ${reason || data.result ? `<p class="note" role="status">${esc(reason || data.result)}</p>` : ''}
    </div>
    <div class="connection">
      <div class="row spread"><strong>Webhook</strong>${badge(data.mode)}</div>
      <p>${locked ? 'Lần nhận từ Sheet · '+stamp(data.last) : 'Bot chưa nhận yêu cầu từ Google Sheets.'}</p>
      ${!controls ? '<a href="#ket-noi">Mở kết nối</a>' : locked ?
        `<button data-action="off" ${disabled}>Dừng webhook</button><p>${data.sending ? 'Đang xử lý bài đăng.' : 'Dừng webhook trước khi đổi tài khoản hoặc sửa giỏ hàng.'}</p>` :
        `<div class="row"><button class="primary" data-action="test" ${ready?'':'disabled'}>Chạy thử</button>
          <button data-action="live" ${live?'':'disabled'}>Bật gửi thật</button></div>
          <p>${live ? 'Đối chiếu nhóm và chế độ gửi trong Apps Script.' : 'Cần xác minh Zalo và chọn nhóm cho từng giỏ để gửi thật.'}</p>`}
    </div></section>`;
}
function render() {
  if (!data) return;
  $('#status').innerHTML = badge(data.mode,'Webhook · '+labels[data.mode]);
  let html;
  if (page === 'lich') html = `<section>${plans()}</section>`;
  if (page === 'nhat-ky') html = `<section>${heading('Kết quả đăng bài')}${activity()}</section>
    <section>${heading('Thao tác quản trị') }${table(['Thời gian','Người quản lý','Thao tác'],
      data.history.map(h=>[stamp(h.created,true), esc(h.manager), esc(h.action)]), 'Chưa có thao tác.')}</section>`;
  if (page === 'tong-quan') html = `${metrics()}<div class="split">${routes(false)}${connections()}</div>
    <section>${heading('Hoạt động gần đây','<a href="#nhat-ky">Xem nhật ký</a>')}${activity(6)}</section>`;
  if (page === 'ket-noi') html = `<div class="split manage">${routes(true)}${connections()}</div>
    ${data.preview ? `<section>${heading('Bản thử gần nhất')}<pre>${esc(data.preview)}</pre></section>` : ''}`;
  const content = $('#content');
  if (content.html !== html) {
    content.innerHTML = html;
    content.html = html;
  }
}
function modal(title, fields, label, submit, cleanup) {
  onSubmit = submit;
  onClose = cleanup;
  $('#modal-title').textContent = title;
  $('#fields').innerHTML = fields;
  $('#modal-error').textContent = '';
  $('#accept').textContent = label;
  $('#accept').hidden = !label;
  $('#accept').disabled = false;
  $('#back').textContent = label ? 'Bỏ qua' : 'Đóng';
  dialog.showModal();
}
$('#back').onclick = $('#close').onclick = () => dialog.close();
dialog.onclose = () => {
  onClose?.();
  onClose = onSubmit = null;
  $('#fields').replaceChildren();
};
$('#modal').onsubmit = async event => {
  event.preventDefault();
  if (!onSubmit || $('#accept').disabled) return;
  const target = onSubmit;
  $('#accept').disabled = true;
  $('#modal-error').textContent = '';
  try {
    await target();
    if (target === onSubmit) dialog.close();
    await refresh();
  } catch (error) {
    if (target === onSubmit) $('#modal-error').textContent = error.message;
    await refresh();
  } finally {
    if (target === onSubmit) $('#accept').disabled = false;
  }
};
function schedule(id, cancel) {
  const plan = data.plans.find(p=>p.id === id);
  const label = cancel ? 'Hủy lịch' : 'Đổi giờ';
  modal(label+' · '+plan.unit, `<p>${esc(plan.tab)} · ${stamp(plan.due)}<br>${lines(plan.live ? plan.target : 'Chạy thử')}</p>
    ${cancel ? '<p>Hủy lịch đăng bài này?</p>' : `<label>Ngày và giờ Việt Nam<input type="datetime-local" id="when" value="${iso(plan.due).slice(0,16)}" required></label>`}`,
    label, async () => {
      const wanted = cancel ? 0 : Date.parse($('#when').value+':00+07:00')/1000;
      await api('schedule', {id,due:plan.due,wanted});
      notify('Đã ghi nhận. Chờ Apps Script đồng bộ với Sheet.');
    });
}
function webhook(mode) {
  const {revision, books, plans} = data;
  const confirm = Object.fromEntries(Object.entries(books).map(([key,b])=>[key,b.group]));
  const skipped = plans.filter(p=>{
    const [key,gid] = p.source.split('/');
    return p.live && ['DUE','PLANNED'].includes(p.status) &&
      (!Object.hasOwn(books,key) || !Object.hasOwn(books[key].sheets,gid) || p.target !== groupNames(books[key]).join('\n'));
  });
  const titles = {off:'Dừng webhook', test:'Bật chạy thử', live:'Bật gửi thật'};
  const text = {
    off:'Bot sẽ ngừng nhận bài và đồng bộ lịch từ Google Sheets cho đến khi được bật lại.',
    test:'Bot kiểm tra dữ liệu và soạn bản thử. Để trống SEND_LIVE trong Apps Script. Không gửi tin Zalo.',
    live:'Bot sẽ tự gửi chữ và ảnh vào các nhóm sau cho cả bài đăng ngay và hẹn giờ.',
  };
  modal(titles[mode], `<p>${text[mode]}</p>${mode === 'live' ?
    `<p>Tài khoản Zalo · <strong>${esc(data.account || 'Đã xác minh')}</strong></p>
      ${Object.values(books).map(b=>`<strong>${esc(b.title)} · ${groupNames(b).length} nhóm</strong>
        <ul>${groupNames(b).map(name=>`<li>${esc(name)}</li>`).join('')}</ul>`).join('')}
      ${skipped.length ? `<p class="error">${skipped.length} lịch chờ có nguồn hoặc nhóm khác sẽ không được gửi.</p>` : ''}
      <label class="row"><input type="checkbox" required>Tôi đã kiểm tra đúng tài khoản và nhóm nhận.</label>` : ''}`,
    titles[mode], () => api('webhook',{revision,mode,confirm:mode==='live'?confirm:null}));
}
function workbook(key) {
  const {revision, books} = data;
  const current = books[key];
  let busy = false, valid = true;
  modal(current ? 'Chỉnh sửa giỏ hàng' : 'Thêm giỏ hàng', `
    <label>Liên kết Google Sheets<div class="row">
      <input id="url" type="url" placeholder="https://docs.google.com/spreadsheets/…" required
        value="${current ? sheet(key,Object.keys(current.sheets)[0]) : ''}" ${current?'readonly':''}>
      <button type="button" id="scan">Quét sheet</button></div></label>
    <p id="scan-info" role="status">Dán một liên kết rồi bấm Quét sheet.</p>
    <div id="editor" hidden>
      <label>Tên giỏ hàng<input id="book-title" maxlength="250"></label>
      <fieldset><legend>Sheet được phép đăng</legend><div id="tabs"></div></fieldset>
      <div class="row spread"><strong>Nhóm Zalo nhận bài</strong>
        <button type="button" class="link" id="add-group">${icon('plus')}Thêm nhóm nhận</button></div>
      <div id="groups"></div>
      <small>Mỗi nhóm nhận cùng bài và ảnh. Nút Kiểm tra không gửi tin.</small>
      <p>Kiểm tra lịch chờ trước khi đổi nhóm. Chỉ cần cập nhật Apps Script khi đổi danh sách sheet.</p>
    </div>
    ${current?'<button type="button" id="remove" class="link danger">Gỡ giỏ hàng</button>':''}`,
    'Lưu giỏ hàng', async () => {
      if (!key || busy) return;
      const gids = [...dialog.querySelectorAll('#tabs input:checked')].map(i=>i.value);
      if (!gids.length) throw new Error('Chọn ít nhất một sheet.');
      const group = [...dialog.querySelectorAll('#groups input')].map(input=>input.value);
      await api('workbook',{revision,key,title:$('#book-title').value,group,gids});
      notify('Đã lưu giỏ hàng.');
    }, () => { valid = false; });
  const groups = $('#groups');
  function labelGroups() {
    [...groups.children].forEach((row, i) => {
      row.querySelector('input').ariaLabel = 'Nhóm Zalo ' + (i+1);
      row.querySelector('.check').ariaLabel = 'Kiểm tra nhóm ' + (i+1);
      row.querySelector('.remove').ariaLabel = 'Xóa nhóm ' + (i+1);
    });
  }
  function addGroup(name) {
    const row = document.createElement('div');
    row.innerHTML = `<div class="row"><input maxlength="200" placeholder="Nhập đúng tên nhóm Zalo">
      <button type="button" class="check">Kiểm tra</button>
      <button type="button" class="remove link danger" title="Xóa nhóm">${icon('x')}</button></div>
      <small role="status"></small>`;
    const input = row.querySelector('input'), info = row.querySelector('small');
    input.value = name;
    input.oninput = () => { info.textContent = ''; };
    row.querySelector('.check').onclick = () => checkGroup(input, info);
    row.querySelector('.remove').onclick = () => {
      if (groups.childElementCount === 1) {
        input.value = info.textContent = '';
        input.focus();
      } else {
        const next = row.nextElementSibling || row.previousElementSibling;
        row.remove();
        labelGroups();
        next.querySelector('input').focus();
      }
    };
    groups.append(row);
    labelGroups();
    return input;
  }
  $('#add-group').onclick = () => addGroup('').focus();
  function fill(book, scanned) {
    if ($('#editor').hidden) groupNames(book).forEach(addGroup);
    $('#editor').hidden = false;
    $('#book-title').value = book.title;
    $('#tabs').innerHTML = Object.entries({...book.sheets,...scanned}).map(([gid,name])=>
      `<label class="row"><input type="checkbox" value="${esc(gid)}" ${Object.hasOwn(book.sheets,gid)?'checked':''}>
        ${esc(name)}${scanned && !Object.hasOwn(scanned,gid)?' · Không thấy khi quét':''}</label>`).join('');
    $('#scan-info').textContent = scanned ? 'Đã quét. Chỉ những sheet được tích mới có quyền đăng.' : 'Đang hiển thị các sheet đã lưu.';
    $('#accept').disabled = false;
    $('#url').readOnly = true;
  }
  if (current) fill(current);
  else $('#accept').disabled = true;
  $('#scan').onclick = async () => {
    const url = $('#url').value;
    groups.querySelectorAll('.check').forEach(button => button.disabled = true);
    busy = $('#scan').disabled = $('#accept').disabled = $('#url').readOnly = true;
    $('#scan-info').textContent = 'Đang quét…';
    try {
      const result = await api('scan',{revision,url});
      if (!valid) return;
      key = result.key;
      const book = books[key] || {title:result.title,sheets:{}};
      const saved = $('#editor').hidden ? book : {...book,title:$('#book-title').value};
      const draft = [...dialog.querySelectorAll('#tabs input')].map(i=>[i.value,i.checked]);
      fill(saved,result.sheets);
      for (const input of dialog.querySelectorAll('#tabs input')) {
        const previous = draft.find(([gid])=>gid===input.value);
        if (previous) input.checked = previous[1];
      }
    } catch (error) {
      if (valid) $('#scan-info').textContent = error.message;
    } finally {
      if (valid) {
        busy = $('#scan').disabled = false;
        groups.querySelectorAll('.check').forEach(button => button.disabled = false);
        $('#url').readOnly = Boolean(key);
        $('#accept').disabled = !key;
      }
    }
  };
  async function checkGroup(input, info) {
    if (busy) return;
    const group = input.value;
    const controls = dialog.querySelectorAll('#groups button, #groups input, #accept, #scan, #add-group, #remove');
    controls.forEach(el => el.disabled = true);
    try {
      info.textContent = 'Đang tìm nhóm…';
      const checkId = await api('zalo',{revision,kind:'group',group});
      let state;
      do {
        await new Promise(resolve=>setTimeout(resolve,1000));
        if (!valid) return;
        state = await api('state');
      } while (state.checkId === checkId && state.busy === 'group');
      info.textContent = state.checkId === checkId ? state.result : 'Có lượt kiểm tra khác. Hãy kiểm tra lại nhóm này.';
    } catch (error) { info.textContent = error.message; }
    finally { if (valid) controls.forEach(el => el.disabled = false); }
  }
  if (current) $('#remove').onclick = async () => {
    if (!confirm(`Gỡ “${current.title}” khỏi bot? Lịch của giỏ này sẽ không gửi. Dữ liệu trên Google Sheets vẫn được giữ.`)) return;
    try {
      await api('workbook',{revision,key,remove:true});
      dialog.close();
      await refresh();
    } catch (error) { $('#modal-error').textContent = error.message; }
  };
}

function signInZalo() {
  const {revision} = data;
  let active = true, started = false, imageUrl, timer;
  function stop() {
    active = false;
    clearTimeout(timer);
    if (imageUrl) URL.revokeObjectURL(imageUrl);
    if (started) api('cancel',{}).catch(()=>{});
  }
  async function poll() {
    try {
      const response = await api('view',{},true);
      if (!active) return;
      if (response.status === 204) {
        started = false;
        dialog.close();
        await refresh();
        if (data) notify(data.result);
        return;
      }
      const image = $('#frame');
      if (response.status === 200) {
        const frame = await response.blob();
        if (!active) return;
        if (imageUrl) URL.revokeObjectURL(imageUrl);
        imageUrl = URL.createObjectURL(frame);
        image.src = imageUrl;
        image.hidden = false;
        $('#waiting').hidden = true;
      } else {
        image.hidden = true;
        $('#waiting').hidden = false;
      }
      timer = setTimeout(poll,1100);
    } catch (error) {
      if (!active) return;
      stop();
      $('#frame').hidden = true;
      $('#modal-error').textContent = error.message;
    }
  }
  modal('Đăng nhập Zalo dùng chung', `<p>Thao tác này đăng nhập Zalo Web trên máy chạy bot. Mọi quản lý của bot sẽ có thể đăng bài bằng tài khoản này.</p>
    <p>Chỉ quét bằng điện thoại của tài khoản chung. Đối chiếu thiết bị trước khi xác nhận trên Zalo.</p>
    <div id="viewer" hidden><p id="waiting" role="status">Đang chờ Zalo xác nhận. Đóng và mở lại nếu mã hết hạn.</p>
      <img id="frame" alt="Cửa sổ đăng nhập Zalo Web trên máy bot" hidden></div>`, '', null, stop);
  const button = document.createElement('button');
  button.className = 'primary';
  button.type = 'button';
  button.textContent = 'Mở đăng nhập';
  $('#fields').append(button);
  button.onclick = async () => {
    button.disabled = true;
    try {
      await api('zalo',{revision,kind:'login'});
      started = true;
      if (!active) return stop();
      button.remove();
      $('#viewer').hidden = false;
      poll();
      refresh();
    } catch (error) {
      if (active) $('#modal-error').textContent = error.message;
      button.disabled = false;
    }
  };
}
$('#content').onclick = async e => {
  const button = e.target.closest('button[data-action]');
  if (!button || !data) return;
  const {action,id} = button.dataset;
  try {
    if (action === 'add' || action === 'edit') workbook(id);
    if (action === 'time' || action === 'cancel') schedule(id,action==='cancel');
    if (['off','live','test'].includes(action)) webhook(action);
    if (action === 'login') signInZalo();
    if (action === 'account') {
      await api('zalo',{revision:data.revision,kind:'account'});
      await refresh();
    }
  } catch (error) { notify(error.message); }
};
navigate();
api('session').then(s => s.present ? refresh() : signedOut()).catch(error => {
  signedOut();
  $('#login-error').textContent = error.message;
});
setInterval(()=>{ if (data && !document.hidden) refresh(); },4000);
document.addEventListener('visibilitychange',()=>{ if (!document.hidden && data) refresh(); });
