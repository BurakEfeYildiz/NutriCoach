/**
 * Tarifler: searchable, filterable recipe cards; detail opens in a sheet and can be logged as a meal.
 */
document.addEventListener("DOMContentLoaded", () => {
  const $ = (id) => document.getElementById(id);
  const fmt = (value, decimals = 0) => ui.formatNumber(value, decimals);
  const MEAL_TAGS = ["kahvaltı", "öğle", "akşam", "ara öğün"];
  let recipes = [];
  let filter = "";
  let query = "";
  let current = null;

  const ingredientNames = new Map([
    ["chicken, broilers or fryers, breast, meat only, cooked, roasted", "Tavuk göğsü"],
    ["rice, white, long-grain, regular, enriched, cooked", "Pişmiş pirinç"],
    ["yogurt, plain, whole milk", "Yoğurt"],
    ["bananas, ripe and slightly ripe, raw", "Muz"],
    ["nuts, almonds, whole, raw", "Badem"],
  ]);
  const ingredientName = (item) => ingredientNames.get(String(item.name || "").trim().toLocaleLowerCase("en-US")) || item.name;

  function art(recipe) {
    const tags = recipe.tags || [];
    if (tags.includes("çorba")) return "soup";
    if (tags.includes("salata")) return "salad";
    if (tags.includes("kahvaltı")) return "breakfast";
    if (tags.includes("ara öğün") && !tags.includes("öğle") && !tags.includes("akşam")) return "snack";
    return "main";
  }
  const minutes = (recipe) => (recipe.tags || []).find((tag) => /^\d+\s*dk$/.test(tag));
  const mealTags = (recipe) => (recipe.tags || []).filter((tag) => MEAL_TAGS.includes(tag));
  const highProtein = (recipe) => {
    const s = recipe.per_serving;
    return (recipe.tags || []).includes("yüksek protein") || Boolean(s && Number(s.protein_g) >= 25);
  };
  const capital = (text) => text.charAt(0).toLocaleUpperCase("tr-TR") + text.slice(1);

  function card(recipe, featured = false) {
    const s = recipe.per_serving;
    const el = document.createElement("button");
    el.type = "button";
    el.className = `recipe-card${featured ? " recipe-card-featured" : ""}`;
    el.innerHTML = `
      <span class="recipe-art art-${art(recipe)}"><img src="/static/assets/recipes/${art(recipe)}.svg" alt="" loading="lazy">${highProtein(recipe) ? '<span class="recipe-flag">Yüksek protein</span>' : ""}</span>
      <span class="recipe-card-body">
        <span class="recipe-card-tags">${mealTags(recipe).map(capital).join(" · ")}</span>
        <strong class="recipe-card-title">${ui.escapeHtml(recipe.name)}</strong>
        ${featured ? `<span class="recipe-card-desc">${ui.escapeHtml(recipe.description)}</span>` : ""}
        <span class="recipe-card-meta">
          <span class="num">${s ? `${fmt(s.calories)} kcal` : "Değerler eksik"}</span>
          ${s ? `<span class="num"><i class="macro-dot dot-protein"></i>${fmt(s.protein_g)} g protein</span>` : ""}
          ${minutes(recipe) ? `<span>${minutes(recipe)}</span>` : ""}
        </span>
      </span>`;
    el.addEventListener("click", () => openDetail(recipe));
    return el;
  }

  function visible() {
    const q = query.trim().toLocaleLowerCase("tr-TR");
    return recipes.filter((recipe) => {
      if (filter === "protein" && !highProtein(recipe)) return false;
      if (filter && filter !== "protein" && !(recipe.tags || []).includes(filter)) return false;
      if (q && !`${recipe.name} ${recipe.description}`.toLocaleLowerCase("tr-TR").includes(q)) return false;
      return true;
    });
  }

  function render() {
    const list = $("recipeRecommendations");
    const rows = visible();
    list.replaceChildren();
    $("recipeCount").textContent = `${rows.length} tarif`;
    const featured = !query && !filter ? recipes.find((r) => /sığıyor/i.test(r.why_it_fits || "")) : null;
    $("recipeFeatured").hidden = !featured;
    $("featuredCard").replaceChildren(...(featured ? [card(featured, true)] : []));
    if (!rows.length) {
      list.innerHTML = `<div class="card empty-state recipe-empty"><img src="/static/brand/mascot-thinking.svg" alt="" width="96" height="96"><p>${recipes.length ? "Bu aramaya uyan tarif bulamadım. Başka bir kelime dene." : "Tercihlerine uyan tarif bulamadım. Hariç tuttuğun yiyecekleri profilinden düzenleyebilirsin."}</p></div>`;
      return;
    }
    rows.forEach((recipe) => list.appendChild(card(recipe)));
  }

  async function openDetail(summary) {
    const dialog = $("recipeDialog");
    let recipe = summary;
    try { recipe = await api.getRecipe(summary.id); }
    catch (error) { ui.showToast(error.message || "Tarif açılamadı.", "error"); return; }
    current = recipe;
    const s = recipe.per_serving;
    const kind = art(recipe);
    $("recipeHero").className = `recipe-hero art-${kind}`;
    $("recipeHero").querySelector("img")?.remove();
    $("recipeHero").insertAdjacentHTML("afterbegin", `<img src="/static/assets/recipes/${kind}.svg" alt="">`);
    $("recipeDetailTitle").textContent = recipe.name;
    $("recipeDetailDesc").textContent = recipe.description;
    $("recipeDetailMeta").innerHTML = [...mealTags(recipe).map((t) => `<span class="badge">${capital(t)}</span>`), minutes(recipe) ? `<span class="badge">${minutes(recipe)}</span>` : "", highProtein(recipe) ? '<span class="badge badge-brand">Yüksek protein</span>' : ""].join("");
    $("recipeDetailStats").innerHTML = s
      ? `<div><strong class="num">${fmt(s.calories)}</strong><span>kcal</span></div><div><strong class="num">${fmt(s.protein_g)} g</strong><span><i class="macro-dot dot-protein"></i>Protein</span></div><div><strong class="num">${fmt(s.carbs_g)} g</strong><span><i class="macro-dot dot-carb"></i>Karb.</span></div><div><strong class="num">${fmt(s.fat_g)} g</strong><span><i class="macro-dot dot-fat"></i>Yağ</span></div>`
      : `<p class="muted">Bazı besin değerleri henüz hesaplanamadı.</p>`;
    const fit = summary.why_it_fits;
    $("recipeDetailFit").hidden = !fit;
    $("recipeDetailFit").textContent = /sığıyor/i.test(fit || "") ? "Bugünkü kalan hedeflerine uyuyor." : fit ? "Kalan hedefine göre porsiyonu biraz küçültebilirsin." : "";
    $("recipeServings").textContent = recipe.servings > 1 ? `· ${recipe.servings} porsiyon` : "· 1 porsiyon";
    $("recipeIngredients").innerHTML = recipe.ingredients.map((item) => `<li><span>${ui.escapeHtml(ingredientName(item))}</span><span class="num muted">${fmt(item.quantity)} ${ui.escapeHtml(item.unit)}</span></li>`).join("");
    $("recipeSteps").innerHTML = recipe.instructions.map((step) => `<li>${ui.escapeHtml(step)}</li>`).join("");
    const preferred = { "kahvaltı": "breakfast", "öğle": "lunch", "akşam": "dinner", "ara öğün": "snack" };
    const guess = foodSheet.guessMealType();
    const tags = mealTags(recipe);
    $("recipeMealType").value = tags.some((t) => preferred[t] === guess) ? guess : preferred[tags[0]] || guess;
    $("btnRecipeLog").disabled = !s;
    dialog.showModal();
    dialog.querySelector(".dialog-card").scrollTop = 0;
  }

  async function logRecipe() {
    if (!current?.per_serving) return;
    const button = $("btnRecipeLog");
    button.disabled = true;
    const per = (value) => Math.max(0, Number((Number(value || 0) / current.servings).toFixed(2)));
    try {
      await api.createMeal({
        occurred_at: new Date().toISOString(),
        meal_type: $("recipeMealType").value,
        original_description: `Tarif: ${current.name}`,
        nutrition_source: "manual",
        items: current.ingredients.filter((item) => item.calories != null).map((item) => ({
          name: ingredientName(item),
          quantity: per(item.quantity),
          unit: item.unit,
          calories: per(item.calories),
          protein_g: per(item.protein_g),
          carbs_g: per(item.carbs_g),
          fat_g: per(item.fat_g),
          source: "manual",
        })),
      });
      $("recipeDialog").close();
      ui.showToast(`${current.name} öğünlerine eklendi.`, "success");
    } catch (error) {
      ui.showToast(error.message || "Eklenemedi.", "error");
    } finally {
      button.disabled = false;
    }
  }

  document.querySelectorAll("[data-recipe-filter]").forEach((button) => button.addEventListener("click", () => {
    filter = button.dataset.recipeFilter;
    document.querySelectorAll("[data-recipe-filter]").forEach((item) => {
      const active = item === button;
      item.classList.toggle("active", active);
      item.setAttribute("aria-pressed", String(active));
    });
    render();
  }));
  $("recipeSearch").addEventListener("input", (event) => { query = event.target.value; render(); });
  document.querySelectorAll("[data-close-recipe]").forEach((b) => b.addEventListener("click", () => $("recipeDialog").close()));
  $("recipeDialog").addEventListener("click", (event) => { if (event.target === $("recipeDialog")) $("recipeDialog").close(); });
  $("btnRecipeLog").addEventListener("click", logRecipe);

  (async () => {
    try {
      recipes = await api.getRecommendedRecipes(null);
    } catch (error) {
      ui.showToast(error.message || "Tarifler yüklenemedi.", "error");
      recipes = [];
    }
    render();
  })();
});
