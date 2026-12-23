/* All-players table: fetch, filter, sort, paginate.
   States: loading (server-rendered skeleton), error (message + retry), empty, results. */
(function () {
  "use strict";
  var i18n = (window.__I18N && window.__I18N.players) || {};
  var region = document.getElementById("players-region");
  if (!region) return;

  var tbody = document.getElementById("players-body");
  var statusEl = document.getElementById("players-status");
  var pagerEl = document.getElementById("players-pager");
  var pageLabel = document.getElementById("page-label");
  var prevBtn = document.getElementById("page-prev");
  var nextBtn = document.getElementById("page-next");
  var form = document.getElementById("players-filters");
  var queryEl = document.getElementById("player-search");
  var teamEl = document.getElementById("player-team");
  var posEl = document.getElementById("player-pos");
  var qualifiedEl = document.getElementById("player-qualified");
  var skeleton = document.getElementById("players-skeleton");
  var tableWrap = document.getElementById("players-table-wrap");
  var stateBox = document.getElementById("players-state");
  var sortButtons = Array.prototype.slice.call(document.querySelectorAll(".sort-btn"));

  var PAGE_SIZE = 50;
  var allPlayers = null;
  var view = [];
  var page = 1;
  var sortKey = "score";
  var sortDir = "desc";
  var loading = false;
  var numberFormat = new Intl.NumberFormat((document.documentElement.lang || "en-US").replace("_", "-"));

  var COLUMNS = {
    player: { type: "text", value: function (p) { return p.name; } },
    team: { type: "text", value: function (p) { return p.team; } },
    pos: { type: "text", value: function (p) { return p.pos; } },
    g: { type: "num", value: function (p) { return p.g; } },
    mp: { type: "num", value: function (p) { return p.mp; } },
    pts: { type: "num", value: function (p) { return p.pts; } },
    reb: { type: "num", value: function (p) { return p.reb; } },
    ast: { type: "num", value: function (p) { return p.ast; } },
    stl: { type: "num", value: function (p) { return p.stl; } },
    blk: { type: "num", value: function (p) { return p.blk; } },
    tov: { type: "num", value: function (p) { return p.tov; } },
    fgPct: { type: "num", value: function (p) { return p.fgPct; } },
    fg3Pct: { type: "num", value: function (p) { return p.fg3Pct; } },
    ts: { type: "num", value: function (p) { return p.ts; } },
    efg: { type: "num", value: function (p) { return p.efg; } },
    usg: { type: "num", value: function (p) { return p.usg; } },
    astPct: { type: "num", value: function (p) { return p.astPct; } },
    trbPct: { type: "num", value: function (p) { return p.trbPct; } },
    tovPct: { type: "num", value: function (p) { return p.tovPct; } },
    per: { type: "num", value: function (p) { return p.per; } },
    ws: { type: "num", value: function (p) { return p.ws; } },
    ws48: { type: "num", value: function (p) { return p.ws48; } },
    obpm: { type: "num", value: function (p) { return p.obpm; } },
    dbpm: { type: "num", value: function (p) { return p.dbpm; } },
    bpm: { type: "num", value: function (p) { return p.bpm; } },
    vorp: { type: "num", value: function (p) { return p.vorp; } },
    rank: { type: "num", value: function (p) { return p.rank; } },
    score: { type: "num", value: function (p) { return p.score; } }
  };

  function t(key, fallback) { return i18n[key] || fallback; }

  function fold(text) {
    return String(text).normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
  }

  function fmt(value, digits) {
    if (value === null || value === undefined) return t("notQualified", "—");
    try {
      return new Intl.NumberFormat((document.documentElement.lang || "en-US").replace("_", "-"), {
        minimumFractionDigits: digits,
        maximumFractionDigits: digits
      }).format(value);
    } catch (e) {
      return value.toFixed(digits);
    }
  }

  function load() {
    if (loading) return;
    loading = true;
    showSkeleton(true);
    statusEl.hidden = true;
    pagerEl.hidden = true;
    tableWrap.hidden = true;
    clearBody();
    fetch("data/players.json")
      .then(function (res) {
        if (!res.ok) throw new Error("HTTP " + res.status);
        return res.json();
      })
      .then(function (data) {
        allPlayers = data.players || [];
        loading = false;
        showSkeleton(false);
        populateFilters();
        applyFilters(true);
      })
      .catch(function () {
        loading = false;
        showSkeleton(false);
        showError();
      });
  }

  function showSkeleton(on) {
    skeleton.hidden = !on;
    region.setAttribute("aria-busy", on ? "true" : "false");
  }

  function clearBody() {
    while (tbody.firstChild) tbody.removeChild(tbody.firstChild);
  }

  function populateFilters() {
    var teams = {};
    var positions = {};
    allPlayers.forEach(function (p) {
      if (p.team) teams[p.team] = p.teamName || p.team;
      if (p.pos) positions[p.pos] = true;
    });
    Object.keys(teams).sort(function (a, b) { return teams[a].localeCompare(teams[b]); }).forEach(function (abbr) {
      var opt = document.createElement("option");
      opt.value = abbr;
      opt.textContent = teams[abbr];
      teamEl.appendChild(opt);
    });
    Object.keys(positions).sort().forEach(function (pos) {
      var opt = document.createElement("option");
      opt.value = pos;
      opt.textContent = pos;
      posEl.appendChild(opt);
    });
  }

  function clearState() {
    while (stateBox.firstChild) stateBox.removeChild(stateBox.firstChild);
    stateBox.hidden = true;
  }

  function showError() {
    clearBody();
    tableWrap.hidden = true;
    clearState();
    stateBox.hidden = false;
    var box = document.createElement("div");
    box.className = "state state--error";
    box.setAttribute("role", "alert");
    var h = document.createElement("h2");
    h.textContent = t("errorTitle", "Player stats could not load");
    var p = document.createElement("p");
    p.textContent = t("errorBody", "The file players.json did not arrive. Check your connection, then try again.");
    var btn = document.createElement("button");
    btn.type = "button";
    btn.className = "button button--secondary";
    btn.textContent = t("retry", "Try again");
    btn.addEventListener("click", load);
    box.appendChild(h);
    box.appendChild(p);
    box.appendChild(btn);
    stateBox.appendChild(box);
  }

  function showEmpty() {
    clearBody();
    pagerEl.hidden = true;
    tableWrap.hidden = true;
    clearState();
    stateBox.hidden = false;
    var box = document.createElement("div");
    box.className = "state";
    var h = document.createElement("h2");
    h.textContent = t("emptyTitle", "No players match");
    var p = document.createElement("p");
    p.textContent = t("emptyBody", "Try a shorter name, or clear the filters to see all 501 players.");
    var btn = document.createElement("button");
    btn.type = "button";
    btn.className = "button button--secondary";
    btn.textContent = t("clear", "Clear filters");
    btn.addEventListener("click", function () {
      queryEl.value = "";
      teamEl.value = "";
      posEl.value = "";
      qualifiedEl.checked = false;
      applyFilters(true);
      queryEl.focus();
    });
    box.appendChild(h);
    box.appendChild(p);
    box.appendChild(btn);
    stateBox.appendChild(box);
  }

  function compare(a, b) {
    var col = COLUMNS[sortKey];
    var av = col.value(a);
    var bv = col.value(b);
    var an = av === null || av === undefined;
    var bn = bv === null || bv === undefined;
    if (an && bn) return 0;
    if (an) return 1; // missing values always sort last
    if (bn) return -1;
    var result;
    if (col.type === "num") result = av - bv;
    else result = String(av).localeCompare(String(bv));
    return sortDir === "asc" ? result : -result;
  }

  function cellFor(key, player, cell) {
    switch (key) {
      case "player": {
        cell.className = "player-cell";
        var link = document.createElement("a");
        link.href = "players/" + player.id + ".html";
        link.textContent = player.name;
        cell.appendChild(link);
        return cell;
      }
      case "team": {
        cell.textContent = player.team;
        cell.title = player.teamName;
        return cell;
      }
      case "pos":
        cell.textContent = player.pos;
        return cell;
      case "fgPct":
      case "fg3Pct":
      case "efg":
      case "ts": {
        var v = player[key];
        cell.textContent = v === null || v === undefined ? "—" : fmt(v * 100, 1);
        cell.className = "is-num" + (v === null || v === undefined ? " muted" : "");
        return cell;
      }
      case "ws48":
        cell.textContent = fmt(player.ws48, 3);
        cell.className = "is-num";
        return cell;
      case "usg":
      case "astPct":
      case "trbPct":
      case "tovPct":
      case "per":
      case "ws":
      case "obpm":
      case "dbpm":
      case "bpm":
      case "vorp":
        cell.textContent = fmt(player[key], 1);
        cell.className = "is-num";
        return cell;
      case "rank":
        cell.textContent = player.rank ? String(player.rank) : t("notQualified", "—");
        cell.className = "is-num" + (player.rank ? "" : " muted");
        return cell;
      case "score":
        cell.textContent = player.score === null || player.score === undefined ? t("notQualified", "—") : fmt(player.score, 1);
        cell.className = "is-num" + (player.score === null || player.score === undefined ? " muted" : "");
        return cell;
      case "g":
        cell.textContent = String(player.g);
        cell.className = "is-num";
        return cell;
      case "mp":
      case "pts":
      case "reb":
      case "ast":
      case "stl":
      case "blk":
      case "tov":
        cell.textContent = fmt(player[key], 1);
        cell.className = "is-num";
        return cell;
      default:
        cell.textContent = "";
        return cell;
    }
  }

  var COLUMN_ORDER = ["player", "team", "pos", "g", "mp", "pts", "reb", "ast", "stl", "blk", "tov", "fgPct", "fg3Pct", "ts", "efg", "usg", "astPct", "trbPct", "tovPct", "per", "ws", "ws48", "obpm", "dbpm", "bpm", "vorp", "rank", "score"];

  function renderPage() {
    clearState();
    tableWrap.hidden = false;
    clearBody();
    var total = view.length;
    var pages = Math.max(1, Math.ceil(total / PAGE_SIZE));
    if (page > pages) page = pages;
    var start = (page - 1) * PAGE_SIZE;
    var slice = view.slice(start, start + PAGE_SIZE);
    var frag = document.createDocumentFragment();
    slice.forEach(function (player) {
      var tr = document.createElement("tr");
      COLUMN_ORDER.forEach(function (key) {
        var cell = document.createElement("td");
        tr.appendChild(cellFor(key, player, cell));
      });
      frag.appendChild(tr);
    });
    tbody.appendChild(frag);

    statusEl.hidden = false;
    statusEl.textContent = "";
    var strong = document.createElement("strong");
    strong.textContent = numberFormat.format(total) + " " + t("playersWord", "players");
    statusEl.appendChild(document.createTextNode(
      t("showing", "Showing") + " " + numberFormat.format(total === 0 ? 0 : start + 1) + "–" + numberFormat.format(Math.min(start + PAGE_SIZE, total)) + " " + t("of", "of") + " "
    ));
    statusEl.appendChild(strong);
    var colLabel = (i18n.cols && i18n.cols[sortKey]) || sortKey;
    statusEl.appendChild(document.createTextNode(" · " + t("sortedBy", "Sorted by {column}, {direction}").replace("{column}", colLabel).replace("{direction}", t(sortDir === "asc" ? "ascending" : "descending", sortDir))));

    pagerEl.hidden = total === 0;
    pageLabel.textContent = t("page", "Page {page} of {pages}").replace("{page}", String(page)).replace("{pages}", String(pages));
    prevBtn.disabled = page <= 1;
    nextBtn.disabled = page >= pages;
  }

  function applyFilters(resetPage) {
    if (!allPlayers) return;
    var query = fold(queryEl.value.trim());
    var team = teamEl.value;
    var pos = posEl.value;
    var onlyQualified = qualifiedEl.checked;

    view = allPlayers.filter(function (p) {
      if (team && p.team !== team) return false;
      if (pos && p.pos !== pos) return false;
      if (onlyQualified && !p.qualified) return false;
      if (!query) return true;
      return fold(p.name + " " + p.team + " " + (p.teamName || "")).indexOf(query) !== -1;
    });
    view.sort(compare);
    if (resetPage) page = 1;
    if (view.length === 0) {
      showEmpty();
      statusEl.hidden = false;
      statusEl.textContent = "0 " + t("playersWord", "players");
      return;
    }
    renderPage();
  }

  function updateSortUi() {
    sortButtons.forEach(function (btn) {
      var th = btn.closest("th");
      if (!th) return;
      if (btn.getAttribute("data-sort") === sortKey) {
        th.setAttribute("aria-sort", sortDir === "asc" ? "ascending" : "descending");
      } else {
        th.removeAttribute("aria-sort");
      }
    });
  }

  sortButtons.forEach(function (btn) {
    btn.addEventListener("click", function () {
      var key = btn.getAttribute("data-sort");
      if (!COLUMNS[key]) return;
      if (sortKey === key) {
        sortDir = sortDir === "desc" ? "asc" : "desc";
      } else {
        sortKey = key;
        sortDir = COLUMNS[key].type === "num" ? "desc" : "asc";
      }
      updateSortUi();
      applyFilters(true);
    });
  });

  var debounceId = null;
  queryEl.addEventListener("input", function () {
    clearTimeout(debounceId);
    debounceId = setTimeout(function () { applyFilters(true); }, 140);
  });
  [teamEl, posEl, qualifiedEl].forEach(function (el) {
    el.addEventListener("change", function () { applyFilters(true); });
  });
  form.addEventListener("submit", function (e) { e.preventDefault(); applyFilters(true); });
  prevBtn.addEventListener("click", function () { if (page > 1) { page -= 1; renderPage(); } });
  nextBtn.addEventListener("click", function () { page += 1; renderPage(); });

  try {
    var initial = new URLSearchParams(location.search);
    if (initial.get("qualified") === "1") qualifiedEl.checked = true;
    if (initial.get("q")) queryEl.value = initial.get("q");
  } catch (e) { /* ignore */ }

  updateSortUi();
  load();
})();
