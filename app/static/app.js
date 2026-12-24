document.addEventListener("DOMContentLoaded", () => {
  const BASKET_STORAGE_NAME = "consumesafe_basket_v1";
  const catalogEl = document.getElementById("catalog-data");
  const CATALOG = catalogEl ? JSON.parse(catalogEl.textContent) : [];
  const BY_ID = Object.fromEntries(CATALOG.map((p) => [p.id, p]));

  function loadBasket() {
    try {
      const saved = JSON.parse(localStorage.getItem(BASKET_STORAGE_NAME) || "[]");
      return Array.isArray(saved) ? saved.filter((id) => Boolean(BY_ID[id])) : [];
    } catch {
      return [];
    }
  }

  let basketIds = loadBasket();

  function saveBasket() {
    localStorage.setItem(BASKET_STORAGE_NAME, JSON.stringify(basketIds));
  }

  function loadBasket() {
    try {
      const saved = JSON.parse(localStorage.getItem(STORAGE_KEY) || "[]");
      return Array.isArray(saved) ? saved.filter((id) => Boolean(BY_ID[id])) : [];
    } catch {
      return [];
    }
  }

  function esc(str) {
    return String(str).replace(/[&<>"']/g, (m) => ({
      "&": "&amp;",
      "<": "&lt;",
      ">": "&gt;",
      '"': "&quot;",
      "'": "&#39;",
    }[m]));
  }

  function addToBasket(id, triggerBtn) {
    if (!BY_ID[id]) return;
    basketIds.push(id);
    saveBasket();
    renderAll();

    if (triggerBtn) {
      const original = triggerBtn.textContent;
      triggerBtn.textContent = "Ajouté au panier ✓";
      triggerBtn.classList.add("added");
      setTimeout(() => {
        triggerBtn.textContent = original;
        triggerBtn.classList.remove("added");
      }, 900);
    }
  }

  function replaceItem(index, newId) {
    if (index >= 0 && index < basketIds.length && BY_ID[newId]) {
      basketIds[index] = newId;
      saveBasket();
      renderAll();
    }
  }

  function removeItem(index) {
    if (index >= 0 && index < basketIds.length) {
      basketIds.splice(index, 1);
      saveBasket();
      renderAll();
    }
  }

  function clearBasket() {
    basketIds = [];
    saveBasket();
    renderAll();
  }

  function renderHeaderAndSidebar(items, safeCount, pct) {
    const headerScore = document.getElementById("header-score");
    if (headerScore) {
      headerScore.textContent = items.length === 0
        ? "Panier (0)"
        : `Panier : ${items.length} • ${pct} % local`;
    }

    const sidebarPct = document.getElementById("sidebar-pct");
    const sidebarRing = document.getElementById("sidebar-ring");
    const sidebarText = document.getElementById("sidebar-subtext");

    if (sidebarPct && sidebarRing) {
      sidebarPct.textContent = items.length === 0 ? "0%" : `${pct}%`;
      sidebarRing.setAttribute("stroke-dasharray", `${items.length === 0 ? 0 : pct}, 100`);
    }
    if (sidebarText) {
      sidebarText.textContent = items.length === 0
        ? "Panier vide. Ajoutez vos articles pour calculer votre score."
        : `${safeCount} sur ${items.length} article(s) 100 % tunisiens indépendants.`;
    }
  }

  function renderBasketPage(items, safeCount, pct) {
    const listEl = document.getElementById("basket-list");
    if (!listEl) return;

    const bigScore = document.getElementById("big-score");
    const impactText = document.getElementById("impact-text");
    const aisleBars = document.getElementById("aisle-bars");

    if (items.length === 0) {
      if (bigScore) bigScore.textContent = "—";
      if (impactText) {
        impactText.textContent = "Votre panier est vide. Ajoutez des produits depuis le Duel des Alternatives.";
      }
      if (aisleBars) aisleBars.innerHTML = "";

      listEl.innerHTML = `
        <div class="empty-state">
          <p style="font-weight:600;margin-bottom:6px;">Aucun article dans votre panier</p>
          <p class="meta" style="margin-bottom:14px;">Sélectionnez des produits dans le comparateur pour tester vos alternatives locales.</p>
          <a href="/" class="btn-primary">Explorer le Duel des Alternatives</a>
        </div>
      `;
      return;
    }

    if (bigScore) bigScore.textContent = `${pct} %`;
    if (impactText) {
      impactText.textContent = `${safeCount} sur ${items.length} article(s) sont 100 % tunisiens indépendants.`;
    }

    listEl.innerHTML = items.map((item, idx) => {
      const isSafe = item.status === "safe";
      const badgeClass = isSafe
        ? "badge-safe"
        : item.status === "partnership"
          ? "badge-partnership"
          : "badge-boycott";
      const badgeLabel = isSafe
        ? "100 % Tunisien Indépendant"
        : item.status === "partnership"
          ? "Partenariat à éviter"
          : "À éviter — Boycott";

      let choicesHtml = "";
      if (!isSafe) {
        const localAlternatives = CATALOG.filter(
          (p) => p.category === item.category && p.status === "safe"
        );
        const buttons = localAlternatives.map(
          (alt) => `<button type="button" class="btn-alt" data-replace-idx="${idx}" data-alt-id="${esc(alt.id)}">Choisir ${esc(alt.brand)}</button>`
        ).join("");

        choicesHtml = `
          <div class="alt-choices">
            <span class="meta" style="font-weight:600;">Remplacer par :</span>
            ${buttons}
          </div>
        `;
      }

      return `
        <div class="basket-item">
          <div class="basket-item-top">
            <div>
              <strong>${esc(item.brand)}</strong>
              <span class="badge ${badgeClass}">${badgeLabel}</span>
              <div class="meta">${esc(item.category)} • ${esc(item.origin)}</div>
            </div>
            <button type="button" class="btn-remove" data-remove-idx="${idx}">Retirer</button>
          </div>
          ${choicesHtml}
        </div>
      `;
    }).join("");

    if (aisleBars) {
      const aisles = ["Boissons", "Laitier", "Épicerie", "Hygiène"];
      const activeAisles = aisles.filter((cat) => items.some((i) => i.category === cat));
      aisleBars.innerHTML = activeAisles.map((cat) => {
        const sub = items.filter((i) => i.category === cat);
        const subPct = Math.round((sub.filter((i) => i.status === "safe").length / sub.length) * 100);
        return `
          <div>
            <div style="display:flex;justify-content:space-between;font-size:0.85rem;">
              <strong>${esc(cat)}</strong>
              <span>${subPct} % local</span>
            </div>
            <div class="bar-track">
              <div class="bar-fill" style="width:${subPct}%;"></div>
            </div>
          </div>
        `;
      }).join("");
    }
  }

  function renderAll() {
    const items = basketIds.map((id) => BY_ID[id]).filter(Boolean);
    const safeCount = items.filter((i) => i.status === "safe").length;
    const pct = items.length ? Math.round((safeCount / items.length) * 100) : 0;

    renderHeaderAndSidebar(items, safeCount, pct);
    renderBasketPage(items, safeCount, pct);
  }

  document.addEventListener("click", (event) => {
    const addBtn = event.target.closest("[data-add-id]");
    if (addBtn) {
      addToBasket(addBtn.dataset.addId, addBtn);
      return;
    }

    const altBtn = event.target.closest("[data-replace-idx]");
    if (altBtn) {
      replaceItem(Number(altBtn.dataset.replaceIdx), altBtn.dataset.altId);
      return;
    }

    const removeBtn = event.target.closest("[data-remove-idx]");
    if (removeBtn) {
      removeItem(Number(removeBtn.dataset.removeIdx));
      return;
    }

    if (event.target.closest("#clear-basket-btn")) {
      clearBasket();
    }
  });

  renderAll();
});