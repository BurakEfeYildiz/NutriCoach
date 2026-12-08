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
          <span class="food-row-name">${ui.escapeHtml(ui.capitalize(food.canonical_name))}</span>
          <span class="food-row-meta"><span class="num">${ui.formatCompactNumber(food.calories)} kcal</span> · ${basisLabel(food)}${food.brand ? ` · ${ui.escapeHtml(food.brand)}` : ""}</span>
          ${macros}
        </button>
        ${external ? "" : `<button type="button" class="food-row-fav" aria-label="Favorilere ekle" aria-pressed="false"><svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><use href="/static/assets/icons.svg?v=12#star"></use></svg></button>`}
        <button type="button" class="btn-round-add food-row-add" aria-label="${ui.escapeHtml(food.canonical_name)} ekle" ${disabled ? "disabled" : ""}><svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" aria-hidden="true"><use href="/static/assets/icons.svg?v=12#plus"></use></svg></button>`;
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
      if (kind === "saved") renderSaved(await api.listSavedMeals());
      else renderFoods(kind === "favorites" ? await api.favoriteFoods() : await api.recentFoods());
    } catch (error) {
      box.innerHTML = `<div class="empty-state compact"><p>${ui.escapeHtml(error.message || "Liste yüklenemedi.")}</p></div>`;
    }
  }

  // ---- Saved meals: log a whole meal again with one tap ----
  const sumKcal = (items) => items.reduce((total, item) => total + Number(item.calories || 0), 0);

  function renderSaved(list) {
    const box = $("sheetResults");
    box.replaceChildren();
    if (!list.length) {
      box.innerHTML = '<div class="empty-state compact"><p>Henüz kayıtlı öğünün yok. Öğünler sayfasında bir öğünün yanındaki kaydet simgesine dokun.</p></div>';
      return;
    }
    list.forEach((saved) => {
      const row = document.createElement("div");
      row.className = "food-row";
      const names = saved.items.map((item) => ui.capitalize(item.name)).join(", ");
      row.innerHTML = `
        <button type="button" class="food-row-main">
          <span class="food-row-name">${ui.escapeHtml(saved.name)}</span>
          <span class="food-row-meta"><span class="num">${ui.formatNumber(sumKcal(saved.items))} kcal</span> · ${saved.items.length} yiyecek</span>
          <span class="food-row-note">${ui.escapeHtml(names)}</span>
        </button>
        <button type="button" class="food-row-fav food-row-delete" aria-label="${ui.escapeHtml(saved.name)} kaydını sil"><svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><use href="/static/assets/icons.svg?v=12#trash"></use></svg></button>
        <button type="button" class="btn-round-add food-row-add" aria-label="${ui.escapeHtml(saved.name)} ekle"><svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" aria-hidden="true"><use href="/static/assets/icons.svg?v=12#plus"></use></svg></button>`;
      const add = async (event) => {
        const button = event.currentTarget;
        const portion = await ui.askPortion(saved.name, sumKcal(saved.items));
        if (portion == null) return;
        button.disabled = true;
        try {
          await api.createMeal({
            occurred_at: occurredAtFor(state.date),
            meal_type: state.mealType || guessMealType(),
            original_description: `Öğün: ${saved.name}`,
            nutrition_source: "manual",
            items: saved.items.map((item) => ui.scalePortion(item, portion)),
          });
          $("foodSheet").close();
          ui.showToast(`${saved.name} eklendi.`, "success");
          notifyLogged({ mealType: state.mealType });
        } catch (error) {
          ui.showToast(error.message || "Eklenemedi.", "error");
        } finally {
          button.disabled = false;
        }
      };
      row.querySelector(".food-row-main").addEventListener("click", add);
      row.querySelector(".food-row-add").addEventListener("click", add);
      row.querySelector(".food-row-delete").addEventListener("click", async () => {
        if (!(await ui.confirmDialog("Kayıtlı öğünü sil", `"${saved.name}" kayıtlı öğünlerden kaldırılsın mı? Geçmiş kayıtların etkilenmez.`))) return;
        try {
          await api.deleteSavedMeal(saved.id);
          loadList("saved");
        } catch (error) {
          ui.showToast(error.message || "Silinemedi.", "error");
        }
      });
      box.appendChild(row);
    });
  }

  // ---- Chain menus: pick a store, browse its menu like a delivery app, pick size and milk ----
  const SIZE_LABELS = { Short: "Mini", Tall: "Küçük", Grande: "Orta", Venti: "Büyük" };
  const DEFAULT_OPTION = "%2 Yağlı Süt";
  const brand = { brands: null, loading: null, menus: {}, slug: null, name: "", menu: null, category: null, product: null, size: null, option: null };

  function loadBrands() {
    if (!brand.loading) {
      brand.loading = api.listBrands()
        .then((brands) => { brand.brands = brands || []; return brand.brands; })
        .catch(() => { brand.loading = null; return []; });
    }
    return brand.loading;
  }

  function loadBrandMenu(slug) {
    if (!brand.menus[slug]) {
      brand.menus[slug] = api.brandMenu(slug).catch((error) => { delete brand.menus[slug]; throw error; });
    }
    return brand.menus[slug];
  }

  const sizeLabel = (size) => SIZE_LABELS[size] || size;
  const sizesOf = (product) => [...new Set(product.variants.map((v) => v.size).filter(Boolean))];
  const optionsOf = (product) => [...new Set(product.variants.map((v) => v.option).filter(Boolean))];

  function defaultVariant(product) {
    const sizes = sizesOf(product);
    const options = optionsOf(product);
    const size = sizes.includes("Grande") ? "Grande" : sizes.includes("Tall") ? "Tall" : sizes[0] || null;
    const option = options.includes(DEFAULT_OPTION) ? DEFAULT_OPTION : options[0] || null;
    return pickVariant(product, size, option);
  }

  function pickVariant(product, size, option) {
    const match = (v) => (size == null || v.size === size) && (option == null || v.option === option);
    return product.variants.find(match)
      || product.variants.find((v) => size == null || v.size === size)
      || product.variants[0];
  }

  function renderBrandCats() {
    const box = $("brandCats");
    box.replaceChildren(...brand.menu.map((category) => {
      const chip = document.createElement("button");
      chip.type = "button";
      chip.className = "chip";
      chip.setAttribute("role", "tab");
      chip.setAttribute("aria-selected", String(category.name === brand.category));
      chip.textContent = category.name.replace(/®/g, "").replace(/Karişim/g, "Karışım").replace(/Bazli/g, "Bazlı").replace(/Aromali/g, "Aromalı");
      chip.addEventListener("click", () => {
        brand.category = category.name;
        $("brandSearch").value = "";
        renderBrandCats();
        renderBrandList();
      });
      return chip;
    }));
  }

  function renderBrandList() {
    const box = $("brandList");
    const query = $("brandSearch").value.trim().toLocaleLowerCase("tr-TR");
    const rows = [];
    brand.menu.forEach((category) => {
      if (!query && category.name !== brand.category) return;
      category.products.forEach((product) => {
        if (query && !product.name.toLocaleLowerCase("tr-TR").includes(query)) return;
        rows.push([category, product]);
      });
    });
    box.replaceChildren();
    if (!rows.length) {
      box.innerHTML = '<div class="empty-state compact"><p>Menüde bulamadım. Başka bir adla dene.</p></div>';
      return;
    }
    rows.slice(0, 120).forEach(([category, product]) => {
      const variant = defaultVariant(product);
      const row = document.createElement("button");
      row.type = "button";
      row.className = "food-row brand-row";
      const sizes = sizesOf(product);
      row.innerHTML = `
        <span class="food-row-main">
          <span class="food-row-name">${ui.escapeHtml(product.name)}</span>
          <span class="food-row-meta">${variant.size ? `${sizeLabel(variant.size)} boy` : "1 adet"}${sizes.length > 1 ? ` · ${sizes.length} boy` : ""}${query ? ` · ${ui.escapeHtml(category.name.replace(/®/g, ""))}` : ""}</span>
        </span>
        <span class="brand-row-kcal"><strong class="num">${variant.calories != null ? ui.formatNumber(variant.calories) : "—"}</strong><small>kcal</small></span>`;
      row.addEventListener("click", () => openBrandProduct(category, product));
      box.appendChild(row);
    });
  }

  function showBrandPicker() {
    $("brandDetail").hidden = true;
    $("brandBrowse").hidden = true;
    $("brandPicker").hidden = false;
    $("brandBack").hidden = true;
    $("brandSheetTitle").textContent = "Mağazalar";
  }

  function renderBrandPicker() {
    $("brandPickerList").replaceChildren(...brand.brands.map((item) => {
      const row = document.createElement("button");
      row.type = "button";
      row.className = "brand-pick";
      row.innerHTML = `<span class="brand-pick-logo" aria-hidden="true" style="background:${/^#[0-9a-f]{6}$/i.test(item.color) ? item.color : "var(--brand)"}"><svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><use href="/static/assets/icons.svg?v=12#cup"></use></svg></span>
        <span class="brand-pick-text"><strong>${ui.escapeHtml(item.name)}</strong><small>${ui.escapeHtml(item.kind)}</small></span>
        <svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><use href="/static/assets/icons.svg?v=12#chevron-right"></use></svg>`;
      row.addEventListener("click", () => selectBrand(item));
      return row;
    }));
  }

  async function selectBrand(item) {
    try {
      const menu = await loadBrandMenu(item.slug);
      if (!menu.length) throw new Error("Bu mağazanın menüsü boş.");
      if (brand.slug !== item.slug) { brand.category = menu[0].name; }
      brand.slug = item.slug;
      brand.name = item.name;
      brand.menu = menu;
      $("brandSearch").value = "";
      showBrandBrowse();
      renderBrandCats();
      renderBrandList();
    } catch (error) {
      ui.showToast(error.message || "Menü şu an yüklenemedi.", "error");
    }
  }

  function showBrandBrowse() {
    $("brandPicker").hidden = true;
    $("brandDetail").hidden = true;
    $("brandBrowse").hidden = false;
    $("brandBack").hidden = false;
    $("brandBack").setAttribute("aria-label", "Mağazalara dön");
    $("brandSheetTitle").textContent = `${brand.name} menüsü`;
  }

  function renderBrandDetail() {
    const product = brand.product;
    const variant = pickVariant(product, brand.size, brand.option);
    brand.size = variant.size;
    brand.option = variant.option;
    $("brandKcal").textContent = variant.calories != null ? ui.formatNumber(variant.calories) : "—";
    $("brandServing").textContent = variant.serving ? `· ${variant.serving}` : "";
    const sizes = sizesOf(product);
    $("brandSizeField").hidden = sizes.length < 2;
    $("brandSizes").replaceChildren(...sizes.map((size) => {
      const button = document.createElement("button");
      button.type = "button";
      const available = product.variants.some((v) => v.size === size && (brand.option == null || v.option === brand.option));
      button.innerHTML = `<span>${ui.escapeHtml(sizeLabel(size))}</span><small>${ui.escapeHtml(size)}</small>`;
      button.className = size === brand.size ? "active" : "";
      button.setAttribute("aria-pressed", String(size === brand.size));
      button.disabled = !available;
      button.addEventListener("click", () => { brand.size = size; renderBrandDetail(); });
      return button;
    }));
    const options = [...new Set(product.variants.filter((v) => v.size === brand.size).map((v) => v.option).filter(Boolean))];
    $("brandOptionField").hidden = options.length < 2;
    $("brandOption").innerHTML = options.map((o) => `<option${o === brand.option ? " selected" : ""}>${ui.escapeHtml(o)}</option>`).join("");
    $("brandAdd").disabled = variant.calories == null;
  }

  function openBrandProduct(category, product) {
    const variant = defaultVariant(product);
    brand.product = product;
    brand.size = variant.size;
    brand.option = variant.option;
    $("brandDetailCat").textContent = category.name.replace(/®/g, "");
    $("brandDetailName").textContent = product.name;
    $("brandMealType").value = state.mealType || guessMealType();
    $("brandBrowse").hidden = true;
    $("brandDetail").hidden = false;
    $("brandBack").hidden = false;
    $("brandBack").setAttribute("aria-label", "Menüye dön");
    $("brandSheetTitle").textContent = brand.name;
    renderBrandDetail();
  }

  async function addBrandProduct() {
    const product = brand.product;
    const variant = pickVariant(product, brand.size, brand.option);
    if (!variant || variant.calories == null) return;
    const details = [variant.size ? sizeLabel(variant.size) : null, variant.option].filter(Boolean).join(", ");
    const name = `${brand.name} ${product.name}${details ? ` (${details})` : ""}`;
    const button = $("brandAdd");
    button.disabled = true;
    try {
      await api.createMeal({
        occurred_at: occurredAtFor(state.date),
        meal_type: $("brandMealType").value,
        original_description: name,
        nutrition_source: "manual",
        items: [{
          name, quantity: 1, unit: variant.size ? `${sizeLabel(variant.size)} boy` : "adet",
          calories: Number(variant.calories), protein_g: 0, carbs_g: 0, fat_g: 0, source: "manual",
          assumptions: `${brand.name} Türkiye resmi besin tablosu; yalnızca kalori bilgisi mevcut.`,
        }],
      });
      $("brandSheet").close();
      $("foodSheet").close();
      ui.showToast(`${product.name} eklendi.`, "success");
      notifyLogged({ mealType: $("brandMealType").value });
    } catch (error) {
      ui.showToast(error.message || "Eklenemedi.", "error");
    } finally {
      button.disabled = false;
    }
  }

  async function openBrandMenu() {
    const brands = await loadBrands();
    if (!brands.length) { ui.showToast("Mağaza menüleri şu an yüklenemedi.", "error"); return; }
    renderBrandPicker();
    showBrandPicker();
    $("brandSheet").showModal();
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
    loadBrands().then((brands) => { $("sheetBrandBtn").hidden = !brands.length; });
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
    $("sheetBrandBtn").addEventListener("click", openBrandMenu);
    $("brandBack").addEventListener("click", () => ($("brandDetail").hidden ? showBrandPicker() : showBrandBrowse()));
    $("brandAdd").addEventListener("click", addBrandProduct);
    $("brandOption").addEventListener("change", () => { brand.option = $("brandOption").value; renderBrandDetail(); });
    $("brandSearchForm").addEventListener("submit", (event) => event.preventDefault());
    $("brandSearch").addEventListener("input", renderBrandList);
    document.querySelectorAll("[data-close-brand]").forEach((b) => b.addEventListener("click", () => $("brandSheet").close()));
    $("sheetCustomFoodBtn").addEventListener("click", () => {
      $("customFoodForm").reset();
      $("customFoodName").value = $("sheetSearchInput").value.trim();
      $("customFoodSheet").showModal();
    });
    document.querySelectorAll("[data-close-sheet]").forEach((b) => b.addEventListener("click", () => sheet.close()));
    document.querySelectorAll("[data-close-log]").forEach((b) => b.addEventListener("click", () => $("foodLogSheet").close()));
    document.querySelectorAll("[data-close-manual]").forEach((b) => b.addEventListener("click", () => $("manualMealSheet").close()));
    document.querySelectorAll("[data-close-custom]").forEach((b) => b.addEventListener("click", () => $("customFoodSheet").close()));
    ["foodSheet", "foodLogSheet", "manualMealSheet", "customFoodSheet", "brandSheet"].forEach((id) => closeOnBackdrop($(id)));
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
