// Client-side validation (HTML constraint API + custom rules), server error mapping,
// and a submit helper that drives loading / success / error states.
import { ApiError } from "./api.js";
import { setLoading, toast } from "./ui.js";

const MESSAGES = {
  valueMissing: (el) => `${labelOf(el)} is required.`,
  typeMismatch: (el) => (el.type === "email" ? "Enter a valid email address." : `Enter a valid ${labelOf(el).toLowerCase()}.`),
  tooShort: (el) => `${labelOf(el)} must be at least ${el.minLength} characters.`,
  tooLong: (el) => `${labelOf(el)} must be at most ${el.maxLength} characters.`,
  rangeUnderflow: (el) => `${labelOf(el)} must be at least ${el.min}.`,
  rangeOverflow: (el) => `${labelOf(el)} must be at most ${el.max}.`,
  stepMismatch: (el) => `${labelOf(el)} must be a whole number.`,
  badInput: (el) => `${labelOf(el)} must be a number.`,
  patternMismatch: (el) => el.dataset.patternMessage || `${labelOf(el)} has an invalid format.`,
};

function labelOf(el) {
  const label = el.id && document.querySelector(`label[for="${el.id}"]`);
  return (label?.textContent || el.name || "This field").replace("*", "").trim();
}

function fieldWrap(el) {
  return el.closest(".field");
}

export function setFieldError(form, name, message) {
  const el = form.elements[name];
  const control = el instanceof RadioNodeList ? el[0] : el;
  const wrap = control && fieldWrap(control);
  if (!wrap) return false;
  const err = wrap.querySelector(".field-error");
  if (message) {
    wrap.dataset.state = "error";
    control.setAttribute("aria-invalid", "true");
    if (err) { err.textContent = message; err.hidden = false; }
  } else {
    delete wrap.dataset.state;
    control.removeAttribute("aria-invalid");
    if (err) { err.textContent = ""; err.hidden = true; }
  }
  return true;
}

function validateControl(el) {
  if (!el.name || el.disabled || el.type === "hidden") return null;
  if (el.dataset.match) {
    const other = el.form.elements[el.dataset.match];
    el.setCustomValidity(other && other.value !== el.value ? "Passwords do not match." : "");
  }
  if (el.dataset.passwordStrength !== undefined && el.value) {
    el.setCustomValidity(/[A-Za-z]/.test(el.value) && /\d/.test(el.value) ? "" : "Password must contain letters and numbers.");
  }
  if (el.validity.valid) return null;
  if (el.validity.customError) return el.validationMessage;
  const key = Object.keys(MESSAGES).find((k) => el.validity[k]);
  return key ? MESSAGES[key](el) : el.validationMessage;
}

export function validateForm(form) {
  let firstInvalid = null;
  for (const el of form.elements) {
    const msg = validateControl(el);
    if (el.name) setFieldError(form, el.name, msg);
    if (msg && !firstInvalid) firstInvalid = el;
  }
  firstInvalid?.focus();
  return !firstInvalid;
}

export function clearErrors(form) {
  for (const el of form.elements) if (el.name) setFieldError(form, el.name, null);
  form.querySelector("[data-form-error]")?.setAttribute("hidden", "");
}

export function serialize(form) {
  const data = {};
  for (const el of form.elements) {
    if (!el.name || el.disabled || el.name === "csrf_token") continue;
    if (el.type === "checkbox") data[el.name] = el.checked;
    else if (el.type === "radio") { if (el.checked) data[el.name] = el.value; }
    else data[el.name] = el.value.trim();
  }
  return data;
}

export function fill(form, values) {
  for (const [k, v] of Object.entries(values)) {
    const el = form.elements[k];
    if (!el) continue;
    if (el.type === "checkbox") el.checked = !!v;
    else el.value = v ?? "";
  }
}

/** Live validation: validate a field after the user leaves it, re-validate while they fix it. */
export function enhanceForm(form) {
  form.noValidate = true;
  form.addEventListener("focusout", (e) => {
    if (e.target.name && e.target.value !== "") setFieldError(form, e.target.name, validateControl(e.target));
  });
  form.addEventListener("input", (e) => {
    const wrap = e.target.name && fieldWrap(e.target);
    if (wrap?.dataset.state === "error") setFieldError(form, e.target.name, validateControl(e.target));
  });
}

/**
 * Wire a form to an async action. `action(data, form)` returns the API response.
 * Handles validation, loading state, field-level server errors and toasts.
 */
export function bindForm(form, action, { onSuccess, successMessage } = {}) {
  enhanceForm(form);
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    clearErrors(form);
    if (!validateForm(form)) return;
    const button = form.querySelector('[type="submit"]');
    setLoading(button, true);
    try {
      const res = await action(serialize(form), form);
      const msg = successMessage ?? res?.message;
      if (msg) toast(msg, "success");
      await onSuccess?.(res, form);
    } catch (err) {
      showFormError(form, err);
    } finally {
      setLoading(button, false);
    }
  });
}

export function showFormError(form, err) {
  const message = err instanceof ApiError || err instanceof Error ? err.message : String(err);
  if (err?.field && setFieldError(form, err.field, message)) {
    form.elements[err.field]?.focus?.();
    return;
  }
  const box = form.querySelector("[data-form-error]");
  if (box) {
    box.querySelector("[data-form-error-text]").textContent = message;
    box.hidden = false;
  } else {
    toast(message, "error");
  }
}
