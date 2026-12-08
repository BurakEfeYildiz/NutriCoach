/**
 * İlerleme: weight card + chart, three stat tiles, weekly calories, activity, last weigh-ins.
 * Detailed plan/trend numbers live in a collapsed "details" section.
 */
document.addEventListener("DOMContentLoaded", () => {
  const $ = (id) => document.getElementById(id);
  const fmt = (value, decimals = 0) => ui.formatNumber(value, decimals);
  const ICON = (name) => `<svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><use href="/static/assets/icons.svg?v=12#${name}"></use></svg>`;
  const shortDate = (value) => new Date(ui.localDate(value) + "T12:00:00").toLocaleDateString("tr-TR", { day: "numeric", month: "short" });

  let weights = [];
  let trendKg = null;
  let rangeDays = 30;
  let calorieTarget = null;

  setupDialogs();
  load();

  async function load() {
    try {
      const [weightList, profile, weekly, activity] = await Promise.all([
        api.listWeights(200),
        api.getProfile(),
        api.getWeeklyNutrition(),
        api.getTodayActivity(),
      ]);
      weights = [...(weightList || [])].sort((a, b) => new Date(b.occurred_at) - new Date(a.occurred_at));
      calorieTarget = profile?.calorie_target ? Number(profile.calorie_target) : null;
      pickDefaultRange();
      renderWeight(profile);
      renderChart();
      renderWeek(weekly);
      renderHistory();
      renderActivity(activity);
    } catch (error) {
      console.error(error);
      ui.showToast("İlerleme verileri yüklenemedi.", "error");
    }
    try { renderAdaptive(await api.getAdaptiveDashboard()); }
    catch (error) { console.error("Adaptive summary unavailable", error); }
  }

  function renderWeight(profile) {
    const latest = weights[0];
    $("currentWeightVal").textContent = latest ? fmt(latest.weight_kg, 1) : "—";
    $("goalWeightVal").textContent = profile?.goal_weight_kg ? `${fmt(profile.goal_weight_kg, 1)} kg` : "—";
    if (latest && profile?.goal_weight_kg) {
      const left = Math.abs(Number(latest.weight_kg) - Number(profile.goal_weight_kg));
      $("remainingWeightVal").textContent = left < 0.05 ? "Hedeftesin" : `${fmt(left, 1)} kg kaldı`;
    } else {
      $("remainingWeightVal").textContent = "";
    }
    renderChange();
  }

  function pickDefaultRange() {
    if (inRange().length >= 2 || weights.length < 2) return;
    rangeDays = null;
    document.querySelectorAll("[data-weight-range]").forEach((item) => {
      const active = item.dataset.weightRange === "all";
      item.classList.toggle("active", active);
      item.setAttribute("aria-pressed", String(active));
    });
  }

  function inRange() {
    if (!weights.length) return [];
    const latestTime = new Date(weights[0].occurred_at).getTime();
    const cutoff = rangeDays == null ? -Infinity : latestTime - rangeDays * 86400000;
    return weights.filter((w) => new Date(w.occurred_at).getTime() >= cutoff).reverse();
  }

  function renderChange() {
    const el = $("weightChange");
    const points = inRange();
    el.className = "weight-change";
    if (points.length < 2) {
      el.textContent = weights.length ? "Değişimi görmek için birkaç ölçüm daha ekle." : "İlk ölçümünü ekleyerek başla.";
      return;
    }
    const delta = Number(points[points.length - 1].weight_kg) - Number(points[0].weight_kg);
    const label = rangeDays == null ? "başlangıçtan beri" : `son ${rangeDays} günde`;
    el.textContent = Math.abs(delta) < 0.05 ? `${label} değişmedi` : `${delta > 0 ? "+" : "−"}${fmt(Math.abs(delta), 1)} kg ${label}`;
    el.classList.add(delta < 0 ? "is-down" : delta > 0 ? "is-up" : "is-flat");
  }

  function renderChart() {
    const box = $("chartContainer");
    const svg = $("weightSvgChart");
    const placeholder = $("chartPlaceholder");
    const points = inRange();
    if (points.length < 2) {
      svg.setAttribute("hidden", "");
      $("chartLegend").hidden = true;
      placeholder.hidden = false;
      placeholder.textContent = points.length === 1 ? `Tek ölçüm var: ${fmt(points[0].weight_kg, 1)} kg. Eğilim için birkaç ölçüm daha ekle.` : "Grafik için en az iki ölçüm gerekli.";
      return;
    }
    placeholder.hidden = true;
    svg.removeAttribute("hidden"); // SVG elements have no .hidden property
    $("chartLegend").hidden = trendKg == null;
    const w = Math.max(280, box.clientWidth);
    const h = 180;
    const padL = 40, padR = 12, padT = 14, padB = 26;
    svg.setAttribute("viewBox", `0 0 ${w} ${h}`);
    svg.setAttribute("preserveAspectRatio", "xMidYMid meet");
    const values = points.map((p) => Number(p.weight_kg));
    if (trendKg != null) values.push(trendKg);
    const min = Math.floor((Math.min(...values) - 0.3) * 2) / 2;
    const max = Math.ceil((Math.max(...values) + 0.3) * 2) / 2;
    const span = max - min || 1;
    const t0 = new Date(points[0].occurred_at).getTime();
    const t1 = new Date(points[points.length - 1].occurred_at).getTime();
    const x = (t) => padL + (t1 === t0 ? 0.5 : (t - t0) / (t1 - t0)) * (w - padL - padR);
    const y = (v) => padT + (1 - (v - min) / span) * (h - padT - padB);
    const coords = points.map((p) => [x(new Date(p.occurred_at).getTime()), y(Number(p.weight_kg)), p]);
    const line = coords.map(([cx, cy]) => `${cx.toFixed(1)},${cy.toFixed(1)}`).join(" ");
    const area = `${padL},${h - padB} ${line} ${coords[coords.length - 1][0].toFixed(1)},${h - padB}`;
    const grid = [max, (max + min) / 2, min].map((v) => `<line x1="${padL}" x2="${w - padR}" y1="${y(v)}" y2="${y(v)}" stroke="var(--border)" stroke-dasharray="3 4"/><text x="${padL - 8}" y="${y(v) + 4}" text-anchor="end" font-size="11" fill="var(--text-muted)">${fmt(v, 1)}</text>`).join("");
    const trend = trendKg == null ? "" : `<line x1="${padL}" x2="${w - padR}" y1="${y(trendKg)}" y2="${y(trendKg)}" stroke="var(--accent)" stroke-width="1.5" stroke-dasharray="5 5"/>`;
    const dots = coords.map(([cx, cy, p], i) => `<circle cx="${cx}" cy="${cy}" r="${i === coords.length - 1 ? 5 : 3.5}" fill="${i === coords.length - 1 ? "var(--brand)" : "var(--surface)"}" stroke="var(--brand)" stroke-width="2"><title>${shortDate(p.occurred_at)}: ${fmt(p.weight_kg, 1)} kg</title></circle>`).join("");
    svg.innerHTML = `<defs><linearGradient id="wfill" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="var(--brand)" stop-opacity=".18"/><stop offset="1" stop-color="var(--brand)" stop-opacity="0"/></linearGradient></defs>${grid}<polygon points="${area}" fill="url(#wfill)"/>${trend}<polyline points="${line}" fill="none" stroke="var(--brand)" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/>${dots}<text x="${padL}" y="${h - 6}" font-size="11" fill="var(--text-muted)">${shortDate(points[0].occurred_at)}</text><text x="${w - padR}" y="${h - 6}" text-anchor="end" font-size="11" fill="var(--text-muted)">${shortDate(points[points.length - 1].occurred_at)}</text>`;
  }

  let resizeFrame = null;
  new ResizeObserver(() => {
    if (resizeFrame) return;
    resizeFrame = requestAnimationFrame(() => { resizeFrame = null; renderChart(); });
  }).observe($("chartContainer"));

  document.querySelectorAll("[data-weight-range]").forEach((button) => button.addEventListener("click", () => {
    rangeDays = button.dataset.weightRange === "all" ? null : Number(button.dataset.weightRange);
    document.querySelectorAll("[data-weight-range]").forEach((item) => {
      const active = item === button;
      item.classList.toggle("active", active);
      item.setAttribute("aria-pressed", String(active));
    });
    renderChange();
    renderChart();
  }));

  function renderWeek(weekly) {
    if (!weekly) return;
    const days = weekly.days || [];
    const chart = $("weeklyChart");
    const maxValue = Math.max(calorieTarget || 0, ...days.map((d) => Number(d.totals?.calories || 0)), 1) * 1.1;
    chart.replaceChildren();
    for (const day of days) {
      const kcal = Number(day.totals?.calories || 0);
      const col = document.createElement("div");
      col.className = "week-col" + (day.has_records ? "" : " is-missing") + (calorieTarget && kcal > calorieTarget ? " is-over" : "") + (day.date === ui.localDate() ? " is-today" : "");
      const label = new Date(day.date + "T12:00:00").toLocaleDateString("tr-TR", { weekday: "short" }).replace(".", "");
      col.setAttribute("aria-label", `${ui.formatDate(day.date)}: ${day.has_records ? fmt(kcal) + " kcal" : "kayıt yok"}`);
      col.innerHTML = `<span class="week-val num">${day.has_records ? fmt(kcal) : ""}</span><div class="week-track"><div class="week-bar" style="height:${day.has_records ? Math.max(4, (kcal / maxValue) * 100) : 0}%"></div></div><span class="week-label">${label}</span>`;
      chart.appendChild(col);
    }
    $("recordedDaysBadge").textContent = `${weekly.recorded_days} / 7 gün`;
  }

  function renderActivity(data) {
    $("todaySteps").textContent = data.total_steps == null ? "—" : fmt(data.total_steps);
    $("todayWorkoutMinutes").textContent = fmt(data.total_workout_minutes || 0);
    $("todayActivityCalories").textContent = data.estimated_activity_calories == null ? "—" : fmt(data.estimated_activity_calories);
    const labels = { walking: "Yürüyüş", running: "Koşu", cycling: "Bisiklet", strength: "Kuvvet", swimming: "Yüzme", yoga: "Yoga", other: "Diğer" };
    $("todayWorkouts").innerHTML = (data.workouts || []).map((row) => `<div class="list-row"><span class="list-row-main"><strong>${labels[row.activity_type] || ui.escapeHtml(row.activity_type)}</strong><span class="label num">${row.duration_minutes} dk${row.estimated_calories == null ? "" : ` · ${fmt(row.estimated_calories)} kcal`}</span></span></div>`).join("");
  }

  function weightRow(w, i, list) {
    const prev = list[i + 1];
    const diff = prev ? Number(w.weight_kg) - Number(prev.weight_kg) : null;
    const diffText = diff == null || Math.abs(diff) < 0.05 ? "" : `<span class="weight-diff ${diff < 0 ? "is-down" : "is-up"} num">${diff > 0 ? "+" : "−"}${fmt(Math.abs(diff), 1)}</span>`;
    return `<div class="list-row">
      <span class="list-row-main"><strong class="num">${fmt(w.weight_kg, 1)} kg</strong><span class="label">${ui.formatDate(ui.localDate(w.occurred_at))}</span></span>
      ${diffText}
      <button type="button" class="btn btn-danger-ghost btn-icon btn-delete-weight" data-id="${w.id}" aria-label="${fmt(w.weight_kg, 1)} kg ölçümünü sil">${ICON("trash")}</button>
    </div>`;
  }

  function renderHistory() {
    const box = $("weightLogsList");
    $("btnAllWeights").hidden = weights.length <= 3;
    if (!weights.length) {
      box.innerHTML = `<div class="empty-state compact"><img src="/static/brand/mascot-thinking.svg" alt="" width="88" height="88"><p>Henüz ölçüm yok. Sağ üstteki "Kilo" ile ilkini ekle.</p></div>`;
      return;
    }
    box.innerHTML = weights.slice(0, 3).map((w, i) => weightRow(w, i, weights)).join("");
    $("allWeightsList").innerHTML = weights.map((w, i) => weightRow(w, i, weights)).join("");
  }

  function renderAdaptive(data) {
    const trend = data.weight;
    trendKg = trend.current_trend_weight_kg == null ? null : Number(trend.current_trend_weight_kg);
    renderChart();
    $("trendWeightVal").textContent = trendKg == null ? "Yeterli ölçüm yok" : `${fmt(trendKg, 1)} kg`;
    $("weightDeltaVal").textContent = trend.weekly_change_kg == null ? "Yeterli ölçüm yok" : `${Number(trend.weekly_change_kg) > 0 ? "+" : ""}${fmt(trend.weekly_change_kg, 2)} kg`;
    const goal = data.goal;
    const maintenance = goal.planned_rate_percent_per_week != null && Number(goal.planned_rate_percent_per_week) === 0;
    const pace = (v) => (v == null ? "Henüz hesaplanamadı" : `${Number(v) > 0 ? "+" : ""}${fmt(v, 2)}% / hafta`);
    const range = (a, b) => (a && b ? `${ui.formatDate(a)} – ${ui.formatDate(b)}` : "Henüz belli değil");
    $("plannedPace").textContent = goal.planned_rate_percent_per_week == null ? "Belirlenmedi" : maintenance ? "Koruma" : `${fmt(goal.planned_rate_percent_per_week, 2)}% / hafta`;
    $("actualPace").textContent = pace(goal.actual_rate_percent_per_week);
    $("plannedEta").textContent = maintenance ? "Koruma hedefi" : range(goal.planned_eta_earliest, goal.planned_eta_latest);
    $("trendEta").textContent = range(goal.trend_eta_earliest, goal.trend_eta_latest);
    const exp = data.expenditure;
    $("adaptiveExpenditure").textContent = exp.estimated_expenditure_kcal == null ? "Yeterli veri yok" : `${fmt(exp.estimated_expenditure_kcal)} kcal`;

    const week = data.weekly_review;
    const avg = week.nutrition.average_over_usable_days;
    $("weeklyAvgCalories").textContent = avg ? fmt(avg.calories) : "—";
    $("reviewProtein").textContent = week.nutrition.usable_days === 0 || week.nutrition.protein_hit_days == null ? "—" : `${week.nutrition.protein_hit_days}/${week.nutrition.usable_days}`;
    $("adaptiveWeekly").textContent = week.nutrition.usable_days < 3
      ? "Daha net bir yorum için bu hafta birkaç gün daha kayıt tutman yeterli."
      : avg && calorieTarget
        ? (Number(avg.calories) > calorieTarget * 1.05 ? `Ortalaman hedefin biraz üstünde (${fmt(avg.calories)} kcal). Küçük ayarlarla dengelenir.` : `Ortalaman hedefinle uyumlu (${fmt(avg.calories)} kcal). Güzel gidiyorsun.`)
        : "Kayıtların düzenli görünüyor.";
    $("adaptiveTargetSuggestion").textContent = week.target_suggestion.action === "insufficient_data" ? "" : week.target_suggestion.reason;

    const game = data.gamification;
    $("loggingStreak").textContent = fmt(game.current_logging_streak);
    $("consistencyRate").textContent = `%${fmt(game.logging_consistency_14d_percent)}`;
    const labels = { first_complete_day: "İlk tam gün", three_day_logging_streak: "3 günlük seri", seven_day_logging_streak: "7 günlük seri", five_of_seven_usable_days: "Haftalık düzen", protein_consistency: "Protein düzeni", regular_weigh_ins: "Düzenli tartı", activity_consistency: "Hareket düzeni" };
    $("achievementList").innerHTML = game.achievements.map((key) => `<span class="badge badge-brand">${ICON("star")}${labels[key] || "Tutarlılık"}</span>`).join("");
  }

  function setupDialogs() {
    const weightDialog = $("modalProgressWeight");
    $("btnOpenAddWeight").addEventListener("click", () => {
      $("formProgressWeight").reset();
      const now = new Date();
      const localIso = new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
      const input = $("inputProgressWeightTime");
      input.value = localIso;
      input.dataset.defaultLocalValue = localIso;
      input.dataset.defaultOccurredAt = now.toISOString();
      if (weights[0]) $("inputProgressWeightKg").placeholder = fmt(weights[0].weight_kg, 1);
      weightDialog.showModal();
    });
    $("btnCloseProgressWeight").addEventListener("click", () => weightDialog.close());
    $("formProgressWeight").addEventListener("submit", async (event) => {
      event.preventDefault();
      const input = $("inputProgressWeightTime");
      const occurredAt = input.value === input.dataset.defaultLocalValue ? input.dataset.defaultOccurredAt : new Date(input.value).toISOString();
      try {
        await api.createWeight({ occurred_at: occurredAt, weight_kg: parseFloat($("inputProgressWeightKg").value) });
        weightDialog.close();
        ui.showToast("Kilo kaydedildi.", "success");
        load();
      } catch (error) {
        ui.showToast(error.message || "Kilo kaydedilemedi.", "error");
      }
    });

    const allDialog = $("modalAllWeights");
    $("btnAllWeights").addEventListener("click", () => allDialog.showModal());
    document.querySelectorAll("[data-close-all-weights]").forEach((b) => b.addEventListener("click", () => allDialog.close()));

    document.addEventListener("click", async (event) => {
      const button = event.target.closest(".btn-delete-weight");
      if (!button) return;
      const confirmed = await ui.confirmDialog("Ölçümü sil", "Bu kilo ölçümü silinsin mi? Bu işlem geri alınamaz.");
      if (!confirmed) return;
      try {
        await api.deleteWeight(button.dataset.id);
        ui.showToast("Ölçüm silindi.", "success");
        load();
      } catch (error) {
        ui.showToast(error.message || "Silinemedi.", "error");
      }
    });

    const stepsDialog = $("modalSteps");
    $("btnAddSteps").addEventListener("click", () => stepsDialog.showModal());
    document.querySelectorAll("[data-close-steps]").forEach((b) => b.addEventListener("click", () => stepsDialog.close()));
    $("formSteps").addEventListener("submit", async (event) => {
      event.preventDefault();
      try {
        await api.putDailySteps({ day: ui.localDate(), step_count: Number($("inputSteps").value), source: "manual" });
        stepsDialog.close();
        ui.showToast("Adımlar kaydedildi.", "success");
        load();
      } catch (error) { ui.showToast(error.message, "error"); }
    });

    const workoutDialog = $("modalWorkout");
    $("btnAddWorkout").addEventListener("click", () => workoutDialog.showModal());
    document.querySelectorAll("[data-close-workout]").forEach((b) => b.addEventListener("click", () => workoutDialog.close()));
    $("formWorkout").addEventListener("submit", async (event) => {
      event.preventDefault();
      try {
        await api.createWorkout({ occurred_at: new Date().toISOString(), activity_type: $("workoutType").value, duration_minutes: Number($("workoutDuration").value), intensity: $("workoutIntensity").value, source: "manual", notes: null });
        workoutDialog.close();
        ui.showToast("Egzersiz kaydedildi.", "success");
        load();
      } catch (error) { ui.showToast(error.message, "error"); }
    });

    $("weeklyCoachLink").addEventListener("click", (event) => sessionStorage.setItem("nutricoach_coach_draft", event.currentTarget.dataset.coachDraft));
  }
});
