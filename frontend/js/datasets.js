(() => {
  const button = document.getElementById("import-csv-button");
  const fileInput = document.getElementById("csv-file-input");
  const status = document.getElementById("upload-status");
  if (!button || !fileInput || !status) return;

  button.addEventListener("click", () => fileInput.click());
  fileInput.addEventListener("change", async () => {
    const file = fileInput.files[0];
    if (!file) return;
    if (!file.name.toLowerCase().endsWith(".csv")) {
      status.textContent = "Choose a CSV file.";
      fileInput.value = "";
      return;
    }

    const form = new FormData();
    form.append("file", file);
    button.disabled = true;
    status.textContent = `Uploading ${file.name}...`;
    try {
      const response = await fetch("/api/datasets", { method: "POST", body: form });
      const result = await response.json().catch(() => ({}));
      if (!response.ok) {
        throw new Error(result?.error?.message || `Upload failed (${response.status})`);
      }
      status.textContent = `Uploaded ${result?.data?.name || file.name}.`;
    } catch (error) {
      status.textContent = error.message || "Upload failed.";
    } finally {
      button.disabled = false;
      fileInput.value = "";
    }
  });
})();
