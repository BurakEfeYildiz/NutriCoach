/**
 * Öğünler: week strip day picker, day totals and meals grouped by slot (edit / delete).
 */
document.addEventListener("DOMContentLoaded", () => {
  const $ = (id) => document.getElementById(id);
  const fmt = (value, decimals = 0) => ui.formatNumber(value, decimals);
  const SAVED_SOURCES = ["manual", "label", "estimate", "user_corrected", "usda", "open_food_facts", "user", "structured", "ai_estimate", "photo_estimate"];
  const ICON = (name) => `<svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><use href="/static/assets/icons.svg?v=12#${name}"></use></svg>`;

  const today = ui.localDate();
  let selectedDate = today;
  window.nutricoachSelectedDate = selectedDate;

  const toDate = (iso) => { const [y, m, d] = iso.split("-").map(Number); return new Date(y, m - 1, d); };
  const toIso = (date) => `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;
  const addDays = (iso, delta) => { const d = toDate(iso); d.setDate(d.getDate() + delta); return toIso(d); };
  const mondayOf = (iso) => { const d = toDate(iso); const offset = (d.getDay() + 6) % 7; d.setDate(d.getDate() - offset); return toIso(d); };

  function selectDate(iso) {
    selectedDate = iso;
    window.nutricoachSelectedDate = iso === today ? null : iso;
    $("selectedDateInput").value = iso;
    $("selectedDateLabel").textContent = iso === today ? `Bugün · ${ui.formatDate(iso)}` : iso === addDays(today, -1) ? `Dün · ${ui.formatDate(iso)}` : ui.formatDate(iso);
    $("btnJumpToday").hidden = iso === today;
    renderWeek();
    load();
  }

  function renderWeek() {
    const start = mondayOf(selectedDate);
    const box = $("weekDays");
    box.replaceChildren();
    for (let i = 0; i < 7; i += 1) {
      const iso = addDays(start, i);
      const date = toDate(iso);
      const button = document.createElement("button");
      button.type = "button";
      button.className = "week-day";
      if (iso === selectedDate) button.setAttribute("aria-current", "date");
      if (iso === today) button.classList.add("is-today");
      if (iso > today) button.disabled = true;
      button.setAttribute("aria-label", ui.formatDate(iso));
      button.innerHTML = `<span>${date.toLocaleDateString("tr-TR", { weekday: "short" }).replace(".", "")}</span><strong class="num">${date.getDate()}</strong>`;
      button.addEventListener("click", () => selectDate(iso));
      box.appendChild(button);
    }
    $("btnNextWeek").disabled = addDays(start, 7) > today;
  }

  $("btnPrevWeek").addEventListener("click", () => selectDate(addDays(selectedDate, -7)));
  $("btnNextWeek").addEventListener("click", () => { const next = addDays(selectedDate, 7); selectDate(next > today ? today : next); });
  $("btnJumpToday").addEventListener("click", () => selectDate(today));
  $("selectedDateInput").max = today;
  $("selectedDateInput").addEventListener("change", (event) => { if (event.target.value) selectDate(event.target.value > today ? today : event.target.value); });
  document.querySelector(".date-picker-btn").addEventListener("click", (event) => {
    const input = $("selectedDateInput");
    if (event.target === input) return;
    event.preventDefault();
    try { input.showPicker(); } catch (_) { input.focus(); input.click(); }
  });
  document.addEventListener("nutricoach:logged", load);

  async function load() {
    const list = $("mealsList");
    list.innerHTML = '<div class="skeleton-card"></div>';
    try {
      const [daily, meals] = await Promise.all([api.getDailyNutrition(selectedDate), api.listMeals(selectedDate)]);
      const totals = daily?.totals || {};
      $("dayTotalCalories").textContent = fmt(totals.calories || 0);
      $("dayTotalProtein").textContent = fmt(totals.protein_g || 0);
      $("dayTotalCarbs").textContent = fmt(totals.carbs_g || 0);
      $("dayTotalFat").textContent = fmt(totals.fat_g || 0);
      render(meals || []);
    } catch (error) {
      console.error(error);
      list.innerHTML = '<div class="empty-state-box">Öğünler yüklenemedi. Sayfayı yenileyip tekrar dene.</div>';
    }
  }

  function itemRow(item) {
    return `<li class="meal-item"><span class="meal-item-name">${ui.escapeHtml(ui.capitalize(item.name))}</span><span class="meal-item-qty num">${ui.formatCompactNumber(item.quantity)} ${ui.escapeHtml(item.unit)}</span><span class="meal-item-kcal num">${fmt(item.calories)} kcal</span></li>`;
  }

  function mealCard(meal) {
    const items = meal.items || [];
    const totals = meal.totals || {};
    const description = String(meal.original_description || "").trim();
    const title = ui.mealTitle(meal);
    const showNote = description && !/^(Tarif|Öğün): /.test(description) && description.localeCompare(title, "tr", { sensitivity: "base" }) !== 0
      && !(items.length === 1 && description.localeCompare(items[0].name || "", "tr", { sensitivity: "base" }) === 0);
    return `<article class="meal-entry" id="meal-${meal.id}">
      <div class="meal-entry-head">
        <div class="meal-entry-title"><h3>${ui.escapeHtml(title)}</h3><span class="meal-entry-time num">${ui.formatTime(meal.occurred_at)}</span></div>
        <strong class="meal-entry-kcal num">${fmt(totals.calories || 0)} <small>kcal</small></strong>
      </div>
      ${items.length > 1 ? `<ul class="meal-items">${items.map(itemRow).join("")}</ul>` : items.length === 1 ? `<p class="meal-entry-single num">${ui.formatCompactNumber(items[0].quantity)} ${ui.escapeHtml(items[0].unit)}</p>` : ""}
      <div class="meal-entry-foot">
        ${(Number(totals.protein_g) || Number(totals.carbs_g) || Number(totals.fat_g) || !Number(totals.calories)) ? `<span class="macro-chips"><span><i class="macro-dot dot-protein"></i>P ${fmt(totals.protein_g || 0)} g</span><span><i class="macro-dot dot-carb"></i>K ${fmt(totals.carbs_g || 0)} g</span><span><i class="macro-dot dot-fat"></i>Y ${fmt(totals.fat_g || 0)} g</span></span>` : `<span class="macro-chips muted">Yalnızca kalori bilgisi</span>`}
        <span class="meal-entry-actions">
          <button type="button" class="btn btn-ghost btn-icon btn-save-meal" data-id="${meal.id}" aria-label="Öğünü kaydet">${ICON("bookmark")}</button>
          <button type="button" class="btn btn-ghost btn-icon btn-edit-meal" data-id="${meal.id}" aria-label="Öğünü düzenle">${ICON("edit")}</button>
          <button type="button" class="btn btn-danger-ghost btn-icon btn-delete-meal" data-id="${meal.id}" aria-label="Öğünü sil">${ICON("trash")}</button>
        </span>
      </div>
      ${showNote ? `<details class="meal-note"><summary>Yazdığın not</summary><p>${ui.escapeHtml(description)}</p></details>` : ""}
    </article>`;
  }

  function render(meals) {
    const list = $("mealsList");
    $("mealsEmpty").hidden = meals.length > 0;
    $("mealsEmptyText").textContent = selectedDate === today
      ? "Bugün henüz bir şey eklemedin. İlk öğününün fotoğrafını çek, gerisini ben hallederim."
      : "Bu gün için kayıt yok. Unuttuğun bir öğün varsa şimdi ekleyebilirsin.";
    document.querySelector(".header-add")?.toggleAttribute("hidden", meals.length === 0);
    if (!meals.length) {
      list.replaceChildren();
      return;
    }
    list.innerHTML = ui.MEAL_SLOTS.map((slot) => {
      const slotMeals = meals.filter((meal) => meal.meal_type === slot.type || (slot.type === "snack" && ["extra", "other"].includes(meal.meal_type)));
      const kcal = slotMeals.reduce((sum, meal) => sum + Number(meal.totals?.calories || 0), 0);
      return `<section class="card meal-group${slotMeals.length ? "" : " is-empty"}" id="slot-${slot.type}" aria-label="${slot.label}">
        <header class="meal-group-head">
          <span class="meal-group-emoji" aria-hidden="true">${slot.emoji}</span>
          <div><h2>${slot.label}</h2><span class="num">${slotMeals.length ? `${fmt(kcal)} kcal` : "Henüz eklenmedi"}</span></div>
          <button type="button" class="btn-round-add" data-add-food data-meal-type="${slot.type}" aria-label="${slot.label} için yiyecek ekle">${ICON("plus")}</button>
        </header>
        ${slotMeals.map(mealCard).join("")}
      </section>`;
    }).join("");

    list.querySelectorAll(".btn-save-meal").forEach((button) => button.addEventListener("click", async () => {
      const meal = meals.find((item) => item.id === button.dataset.id);
      button.disabled = true;
      try {
        await api.saveMeal({
          name: ui.mealTitle(meal).slice(0, 200),
          meal_type: meal.meal_type,
          items: (meal.items || []).map((item) => ({
            name: item.name, quantity: item.quantity, unit: item.unit, calories: item.calories,
            protein_g: item.protein_g, carbs_g: item.carbs_g, fat_g: item.fat_g,
            source: SAVED_SOURCES.includes(item.source) ? item.source : "manual", assumptions: item.assumptions || null,
          })),
        });
        button.classList.add("is-saved");
        button.setAttribute("aria-label", "Kayıtlı öğünlerde");
        ui.showToast("Kayıtlı öğünlere eklendi. Yiyecek ekle → Kayıtlı öğünler'den tek dokunuşla tekrar ekleyebilirsin.", "success");
      } catch (error) {
        button.disabled = false;
        ui.showToast(error.message || "Kaydedilemedi.", "error");
      }
    }));
    list.querySelectorAll(".btn-edit-meal").forEach((button) => button.addEventListener("click", () => {
      const meal = meals.find((item) => item.id === button.dataset.id);
      ui.openPhotoReviewModal(meal, null, load, meal);
    }));
    list.querySelectorAll(".btn-delete-meal").forEach((button) => button.addEventListener("click", async () => {
      const meal = meals.find((item) => item.id === button.dataset.id);
      const confirmed = await ui.confirmDialog("Öğünü sil", `"${ui.mealTitle(meal)}" silinsin mi? Bu işlem geri alınamaz.`);
      if (!confirmed) return;
      try {
        await api.deleteMeal(button.dataset.id);
        ui.showToast("Öğün silindi.", "success");
        load();
      } catch (error) {
        ui.showToast(error.message || "Öğün silinemedi.", "error");
      }
    }));
    if (location.hash) document.querySelector(location.hash)?.scrollIntoView({ block: "start" });
  }

  selectDate(today);
});
