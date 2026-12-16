RECORDER_JS = r'''
(() => {
  if (window.__uiaInjected) return;
  window.__uiaInjected = true;

  const TEXT_MAX = 40;
  const SCORE = {
    testid: 1,
    testAttr: 2,
    roleName: 100,
    placeholder: 120,
    label: 140,
    alt: 160,
    text: 180,
    title: 200,
    cssId: 500,
    roleNoName: 510,
    cssAttr: 520,
    cssTag: 530,
    nth: 10000,
    cssFallback: 10000000,
  };

  const send = (action) => {
    if (typeof window.__uiaRecord !== 'function') return;
    action.url = location.href;
    action.ts = Date.now();
    window.__uiaRecord(action);
  };

  const flat = (s) => (s || '').replace(/\s+/g, ' ').trim();
  const clean = (s) => flat(s).slice(0, TEXT_MAX);

  const INTERACTIVE = 'button,a,[role=button],[role=menuitem],[role=tab],[role=option],.el-button,.el-menu-item,.el-sub-menu__title,.el-tabs__item,.el-checkbox,.el-radio,.el-switch,li,[class*=btn],.el-select,.el-input,.el-icon';

  const roleOf = (el) => {
    const attr = el.getAttribute('role');
    if (attr) return attr;
    const tag = el.tagName.toLowerCase();
    if (tag === 'button' || el.classList.contains('el-button')) return 'button';
    if (tag === 'a') return 'link';
    if (tag === 'input') {
      if (el.type === 'checkbox') return 'checkbox';
      if (el.type === 'radio') return 'radio';
      return 'textbox';
    }
    if (tag === 'textarea') return 'textbox';
    if (tag === 'select') return 'combobox';
    if (tag === 'li') return 'listitem';
    return '';
  };

  const accessibleName = (el) => {
    const aria = el.getAttribute('aria-label');
    if (aria && flat(aria)) return flat(aria);
    if (el.tagName === 'INPUT' || el.tagName === 'TEXTAREA' || el.tagName === 'SELECT') {
      const label = el.id ? document.querySelector('label[for="' + esc(el.id) + '"]') : null;
      if (label && flat(label.innerText)) return flat(label.innerText);
      const ph = flat(el.getAttribute('placeholder'));
      if (ph) return ph;
      return '';
    }
    return flat(el.innerText);
  };

  const ROLE_QUERY = {
    button: 'button,[role=button]',
    link: 'a[href],[role=link]',
    checkbox: 'input[type=checkbox],[role=checkbox]',
    radio: 'input[type=radio],[role=radio]',
    tab: '[role=tab]',
    menuitem: '[role=menuitem]',
    option: '[role=option]',
    textbox: 'input:not([type=checkbox]):not([type=radio]),textarea,[role=textbox]',
    combobox: 'select,[role=combobox]',
    heading: 'h1,h2,h3,h4,h5,h6,[role=heading]',
  };

  // 只有这些角色的名字能在回放时被 get_by_role(name=...) 匹配（listitem 等不支持 name from content）
  const NAME_ROLES = new Set(['button', 'link', 'checkbox', 'radio', 'tab', 'menuitem', 'option', 'treeitem', 'textbox', 'combobox', 'heading']);

  const INLINE_TAGS = new Set(['SPAN', 'I', 'B', 'EM', 'STRONG', 'SMALL', 'LABEL', 'FONT', 'U']);
  const STATE_CLASS = /^(hover|focus|focus-within|active|selected|checked|disabled|is-[a-z-]+|current)$/;
  const DROPDOWN = '.el-select-dropdown, .el-dropdown-menu, .el-autocomplete-suggestion, .el-cascader__dropdown, [role=listbox], [role=menu]';

  const textCandidateAllowed = (el) => {
    if (ownTextOf(el).length > 0) return true;
    if (el.closest(DROPDOWN)) return true;
    const kids = Array.from(el.children);
    return kids.length > 0 && kids.length <= 2 && kids.every((k) => INLINE_TAGS.has(k.tagName));
  };

  // 无自有文本时，沿"唯一有文本的子节点链"下钻，拿到真正承载文本的元素
  const leafText = (el) => {
    let node = el;
    for (let i = 0; i < 4; i++) {
      const next = Array.from(node.children).find((c) => flat(c.innerText));
      if (!next) break;
      node = next;
    }
    return node === el ? '' : clean(node.innerText);
  };

  const esc = (s) => (window.CSS && CSS.escape ? CSS.escape(s) : String(s).replace(/"/g, '\\"'));

  const ownTextOf = (el) => flat(Array.from(el.childNodes).filter((n) => n.nodeType === 3).map((n) => n.textContent).join(''));

  const pickTarget = (e) => {
    const base = e.target.closest(INTERACTIVE);
    if (base && flat(base.innerText).length > 0 && flat(base.innerText).length <= TEXT_MAX) return base;
    let el = e.target;
    while (el && el !== document.body && el.nodeType === 1) {
      const own = ownTextOf(el);
      if (own.length > 0 && own.length <= TEXT_MAX) return el;
      if (el.getAttribute('placeholder') || el.getAttribute('data-testid') || el.getAttribute('aria-label')) return el;
      el = el.parentElement;
    }
    return base || e.target;
  };

  const looksClickable = (el) => {
    let cur = el;
    for (let i = 0; i < 4 && cur && cur.nodeType === 1; i++) {
      try {
        if (getComputedStyle(cur).cursor === 'pointer') return true;
      } catch (e) {
        break;
      }
      cur = cur.parentElement;
    }
    return false;
  };

  const scopeElOf = (el) => el.closest('.el-table__row, .el-dialog, .el-drawer, [role=dialog]') || el.closest('.el-form, form');

  const scopeOf = (el) => {
    const s = scopeElOf(el);
    if (!s) return null;
    if (s.classList.contains('el-table__row')) return { kind: 'row', text: clean(s.innerText).slice(0, 30) };
    if (s.classList.contains('el-dialog') || s.getAttribute('role') === 'dialog') return { kind: 'dialog' };
    if (s.classList.contains('el-drawer')) return { kind: 'drawer' };
    return { kind: 'form' };
  };

  const cssPath = (el) => {
    const parts = [];
    let cur = el;
    for (let i = 0; i < 5 && cur && cur.nodeType === 1; i++) {
      let seg = cur.tagName.toLowerCase();
      const cls = (typeof cur.className === 'string' ? cur.className : '')
        .split(/\s+/)
        .filter((c) => c && !STATE_CLASS.test(c))
        .slice(0, 2);
      if (cls.length) seg += '.' + cls.map(esc).join('.');
      const parent = cur.parentElement;
      if (parent) {
        const same = Array.from(parent.children).filter((c) => c.tagName === cur.tagName);
        if (same.length > 1) seg += ':nth-of-type(' + (same.indexOf(cur) + 1) + ')';
      }
      parts.unshift(seg);
      if (cur.id === 'app' || cur === document.body) break;
      cur = parent;
    }
    return parts.join(' > ');
  };

  const matchRole = (role, name, root) => {
    root = root || document;
    const query = ROLE_QUERY[role] || ('[role="' + role + '"]');
    return Array.from(document.querySelectorAll(query)).filter((e) => {
      const n = accessibleName(e);
      return n && (n === name || n.indexOf(name) >= 0);
    });
  };

  const matchText = (value, exact, root) => {
    root = root || document;
    const hits = Array.from(root.querySelectorAll('*')).filter((e) => {
      const t = flat(e.innerText);
      if (!t) return false;
      return exact ? t === value : t.indexOf(value) >= 0;
    });
    const set = new Set(hits);
    return hits.filter((e) => {
      for (const d of e.querySelectorAll('*')) if (set.has(d)) return false;
      return true;
    });
  };

  const uniqueOrNth = (list, el, engine, args, score) => {
    let idx = list.indexOf(el);
    if (idx < 0) {
      const inside = list.filter((x) => el.contains(x));
      if (inside.length !== 1) return null;
      idx = list.indexOf(inside[0]);
    }
    if (idx < 0) return null;
    if (list.length === 1) return { engine, args, score };
    return { engine, args, score: score + SCORE.nth, nth: idx };
  };

  const buildSelector = (el) => {
    const out = [];
    const root = scopeElOf(el) || document;
    const push = (c) => { if (c) out.push(c); };
    const name = clean(accessibleName(el));
    const role = roleOf(el);

    const testid = el.getAttribute('data-testid');
    if (testid) push(uniqueOrNth(Array.from(root.querySelectorAll('[data-testid="' + esc(testid) + '"]')), el, 'testid', { value: testid }, SCORE.testid));

    ['data-test', 'data-qa', 'data-cy'].forEach((attrName) => {
      const v = el.getAttribute(attrName);
      if (v) push(uniqueOrNth(Array.from(root.querySelectorAll('[' + attrName + '="' + esc(v) + '"]')), el, 'css', { value: '[' + attrName + '="' + v + '"]' }, SCORE.testAttr));
    });

    if (role && name && name.length <= TEXT_MAX && NAME_ROLES.has(role)) {
      push(uniqueOrNth(matchRole(role, name, root), el, 'role', { role, name }, SCORE.roleName));
    }
    if (role && NAME_ROLES.has(role)) push(uniqueOrNth(matchRole(role, '', root), el, 'role', { role }, SCORE.roleNoName));

    const placeholder = el.getAttribute('placeholder');
    if (placeholder) push(uniqueOrNth(Array.from(root.querySelectorAll('[placeholder="' + esc(placeholder) + '"]')), el, 'placeholder', { value: placeholder }, SCORE.placeholder));

    if (el.id) {
      const label = root.querySelector('label[for="' + esc(el.id) + '"]');
      const labelText = label ? clean(label.innerText) : '';
      if (labelText) push({ engine: 'label', args: { value: labelText }, score: SCORE.label });
      push(uniqueOrNth(Array.from(root.querySelectorAll('#' + esc(el.id))), el, 'css', { value: '#' + el.id }, SCORE.cssId));
    }

    // 标签 + 类名（如 canvas.amap-layer），比整条祖先链稳定
    const tagName = el.tagName.toLowerCase();
    const stateCls = (typeof el.className === 'string' ? el.className : '')
      .split(/\s+/)
      .filter((c) => c && !STATE_CLASS.test(c))
      .slice(0, 2);
    if (stateCls.length) {
      const clsSel = tagName + '.' + stateCls.map(esc).join('.');
      push(uniqueOrNth(Array.from(root.querySelectorAll(clsSel)), el, 'css', { value: clsSel }, SCORE.cssAttr));
    }

    const alt = el.getAttribute('alt');
    if (alt) push(uniqueOrNth(Array.from(root.querySelectorAll('[alt="' + esc(alt) + '"]')), el, 'alt', { value: alt }, SCORE.alt));

    const text = clean(el.innerText);
    if (text && text.length <= TEXT_MAX && textCandidateAllowed(el)) {
      const value = ownTextOf(el).length > 0 ? text : leafText(el);
      if (value) {
        push(uniqueOrNth(matchText(value, true, root), el, 'text', { value, exact: true }, SCORE.text));
        push(uniqueOrNth(matchText(value, false, root), el, 'text', { value, exact: false }, SCORE.text + 20));
      }
    }

    const title = el.getAttribute('title');
    if (title) push(uniqueOrNth(Array.from(root.querySelectorAll('[title="' + esc(title) + '"]')), el, 'title', { value: title }, SCORE.title));

    const path = cssPath(el);
    if (path) push(uniqueOrNth(Array.from(root.querySelectorAll(path)), el, 'css', { value: path }, SCORE.cssFallback));

    if (!out.length) return null;
    out.sort((a, b) => a.score - b.score);
    const best = out[0];
    return {
      selector: best,
      score: best.score,
      candidates: out.slice(0, 3).map((c) => ({ engine: c.engine, args: c.args, score: c.score, nth: c.nth })),
    };
  };

  const describe = (el) => {
    const built = buildSelector(el);
    return {
      tag: el.tagName.toLowerCase(),
      selector: built ? built.selector : { engine: 'css', args: { value: cssPath(el) }, score: SCORE.cssFallback },
      candidates: built ? built.candidates : [],
      score: built ? built.score : SCORE.cssFallback,
      scope: scopeOf(el),
    };
  };

  const panel = document.createElement('div');
  panel.style.cssText = 'position:fixed;z-index:2147483647;top:12px;right:12px;background:#111827;color:#fff;' +
    'font:12px/1.6 system-ui,sans-serif;padding:8px 10px;border-radius:8px;box-shadow:0 6px 20px rgba(0,0,0,.35);' +
    'display:flex;gap:10px;align-items:center;user-select:none';
  const btn = document.createElement('button');
  btn.textContent = '开始录制';
  btn.style.cssText = 'border:0;border-radius:6px;padding:5px 10px;cursor:pointer;font:inherit;background:#334155;color:#fff';
  const cnt = document.createElement('span');
  cnt.style.cssText = 'color:#94a3b8;font-family:ui-monospace,monospace';
  panel.appendChild(btn);
  panel.appendChild(cnt);
  panel.id = '__uiaPanel';
  const mount = () => (document.body || document.documentElement).appendChild(panel);
  if (document.body) mount();
  else document.addEventListener('DOMContentLoaded', mount, { once: true });

  let recording = sessionStorage.getItem('__uiaRecOn') === '1';
  let steps = Number(sessionStorage.getItem('__uiaSteps') || 0);
  const sync = () => {
    btn.textContent = recording ? '停止录制' : '开始录制';
    btn.style.background = recording ? '#dc2626' : '#334155';
    cnt.textContent = steps + ' 步';
  };
  const bump = () => {
    steps += 1;
    sessionStorage.setItem('__uiaSteps', String(steps));
    cnt.textContent = steps + ' 步';
  };
  sync();

  btn.addEventListener('click', () => {
    if (recording) flushPending();
    recording = !recording;
    sessionStorage.setItem('__uiaRecOn', recording ? '1' : '0');
    sync();
  });

  const lastAction = { key: '', at: 0 };
  const emit = (action) => {
    const key = JSON.stringify(action);
    const at = Date.now();
    if (key === lastAction.key && at - lastAction.at < 800) return;
    lastAction.key = key;
    lastAction.at = at;
    send(action);
    bump();
  };

  document.addEventListener('click', (e) => {
    if (!recording || panel.contains(e.target)) return;

    // canvas（地图/图表）没有文本和 role，必须按元素内相对坐标点击
    const canvas = e.target.tagName === 'CANVAS' ? e.target : e.target.closest('canvas');
    if (canvas) {
      const rect = canvas.getBoundingClientRect();
      emit({
        type: 'click',
        ...describe(canvas),
        position: {
          x: Math.round(e.clientX - rect.left),
          y: Math.round(e.clientY - rect.top),
        },
      });
      return;
    }

    // 纯图标（img/svg/图标字体）没有文本，pickTarget 会爬到带文字的表单项上；先按图标本身记
    const raw = e.target;
    if (raw && raw.nodeType === 1 && (['IMG', 'SVG', 'PATH'].includes(raw.tagName) || /(^|[\s_-])icon($|[\s_-])/i.test(raw.getAttribute('class') || ''))) {
      const owner = raw.closest('button,a,[role=button],.el-button');
      if (owner && flat(owner.innerText).length === 0) {
        emit({ type: 'click', ...describe(owner) });
        return;
      }
      if (!owner) {
        const node = raw.tagName === 'PATH' ? raw.closest('svg') || raw : raw;
        emit({ type: 'click', ...describe(node) });
        return;
      }
    }

    const el = pickTarget(e);
    const tag = el.tagName.toLowerCase();
    // 只读 input（el-select / 日期 / 级联的下拉触发器）要点开下拉，必须记成 click；普通输入框只记 fill
    const dropdownTrigger =
      tag === 'input' && (el.readOnly || !!el.closest('.el-select, .el-cascader, .el-date-editor'));
    const textish =
      !dropdownTrigger &&
      (tag === 'select' ||
        tag === 'textarea' ||
        (tag === 'input' && !['checkbox', 'radio', 'button', 'submit', 'file', 'image', 'range', 'color'].includes(el.type)));
    if (textish) return;
    const interactive = dropdownTrigger || el.matches(INTERACTIVE) || looksClickable(el);
    if (!interactive && ownTextOf(el).length === 0) return;
    emit({ type: 'click', ...describe(el) });
  }, true);

  const focused = new WeakMap();
  document.addEventListener('focusin', (e) => {
    focused.set(e.target, e.target.value);
  }, true);

  // 环境配置里绑定过的元素：录制时写成 {{变量名}}，由平台在运行时填值
  const matchBinding = (el) => {
    const list = window.__uiaBindings || [];
    const labelOf = (node) => {
      if (node.id) {
        const lbl = document.querySelector('label[for="' + esc(node.id) + '"]');
        if (lbl) return flat(lbl.innerText);
      }
      const wrap = node.closest('label');
      return wrap ? flat(wrap.innerText) : '';
    };
    for (const b of list) {
      const value = b.value || '';
      if (b.strategy === 'testid' && el.getAttribute('data-testid') === value) return b.varKey;
      if (b.strategy === 'placeholder' && el.getAttribute('placeholder') === value) return b.varKey;
      if (b.strategy === 'label' && labelOf(el) === value) return b.varKey;
      if (b.strategy === 'role') {
        const name = value.split('|')[1] || '';
        if (accessibleName(el) === name) return b.varKey;
      }
      if (b.strategy === 'css') {
        try {
          const hit = el.matches(value) ? el : null;
          if (hit) return b.varKey;
        } catch (e) {
          /* 选择器不合法就跳过 */
        }
      }
    }
    return null;
  };

  const pending = new Map();
  const fillable = (el) => {
    if (!el || !('value' in el)) return false;
    const tag = el.tagName.toLowerCase();
    if (tag !== 'input' && tag !== 'textarea') return false;
    return !(el.type === 'checkbox' || el.type === 'radio' || el.readOnly || el.disabled);
  };
  const commitFill = (el) => {
    if (!recording) return;
    if (!fillable(el)) return;
    const before = focused.get(el);
    if (before === el.value) return;
    focused.set(el, el.value);
    const varKey = matchBinding(el);
    emit({ type: 'fill', value: varKey ? '{{' + varKey + '}}' : el.value, varKey, ...describe(el) });
  };
  const flushPending = () => {
    for (const el of Array.from(pending.keys())) {
      clearTimeout(pending.get(el));
      pending.delete(el);
      commitFill(el);
    }
  };

  // 有的输入框不触发 change（受控组件、点别处前就切走），打字停 500ms 也落一步
  document.addEventListener('input', (e) => {
    if (!recording || !fillable(e.target)) return;
    const el = e.target;
    clearTimeout(pending.get(el));
    pending.set(el, setTimeout(() => {
      pending.delete(el);
      commitFill(el);
    }, 500));
  }, true);
  document.addEventListener('change', (e) => {
    if (e.target && e.target.tagName === 'SELECT') {
      if (!recording) return;
      const opt = e.target.options[e.target.selectedIndex];
      const varKey = matchBinding(e.target);
      emit({ type: 'select', value: varKey ? '{{' + varKey + '}}' : e.target.value,
             varKey, label: opt ? opt.textContent.trim() : '', ...describe(e.target) });
      return;
    }
    if (e.target) { clearTimeout(pending.get(e.target)); pending.delete(e.target); }
    commitFill(e.target);
  }, true);
  document.addEventListener('keydown', (e) => {
    if (!recording) return;
    if (e.key === 'Enter' && e.target && e.target.tagName === 'INPUT') {
      commitFill(e.target);
      emit({ type: 'press', key: 'Enter', ...describe(e.target) });
    }
  }, true);
})();
'''.strip()
