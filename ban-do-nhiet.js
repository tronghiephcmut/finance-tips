(function () {
  const $ = (id) => document.getElementById(id);
  const PERIODS = { d: ['Phiên này', 'phiên này', 5], w: ['5 phiên', '5 phiên', 10], m: ['20 phiên', '20 phiên', 20] }; // [nhãn, nhãn trong câu, % ứng với màu đậm nhất]
  const SIZES = { v: 'Giá trị giao dịch', cap: 'Vốn hóa', f: 'Khối ngoại', p: 'Tự doanh' };
  const FIELD = { v: { d: 'v', w: 'v5', m: 'v20' }, f: { d: 'f', w: 'f5', m: 'f20' }, p: { d: 'p', w: 'p5', m: 'p20' } };
  const st = { per: 'd', ex: 'HOSE', size: 'v', sec: null };
  const sorts = { sectors: ['v', -1], stocks: ['v', -1] };
  let D, S = [];

  // ---------- Tiện ích
  const num = (v, d = 1) => v === null || v === undefined || !isFinite(v) ? '—' : v.toLocaleString('vi-VN', { minimumFractionDigits: d, maximumFractionDigits: d });
  const signed = (v, d = 1) => v === null || v === undefined || !isFinite(v) ? '—' : (Number(v.toFixed(d)) > 0 ? '+' : '') + num(Number(v.toFixed(d)) || 0, d);
  const pct = (v) => v === null || v === undefined ? '—' : signed(v, 2) + '%';
  const money = (v, sign) => v === null || v === undefined ? '—' : (sign ? signed : num)(v, Math.abs(v) >= 100 ? 0 : 1) + ' tỷ';
  const times = (v) => v === null || v === undefined || !isFinite(v) ? '—' : num(v, 1) + 'x';
  const tone = (v) => v >= .005 ? 'up' : v <= -.005 ? 'down' : '';
  const ddmm = (iso) => iso ? iso.slice(8, 10) + '.' + iso.slice(5, 7) : '';
  const sum = (a, f) => a.reduce((t, x) => t + (f(x) || 0), 0);
  // Có mã nào có số liệu thì cộng, không có thì để trống thay vì ghi 0.
  const sumOr = (a, f) => a.some((x) => f(x) !== null && f(x) !== undefined) ? sum(a, f) : null;
  // Chữ luôn đưa vào bằng textContent, nên tên công ty từ nguồn ngoài không thể chèn mã.
  function el(tag, props = {}, ...kids) {
    const { attr, ...rest } = props, n = Object.assign(document.createElement(tag), rest);
    for (const k in attr || {}) n.setAttribute(k, attr[k]);
    n.append(...kids.flat().filter((k) => k !== null && k !== undefined && k !== false));
    return n;
  }
  function svg(tag, attr, ...kids) {
    const n = document.createElementNS('http://www.w3.org/2000/svg', tag);
    for (const k in attr) n.setAttribute(k, attr[k]);
    n.append(...kids);
    return n;
  }

  // ---------- Màu: đỏ – xám – xanh, đậm dần theo mức; vàng/tím/lam theo quy ước bảng giá Việt Nam
  const dark = matchMedia('(prefers-color-scheme: dark)');
  const POLE = { up: [20, 148, 88], down: [214, 52, 52] };
  const FLAT = [236, 214, 120], CEIL = [150, 70, 200], FLOOR = [24, 150, 190];
  const mid = () => dark.matches ? [64, 74, 96] : [222, 225, 231];
  const mix = (a, b, k) => a.map((x, i) => Math.round(x + (b[i] - x) * k));
  const css = (c) => `rgb(${c.join(',')})`;
  const lum = (c) => { const [r, g, b] = c.map((x) => { x /= 255; return x <= .03928 ? x / 12.92 : ((x + .055) / 1.055) ** 2.4; }); return .2126 * r + .7152 * g + .0722 * b; };
  const inkOn = (c) => { const l = lum(c); return 1.05 / (l + .05) > (l + .05) / .0545 ? '#fff' : '#0d1524'; };
  const scale = (v, max) => mix(mid(), v > 0 ? POLE.up : POLE.down, Math.min(1, .12 + Math.abs(v) / max * .88));
  const isNet = () => st.size === 'f' || st.size === 'p';
  function color(s) {
    if (isNet()) { const n = s[FIELD[st.size][st.per]], v = s[FIELD.v[st.per]]; return scale(n, .3 * Math.max(v || 0, 1)); }
    if (st.per === 'd' && s.limit) return s.limit > 0 ? CEIL : FLOOR;
    const c = s[st.per];
    return c === null ? mid() : c === 0 ? FLAT : scale(c, PERIODS[st.per][2]);
  }

  // ---------- Gộp số liệu
  const inScope = () => S.filter((s) => st.ex === 'ALL' || s.ex === st.ex);
  function group(list, all) {
    const V = FIELD.v[st.per], v = sum(list, (s) => s[V]), av = sum(all, (s) => s[V]), b = sum(list, (s) => s.b), ab = sum(all, (s) => s.b);
    let top = 0, base = 0;
    for (const s of list) if (s.cap && s[st.per] !== null) { const w = s.cap / (1 + s[st.per] / 100); top += w * s[st.per]; base += w; } // trọng số là vốn hóa đầu kỳ
    return {
      list, v, pct: base ? top / base : null, cap: sum(list, (s) => s.cap), share: av ? v / av * 100 : null,
      heat: st.per !== 'm' && av && b && ab ? (v / av) / (b / ab) : null,
      f: sumOr(list, (s) => s[FIELD.f[st.per]]), p: sumOr(list, (s) => s[FIELD.p[st.per]]),
      up: v ? sum(list, (s) => s[st.per] > 0 ? s[V] : 0) / v * 100 : null,
    };
  }
  function sectors(all) {
    const by = {};
    for (const s of all) (by[s.sec] = by[s.sec] || []).push(s);
    return Object.entries(by).map(([id, list]) => ({ id, name: D.sectors[id], ...group(list, all) }));
  }

  // ---------- Xếp ô (squarified treemap)
  function squarify(items, x, y, w, h) {
    const out = [], total = sum(items, (i) => i.size);
    if (!(total > 0) || w <= 0 || h <= 0) return out;
    const k = w * h / total;
    let rest = items.filter((i) => i.size > 0).sort((a, b) => b.size - a.size);
    const worst = (row, side) => { const s = sum(row, (r) => r.size * k), t = s / side; return Math.max(...row.map((r) => { const l = r.size * k / t; return Math.max(l / t, t / l); })); };
    while (rest.length) {
      const side = Math.min(w, h), row = [rest[0]];
      while (row.length < rest.length && worst([...row, rest[row.length]], side) <= worst(row, side)) row.push(rest[row.length]);
      rest = rest.slice(row.length);
      const t = Math.min(sum(row, (r) => r.size * k) / side, Math.max(w, h));
      let at = 0;
      for (const r of row) {
        const l = r.size * k / t;
        out.push(w >= h ? { item: r, x, y: y + at, w: t, h: l } : { item: r, x: x + at, y, w: l, h: t });
        at += l;
      }
      if (w >= h) { x += t; w -= t; } else { y += t; h -= t; }
      if (w < .5 || h < .5) break;
    }
    return out;
  }
  const sizeOf = (s) => st.size === 'cap' ? s.cap || 0 : Math.abs(s[FIELD[st.size][st.per]] || 0);
  const mainValue = (s) => st.size === 'cap' ? num((s.cap || 0) / 1000, s.cap >= 1e5 ? 0 : 1) + ' nghìn tỷ' : money(s[FIELD[st.size][st.per]], isNet());

  function tile(s, r) {
    const c = color(s), w = r.w - 1.5, h = r.h - 1.5; // chừa khe giữa các ô
    const n = el('div', { className: 't' });
    n.style.cssText = `left:${r.x}px;top:${r.y}px;width:${Math.max(w, .5)}px;height:${Math.max(h, .5)}px;background:${css(c)};color:${inkOn(c)}`;
    const size = Math.min(28, w / (s.code.length * .95), h / 1.7), lines = [];
    if (size >= 8.5) {
      const change = isNet() ? mainValue(s) : pct(s[st.per]), sub = Math.max(9, size * .62);
      lines.push([s.code, size, 'b']);
      if (h > size * 1.2 + sub * 1.3 && w > change.length * sub * .68) lines.push([change, sub, 'span']);
      if (!isNet() && lines.length === 2 && h > size * 1.2 + sub * 2.6 && w > mainValue(s).length * sub * .66) lines.push([mainValue(s), sub * .92, 'span']);
    }
    for (const [text, px, tag] of lines) { const e = el(tag, { textContent: text }); e.style.fontSize = px.toFixed(1) + 'px'; n.append(e); }
    n.onpointermove = (e) => stockTip(s, e);
    n.onpointerleave = hideTip;
    n.onclick = (e) => { if (e.pointerType === 'touch') stockTip(s, e); else if (!st.sec) open(s.sec); };
    return n;
  }

  function drawMap() {
    const all = inScope(), scope = st.sec ? all.filter((s) => s.sec === st.sec) : all, box = $('map');
    const by = {};
    for (const s of scope) (by[st.sec ? s.sub || '-' : s.sec] = by[st.sec ? s.sub || '-' : s.sec] || []).push(s);
    const groups = Object.entries(by).map(([id, list]) => ({ id, list, size: sum(list, sizeOf) }));
    const W = box.clientWidth, H = W > 900 ? Math.min(690, Math.max(480, innerHeight * .78)) : W > 560 ? 640 : st.sec ? 460 : 860;
    const nodes = [];
    for (const g of squarify(groups, 0, 0, W, H)) {
      const info = group(g.item.list, all), name = (st.sec ? D.subs[g.item.id] : D.sectors[g.item.id]) || 'Khác';
      const w = g.w - 3, h = g.h - 3, head = h > 46 && w > 40 && !(st.sec && groups.length === 1) ? 18 : 0;
      const sec = el('div', { className: 'sec' });
      sec.style.cssText = `left:${g.x}px;top:${g.y}px;width:${w}px;height:${h}px`;
      if (head) {
        const val = isNet() ? info[st.size] : info.pct;
        const label = [name + ' ', el('span', { className: tone(val), textContent: isNet() ? money(val, true) : pct(val) })];
        const hd = st.sec ? el('div', { className: 'sec-h' }, label) : el('button', { className: 'sec-h', type: 'button', onclick: () => open(g.item.id) }, label);
        hd.onpointermove = (e) => groupTip(name, info, e);
        hd.onpointerleave = hideTip;
        sec.append(hd);
      }
      const items = g.item.list.map((s) => ({ s, size: sizeOf(s) }));
      for (const r of squarify(items, 0, head, w, h - head)) if (r.w > 1.6 && r.h > 1.6) sec.append(tile(r.item.s, r));
      nodes.push(sec);
    }
    box.style.height = nodes.length ? H + 'px' : 'auto';
    box.replaceChildren(...(nodes.length ? nodes : [el('p', { className: 'empty', textContent: 'Nguồn chưa có số liệu cho lựa chọn này. Hãy thử kỳ 5 phiên hoặc 20 phiên.' })]));
    $('map-title').textContent = (st.sec ? D.sectors[st.sec] : 'Toàn thị trường') + ' · ' + SIZES[st.size].toLowerCase() + ' ' + (st.size === 'cap' ? '' : PERIODS[st.per][1]);
    $('back').hidden = !st.sec;
    $('map-hint').textContent = (isNet() ? 'Ô càng lớn thì mua hoặc bán ròng càng nhiều; màu càng đậm thì càng lớn so với giao dịch của mã.' : 'Màu là % thay đổi giá.')
      + (st.sec ? '' : ' Bấm tên ngành để xem từng nhóm nhỏ bên trong.') + propNote();
    legend();
  }
  const propNote = () => st.size === 'p' && session(D.prop_as_of) !== session(D.sessions) ? ` Tự doanh mới công bố đến phiên ${ddmm(session(D.prop_as_of))}.` : '';
  const session = (by) => st.ex === 'ALL' ? Object.values(by).sort().pop() : by[st.ex];

  function legend() {
    const bar = el('span', { className: 'bar' });
    bar.style.background = `linear-gradient(90deg,${css(POLE.down)},${css(mid())},${css(POLE.up)})`;
    const key = (c, t) => { const i = el('i'); i.style.background = css(c); return el('span', {}, i, t); };
    const max = PERIODS[st.per][2];
    $('legend').replaceChildren(...(isNet() ? ['Bán ròng', bar, 'Mua ròng'] : [`−${max}%`, bar, `+${max}%`, key(FLAT, 'Không đổi'), ...(st.per === 'd' ? [key(CEIL, 'Trần'), key(FLOOR, 'Sàn')] : [])]));
  }

  // ---------- Chú thích khi rê chuột
  function tip(e, nodes) {
    const t = $('tip');
    t.replaceChildren(...nodes);
    t.hidden = false;
    const r = t.getBoundingClientRect(), gap = 14;
    t.style.left = Math.max(6, e.clientX + gap + r.width > innerWidth ? e.clientX - gap - r.width : e.clientX + gap) + 'px';
    t.style.top = Math.max(6, Math.min(innerHeight - r.height - 6, e.clientY + gap)) + 'px';
  }
  const hideTip = () => { $('tip').hidden = true; };
  const line = (k, v, c = '') => el('div', {}, k, el('b', { textContent: v, className: c }));
  const flows = (g) => [line('Khối ngoại ròng', money(g.f, true), tone(g.f)), line('Tự doanh ròng', money(g.p, true), tone(g.p))];
  function stockTip(s, e) {
    const one = group([s], inScope());
    tip(e, [el('b', { textContent: s.code + ' ' }), el('b', { className: tone(s[st.per]), textContent: pct(s[st.per]) }), el('p', { textContent: s.name }),
      line('Giá', num(s.price, 2)), line('Giao dịch ' + PERIODS[st.per][1], money(one.v)), line('Sức hút tiền', times(one.heat)), ...flows(one), line('Vốn hóa', s.cap ? money(s.cap) : '—')]);
  }
  function groupTip(name, g, e) {
    tip(e, [el('b', { textContent: name + ' ' }), el('b', { className: tone(g.pct), textContent: pct(g.pct) }), el('p', { textContent: g.list.length + ' mã' }),
      line('Giao dịch ' + PERIODS[st.per][1], money(g.v)), line('Tỷ trọng', num(g.share, 1) + '%'), line('Sức hút tiền', times(g.heat)), ...flows(g)]);
  }

  // ---------- Biểu đồ 20 phiên
  function series(k) {
    const exs = st.ex === 'ALL' ? Object.keys(D.hist) : [st.ex];
    const rows = exs.flatMap((x) => Object.entries(D.hist[x] || {}).filter(([id]) => !st.sec || id === st.sec).map(([, h]) => h[k]));
    return D.dates.map((_, i) => sumOr(rows, (r) => r[i]));
  }
  function chart(title, k) {
    const vals = series(k), W = 400, H = 120, bottom = 16, n = vals.length, net = k !== 'v';
    const hi = Math.max(0, ...vals.filter((v) => v !== null)), lo = Math.min(0, ...vals.filter((v) => v !== null)), span = hi - lo || 1;
    const y = (v) => 4 + (hi - v) / span * (H - bottom - 8), step = W / n;
    const g = svg('svg', { viewBox: `0 0 ${W} ${H}`, preserveAspectRatio: 'none', role: 'img', 'aria-label': `${title}, ${n} phiên` });
    vals.forEach((v, i) => {
      const fill = net ? (v < 0 ? 'var(--down)' : 'var(--up)') : 'var(--blue)';
      const col = svg('g', { class: 'col' }, svg('rect', { class: 'hit', x: i * step, y: 0, width: step, height: H - bottom, fill: 'transparent' }));
      if (v) col.append(svg('rect', { x: i * step + 2, y: Math.min(y(v), y(0)), width: step - 4, height: Math.max(1, Math.abs(y(v) - y(0))), rx: 2, fill }));
      col.onpointermove = (e) => tip(e, [el('b', { textContent: money(v, net), className: net ? tone(v) : '' }), el('p', { textContent: `${title}, phiên ${ddmm(D.dates[i])}` })]);
      col.onpointerleave = hideTip;
      g.append(col);
    });
    g.append(svg('line', { x1: 0, x2: W, y1: y(0), y2: y(0), stroke: 'var(--muted)', 'stroke-width': 1, 'vector-effect': 'non-scaling-stroke' }));
    const total = sumOr(vals, (v) => v), have = vals.filter((v) => v !== null).length;
    return el('div', {}, el('h3', { textContent: title + (net ? `, cộng ${have} phiên` : ', bình quân mỗi phiên') }),
      el('strong', { className: net ? tone(total) : '', textContent: total === null ? '—' : net ? money(total, true) : money(total / have) }), g,
      el('div', { className: 'meta' }, `${ddmm(D.dates[0])} – ${ddmm(D.dates[n - 1])}`, vals.length ? ` · phiên gần nhất ${money([...vals].reverse().find((v) => v !== null), net)}` : ''));
  }

  // ---------- Bảng
  function table(box, key, cols, rows, isOn) {
    const [by, dir] = sorts[key];
    const val = (r) => { const v = cols.find((c) => c.k === by).get(r); return v === null || v === undefined ? null : v; };
    rows = [...rows].sort((a, b) => { const x = val(a), y = val(b); if (x === null || y === null) return (x === null) - (y === null); return typeof x === 'string' ? dir * x.localeCompare(y, 'vi') : dir * (x - y); });
    const head = cols.map((c) => el('th', { attr: { scope: 'col', 'aria-sort': c.k === by ? (dir > 0 ? 'ascending' : 'descending') : 'none' } },
      el('button', { type: 'button', textContent: c.t + (c.k === by ? (dir > 0 ? ' ▲' : ' ▼') : ''), onclick: () => { sorts[key] = [c.k, c.k === by ? -dir : typeof c.get(rows[0] || {}) === 'string' ? 1 : -1]; tables(); } })));
    const body = rows.map((r) => el('tr', { className: isOn && isOn(r) ? 'on' : '' }, cols.map((c) => { const v = c.get(r); return c.cell ? c.cell(r, v) : el('td', { textContent: c.f(v), className: c.tone ? tone(v) : '' }); })));
    $(box).replaceChildren(el('table', {}, el('thead', {}, el('tr', {}, head)), el('tbody', {}, body)));
  }
  function upCell(r, v) {
    if (v === null) return el('td', { textContent: '—' });
    const bar = el('span', { className: 'share' });
    bar.style.background = `linear-gradient(90deg,var(--up) ${v}%,var(--line) ${v}%)`;
    return el('td', {}, bar, el('span', { className: 'n', textContent: num(v, 0) + '%' }));
  }
  function tables() {
    const all = inScope(), per = PERIODS[st.per][1];
    const common = [
      { k: 'v', t: 'Giao dịch (tỷ)', get: (r) => r.v, f: (v) => num(v, v >= 100 ? 0 : 1) },
      { k: 'share', t: 'Tỷ trọng', get: (r) => r.share, f: (v) => v === null ? '—' : num(v, 1) + '%' },
      { k: 'heat', t: 'Sức hút tiền', get: (r) => r.heat, f: times },
      { k: 'f', t: 'Khối ngoại ròng (tỷ)', get: (r) => r.f, f: (v) => signed(v), tone: 1 },
      { k: 'p', t: 'Tự doanh ròng (tỷ)', get: (r) => r.p, f: (v) => signed(v), tone: 1 }];
    const change = { k: 'pct', t: '% ' + per, get: (r) => r.pct, f: pct, tone: 1 };
    table('sectors', 'sectors', [{ k: 'name', t: 'Ngành', get: (r) => r.name, cell: (r) => el('td', {}, el('button', { type: 'button', className: 'go', textContent: r.name, onclick: () => open(r.id) })) },
      change, ...common, { k: 'up', t: 'Tiền vào mã tăng', get: (r) => r.up, cell: upCell }], sectors(all), (r) => r.id === st.sec);
    $('stocks-card').hidden = !st.sec;
    if (!st.sec) return;
    const rows = all.filter((s) => s.sec === st.sec).map((s) => ({ ...group([s], all), code: s.code, name: s.name, price: s.price, pct: s[st.per], cap: s.cap }));
    $('stocks-title').textContent = `${D.sectors[st.sec]}: ${rows.length} mã`;
    table('stocks', 'stocks', [{ k: 'code', t: 'Mã', get: (r) => r.code || '', cell: (r) => el('td', {}, el('b', { textContent: r.code })) },
      { k: 'name', t: 'Công ty', get: (r) => r.name || '', cell: (r) => el('td', { className: 'nm', textContent: r.name, title: r.name }) },
      { k: 'price', t: 'Giá (nghìn đ)', get: (r) => r.price, f: (v) => num(v, 2) }, change, ...common, { k: 'cap', t: 'Vốn hóa (tỷ)', get: (r) => r.cap, f: (v) => num(v, 0) }], rows);
  }

  // ---------- Nhận định theo quy tắc
  function insight() {
    const all = inScope(), rows = sectors(all).filter((r) => r.share >= 1), total = group(all, all), out = [];
    const up = all.filter((s) => s[st.per] > 0).length, down = all.filter((s) => s[st.per] < 0).length;
    out.push(`${up} mã tăng, ${down} mã giảm; khớp lệnh ${money(total.v)}, ${num(total.up, 0)}% nằm ở mã tăng.`);
    const names = (list, f) => list.map((r) => `${r.name} (${f(r)})`).join(', ');
    const hot = rows.filter((r) => r.heat >= 1.15).sort((a, b) => b.heat - a.heat).slice(0, 3), cold = rows.filter((r) => r.heat !== null && r.heat <= .8).sort((a, b) => a.heat - b.heat).slice(0, 2);
    if (hot.length) out.push(`Tiền tập trung hơn bình thường ở ${names(hot, (r) => times(r.heat) + ', giá ' + pct(r.pct))}.`);
    if (cold.length) out.push(`Vắng hơn bình thường: ${names(cold, (r) => times(r.heat))}.`);
    const byF = rows.filter((r) => r.f !== null).sort((a, b) => b.f - a.f);
    if (byF.length && byF[0].f > 0) out.push(`Khối ngoại mua ròng nhiều nhất ở ${names([byF[0]], (r) => money(r.f, true))}` + (byF[byF.length - 1].f < 0 ? `, bán ròng nhiều nhất ở ${names([byF[byF.length - 1]], (r) => money(r.f, true))}.` : '.'));
    $('insight').textContent = out.join(' ');
  }

  // ---------- Điều khiển
  function open(id) {
    st.sec = id;
    render();
    $('map-title').scrollIntoView({ block: 'center', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' });
  }
  function seg(box, key, options) {
    $(box).replaceChildren(...Object.entries(options).map(([v, t]) => el('button', { type: 'button', textContent: t, attr: { 'aria-pressed': String(st[key] === v) }, onclick: () => { st[key] = v; render(); } })));
  }
  function render() {
    hideTip();
    if (st.sec && !inScope().some((s) => s.sec === st.sec)) st.sec = null;
    seg('f-per', 'per', Object.fromEntries(Object.entries(PERIODS).map(([k, v]) => [k, v[0]])));
    seg('f-ex', 'ex', { HOSE: 'HOSE', HNX: 'HNX', ALL: 'Cả hai sàn' });
    seg('f-size', 'size', SIZES);
    $('m-date').textContent = (session(D.sessions) || D.as_of).split('-').reverse().join('.');
    insight();
    drawMap();
    $('flow-title').textContent = 'Dòng tiền từng phiên: ' + (st.sec ? D.sectors[st.sec] : 'toàn thị trường');
    $('charts').replaceChildren(chart('Giá trị khớp lệnh', 'v'), chart('Khối ngoại ròng', 'f'), chart('Tự doanh ròng', 'p'));
    tables();
  }
  function start() {
    D = window.MARKET_MAP;
    if (!D || !D.stocks || !D.stocks.length) { $('insight').textContent = 'Không tải được dữ liệu bản đồ nhiệt. Hãy tải lại trang sau ít phút.'; return; }
    S = D.stocks.map((r) => Object.fromEntries(D.cols.map((c, i) => [c, r[i]])));
    $('m-meta').textContent = 'Cập nhật ' + new Date(D.generated_at).toLocaleString('vi-VN', { hour: '2-digit', minute: '2-digit', day: '2-digit', month: '2-digit', timeZone: 'Asia/Ho_Chi_Minh' });
    $('warn').hidden = !D.warn.length;
    $('warn').textContent = '⚠ ' + D.warn.join('. ');
    $('back').onclick = () => { st.sec = null; render(); };
    let timer, width = innerWidth;
    addEventListener('resize', () => { if (innerWidth === width) return; width = innerWidth; clearTimeout(timer); timer = setTimeout(drawMap, 120); });
    dark.addEventListener('change', drawMap);
    addEventListener('scroll', hideTip, { passive: true });
    render();
  }
  // Thêm mốc thời gian để không dính bản cũ trong bộ nhớ đệm của trình duyệt.
  const s = el('script', { src: 'ban-do-nhiet-data.js?t=' + Math.floor(Date.now() / 60000), onload: start, onerror: start });
  document.head.append(s);
})();
