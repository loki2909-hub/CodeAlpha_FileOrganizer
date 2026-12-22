/* Smart File Organizer Pro — Client Interactions */
(function () {
  "use strict";

  function initIcons() {
    if (window.lucide && typeof window.lucide.createIcons === "function") {
      window.lucide.createIcons();
    }
  }

  function showToast(message, category) {
    let stack = document.getElementById("toastStack");
    if (!stack) {
      stack = document.createElement("div");
      stack.id = "toastStack";
      stack.className = "toast-stack";
      document.body.appendChild(stack);
    }
    const toast = document.createElement("div");
    const colorMap = {
      success: "#34d399",
      danger: "#fb7185",
      warning: "#fbbf24",
      info: "#38bdf8",
    };
    const accent = colorMap[category] || "#a5b4fc";
    toast.className = "app-toast";
    toast.style.borderLeft = `3px solid ${accent}`;
    toast.innerHTML =
      `<div style="flex:1;font-size:0.88rem;line-height:1.45;"></div>` +
      `<button type="button" class="btn-close btn-close-white btn-sm" aria-label="Close"></button>`;
    toast.querySelector("div").textContent = message;
    toast.querySelector("button").addEventListener("click", () => toast.remove());
    stack.appendChild(toast);
    setTimeout(() => toast.remove(), 5500);
  }
  window.showAppToast = showToast;

  function initToasts() {
    document.querySelectorAll(".app-toast").forEach((el) => {
      const btn = el.querySelector(".btn-close");
      if (btn) btn.addEventListener("click", () => el.remove());
      setTimeout(() => {
        el.style.opacity = "0";
        el.style.transition = "opacity 0.25s ease";
        setTimeout(() => el.remove(), 260);
      }, 6000);
    });
  }

  function initSidebar() {
    const toggle = document.getElementById("sidebarToggle");
    const sidebar = document.getElementById("appSidebar");
    const backdrop = document.getElementById("sidebarBackdrop");
    if (!toggle || !sidebar || !backdrop) return;

    const close = () => {
      sidebar.classList.remove("open");
      backdrop.classList.remove("open");
    };
    toggle.addEventListener("click", () => {
      sidebar.classList.toggle("open");
      backdrop.classList.toggle("open");
    });
    backdrop.addEventListener("click", close);
  }

  function initConfirmModals() {
    const modalEl = document.getElementById("confirmModal");
    if (!modalEl || !window.bootstrap) return;
    const modal = new window.bootstrap.Modal(modalEl);
    const bodyEl = document.getElementById("confirmModalMessage");
    const titleEl = document.getElementById("confirmModalTitle");
    const okBtn = document.getElementById("confirmModalSubmit");
    let pendingForm = null;

    document.querySelectorAll("form[data-confirm]").forEach((form) => {
      form.addEventListener("submit", (e) => {
        if (form.dataset.confirmed === "true") return;
        e.preventDefault();
        pendingForm = form;
        titleEl.textContent = form.dataset.confirmTitle || "Confirm Action";
        bodyEl.textContent = form.dataset.confirm || "Are you sure you want to continue?";
        modal.show();
      });
    });

    okBtn.addEventListener("click", () => {
      if (pendingForm) {
        pendingForm.dataset.confirmed = "true";
        modal.hide();
        pendingForm.submit();
      }
    });
  }

  function initLoadingForms() {
    const overlay = document.getElementById("loadingOverlay");
    if (!overlay) return;
    document.querySelectorAll("form[data-loading]").forEach((form) => {
      form.addEventListener("submit", () => {
        const msgEl = document.getElementById("loadingOverlayText");
        if (msgEl && form.dataset.loading) msgEl.textContent = form.dataset.loading;
        overlay.classList.add("active");
      });
    });
  }

  function formatBytes(bytes) {
    if (bytes < 1024) return `${bytes} B`;
    const units = ["KB", "MB", "GB"];
    let val = bytes / 1024;
    for (let i = 0; i < units.length; i++) {
      if (val < 1024 || i === units.length - 1) return `${val.toFixed(2)} ${units[i]}`;
      val /= 1024;
    }
    return `${val.toFixed(2)} GB`;
  }

  function initOrganizerUploader() {
    const dropzone = document.getElementById("uploadDropzone");
    const input = document.getElementById("fileInput");
    const fileListEl = document.getElementById("selectedFilesList");
    const fileItemsEl = document.getElementById("selectedFilesItems");
    const clearBtn = document.getElementById("clearFilesBtn");
    const uploadBtn = document.getElementById("uploadSubmitBtn");
    const progressWrap = document.getElementById("uploadProgressWrap");
    const progressBar = document.getElementById("uploadProgressBar");
    const progressText = document.getElementById("uploadProgressText");
    const countBadge = document.getElementById("selectedCountBadge");
    const csrfMeta = document.querySelector('meta[name="csrf-token"]');

    if (!dropzone || !input || !uploadBtn) return;

    let selectedFiles = [];
    const maxFileBytes = parseInt(dropzone.dataset.maxFileBytes || "20971520", 10);
    const maxFiles = parseInt(dropzone.dataset.maxFiles || "100", 10);
    const uploadUrl = dropzone.dataset.uploadUrl;

    function renderSelection() {
      fileItemsEl.innerHTML = "";
      if (!selectedFiles.length) {
        fileListEl.classList.add("d-none");
        uploadBtn.disabled = true;
        return;
      }
      fileListEl.classList.remove("d-none");
      uploadBtn.disabled = false;
      const totalBytes = selectedFiles.reduce((acc, f) => acc + f.size, 0);
      countBadge.textContent = `${selectedFiles.length} file(s) • ${formatBytes(totalBytes)}`;

      selectedFiles.forEach((file, idx) => {
        const row = document.createElement("div");
        row.className = "d-flex align-items-center justify-content-between py-2 px-3 rounded mb-2";
        row.style.background = "rgba(10,16,30,0.65)";
        row.style.border = "1px solid rgba(148,163,184,0.12)";
        row.innerHTML =
          `<div class="text-truncate me-2">` +
          `<span class="fw-medium small name-slot"></span>` +
          `<span class="text-secondary small ms-2 size-slot"></span>` +
          `</div>` +
          `<button type="button" class="btn btn-sm btn-link text-danger p-0" aria-label="Remove">&times;</button>`;
        row.querySelector(".name-slot").textContent = file.name;
        row.querySelector(".size-slot").textContent = formatBytes(file.size);
        row.querySelector("button").addEventListener("click", () => {
          selectedFiles.splice(idx, 1);
          renderSelection();
        });
        fileItemsEl.appendChild(row);
      });
    }

    function addFiles(list) {
      const incoming = Array.from(list || []);
      let rejected = 0;
      incoming.forEach((file) => {
        if (selectedFiles.length >= maxFiles) {
          rejected += 1;
          return;
        }
        if (file.size > maxFileBytes) {
          showToast(`Skipped ${file.name}: exceeds per-file limit.`, "warning");
          rejected += 1;
          return;
        }
        selectedFiles.push(file);
      });
      if (rejected > 0 && selectedFiles.length >= maxFiles) {
        showToast(`Maximum ${maxFiles} files allowed per job.`, "warning");
      }
      renderSelection();
    }

    dropzone.addEventListener("click", () => input.click());
    input.addEventListener("change", () => addFiles(input.files));

    ["dragenter", "dragover"].forEach((evt) => {
      dropzone.addEventListener(evt, (e) => {
        e.preventDefault();
        dropzone.classList.add("dragover");
      });
    });
    ["dragleave", "drop"].forEach((evt) => {
      dropzone.addEventListener(evt, (e) => {
        e.preventDefault();
        dropzone.classList.remove("dragover");
      });
    });
    dropzone.addEventListener("drop", (e) => addFiles(e.dataTransfer.files));

    clearBtn.addEventListener("click", () => {
      selectedFiles = [];
      input.value = "";
      renderSelection();
    });

    uploadBtn.addEventListener("click", () => {
      if (!selectedFiles.length) return;
      const formData = new FormData();
      selectedFiles.forEach((f) => formData.append("files", f, f.name));

      const xhr = new XMLHttpRequest();
      xhr.open("POST", uploadUrl, true);
      xhr.setRequestHeader("X-Requested-With", "XMLHttpRequest");
      if (csrfMeta) xhr.setRequestHeader("X-CSRFToken", csrfMeta.content);

      progressWrap.classList.remove("d-none");
      uploadBtn.disabled = true;

      xhr.upload.addEventListener("progress", (e) => {
        if (e.lengthComputable) {
          const pct = Math.round((e.loaded / e.total) * 100);
          progressBar.style.width = `${pct}%`;
          progressText.textContent = `Uploading ${pct}% (${formatBytes(e.loaded)} / ${formatBytes(e.total)})`;
        }
      });

      xhr.onload = () => {
        let data = {};
        try {
          data = JSON.parse(xhr.responseText || "{}");
        } catch (_) {
          data = {};
        }
        if (xhr.status >= 200 && xhr.status < 300 && data.ok) {
          progressBar.style.width = "100%";
          progressText.textContent = `Uploaded ${data.files_count} file(s)! Preparing workspace...`;
          window.location.href = data.redirect_url;
        } else {
          showToast(data.error || "Upload failed. Check file types and size limits.", "danger");
          progressWrap.classList.add("d-none");
          uploadBtn.disabled = false;
        }
      };

      xhr.onerror = () => {
        showToast("Network error during upload.", "danger");
        progressWrap.classList.add("d-none");
        uploadBtn.disabled = false;
      };

      xhr.send(formData);
    });
  }

  document.addEventListener("DOMContentLoaded", () => {
    initIcons();
    initToasts();
    initSidebar();
    initConfirmModals();
    initLoadingForms();
    initOrganizerUploader();
  });
})();
