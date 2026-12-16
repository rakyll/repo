(() => {
  "use strict";

  const state = {
    manifest: null,
    items: [],
    textCache: new Map(),
    activeCategory: "all",
    searchQuery: "",
    activeCheckoutItem: null,
    selectedTier: "personal",
  };

  const els = {
    grid: document.getElementById("catalog-grid"),
    search: document.getElementById("catalog-search"),
    tabButtons: Array.from(document.querySelectorAll(".tab-btn")),
    filterLinks: Array.from(document.querySelectorAll("[data-filter-link]")),
    previewModal: document.getElementById("preview-modal"),
    previewTitle: document.getElementById("preview-title"),
    previewBadge: document.getElementById("preview-badge"),
    previewCanvas: document.getElementById("preview-canvas"),
    previewDims: document.getElementById("preview-dims"),
    previewCheckoutLink: document.getElementById("preview-checkout-link"),
    togglePaperBtn: document.getElementById("toggle-paper-btn"),
    copyUtf8Btn: document.getElementById("copy-utf8-btn"),
    checkoutModal: document.getElementById("checkout-modal"),
    checkoutTitle: document.getElementById("checkout-title"),
    checkoutBadge: document.getElementById("checkout-badge"),
    checkoutDesc: document.getElementById("checkout-desc"),
    pricePersonal: document.getElementById("price-personal"),
    priceCommercial: document.getElementById("price-commercial"),
    priceExtended: document.getElementById("price-extended"),
    checkoutTotal: document.getElementById("checkout-total"),
    completeCheckoutBtn: document.getElementById("complete-checkout-btn"),
    checkoutConfirmation: document.getElementById("checkout-confirmation"),
    dlZip: document.getElementById("dl-zip"),
    dlSvg: document.getElementById("dl-svg"),
    dlPng: document.getElementById("dl-png"),
    dlTxt: document.getElementById("dl-txt"),
  };

  async function fetchPieceText(item) {
    if (state.textCache.has(item.id)) {
      return state.textCache.get(item.id);
    }
    const res = await fetch(item.assets.txt);
    if (!res.ok) {
      throw new Error(`Failed to fetch ${item.assets.txt}: ${res.status}`);
    }
    const text = await res.text();
    state.textCache.set(item.id, text);
    return text;
  }

  function escapeHtml(str) {
    return str
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function filteredItems() {
    const q = state.searchQuery.trim().toLowerCase();
    return state.items.filter((item) => {
      const catMatch = state.activeCategory === "all" || item.category === state.activeCategory;
      if (!catMatch) return false;
      if (!q) return true;
      const haystack = [item.id, item.title, item.description, item.category_label, ...item.tags]
        .join(" ")
        .toLowerCase();
      return haystack.includes(q);
    });
  }

  async function renderGrid() {
    const items = filteredItems();
    if (!items.length) {
      els.grid.innerHTML = '<p class="loading-msg">No pieces match the current filter.</p>';
      return;
    }

    const cardsHtml = items
      .map((item) => {
        const tagsHtml = item.tags.map((t) => `<span class="tag">#${escapeHtml(t)}</span>`).join("");
        return `
          <article class="card" data-piece-id="${escapeHtml(item.id)}">
            <div class="card-top">
              <span class="badge">${escapeHtml(item.category_label)}</span>
              <span class="dims">${item.cols}×${item.rows} · UTF-8</span>
            </div>
            <h3>${escapeHtml(item.title)}</h3>
            <p class="card-desc">${escapeHtml(item.description)}</p>
            <pre class="card-preview" id="snippet-${escapeHtml(item.id)}">Loading 80-col preview...</pre>
            <div class="card-tags">${tagsHtml}</div>
            <div class="card-footer">
              <span class="price-tag">From $${item.pricing.personal}</span>
              <div class="card-actions">
                <button class="btn btn-secondary" type="button" data-preview-id="${escapeHtml(item.id)}">Preview</button>
                <a class="btn btn-primary" href="#checkout/${escapeHtml(item.id)}">Checkout</a>
              </div>
            </div>
          </article>
        `;
      })
      .join("");

    els.grid.innerHTML = cardsHtml;

    // Populate compact 80-column snippets
    await Promise.all(
      items.map(async (item) => {
        const pre = document.getElementById(`snippet-${item.id}`);
        if (!pre) return;
        try {
          const text = await fetchPieceText(item);
          const snippetLines = text.trimEnd().split("\n").slice(0, 8);
          pre.textContent = snippetLines.join("\n");
        } catch (err) {
          pre.textContent = "Preview unavailable.";
        }
      })
    );
  }

  async function openPreview(pieceId) {
    const item = state.items.find((x) => x.id === pieceId);
    if (!item) return;

    els.previewBadge.textContent = item.category_label;
    els.previewTitle.textContent = item.title;
    els.previewDims.textContent = `${item.cols} cols × ${item.rows} rows · UTF-8 Monospace`;
    els.previewCheckoutLink.href = `#checkout/${item.id}`;
    els.previewCanvas.textContent = "Loading...";
    els.previewModal.classList.remove("hidden");

    const text = await fetchPieceText(item);
    els.previewCanvas.textContent = text.trimEnd();
  }

  function closeModal(kind) {
    if (kind === "preview") {
      els.previewModal.classList.add("hidden");
    } else if (kind === "checkout") {
      els.checkoutModal.classList.add("hidden");
      if (window.location.hash.startsWith("#checkout/")) {
        history.replaceState(null, "", "#catalog");
      }
    }
  }

  function updateCheckoutPricing() {
    const item = state.activeCheckoutItem;
    if (!item) return;
    const price = item.pricing[state.selectedTier];
    els.checkoutTotal.textContent = `$${price}`;
  }

  function openCheckout(pieceId) {
    const item = state.items.find((x) => x.id === pieceId);
    if (!item) return;

    state.activeCheckoutItem = item;
    state.selectedTier = "personal";
    const personalRadio = els.checkoutModal.querySelector('input[name="license-tier"][value="personal"]');
    if (personalRadio) personalRadio.checked = true;

    els.previewModal.classList.add("hidden");
    els.checkoutBadge.textContent = item.category_label;
    els.checkoutTitle.textContent = item.title;
    els.checkoutDesc.textContent = `${item.description} Includes ${item.cols}×${item.rows} UTF-8 .txt, print-ready .svg, 300 DPI .png, and .zip bundle.`;
    els.pricePersonal.textContent = `$${item.pricing.personal}`;
    els.priceCommercial.textContent = `$${item.pricing.commercial}`;
    els.priceExtended.textContent = `$${item.pricing.extended}`;

    els.dlZip.href = item.assets.zip;
    els.dlSvg.href = item.assets.svg;
    els.dlPng.href = item.assets.png;
    els.dlTxt.href = item.assets.txt;
    els.checkoutConfirmation.classList.add("hidden");

    updateCheckoutPricing();
    els.checkoutModal.classList.remove("hidden");
  }

  function handleHashRoute() {
    const hash = window.location.hash || "";
    if (hash.startsWith("#checkout/")) {
      const pieceId = hash.slice("#checkout/".length).trim();
      openCheckout(pieceId);
    } else if (hash === "#prints") {
      setCategory("print");
    } else if (hash === "#packs") {
      setCategory("pack");
    }
  }

  function setCategory(category) {
    state.activeCategory = category;
    els.tabButtons.forEach((btn) => {
      const active = btn.dataset.category === category;
      btn.classList.toggle("active", active);
      btn.setAttribute("aria-selected", active ? "true" : "false");
    });
    renderGrid();
  }

  function bindEvents() {
    els.tabButtons.forEach((btn) => {
      btn.addEventListener("click", () => setCategory(btn.dataset.category));
    });

    els.filterLinks.forEach((link) => {
      link.addEventListener("click", () => setCategory(link.dataset.filterLink));
    });

    els.search.addEventListener("input", (e) => {
      state.searchQuery = e.target.value;
      renderGrid();
    });

    els.grid.addEventListener("click", (e) => {
      const btn = e.target.closest("[data-preview-id]");
      if (btn) {
        openPreview(btn.dataset.previewId);
      }
    });

    document.querySelectorAll("[data-close-modal]").forEach((el) => {
      el.addEventListener("click", () => closeModal(el.dataset.closeModal));
    });

    els.togglePaperBtn.addEventListener("click", () => {
      const stage = els.previewCanvas.parentElement;
      const isLight = stage.classList.toggle("light-paper");
      els.togglePaperBtn.textContent = isLight ? "Dark Terminal" : "Light Paper";
    });

    els.copyUtf8Btn.addEventListener("click", async () => {
      const text = els.previewCanvas.textContent || "";
      if (navigator.clipboard) {
        await navigator.clipboard.writeText(text);
        els.copyUtf8Btn.textContent = "Copied!";
        setTimeout(() => {
          els.copyUtf8Btn.textContent = "Copy UTF-8";
        }, 1500);
      }
    });

    els.checkoutModal.querySelectorAll('input[name="license-tier"]').forEach((radio) => {
      radio.addEventListener("change", (e) => {
        state.selectedTier = e.target.value;
        updateCheckoutPricing();
      });
    });

    els.completeCheckoutBtn.addEventListener("click", () => {
      els.checkoutConfirmation.classList.remove("hidden");
    });

    window.addEventListener("hashchange", handleHashRoute);
  }

  async function init() {
    bindEvents();
    try {
      const res = await fetch("catalog/manifest.json");
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      state.manifest = await res.json();
      state.items = state.manifest.items || [];
      await renderGrid();
      handleHashRoute();
    } catch (err) {
      els.grid.innerHTML = `<p class="loading-msg">Failed to load catalog manifest: ${escapeHtml(String(err))}</p>`;
    }
  }

  init();
})();
