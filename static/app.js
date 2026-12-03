const $ = id => document.getElementById(id);
const assets = [
  ["nasdaq", "纳斯达克综合指数", "IXIC", "Yahoo Finance", "https://finance.yahoo.com/quote/%5EIXIC/"],
  ["sp500", "标普 500", "SPX", "Yahoo Finance", "https://finance.yahoo.com/quote/%5EGSPC/"],
  ["pearl", "PeARL 珍珠币", "PEARL/USD", "Kraken", "https://pro.kraken.com/app/trade/pearl-usd"],
];
const categories = {all:"全部", us:"美股", broad:"宽基", industry_theme:"行业主题", hong_kong:"港股", style_strategy:"风格策略"};
const columns = {name:"指数", pe:"PE", peRank:"PE 分位", pbRank:"PB 分位", psRank:"PS 分位", tone:"PE 温度", date:"数据日"};
const temperatures = ["极冷", "偏冷", "正常", "偏热", "极热"];
const benchmarks = [["000300","沪深300"], ["000905","中证500"], ["000852","中证1000"]];
let selected = "all";
let snapshot = {};
let busy = false;
const escapeHtml = value => String(value ?? "").replace(/[&<>"']/g, char =>
  ({"&":"&amp;", "<":"&lt;", ">":"&gt;", '"':"&quot;", "'":"&#39;"})[char]);
const pct = n => Number.isFinite(n) ? n.toFixed(1) + "%" : "—";
const stamp = iso => new Date(iso).toLocaleString("zh-CN", {month:"2-digit",day:"2-digit",hour:"2-digit",minute:"2-digit",hour12:false});
function chart(values, id) {
  const low = Math.min(...values), high = Math.max(...values);
  const coords = values.map((v,i) => [2 + i * 296 / (values.length-1), high === low ? 25 : 48 - (v-low)*44/(high-low)]);
  const line = coords.map(point => point.join(",")).join(" ");
  const [x,y] = coords.at(-1);
  return `<svg class="spark" role="img" aria-label="最近 ${values.length} 个日线价格点" viewBox="0 0 302 54" preserveAspectRatio="none">
    <defs><linearGradient id="${id}-fill" x1="0" x2="0" y1="0" y2="1"><stop stop-color="currentColor" stop-opacity=".25"/><stop offset="1" stop-color="currentColor" stop-opacity="0"/></linearGradient></defs>
    <polygon points="2,54 ${line} ${x},54" fill="url(#${id}-fill)"/><polyline points="${line}" fill="none" stroke="currentColor" stroke-width="2" vector-effect="non-scaling-stroke"/><circle cx="${x}" cy="${y}" r="2.6" fill="currentColor"/></svg>`;
}
function renderDomestic() {
  const item = snapshot.valuations;
  const rows = item?.data?.rows;
  $("benchmarks").innerHTML = benchmarks.map(([code,name]) => {
    const row = rows?.find(row => row.code === code);
    if (!row) {
      const message = rows ? "本期缺少数据" : item?.status === "unavailable" ? "采集失败" : "等待数据";
      return `<div class="benchmark"><b>${name}</b><small>${message}</small></div>`;
    }
    const tone = row.tone ?? "—";
    const heat = /热/.test(tone) ? "hot" : /冷/.test(tone) ? "cold" : "";
    return `<div class="benchmark"><a href="${escapeHtml(row.url)}" rel="noreferrer" target="_blank">${name} ↗</a>
      <div><strong>${pct(row.peRank)}</strong> <span class="tone ${heat}">${escapeHtml(tone)}</span></div>
      <small>${escapeHtml(row.date)}${item.status === "cached" ? " · 缓存" : ""}</small></div>`;
  }).join("");
}
function sourceWarnings() {
  const feeds = [...assets.map(([id,name]) => [id,name]), ["valuations","中港指数估值"], ["usValuations","美股指数估值"]];
  const messages = [];
  for (const [id,name] of feeds) {
    const item = snapshot[id];
    if (item?.status === "unavailable") messages.push(`${name}采集失败，暂无数据，将自动重试。`);
    if (item?.status === "cached") {
      const reason = item.failedAt ? "更新失败" : "正在更新";
      messages.push(`${name}${reason}，显示 ${stamp(item.fetched)} 的缓存。`);
    }
  }
  return messages.join(" ");
}
function renderQuotes() {
  $("quotes").innerHTML = assets.map(([id,name,ticker,source,url]) => {
    const item = snapshot[id], data = item?.data;
    const head = `<div class="q-head"><h3>${name}</h3><span class="ticker">${ticker}</span></div>`;
    if (!data) return `<article class="quote ${id}">${head}<p class="empty">${item?.status === "unavailable" ? "行情暂不可用 · 等待重试" : "正在读取行情…"}</p></article>`;
    const coin = id === "pearl";
    const price = data.price.toLocaleString("en-US", {minimumFractionDigits:coin ? 4 : 2, maximumFractionDigits:coin ? 4 : 2});
    const change = (data.change > 0 ? "+" : "") + data.change.toFixed(2) + "%";
    return `<article class="quote ${id}">${head}
      <div class="price">${price}<small>${coin ? "USD" : "点"}</small></div>
      <p class="move"><b>${change}</b> ${coin ? "较前一 UTC 日收盘" : "较前收盘"}</p>
      ${chart(data.series,id)}<div class="rank"><span>近 ${data.count} ${coin ? "日" : "个交易日"}价格分位</span><b>${pct(data.rank)}</b></div>
      <div class="track"><i style="width:${data.rank}%"></i></div>
      <div class="q-foot"><span>${escapeHtml(data.date)} · <a target="_blank" rel="noreferrer" href="${url}">${source} ↗</a></span><span>${item.status === "ok" ? "采集" : "缓存"} ${stamp(item.fetched)}</span></div></article>`;
  }).join("");
}
function setupSorting() {
  const header = $("columns"), select = $("order");
  for (const [key,label] of Object.entries(columns)) {
    const cell = document.createElement("th");
    cell.scope = "col";
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = label;
    cell.dataset.key = key;
    button.addEventListener("click", () => {
      const [current,direction] = select.value.split(":");
      const ascending = current === key ? direction === "desc" : key === "name";
      select.value = key + (ascending ? ":asc" : ":desc");
      renderTable();
    });
    cell.append(button);
    header.append(cell);
    for (const [direction,text] of [["desc","降序"],["asc","升序"]]) {
      select.add(new Option(`${label} · ${text}`, `${key}:${direction}`));
    }
  }
}
function sortValue(row, key) {
  if (key === "tone") {
    const rank = temperatures.indexOf(row.tone);
    return rank < 0 ? null : rank;
  }
  return row[key] === "" ? null : row[key];
}
function sortRows(rows) {
  const [key, direction] = $("order").value.split(":");
  for (const th of $("columns").children) {
    if (th.dataset.key === key) th.setAttribute("aria-sort", direction === "asc" ? "ascending" : "descending");
    else th.removeAttribute("aria-sort");
  }
  if (key === "source") return;
  rows.sort((left,right) => {
    const a = sortValue(left,key), b = sortValue(right,key);
    if (a == null || b == null) return Number(a == null) - Number(b == null);
    const delta = typeof a === "string" ? a.localeCompare(b,"zh-CN",{numeric:true}) : a - b;
    return direction === "asc" ? delta : -delta;
  });
}
function renderTable() {
  const regionalFeeds = [["中港",snapshot.valuations], ["美股",snapshot.usValuations]];
  const all = regionalFeeds.flatMap(([,feed]) => feed?.data?.rows ?? []);
  const query = $("search").value.replace(/\s+/g,"").toLowerCase();
  const rows = all.filter(row => (selected === "all" || row.category === selected) &&
    (row.name + row.code).replace(/\s+/g,"").toLowerCase().includes(query));
  sortRows(rows);
  const feedTimes = regionalFeeds.map(([label,feed]) => {
    if (feed?.fetched) return label + (feed.status === "cached" ? "缓存 " : "采集 ") + stamp(feed.fetched);
    return label + (feed?.status === "unavailable" ? "暂不可用" : "读取中");
  });
  $("table-state").textContent = [`${rows.length} / ${all.length} 个指数`, ...feedTimes].join(" · ");
  $("rows").innerHTML = rows.map(row => {
    const tone = row.tone || "—", heat = /热/.test(tone) ? "hot" : /冷/.test(tone) ? "cold" : "";
    const color = {hot:"#da9556",cold:"#6badad","":"#8ca98f"}[heat];
    const detailUrl = row.category === "us" ? "/sources/xueqiu#" + encodeURIComponent(row.code) : row.url;
    return `<tr><td><a target="_blank" rel="noreferrer" href="${escapeHtml(detailUrl)}">${escapeHtml(row.name)} ↗</a><small>${escapeHtml(row.code)}</small></td>
      <td>${row.pe?.toFixed(2) ?? "—"}</td><td><span class="meter"><i style="--accent:${color};width:${row.peRank ?? 0}%"></i></span>${pct(row.peRank)}</td>
      <td>${pct(row.pbRank)}</td><td>${pct(row.psRank)}</td><td><span class="tone ${heat}">${escapeHtml(tone)}</span></td><td>${escapeHtml(row.date || "—")}</td></tr>`;
  }).join("");
  if (all.length && !rows.length) $("rows").innerHTML = '<tr><td colspan="7">没有匹配的指数</td></tr>';
}
async function refresh() {
  if (busy) return;
  busy = true;
  $("refresh").disabled = true;
  try {
    const response = await fetch("/api/market", {cache:"no-store",signal:AbortSignal.timeout(12000)});
    if (!response.ok) throw Error("HTTP " + response.status);
    snapshot = await response.json();
    renderDomestic();
    renderQuotes();
    renderTable();
    $("notice").textContent = sourceWarnings();
  } catch {
    const hasData = Object.values(snapshot).some(item => item?.data);
    $("notice").textContent = (hasData ? "行情服务读取失败，保留上次显示的数据。" : "行情服务读取失败，尚未取得数据。") +
      "页面每分钟重试，也可点击「刷新数据」。";
  } finally {
    busy = false;
    $("refresh").disabled = false;
  }
}
$("filters").innerHTML = Object.entries(categories).map(([key,label]) =>
  `<button type="button" data-key="${key}" aria-pressed="${key === selected}">${label}</button>`).join("");
$("filters").addEventListener("click", event => {
  const button = event.target.closest("button");
  if (!button) return;
  selected = button.dataset.key;
  for (const filter of $("filters").children) filter.setAttribute("aria-pressed", filter === button);
  renderTable();
});
$("today").textContent = new Date().toLocaleDateString("zh-CN",{year:"numeric",month:"long",day:"numeric",weekday:"short"});
$("search").addEventListener("input",renderTable);
$("order").addEventListener("change",renderTable);
$("refresh").addEventListener("click",refresh);
setupSorting();
renderDomestic();
renderQuotes();
renderTable();
refresh();
setInterval(refresh, 60000);
