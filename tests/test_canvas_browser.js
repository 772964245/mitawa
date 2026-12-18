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
    const description = el(".small .info p");
    description.textContent = "Restore the original article and the reader's saved position after signing in.";
    const box = description.getBoundingClientRect();
    const card = description.closest(".card");
    const footer = card.querySelector(".foot");
    check(box.height > 0 && box.bottom <= footer.getBoundingClientRect().top + 0.5,
          "description stays above actions");
    for (const action of footer.querySelectorAll("button")) {
      const rect = action.getBoundingClientRect();
      check(rect.height > 0 && rect.bottom <= card.getBoundingClientRect().bottom + 0.5,
            "compact card clips footer button");
    }
    const world = el("#world");
    const original = world.style.transform;
    button("plus");
    check(world.style.transform !== original, "zoom");
    button("fit");
    check(world.style.transform === original, "fit");
    const lastPage = flow[5];
    const previousColumn = lastPage.x;
    lastPage.x = 3;
    stage.style.width = "1390px";
    stage.style.height = "844px";
    build();
    drawCards();
    button("fit");
    minimap();
    const hit = el('[data-i="5"] .foot button:last-child').getBoundingClientRect();
    const map = el("#mini").getBoundingClientRect();
    check(hit.bottom <= map.top || hit.right <= map.left,
          "minimap covers action after fit");
    stage.style.width = stage.style.height = "";
    lastPage.x = previousColumn;
    build();
    drawCards();
    button("fit");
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
    button("close");
    button("home");
    const web = el(".preview");
    const imageSrc = web.src;
    check(web.width > web.height, "default wide preview");
    goCase("repeat");
    button("platform", "h5");
    check(focusCase === "repeat" && selected === 1, "selected case follows the platform");
    button("close");
    check(el(".preview").src !== imageSrc && el(".preview").height > el(".preview").width, "H5 companion");
    button("platform", "web");
    check(el(".preview").src === imageSrc, "restore Web");
    const beforeRecap=world.style.transform;
    button("lane","impact");
    contains("#modal","影响待核");
    button("dismiss");
    button("recap");
    contains("#modal","交付回顾");
    contains("#modal","基线");
    contains("#modal","断网重启后阅读");
    button("dismiss");
    check(world.style.transform===beforeRecap,"recap does not move canvas");
    const input=el("#lookup");
    input.value="按用户读取索引";
    input.dispatchEvent(new Event("input"));
    contains("#matches","离线阅读 / 读取本地缓存 / 按用户读取索引");
    el("#matches button").click();
    contains("#panel","按用户读取索引");
    check(document.querySelectorAll(".twig.here").length >= 3, "reveal tree ancestors");
    button("lane", "verify");
    contains("#modal","断网重启后阅读");
    button("dismiss");
    button("lane","accepted");
    check(!el("#modal").innerText.includes("断网重启后阅读"),"failed case leaked into accepted");
    button("dismiss");
    button("selection");
    contains("#modal", "增量验收");
    contains("#modal", "当前工作区");
    check(el("#modal .planRows details"), "missing selection reasons");
    button("dismiss");
    const sampleKey=Object.keys(data.selection.items)[0];
    const sampleItem=data.selection.items[sampleKey];
    sampleItem.triage="reuse";
    sampleItem.proof=["example boundary <script>"];
    data.selection.triage={reuse:[sampleKey],merge:[],process:[],retest:[]};
    button("lane","impact");
    contains("#modal","沿用旧证据");
    el(".triage summary").click();
    el(".triage .proof summary").click();
    contains("#modal","example boundary <script>");
    check(!document.querySelector(".triage script"),"proof must be plain text");
    button("dismiss");
    document.body.dataset.smoke = "passed";
  } catch (error) {
    document.body.dataset.failure = String(error);
  }
})();
