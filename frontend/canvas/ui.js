"use strict";
const $ = id => document.getElementById(id);
const esc = value => String(value ?? "").replace(/[&<>"']/g, c => ({
  "&":"&amp;", "<":"&lt;", ">":"&gt;", '"':"&quot;", "'":"&#39;"
})[c]);
const icons = {
  grid:"M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z",
  phone:"M7 2h10q2 0 2 2v16q0 2-2 2H7q-2 0-2-2V4q0-2 2-2 M11 18h2",
  logic:"M9 2h6v5H9z M12 7v5M5 16v-4h14v4 M2 16h6v5H2z M16 16h6v5h-6z",
  history:"M3 5v5h5 M3 10a9 9 0 1 1 1 7 M12 7v5l4 2",
  search:"M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0 M15 15l6 6",
  right:"M9 6l6 6-6 6", cross:"M6 6l12 12M6 18 18 6",
  plus:"M12 5v14M5 12h14", minus:"M5 12h14",
  pointer:"M4 3l16 9-7 1-3 7z",
  hand:"M6 13V6a1.7 1.7 0 0 1 3.4 0v5-7a1.7 1.7 0 0 1 3.4 0v7-6a1.7 1.7 0 0 1 3.4 0v7-4a1.7 1.7 0 0 1 3.4 0v7q0 7-7 7-4 0-6-3l-4-6q1-3 3.4 0Z",
  fit:"M3 9V4h5 M16 4h5v5 M21 15v5h-5 M8 20H3v-5 M8 8h8v8H8z",
  reset:"M4 4v6h6 M4 10a8.5 8.5 0 1 1 1 7",
  help:"M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0 M9 9a3 3 0 1 1 5 2l-2 2v1 M12 17v.2",
  tests:"M9 4H5v17h14V4h-4 M9 2h6v4H9z M8 13l3 3 5-6",
  branch:"M5 3v15a3 3 0 1 0 .1 0 M5 15q13 0 13-7 M18 8a3 3 0 1 1 .1 0",
  decision:"M12 2l10 10-10 10L2 12z M12 8v5 M12 16v.1",
  expand:"M14 4h6v6M20 4l-7 7M10 20H4v-6 M4 20l7-7",
  back:"M20 12H4 M10 6l-6 6 6 6",
  layers:"M2 7l10-5 10 5-10 5z M2 12l10 5 10-5M2 17l10 5 10-5"
};
const icon = k => `<svg class="ico ${k==='right'?'chev':''}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${icons[k]}"/></svg>`;
const op = (a,v="") => `data-op="${a}" data-key="${esc(v)}"`;
function btn(a, value, body, title="", cls="") {
  return `<button ${op(a,value)} class="${cls}" ${title?`title="${esc(title)}" aria-label="${esc(title)}"`:""}>${body}</button>`;
}
const names = {impact:data.selection?.triage?"已分流":"影响待核",pass:"通过",fail:"失败",blocked:"受阻",unverified:"未验证",partial:"部分验证",stale:"待复测",warn:"待核"};
const badge = s => `<span class="status ${esc(s)}">${esc(names[s]||"未验证")}</span>`;
const image = x => /^data:image\/(?:png|jpeg|webp|svg\+xml);base64,[a-zA-Z0-9+/=]+$/.test(x||"") ? x : "";
const date = x => String(x||"").replace("T"," ").slice(0,19);
const clamp = (x,l,h) => Math.min(h,Math.max(l,x));
