document.addEventListener("DOMContentLoaded", async () => {
  const list = document.getElementById("recipeRecommendations");
  const detail = document.getElementById("recipeDetail");
  const detailBody = document.getElementById("recipeDetailBody");
  const filterButtons = [...document.querySelectorAll("[data-recipe-filter]")];
  let mealType = "";
  const recommendationReasons = new Map();
  const ingredientDisplayNames = new Map([
    ["chicken, broilers or fryers, breast, meat only, cooked, roasted", "Tavuk göğsü"],
    ["rice, white, long-grain, regular, enriched, cooked", "Pişmiş pirinç"],
    ["yogurt, plain, whole milk", "Yoğurt"],
    ["bananas, ripe and slightly ripe, raw", "Muz"],
    ["nuts, almonds, whole, raw", "Badem"],
  ]);

  function ingredientDisplayName(item) {
    return ingredientDisplayNames.get(String(item.name || "").trim().toLocaleLowerCase("en-US")) || item.name;
  }

  function category(recipe) {
    if (recipe.tags.some(tag => /ara öğün|kahvaltı/.test(tag))) return "snack";
    return /tavuk/i.test(recipe.name) ? "protein" : "meal";
  }

  function recipeArt(recipe) {
    const art = document.createElement("div"); art.className = `recipe-art recipe-art-${category(recipe)}`;
    const image = document.createElement("img"); image.src = "/static/assets/recipe-plate.svg"; image.alt = "";
    art.appendChild(image); return art;
  }

  function nutritionLabel(recipe) {
    if (!recipe.per_serving) return "Bazı besin değerleri henüz tamamlanmadı";
    const totals = recipe.per_serving;
    return `${ui.formatNumber(totals.calories)} kcal · Protein ${ui.formatNumber(totals.protein_g)} g · Karbonhidrat ${ui.formatNumber(totals.carbs_g)} g · Yağ ${ui.formatNumber(totals.fat_g)} g / porsiyon`;
  }

  function fitLabel(value) {
    if (/bağlamına sığıyor/i.test(value || "")) return "Bugünkü kalan hedeflerine uygun.";
    return ui.localizeDecimalText(value || "Bugünkü kalan hedef için yeterli kayıt yok.");
  }

  function renderRecipeList(recipes) {
    list.replaceChildren(); recommendationReasons.clear();
    if (!recipes.length) {
      const empty = document.createElement("div");
      empty.className = "card empty-state-box";
      empty.textContent = "Bu tercihlere uygun kayıtlı tarif bulunamadı. Hariç tuttuklarını gözden geçirebilirsin.";
      list.appendChild(empty);
      return;
    }
    recipes.forEach(recipe => {
      recommendationReasons.set(recipe.id, recipe.why_it_fits);
      const card = document.createElement("article");
      card.className = "card recipe-card card-interactive";
      const badge = document.createElement("span"); badge.className = "badge recipe-nutrition-badge"; badge.textContent = "Bazı besin değerleri eksik";
      const title = document.createElement("h3"); title.textContent = recipe.name;
      const summary = document.createElement("p"); summary.className = "recipe-summary"; summary.textContent = recipe.description;
      const nutrition = document.createElement("p"); nutrition.className = "recipe-energy"; nutrition.textContent = recipe.per_serving ? `${ui.formatNumber(recipe.per_serving.calories)} kcal / porsiyon` : "Toplam henüz hesaplanamadı";
      const macros = document.createElement("p"); macros.className = "recipe-macros"; macros.textContent = recipe.per_serving ? `Protein ${ui.formatNumber(recipe.per_serving.protein_g)} g · Karbonhidrat ${ui.formatNumber(recipe.per_serving.carbs_g)} g · Yağ ${ui.formatNumber(recipe.per_serving.fat_g)} g` : "Besin değerleri henüz tamamlanmadı";
      const fit = document.createElement("p"); fit.className = "recipe-fit"; fit.textContent = fitLabel(recipe.why_it_fits);
      const button = document.createElement("button"); button.className = "btn btn-secondary recipe-open"; button.type = "button"; button.textContent = "Tarifi incele";
      button.addEventListener("click", async () => {
        button.disabled = true; button.setAttribute("aria-busy", "true");
        try { renderDetail(await api.getRecipe(recipe.id), recommendationReasons.get(recipe.id)); detail.scrollIntoView({ behavior: "smooth", block: "start" }); }
        catch (error) { ui.showToast(error.message, "error"); }
        finally { button.disabled = false; button.removeAttribute("aria-busy"); }
      });
      if (recipe.nutrition_status === "partial") card.appendChild(badge);
      card.append(title, summary, nutrition, macros, fit, button);
      list.appendChild(card);
    });
  }

  function renderDetail(recipe, fitReason) {
    document.getElementById("recipeDetailTitle").textContent = recipe.name;
    detailBody.replaceChildren();
    const overview = document.createElement("div"); overview.className = "recipe-detail-overview";
    const info = document.createElement("div"); info.className = "recipe-detail-info";
    const badge = document.createElement("span"); badge.className = "badge"; badge.textContent = "Bazı besin değerleri eksik";
    const servings = document.createElement("p"); servings.className = "muted"; servings.textContent = `${recipe.servings} porsiyonluk tarif`;
    const nutrition = document.createElement("p"); nutrition.className = "recipe-energy"; nutrition.textContent = nutritionLabel(recipe);
    const fit = document.createElement("p"); fit.className = "recipe-fit"; fit.textContent = fitLabel(fitReason || "Kalan hedefe göre porsiyonunu seçebilirsin.");
    if (recipe.nutrition_status === "partial") info.appendChild(badge);
    info.append(servings, nutrition, fit); overview.append(recipeArt(recipe), info);
    const columns = document.createElement("div"); columns.className = "recipe-detail-columns";
    const ingredientSection = document.createElement("section");
    const ingredientsTitle = document.createElement("h3"); ingredientsTitle.textContent = "Malzemeler";
    const ingredients = document.createElement("ul");
    recipe.ingredients.forEach(item => { const row = document.createElement("li"); row.textContent = `${ui.formatNumber(item.quantity)} ${item.unit} ${ingredientDisplayName(item)}`; ingredients.appendChild(row); });
    const instructionsTitle = document.createElement("h3"); instructionsTitle.textContent = "Hazırlanışı";
    const instructions = document.createElement("ol");
    recipe.instructions.forEach(text => { const row = document.createElement("li"); row.textContent = text; instructions.appendChild(row); });
    ingredientSection.append(ingredientsTitle, ingredients);
    const instructionSection = document.createElement("section"); instructionSection.append(instructionsTitle, instructions);
    columns.append(ingredientSection, instructionSection); detailBody.append(overview, columns);
    detail.hidden = false;
  }

  async function loadRecipes() {
    list.innerHTML = '<div class="skeleton-card"></div><div class="skeleton-card"></div>';
    try { renderRecipeList(await api.getRecommendedRecipes(mealType || null)); }
    catch (error) { list.textContent = "Tarif önerileri şu an yüklenemedi."; ui.showToast(error.message, "error"); }
  }

  filterButtons.forEach(button => button.addEventListener("click", async () => {
    mealType = button.dataset.recipeFilter;
    filterButtons.forEach(item => { const selected = item === button; item.classList.toggle("active", selected); item.setAttribute("aria-pressed", String(selected)); });
    detail.hidden = true; await loadRecipes();
  }));
  document.getElementById("closeRecipeDetail").addEventListener("click", () => { detail.hidden = true; });

  await loadRecipes();
});
