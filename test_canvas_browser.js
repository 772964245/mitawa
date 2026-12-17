// Runs only inside a disposable copy of the bundled demo in headless Chrome.
(() => {
  function check(ok, label) {
    if (!ok) throw Error(label);
  }
  const el = selector => {
    const found = document.querySelector(selector);
    check(found, selector);
    return found;
  };
  const button = (op, key) => el('[data-op="' + op + '"]' +
    (key === undefined ? "" : '[data-key="' + key + '"]')).click();
  const contains = (selector, value) => check(el(selector).innerText.includes(value), value);
  try {
    check(document.querySelectorAll(".node").length === 6, "page count");
    check(document.querySelectorAll(".preview").length === 4, "previews");
    const world = el("#world");
    const original = world.style.transform;
    button("plus");
    check(world.style.transform !== original, "zoom");
    button("fit");
    check(world.style.transform === original, "fit");
    const startX=cards[0].x;
    cards[0].x=-36;
    persist();
    const first=flow[0];
    flow.unshift({id:"next",name:"New",x:0,y:0,status:"unverified",next:[],hits:[]});
    build();
    check(cards[1].n===first&&cards[1].x===-36,"stable position");
    check(cards[0].x>=cards[1].x+cards[1].w,"new page collision");
    flow.shift();
    build();reset();
    check(cards[0].x===startX,"reset this view");
    button("enter", 3);
    contains("#context", "离线阅读");
    check(el('[data-i="0"]').dataset.status === "pass", "observed pass");
    check(el('[data-i="2"]').dataset.status === "fail", "observed failure");
    check(el('[data-i="3"]').dataset.status === "unverified", "unknown step");
    button("enter", 2);
    contains("#context", "读取本地缓存");
    button("inspect", 0);
    contains("#panel", "未找到 A17");
    button("tab", 2);
    contains("#panel", "调整离线恢复规则");
    button("depth", -1);
    check(world.style.transform === original, "restore viewport");
    button("group", "pending");
    check(document.querySelectorAll(".result").length === 4, "unverified cases");
    button("dismiss");
    button("group", "bad");
    check(document.querySelectorAll(".result").length === 1, "failed case");
    button("found", 0);
    contains("#panel", "断网重启后阅读");
    document.body.dataset.smoke = "passed";
  } catch (error) {
    document.body.dataset.failure = String(error);
  }
})();
