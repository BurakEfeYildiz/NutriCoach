/**
 * Bugün: one summary card (eaten · remaining ring · burned + macros) and four meal slots.
 */
document.addEventListener("DOMContentLoaded", () => {
  const $ = (id) => document.getElementById(id);
  const fmt = (value, decimals = 0) => ui.formatNumber(value, decimals);

  $("todayDate").textContent = ui.formatDate(ui.localDate());
  document.addEventListener("nutricoach:logged", load);
  setupWater();
  load();

  async function load() {
    try {
      const [daily, meals, profile] = await Promise.all([api.getDailyNutrition(), api.getTodayMeals(), api.getProfile()]);
      renderSummary(daily, profile);
      renderSlots(meals || [], profile);
      maybeCelebrate(daily, profile);
    } catch (error) {
      console.error(error);
      ui.showToast("Bugünün verileri yüklenemedi. Sayfayı yenileyip tekrar dene.", "error");
    }
    // Secondary data: never blocks the main view.
    api.getTodayActivity().then((activity) => {
      $("burnedValue").textContent = fmt(activity?.estimated_activity_calories || 0);
    }).catch(() => {});
    api.getAdaptiveDashboard().then(renderAdaptive).catch(() => {});
  }

  function renderSummary(daily, profile) {
    const consumed = Number(daily?.totals?.calories || 0);
    const target = profile?.calorie_target ? Number(profile.calorie_target) : null;
    const ring = $("calorieRing");
    const note = $("summaryNote");
    $("eatenValue").textContent = fmt(consumed);
    note.hidden = true;
    ring.classList.remove("is-over");

    if (!target) {
      $("remainingValue").textContent = fmt(consumed);
      $("remainingLabel").textContent = "kcal";
      ui.setRing(ring, consumed ? 1 : 0);
      note.textContent = "Kalori hedefin henüz yok. Profilinden planını oluşturabilirsin.";
      note.hidden = false;
    } else {
      const remaining = target - consumed;
      if (remaining >= 0) {
        $("remainingValue").textContent = fmt(remaining);
        $("remainingLabel").textContent = "kcal kaldı";
      } else {
        ring.classList.add("is-over");
        $("remainingValue").textContent = fmt(Math.abs(remaining));
        $("remainingLabel").textContent = "kcal fazla";
        note.textContent = `Bugün ${fmt(Math.abs(remaining))} kcal fazla, yarın dengeleriz.`;
        note.hidden = false;
      }
      ui.setRing(ring, consumed / target);
    }

    const totals = daily?.totals || {};
    macro("carbs", totals.carbs_g, profile?.carb_target_g);
    macro("protein", totals.protein_g, profile?.protein_target_g);
    macro("fat", totals.fat_g, profile?.fat_target_g);
  }

  function macro(key, consumedRaw, targetRaw) {
    const consumed = Number(consumedRaw || 0);
    const target = targetRaw ? Number(targetRaw) : null;
    const bar = $(`${key}Bar`);
    $(`${key}Value`).textContent = target ? `${fmt(consumed)} / ${fmt(target)} g` : `${fmt(consumed)} g`;
    bar.classList.toggle("is-over", Boolean(target) && consumed > target * 1.05);
    const pct = target ? Math.min(100, (consumed / target) * 100) : consumed ? 100 : 0;
    requestAnimationFrame(() => { bar.firstElementChild.style.width = `${pct}%`; });
  }

  function renderSlots(meals, profile) {
    const target = profile?.calorie_target ? Number(profile.calorie_target) : null;
    $("todayEmpty").hidden = meals.length > 0;
    document.querySelector(".header-add")?.toggleAttribute("hidden", meals.length === 0);
    for (const slot of ui.MEAL_SLOTS) {
      const row = document.querySelector(`[data-slot="${slot.type}"]`);
      const slotMeals = meals.filter((meal) => meal.meal_type === slot.type || (slot.type === "snack" && ["extra", "other"].includes(meal.meal_type)));
      const kcal = slotMeals.reduce((sum, meal) => sum + Number(meal.totals?.calories || 0), 0);
      const budget = target ? Math.round((target * slot.share) / 10) * 10 : null;
      row.querySelector("[data-slot-kcal]").textContent = budget ? `${fmt(kcal)} / ${fmt(budget)} kcal` : `${fmt(kcal)} kcal`;
      const titles = slotMeals.map(ui.mealTitle);
      row.querySelector("[data-slot-items]").textContent = titles.length ? titles.join(" · ") : "Henüz eklenmedi";
      row.classList.toggle("is-empty", !slotMeals.length);
      const ring = row.querySelector(".slot-ring");
      ring.classList.toggle("is-over", Boolean(budget) && kcal > budget * 1.15);
      ui.setRing(ring, budget ? kcal / budget : kcal ? 1 : 0);
    }
  }

  function renderAdaptive(data) {
    const streak = data?.gamification?.current_logging_streak || 0;
    if (streak > 0) {
      $("streakValue").textContent = fmt(streak);
      $("streakPill").hidden = false;
      $("streakPill").title = `${fmt(streak)} günlük kayıt serisi`;
    }
    const insight = (data?.insights || [])[0];
    if (insight?.text) {
      $("coachNoteText").textContent = ui.localizeDecimalText(insight.text);
      $("coachNote").hidden = false;
    }
  }

  function maybeCelebrate(daily, profile) {
    if (!daily?.has_records || !profile?.calorie_target) return;
    const consumed = Number(daily.totals?.calories || 0);
    const target = Number(profile.calorie_target);
    const proteinTarget = profile.protein_target_g ? Number(profile.protein_target_g) : null;
    const hour = new Date().getHours();
    const calorieDone = hour >= 19 && consumed >= target * 0.9 && consumed <= target;
    const proteinDone = proteinTarget && Number(daily.totals?.protein_g || 0) >= proteinTarget && consumed <= target * 1.05;
    if (calorieDone) ui.celebrateOnce("Bugünkü hedefini tutturdun!");
    else if (proteinDone) ui.celebrateOnce("Protein hedefine ulaştın!");
  }

  // ---- Water: one tap per 250 ml glass, saved per local day ----
  function setupWater() {
    const box = document.getElementById("waterGlasses");
    if (!box) return;
    const day = ui.localDate();
    let glasses = 0;
    let target = 8;
    let saveTimer = null;
    const render = () => {
      const shown = Math.max(target, glasses);
      box.replaceChildren(...Array.from({ length: shown }, (_, i) => {
        const button = document.createElement("button");
        button.type = "button";
        button.className = `water-glass${i < glasses ? " is-full" : ""}`;
        button.setAttribute("aria-label", `${i + 1}. bardak`);
        button.setAttribute("aria-pressed", String(i < glasses));
        button.innerHTML = '<svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><use href="/static/assets/icons.svg?v=11#droplet"></use></svg>';
        button.addEventListener("click", () => update(i + 1 === glasses ? i : i + 1));
        return button;
      }));
      document.getElementById("waterTotal").textContent = `${glasses} / ${target} bardak`;
      document.getElementById("waterLiters").textContent = `${ui.formatNumber(glasses * 0.25, 2)} L`;
      document.getElementById("waterMinus").disabled = glasses === 0;
    };
    const update = (value) => {
      const reachedTarget = glasses < target && value >= target;
      glasses = Math.max(0, Math.min(40, value));
      render();
      clearTimeout(saveTimer);
      saveTimer = setTimeout(() => api.setWater(day, glasses).catch(() => ui.showToast("Su kaydedilemedi.", "error")), 400);
      if (reachedTarget) ui.showToast("Günlük su hedefine ulaştın. Harika!", "success");
    };
    document.getElementById("waterPlus").addEventListener("click", () => update(glasses + 1));
    document.getElementById("waterMinus").addEventListener("click", () => update(glasses - 1));
    render();
    api.getWater(day).then((data) => { glasses = data.glasses; target = data.target || 8; render(); }).catch(() => {});
  }
});
