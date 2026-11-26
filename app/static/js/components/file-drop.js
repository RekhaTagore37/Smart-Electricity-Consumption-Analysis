// Drag-and-drop + client-side validation for a file input inside [data-dropzone].
const MAX_MB = 16;

export function setupDropzone(form, { extensions = [".csv", ".xlsx"], maxMb = MAX_MB } = {}) {
  const zone = form.querySelector("[data-dropzone]");
  const input = zone.querySelector('input[type="file"]');
  const label = zone.querySelector("[data-file-name]");
  const defaultLabel = label.textContent;

  const show = () => {
    const f = input.files[0];
    label.textContent = f ? `${f.name} · ${(f.size / 1024).toFixed(0)} KB` : defaultLabel;
    zone.classList.toggle("border-primary", !!f);
  };
  input.addEventListener("change", show);
  ["dragenter", "dragover"].forEach((ev) => zone.addEventListener(ev, (e) => { e.preventDefault(); zone.classList.add("border-primary", "bg-primary-soft/40"); }));
  ["dragleave", "drop"].forEach((ev) => zone.addEventListener(ev, (e) => { e.preventDefault(); zone.classList.remove("bg-primary-soft/40"); }));
  zone.addEventListener("drop", (e) => {
    if (e.dataTransfer.files.length) { input.files = e.dataTransfer.files; show(); }
  });

  return {
    input,
    reset() { input.value = ""; show(); },
    /** Returns an error message or null. */
    validate() {
      const f = input.files[0];
      if (!f) return "Choose a file to upload.";
      const ext = f.name.slice(f.name.lastIndexOf(".")).toLowerCase();
      if (!extensions.includes(ext)) return `Only ${extensions.join(" and ")} files are supported.`;
      if (f.size > maxMb * 1024 * 1024) return `File is larger than ${maxMb} MB.`;
      if (f.size === 0) return "The file is empty.";
      return null;
    },
  };
}
