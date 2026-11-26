// Shared motion constants (Framer-Motion-like springs expressed as GSAP eases).
export const prefersReducedMotion = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;

export const ease = {
  out: "expo.out",
  spring: "back.out(1.5)",
  soft: "power3.out",
};

export const dur = { fast: 0.25, base: 0.6, slow: 0.9 };
