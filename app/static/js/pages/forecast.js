import { reveal } from "../animations.js";
import { api } from "../api.js";
import { forecastCard } from "../components/forecast-card.js";
import { prefersReducedMotion } from "../motion.js";
import { setLoading, toast } from "../ui.js";

export async function init() {
  const result = document.querySelector("[data-result]");
  const empty = document.querySelector("[data-result-empty]");
  const loading = document.querySelector("[data-result-loading]");
  const button = document.querySelector("[data-run-forecast]");
  const { warning_ratio: warningRatio } = await api.get("/api/meta").catch(() => ({ warning_ratio: 0.9 }));

  const show = (prediction, animate) => {
    result.innerHTML = forecastCard(prediction, warningRatio);
    result.hidden = false;
    empty.hidden = true;
    if (animate) {
      reveal(result.firstElementChild);
      if (!prefersReducedMotion()) gsap.from(result.querySelector("[data-fc-bar]"), { scaleX: 0, duration: 1.2, ease: "expo.out", delay: 0.2 });
    }
  };

  // Show the most recent forecast on load.
  try {
    const res = await api.get("/api/predictions", { per_page: 1 });
    if (res.items.length) show(res.items[0], false);
  } catch { /* the empty state remains */ }

  button?.addEventListener("click", async () => {
    setLoading(button, true);
    loading.hidden = false;
    result.hidden = true;
    empty.hidden = true;
    try {
      const res = await api.post("/api/forecast");
      show(res.item, true);
      const level = res.item.alert_level;
      toast(level === "safe" ? "Forecast generated — you're within your limit." : "Forecast generated — check the alert.", level === "safe" ? "success" : "warning");
    } catch (err) {
      toast(err.message, "error", 7000);
      if (result.innerHTML) result.hidden = false; else empty.hidden = false;
    } finally {
      loading.hidden = true;
      setLoading(button, false);
    }
  });
}
