(function () {
  // 英文代碼只在這裡換成中文。這個檔案只負責顯示，不會改人工審查的按鈕或答案。
  var LABELS = {
    evidence_level: {
      confirmed_case: "確定詐騙案例",
      suspected_case: "疑似詐騙",
      related_discussion: "詐騙相關討論",
      not_scam_related: "與詐騙無關",
      cannot_determine: "無法判斷",
    },
    triage_bucket: {
      priority_human_verify: "優先人工確認",
      needs_second_look: "需要再看一次",
      likely_irrelevant_or_discussion: "可能無關或只是討論",
    },
    incident_outcome: {
      successful: "已造成損失",
      attempted: "有嘗試但未得手",
      not_applicable: "不適用",
      unknown: "結果不明",
    },
    author_vs_third_party: {
      author_firsthand: "作者親身經歷",
      third_party_or_news: "第三方或新聞轉述",
      general_discussion: "一般討論",
      cannot_determine: "無法判斷",
    },
  };

  var PILL_CLASS = {
    priority_human_verify: "is-priority",
    needs_second_look: "is-look",
    likely_irrelevant_or_discussion: "is-low",
  };

  var payload = null;
  var loadPromise = null;

  function label(group, code) {
    var table = LABELS[group] || {};
    var text = code == null ? "" : String(code);
    if (!text) return "—";
    if (text === "cannot_determine") return "無法判斷";
    return table[text] || text;
  }

  function load(url) {
    if (loadPromise) return loadPromise;
    var configured = window.REVIEW_CONFIG && window.REVIEW_CONFIG.AI_PRESCREEN_URL;
    var target = url || configured || "ai_prescreen.json";
    loadPromise = fetch(target)
      .then(function (response) {
        if (!response.ok) throw new Error("AI 預審檔讀取失敗");
        return response.json();
      })
      .then(function (data) {
        payload = data || { suggestions: {} };
        return payload;
      })
      .catch(function () {
        payload = { suggestions: {} };
        return payload;
      });
    return loadPromise;
  }

  function suggestionMap() {
    return (payload && payload.suggestions) || {};
  }

  function get(reviewId) {
    if (!reviewId) return null;
    return suggestionMap()[String(reviewId)] || null;
  }

  function meta() {
    return payload || {};
  }

  function addLine(parent, title, value) {
    var row = document.createElement("div");
    row.className = "ai-row";
    var titleNode = document.createElement("div");
    titleNode.className = "ai-dt";
    titleNode.textContent = title;
    var valueNode = document.createElement("div");
    valueNode.className = "ai-dd";
    valueNode.textContent = value || "—";
    row.appendChild(titleNode);
    row.appendChild(valueNode);
    parent.appendChild(row);
  }

  function show(reviewId) {
    var root = document.getElementById("aiSuggest");
    if (!root) return;
    while (root.firstChild) root.removeChild(root.firstChild);

    var kicker = document.createElement("p");
    kicker.className = "ai-kicker";
    kicker.textContent = "AI 預審建議（非人工審查）";
    root.appendChild(kicker);

    var row = get(reviewId);
    if (!row) {
      var empty = document.createElement("p");
      empty.className = "ai-empty";
      empty.textContent = "無 AI 建議";
      root.appendChild(empty);
      return;
    }

    var pills = document.createElement("div");
    pills.className = "ai-pills";
    var triage = document.createElement("span");
    triage.className = "ai-pill " + (PILL_CLASS[row.triage_bucket] || "is-low");
    triage.textContent = label("triage_bucket", row.triage_bucket);
    var level = document.createElement("span");
    level.className = "ai-pill is-level";
    level.textContent = label("evidence_level", row.evidence_level);
    pills.appendChild(triage);
    pills.appendChild(level);
    root.appendChild(pills);

    var scamType = row.scam_type || "";
    addLine(root, "詐騙類型", scamType === "cannot_determine" ? "無法判斷" : scamType);
    addLine(root, "發生結果", label("incident_outcome", row.incident_outcome));
    addLine(root, "誰的經歷", label("author_vs_third_party", row.author_vs_third_party));
    addLine(root, "理由", row.rationale || "—");

    var quotes = row.evidence_quotes || [];
    if (quotes.length) {
      var quoteTitle = document.createElement("div");
      quoteTitle.className = "ai-dt";
      quoteTitle.textContent = "原文引文（已遮蔽個資）";
      root.appendChild(quoteTitle);
      quotes.forEach(function (quote) {
        var block = document.createElement("blockquote");
        block.className = "ai-quote";
        block.textContent = quote;
        root.appendChild(block);
      });
    }

    var note = document.createElement("p");
    note.className = "ai-note";
    note.textContent = "只供參考。程式不會幫你選答案，也不會自動儲存。請自己判斷後再按「儲存」。";
    root.appendChild(note);
  }

  load();

  window.AiPrescreen = {
    load: load,
    ready: function () {
      return loadPromise || load();
    },
    get: get,
    meta: meta,
    show: show,
    label: label,
  };
})();
