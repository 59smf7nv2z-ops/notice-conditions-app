"""안내문 틀 직접 쓰기: 글 상자 + 값 블록(Streamlit components v2, 빌드 없이 HTML·CSS·JS).

- 블록(주소·사용승인일·접수기간 …)을 누르면 글 상자의 커서 자리에 {{지번주소}}처럼 들어간다. 끌어다 놓아도 된다.
- 블록에 마우스를 올리면 첫 번째 대상 건물로 채운 예시 값이 보인다.
- 글은 입력을 멈추고 0.6초 뒤(또는 글 상자를 벗어날 때) Python으로 보낸다. 값은 session_state[f"{key}-text"]가 기준이다.
"""

from __future__ import annotations

import streamlit as st

CSS = """
:host { display: block; }
*, *::before, *::after { box-sizing: border-box; }
.te { --pc: var(--st-primary-color, #c8323a); font-family: var(--st-font, sans-serif); color: var(--st-text-color, inherit);
  display: flex; flex-direction: column; gap: 10px; }
.te-groups { display: flex; flex-direction: column; gap: 6px; }
.te-group { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; }
.te-group > span { font-size: .8rem; opacity: .7; min-width: 3.2em; }
.te-chip { font: inherit; font-size: .85rem; line-height: 1; padding: 6px 10px; border-radius: 999px; cursor: grab;
  border: 1px solid color-mix(in srgb, var(--pc) 45%, transparent); background: color-mix(in srgb, var(--pc) 8%, transparent);
  color: inherit; }
.te-chip:hover { background: color-mix(in srgb, var(--pc) 16%, transparent); }
.te-chip:focus-visible { outline: 2px solid var(--pc); outline-offset: 2px; }
.te-chip:active { cursor: grabbing; }
.te-text { width: 100%; min-height: 320px; resize: vertical; padding: 12px 14px; border-radius: 8px;
  border: 1px solid rgba(127,127,127,.35); background: var(--st-secondary-background-color, transparent);
  color: inherit; font: inherit; font-size: .95rem; line-height: 1.6; }
.te-text:focus { outline: none; border-color: var(--pc); }
.te-hint { font-size: .8rem; opacity: .7; margin: 0; }
"""

HTML = (
    '<div class="te"><div class="te-groups" role="group" aria-label="값 블록"></div>'
    '<textarea class="te-text" spellcheck="false" aria-label="안내문 틀"></textarea>'
    '<p class="te-hint">블록을 누르면 커서 자리에 들어갑니다. 글 상자로 끌어다 놓아도 됩니다.</p></div>'
)

JS = """
export default function (component) {
  const { data, parentElement, setStateValue } = component;
  const root = parentElement.querySelector('.te');
  const box = root.querySelector('.te-text');
  root._send = setStateValue;
  if (box.getRootNode().activeElement !== box && box.value !== data.text) box.value = data.text;  // 쓰는 중에는 덮지 않는다

  const sig = JSON.stringify(data.groups);
  if (root._sig !== sig) {
    root._sig = sig;
    const wrap = root.querySelector('.te-groups');
    wrap.replaceChildren();
    for (const g of data.groups) {
      const row = document.createElement('div'); row.className = 'te-group';
      const lab = document.createElement('span'); lab.textContent = g.name; row.append(lab);
      for (const it of g.items) {
        const b = document.createElement('button');
        b.type = 'button'; b.className = 'te-chip'; b.draggable = true; b.textContent = it.k;
        b.title = '예: ' + it.s; b.dataset.tok = '{{' + it.k + '}}';
        b.setAttribute('aria-label', it.k + ' 블록 넣기, 예: ' + it.s);
        row.append(b);
      }
      wrap.append(row);
    }
  }
  if (root._wired) return;
  root._wired = true;

  let wait = null;
  const send = () => { clearTimeout(wait); wait = null; root._send('text', box.value); };
  const soon = () => { clearTimeout(wait); wait = setTimeout(send, 600); };
  box.addEventListener('input', soon);
  box.addEventListener('blur', () => { if (wait) send(); });
  root.addEventListener('click', (e) => {
    const b = e.target.closest('.te-chip'); if (!b) return;
    box.focus();
    box.setRangeText(b.dataset.tok, box.selectionStart, box.selectionEnd, 'end');  // 커서 자리(고른 글은 바꿈)
    soon();
  });
  root.addEventListener('dragstart', (e) => {
    const b = e.target.closest('.te-chip'); if (!b) return;
    e.dataTransfer.setData('text/plain', b.dataset.tok);   // 글 상자가 놓은 자리에 넣고 input을 보낸다
    e.dataTransfer.effectAllowed = 'copy';
  });
}
"""

_editor = st.components.v2.component("template_editor", html=HTML, css=CSS, js=JS)


def editor(key: str, groups: list[dict]) -> str:
    """groups=[{"name": "건물", "items": [{"k": "지번주소", "s": "예시 값"}]}]. 지금 글을 돌려준다."""
    tk = f"{key}-text"

    def sync() -> None:
        st.session_state[tk] = (st.session_state.get(key) or {}).get("text", st.session_state[tk])

    _editor(key=key, data={"text": st.session_state[tk], "groups": groups},
            default={"text": st.session_state[tk]}, on_text_change=sync)
    return st.session_state[tk]
