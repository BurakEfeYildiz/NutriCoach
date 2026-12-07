/**
 * Shared "add food" flow. Any page opens it with foodSheet.open({ mealType, date });
 * after something is logged, a `nutricoach:logged` event is dispatched on document.
 */
const foodSheet = (() => {
  const MEAL_TYPES = ["breakfast", "lunch", "dinner", "snack"];
  let state = { mealType: null, date: null, list: "recent" };
  let selectedFood = null;
  let searchTimer = null;
  let searchSeq = 0;

  const $ = (id) => document.getElementById(id);

  function guessMealType() {
    const hour = Number(new Intl.DateTimeFormat("en-GB", {
      hour: "numeric", hour12: false,
      timeZone: document.documentElement.dataset.timezone || "Europe/Istanbul",
    }).format(new Date()));
    if (hour < 11) return "breakfast";
    if (hour < 16) return "lunch";
    if (hour < 21) return "dinner";
    return "snack";
  }

  function occurredAtFor(date) {
    const today = ui.localDate();
    if (!date || date === today) return new Date().toISOString();
    const now = new Date();
    const time = `${String(now.getHours()).padStart(2, "0")}:${String(now.getMinutes()).padStart(2, "0")}:00`;
    return new Date(`${date}T${time}`).toISOString();
  }

  function notifyLogged(detail = {}) {
    document.dispatchEvent(new CustomEvent("nutricoach:logged", { detail }));
  }

  function setMealType(type) {
    state.mealType = MEAL_TYPES.includes(type) || type === "extra" ? type : guessMealType();
    document.querySelectorAll("[data-sheet-meal]").forEach((button) => {
      const active = button.dataset.sheetMeal === state.mealType;
      button.setAttribute("aria-pressed", String(active));
      button.classList.toggle("active", active);
    });
  }

  function basisLabel(food) {
    return food.basis_type === "per_serving" ? "1 servis" : food.basis_type === "per_100ml" ? "100 ml" : "100 g";
  }

  function hasMacros(food) {
    return ![food.protein_g, food.carbs_g, food.fat_g].some((value) => value == null);
  }

  function renderFoods(foods, { external = false, append = false, title = "" } = {}) {
    const box = $("sheetResults");
    if (!append) box.replaceChildren();
    if (!foods.length) {
      if (!append) {
        box.innerHTML = `<div class="empty-state compact"><p>${state.list === "favorites" && !$("sheetSearchInput").value ? "Henüz favorin yok. Bir yiyeceğin yanındaki yıldıza dokunarak ekleyebilirsin." : $("sheetSearchInput").value ? "Bulamadım. Başka bir adla dene ya da kendin oluştur." : "Son eklediğin yiyecekler burada görünecek."}</p></div>`;
      }
      return;
    }
    if (title) {
      const heading = document.createElement("p");
      heading.className = "food-list-title";
      heading.textContent = title;
      box.appendChild(heading);
    }
    foods.forEach((food) => {
      const row = document.createElement("div");
      row.className = "food-row";
      const disabled = external && !food.has_complete_nutrition;
      const macros = hasMacros(food)
        ? `<span class="macro-chips"><span><i class="macro-dot dot-protein"></i>P ${ui.formatNumber(food.protein_g, 1)} g</span><span><i class="macro-dot dot-carb"></i>K ${ui.formatNumber(food.carbs_g, 1)} g</span><span><i class="macro-dot dot-fat"></i>Y ${ui.formatNumber(food.fat_g, 1)} g</span></span>`
        : `<span class="food-row-note">Makro bilgisi eksik</span>`;
      row.innerHTML = `
        <button type="button" class="food-row-main" ${disabled ? "disabled" : ""}>
          <span class="food-row-name">${ui.escapeHtml(food.canonical_name)}</span>
          <span class="food-row-meta"><span class="num">${ui.formatCompactNumber(food.calories)} kcal</span> · ${basisLabel(food)}${food.brand ? ` · ${ui.escapeHtml(food.brand)}` : ""}</span>
          ${macros}
        </button>
        ${external ? "" : `<button type="button" class="food-row-fav" aria-label="Favorilere ekle" aria-pressed="false"><svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><use href="/static/assets/icons.svg?v=3#star"></use></svg></button>`}
        <button type="button" class="btn-round-add food-row-add" aria-label="${ui.escapeHtml(food.canonical_name)} ekle" ${disabled ? "disabled" : ""}><svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" aria-hidden="true"><use href="/static/assets/icons.svg?v=3#plus"></use></svg></button>`;
      const choose = async () => {
        try {
          selectedFood = external ? await api.cacheExternalFood(food.source_food_id) : food;
          openFoodLog(selectedFood);
        } catch (error) {
          ui.showToast(error.message || "Yiyecek açılamadı.", "error");
        }
      };
      row.querySelector(".food-row-main").addEventListener("click", choose);
      row.querySelector(".food-row-add").addEventListener("click", choose);
      const fav = row.querySelector(".food-row-fav");
      if (fav) {
        if (state.list === "favorites" && !$("sheetSearchInput").value) {
          fav.classList.add("is-favorite");
          fav.setAttribute("aria-pressed", "true");
          fav.disabled = true;
        }
        fav.addEventListener("click", async () => {
          fav.disabled = true;
          try {
            await api.favoriteFood(food.id);
            fav.classList.add("is-favorite");
            fav.setAttribute("aria-pressed", "true");
            fav.setAttribute("aria-label", "Favorilerde");
            ui.showToast("Favorilere eklendi.", "success");
          } catch (error) {
            fav.disabled = false;
            ui.showToast(error.message, "error");
          }
        });
      }
      box.appendChild(row);
    });
  }

  async function loadList(kind) {
    state.list = kind;
    document.querySelectorAll("[data-sheet-list]").forEach((chip) => chip.setAttribute("aria-selected", String(chip.dataset.sheetList === kind)));
    const box = $("sheetResults");
    box.innerHTML = '<div class="skeleton-card"></div>';
    try {
      renderFoods(kind === "favorites" ? await api.favoriteFoods() : await api.recentFoods());
    } catch (error) {
      box.innerHTML = `<div class="empty-state compact"><p>${ui.escapeHtml(error.message || "Liste yüklenemedi.")}</p></div>`;
    }
  }

  async function search(query) {
    const seq = ++searchSeq;
    const box = $("sheetResults");
    box.innerHTML = '<div class="skeleton-card"></div>';
    try {
      const result = await api.searchFoods(query, $("sheetIncludeExternal").checked);
      if (seq !== searchSeq) return;
      renderFoods(result.local, { title: result.external.length ? "Genel yiyecekler" : "" });
      if (result.external.length) renderFoods(result.external, { external: true, append: result.local.length > 0, title: "Paketli ürünler" });
    } catch (error) {
      if (seq === searchSeq) box.innerHTML = `<div class="empty-state compact"><p>${ui.escapeHtml(error.message)}</p></div>`;
    }
  }

  function openFoodLog(food) {
    $("foodLogTitle").textContent = food.canonical_name;
    const measure = $("foodLogMeasure");
    const baseUnit = food.basis_type === "per_100ml" ? "ml" : food.basis_type === "per_serving" ? "serving" : "g";
    const portions = food.portions || [];
    measure.innerHTML = portions.map((p) => `<option value="portion:${p.id}">${ui.escapeHtml(p.label)}</option>`).join("")
      + `<option value="unit:${baseUnit}">${baseUnit === "serving" ? "servis" : baseUnit === "ml" ? "mililitre (ml)" : "gram (g)"}</option>`;
    $("foodLogQuantity").value = portions.length || baseUnit === "serving" ? 1 : 100;
    $("foodLogMealType").value = state.mealType || guessMealType();
    $("foodLogSheet").showModal();
    refreshPreview();
  }

  async function refreshPreview() {
    if (!selectedFood) return;
    const quantity = Number($("foodLogQuantity").value);
    const [kind, value] = $("foodLogMeasure").value.split(":");
    if (!(quantity > 0)) return;
    try {
      const preview = await api.previewFood({ food_id: selectedFood.id, quantity, portion_id: kind === "portion" ? value : null, unit: kind === "unit" ? value : null });
      $("foodLogKcal").textContent = ui.formatNumber(preview.calories);
      $("foodLogMacros").innerHTML = `<span><i class="macro-dot dot-protein"></i>Protein ${ui.formatNumber(preview.protein_g, 1)} g</span><span><i class="macro-dot dot-carb"></i>Karb. ${ui.formatNumber(preview.carbs_g, 1)} g</span><span><i class="macro-dot dot-fat"></i>Yağ ${ui.formatNumber(preview.fat_g, 1)} g</span>`;
    } catch (error) {
      $("foodLogKcal").textContent = "—";
      $("foodLogMacros").textContent = error.message;
    }
  }

  async function submitFoodLog(event) {
    event.preventDefault();
    const [kind, value] = $("foodLogMeasure").value.split(":");
    const button = event.submitter || $("foodLogForm").querySelector("[type=submit]");
    button.disabled = true;
    try {
      await api.logFood({
        food_id: selectedFood.id,
        quantity: Number($("foodLogQuantity").value),
        portion_id: kind === "portion" ? value : null,
        unit: kind === "unit" ? value : null,
        meal_type: $("foodLogMealType").value,
        occurred_at: occurredAtFor(state.date),
      });
      $("foodLogSheet").close();
      $("foodSheet").close();
      ui.showToast(`${selectedFood.canonical_name} eklendi.`, "success");
      notifyLogged({ mealType: $("foodLogMealType").value });
    } catch (error) {
      ui.showToast(error.message || "Eklenemedi.", "error");
    } finally {
      button.disabled = false;
    }
  }

  function openManual() {
    $("manualMealForm").reset();
    $("manualMealType").value = state.mealType || guessMealType();
    $("manualMealSheet").showModal();
    $("manualName").focus();
  }

  async function submitManual(event) {
    event.preventDefault();
    const name = $("manualName").value.trim();
    const num = (id) => Number($(id).value) || 0;
    const button = $("manualMealForm").querySelector("[type=submit]");
    button.disabled = true;
    try {
      await api.createMeal({
        occurred_at: occurredAtFor(state.date),
        meal_type: $("manualMealType").value,
        original_description: name,
        nutrition_source: "manual",
        items: [{
          name, quantity: num("manualQuantity") || 1, unit: $("manualUnit").value.trim() || "porsiyon",
          calories: num("manualCalories"), protein_g: num("manualProtein"), carbs_g: num("manualCarbs"), fat_g: num("manualFat"), source: "manual",
        }],
      });
      $("manualMealSheet").close();
      $("foodSheet").close();
      ui.showToast("Öğün kaydedildi.", "success");
      notifyLogged({ mealType: $("manualMealType").value });
    } catch (error) {
      ui.showToast(error.message || "Öğün kaydedilemedi.", "error");
    } finally {
      button.disabled = false;
    }
  }

  async function submitCustomFood(event) {
    event.preventDefault();
    try {
      const food = await api.createCustomFood({
        canonical_name: $("customFoodName").value, basis_type: "per_100g", basis_amount: 100, basis_unit: "g",
        calories: Number($("customFoodCalories").value), protein_g: Number($("customFoodProtein").value),
        carbs_g: Number($("customFoodCarbs").value), fat_g: Number($("customFoodFat").value), aliases: [], portions: [],
      });
      $("customFoodSheet").close();
      selectedFood = food;
      openFoodLog(food);
    } catch (error) {
      ui.showToast(error.message, "error");
    }
  }

  async function handlePhoto() {
    const input = $("sheetPhotoInput");
    const file = input.files?.[0];
    input.value = "";
    if (!file) return;
    if (file.size > 10 * 1024 * 1024) {
      ui.showToast("Fotoğraf 10 MB'tan küçük olmalı.", "error");
      return;
    }
    $("foodSheet").close();
    try {
      const analysis = await ui.analyzePhoto(file);
      if (state.mealType) analysis.meal_type = state.mealType;
      ui.openPhotoReviewModal(analysis, file, (meal) => notifyLogged({ mealType: meal?.meal_type }));
    } catch (error) {
      ui.showToast(error.message || "Fotoğraf analiz edilemedi.", "error");
    }
  }

  function open({ mealType = null, date = null, mode = "search" } = {}) {
    state.date = date;
    setMealType(mealType);
    if (mode === "photo") {
      $("sheetPhotoInput").click();
      return;
    }
    if (mode === "manual") {
      openManual();
      return;
    }
    $("sheetSearchInput").value = "";
    $("foodSheet").showModal();
    loadList("recent");
  }

  function closeOnBackdrop(dialog) {
    dialog?.addEventListener("click", (event) => {
      if (event.target === dialog) dialog.close();
    });
  }

  function init() {
    const sheet = $("foodSheet");
    if (!sheet) return;
    document.querySelectorAll("[data-sheet-meal]").forEach((button) => button.addEventListener("click", () => setMealType(button.dataset.sheetMeal)));
    document.querySelectorAll("[data-sheet-list]").forEach((chip) => chip.addEventListener("click", () => {
      $("sheetSearchInput").value = "";
      loadList(chip.dataset.sheetList);
    }));
    $("sheetSearchForm").addEventListener("submit", (event) => {
      event.preventDefault();
      const query = $("sheetSearchInput").value.trim();
      if (query.length >= 2) search(query);
    });
    $("sheetSearchInput").addEventListener("input", () => {
      clearTimeout(searchTimer);
      const query = $("sheetSearchInput").value.trim();
      searchTimer = setTimeout(() => (query.length >= 2 ? search(query) : loadList(state.list)), 280);
    });
    $("sheetIncludeExternal").addEventListener("change", () => {
      const query = $("sheetSearchInput").value.trim();
      if (query.length >= 2) search(query);
    });
    $("sheetPhotoBtn").addEventListener("click", () => $("sheetPhotoInput").click());
    $("sheetPhotoInput").addEventListener("change", handlePhoto);
    $("sheetManualBtn").addEventListener("click", openManual);
    $("sheetCustomFoodBtn").addEventListener("click", () => {
      $("customFoodForm").reset();
      $("customFoodName").value = $("sheetSearchInput").value.trim();
      $("customFoodSheet").showModal();
    });
    document.querySelectorAll("[data-close-sheet]").forEach((b) => b.addEventListener("click", () => sheet.close()));
    document.querySelectorAll("[data-close-log]").forEach((b) => b.addEventListener("click", () => $("foodLogSheet").close()));
    document.querySelectorAll("[data-close-manual]").forEach((b) => b.addEventListener("click", () => $("manualMealSheet").close()));
    document.querySelectorAll("[data-close-custom]").forEach((b) => b.addEventListener("click", () => $("customFoodSheet").close()));
    ["foodSheet", "foodLogSheet", "manualMealSheet", "customFoodSheet"].forEach((id) => closeOnBackdrop($(id)));
    $("foodLogQuantity").addEventListener("input", refreshPreview);
    $("foodLogMeasure").addEventListener("change", () => {
      const [kind, value] = $("foodLogMeasure").value.split(":");
      if (kind === "unit" && value !== "serving" && Number($("foodLogQuantity").value) < 5) $("foodLogQuantity").value = 100;
      if (kind === "portion" && Number($("foodLogQuantity").value) >= 5) $("foodLogQuantity").value = 1;
      refreshPreview();
    });
    $("foodLogForm").addEventListener("submit", submitFoodLog);
    $("manualMealForm").addEventListener("submit", submitManual);
    $("customFoodForm").addEventListener("submit", submitCustomFood);

    document.addEventListener("click", (event) => {
      const trigger = event.target.closest("[data-add-food]");
      if (!trigger) return;
      event.preventDefault();
      open({ mealType: trigger.dataset.mealType || null, date: trigger.dataset.date || window.nutricoachSelectedDate || null, mode: trigger.dataset.addFood || "search" });
    });

    const params = new URLSearchParams(window.location.search);
    const addMode = params.get("add");
    if (addMode) {
      history.replaceState(null, "", window.location.pathname);
      open({ mealType: params.get("meal"), mode: addMode === "manual" ? "manual" : "search" });
    }
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();

  return { open, guessMealType };
})();
