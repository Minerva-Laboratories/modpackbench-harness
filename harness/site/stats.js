// The Statistics screen of Minecraft for the moment on the picture: General, Blocks and items, Mobs. The data is that of stats-<clock>.
const make = (tag, props = {}, ...inside) => { const e = Object.assign(document.createElement(tag), props); e.append(...inside); return e; };
const number = n => Number(n || 0).toLocaleString("en");
const TABS = {general: "General", blocks: "Blocks and items", mobs: "Mobs"};
// What the table shows of each entry, with the words of the game. The first column is the name.
const COLUMNS = {
  blocks: [["name", "Name"], ["mined", "Mined"], ["crafted", "Crafted"], ["used", "Used"], ["broken", "Broken"], ["picked", "Picked up"], ["dropped", "Dropped"]],
  mobs: [["name", "Name"], ["killed", "Killed by the player"], ["killedBy", "Killed the player"]],
};
const OLD = 3600;  // seconds. The game saves every 45 while it runs, and of long ago one copy for each 20 minutes stays.
const FIRST = 80;  // rows of a table at once; the next ones come when somebody scrolls to them

/** ROOT is the section, HOUR writes a time by the clock. */
export function createStats({root, hour}) {
  let data = null, moment = 0, tab = "general", words = "", many = FIRST, made = "";
  const sorts = {blocks: ["mined", -1], mobs: ["killed", -1]}, tops = {};
  const when = make("p", {className: "soft"});
  const search = make("input", {type: "search", placeholder: "Search", ariaLabel: "Search the statistics", autocomplete: "off", spellcheck: false,
    oninput: () => { words = search.value.toLowerCase().trim(); many = FIRST; body.scrollTop = 0; draw(); }});
  const tabs = make("div", {className: "choice", role: "tablist", ariaLabel: "Statistics"}, ...Object.entries(TABS).map(([name, text]) => {
    const b = make("button", {type: "button", role: "tab", textContent: text, onclick: () => { tops[tab] = body.scrollTop; tab = name; many = FIRST; draw(); body.scrollTop = tops[tab] || 0; }});
    b.dataset.tab = name;
    return b;
  }));
  const body = make("div", {className: "body", tabIndex: 0, role: "tabpanel"});
  root.replaceChildren(make("div", {className: "top"}, make("h2", {textContent: "Statistics"}), when), make("div", {className: "tools"}, tabs, search), body);

  const more = new IntersectionObserver(seen => { if (seen.some(e => e.isIntersecting)) { many += FIRST; draw(); } });  // the end of the table is in sight
  const found = rows => words ? rows.filter(r => r.name.toLowerCase().includes(words)) : rows;
  const none = text => make("p", {className: "soft none", textContent: text});
  function general() {
    const rows = found(data.general || []);
    if (!rows.length) return [none(words ? "Nothing has this name." : "Nothing is counted yet.")];
    return [make("ul", {}, ...rows.map(r => make("li", {}, make("span", {textContent: r.name}), make("b", {textContent: r.text ?? number(r.value)}))))];
  }
  function table(kind) {
    const [key, way] = sorts[kind], all = found(data[kind] || []);
    if (!all.length) return [none(words ? "Nothing has this name." : kind === "mobs" ? "It has met no mob yet." : "Nothing is counted yet.")];
    const rows = [...all].sort((a, b) => key === "name" ? way * a.name.localeCompare(b.name) : way * ((a[key] || 0) - (b[key] || 0)) || a.name.localeCompare(b.name));
    const head = make("tr", {}, ...COLUMNS[kind].map(([name, text]) => {
      const th = make("th", {scope: "col"}, make("button", {type: "button", textContent: text, onclick: () => {
        sorts[kind] = [name, name === key ? -way : name === "name" ? 1 : -1]; many = FIRST; draw(); body.querySelector('[data-sort="' + name + '"]').focus();
      }}));
      th.firstChild.dataset.sort = name;
      if (name === key) th.setAttribute("aria-sort", way > 0 ? "ascending" : "descending");
      return th;
    }));
    const lines = rows.slice(0, many).map(r => make("tr", {}, ...COLUMNS[kind].map(([name], i) => {
      if (i) return make("td", {textContent: r[name] ? number(r[name]) : "", className: name === key ? "chosen" : ""});
      const cell = make("th", {scope: "row"});
      if (kind === "blocks") {
        const icon = make("span", {className: "icon16"});
        if (r.icon) icon.style.backgroundImage = "url(icon-" + r.icon + ")";
        cell.append(make("div", {}, icon, make("span", {textContent: r.name})));
      } else cell.textContent = r.name;
      return cell;
    })));
    return [make("table", {className: kind}, make("thead", {}, head), make("tbody", {}, ...lines)), ...(rows.length > many ? [none(number(rows.length - many) + " more")] : [])];
  }
  function tell() {
    const at = data && data.at, text = !at ? "" : at > moment + 60 ? "From " + hour(at) + ", the first ones that were saved" : moment - at > OLD ? "From " + hour(at) + ". Nothing newer was saved for this moment."
      : "As of " + hour(at);
    if (when.textContent !== text) when.textContent = text;
  }
  function draw() {
    for (const b of tabs.children) { b.setAttribute("aria-selected", b.dataset.tab === tab); b.tabIndex = b.dataset.tab === tab ? 0 : -1; }
    tell();
    const top = body.scrollTop;
    body.replaceChildren(...(!data ? [none("The statistics of this moment are not here yet.")] : tab === "general" ? general() : table(tab)));
    body.scrollTop = top;
    more.disconnect();
    if (data && tab !== "general" && many < (data[tab] || []).length && body.lastElementChild.matches(".none")) more.observe(body.lastElementChild);
  }
  tabs.onkeydown = e => {
    const step = {ArrowLeft: "previousElementSibling", ArrowRight: "nextElementSibling"}[e.key];
    if (!step) return;
    e.preventDefault(); e.stopPropagation();
    const next = tabs.querySelector("[aria-selected=true]")[step];
    if (next) { next.click(); next.focus(); }
  };
  draw();
  /** NEWS is the answer of stats-<clock>, or null when there is none, and AT that clock. */
  return {update(news, at) { const key = JSON.stringify(news); moment = at; if (key !== made) { made = key; data = news; draw(); } else tell(); }};
}
