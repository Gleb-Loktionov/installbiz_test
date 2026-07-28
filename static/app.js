const DIGITS = Array.from({ length: 10 }, (_, index) => String(index));
const selectionStorageKey = "installbiz-file-selection";

function formatNovosibirsk(value) {
    if (!value) return "—";
    return new Intl.DateTimeFormat("ru-RU", {
        timeZone: "Asia/Novosibirsk",
        dateStyle: "medium",
        timeStyle: "medium",
    }).format(new Date(value));
}

function errorMessage(error) {
    if (error instanceof Error) return error.message;
    return String(error);
}

async function requestJson(url, options = {}) {
    const response = await fetch(url, {
        headers: { "Content-Type": "application/json", ...(options.headers || {}) },
        ...options,
    });
    const body = response.status === 204 ? null : await response.json();
    if (!response.ok) {
        const detail = body?.detail;
        throw new Error(typeof detail === "string" ? detail : "Ошибка запроса");
    }
    return body;
}

function initDownloadPage() {
    const startButton = document.querySelector("#start-download");
    if (!startButton) return;

    const cancelButton = document.querySelector("#cancel-download");
    const badge = document.querySelector("#job-status");
    const progressText = document.querySelector("#job-progress");
    const progressBar = document.querySelector("#job-progress-bar");
    const startedAt = document.querySelector("#job-started-at");
    const retryAt = document.querySelector("#job-retry-at");
    const errorBlock = document.querySelector("#job-error");
    const activeStatuses = new Set(["pending", "running", "waiting"]);
    let pollTimer = null;
    let currentJob = null;

    const labels = {
        pending: "Запускается",
        running: "Скачивание",
        waiting: "Пауза API",
        completed: "Завершено",
        failed: "Ошибка",
        cancelled: "Отменено",
    };

    function render(job) {
        currentJob = job;
        if (!job) {
            badge.textContent = "Не запускалось";
            progressText.textContent = "0 из 0";
            progressBar.style.width = "0%";
            startedAt.textContent = "—";
            retryAt.textContent = "—";
            errorBlock.hidden = true;
            startButton.disabled = false;
            cancelButton.hidden = true;
            return;
        }

        const isActive = activeStatuses.has(job.status);
        badge.textContent = labels[job.status] || job.status;
        badge.className = `badge ${job.status}`;
        progressText.textContent =
            `${job.files_downloaded_count} из ${job.names_received_count}`;
        const percent = job.names_received_count
            ? Math.min(
                100,
                (job.files_downloaded_count / job.names_received_count) * 100,
            )
            : 0;
        progressBar.style.width = `${percent}%`;
        startedAt.textContent = formatNovosibirsk(job.started_at);
        retryAt.textContent = formatNovosibirsk(job.next_retry_at);
        const visibleMessage =
            job.status === "failed" || job.status === "waiting"
                ? job.last_error
                : null;
        errorBlock.className =
            job.status === "waiting" ? "alert warning" : "alert";
        errorBlock.textContent = visibleMessage || "";
        errorBlock.hidden = !visibleMessage;
        startButton.disabled = false;
        startButton.textContent = isActive
            ? "Продолжить скачивание"
            : job.status === "completed"
              ? "Проверить новые данные"
              : "Скачать данные";
        cancelButton.hidden = !isActive;
        cancelButton.disabled = !isActive;
    }

    function schedulePoll() {
        window.clearTimeout(pollTimer);
        pollTimer = window.setTimeout(poll, 1000);
    }

    async function poll() {
        try {
            const job = await requestJson("/api/downloads/current");
            render(job);
            if (job && activeStatuses.has(job.status)) schedulePoll();
        } catch (error) {
            errorBlock.className = "alert";
            errorBlock.textContent = errorMessage(error);
            errorBlock.hidden = false;
        }
    }

    startButton.addEventListener("click", async () => {
        startButton.disabled = true;
        errorBlock.hidden = true;
        try {
            const job = await requestJson("/api/downloads", { method: "POST" });
            render(job);
            if (activeStatuses.has(job.status)) schedulePoll();
        } catch (error) {
            errorBlock.className = "alert";
            errorBlock.textContent = errorMessage(error);
            errorBlock.hidden = false;
            startButton.disabled = false;
        }
    });

    cancelButton.addEventListener("click", async () => {
        if (!currentJob || !activeStatuses.has(currentJob.status)) return;

        window.clearTimeout(pollTimer);
        cancelButton.disabled = true;
        errorBlock.hidden = true;
        try {
            const job = await requestJson(
                `/api/downloads/${currentJob.id}/cancel`,
                { method: "POST" },
            );
            render(job);
        } catch (error) {
            errorBlock.className = "alert";
            errorBlock.textContent = errorMessage(error);
            errorBlock.hidden = false;
            cancelButton.disabled = false;
            schedulePoll();
        }
    });

    poll();
}

function readSelection() {
    try {
        const stored = JSON.parse(sessionStorage.getItem(selectionStorageKey));
        return {
            selectAll: Boolean(stored?.selectAll),
            selected: new Set(stored?.selected || []),
            excluded: new Set(stored?.excluded || []),
        };
    } catch {
        return { selectAll: false, selected: new Set(), excluded: new Set() };
    }
}

function writeSelection(state) {
    sessionStorage.setItem(
        selectionStorageKey,
        JSON.stringify({
            selectAll: state.selectAll,
            selected: [...state.selected],
            excluded: [...state.excluded],
        }),
    );
}

function initFilesPage() {
    const calculateButton = document.querySelector("#calculate");
    if (!calculateButton) return;

    const checkboxes = [...document.querySelectorAll(".file-checkbox")];
    const selectPageButton = document.querySelector("#select-page");
    const selectAllButton = document.querySelector("#select-all");
    const clearButton = document.querySelector("#clear-selection");
    const selectionInfo = document.querySelector("#selection-info");
    const results = document.querySelector("#results");
    const resultError = document.querySelector("#calculation-error");
    const totalGrid = document.querySelector("#total-statistics");
    const perFileBody = document.querySelector("#per-file-statistics");
    const state = readSelection();

    function checkboxValue(checkbox) {
        return checkbox.dataset.fileId;
    }

    function syncCheckboxes() {
        for (const checkbox of checkboxes) {
            const id = checkboxValue(checkbox);
            checkbox.checked = state.selectAll
                ? !state.excluded.has(id)
                : state.selected.has(id);
        }
        const count = state.selectAll
            ? `Выбраны все файлы${state.excluded.size ? `, исключено: ${state.excluded.size}` : ""}`
            : `Выбрано: ${state.selected.size}`;
        selectionInfo.textContent = count;
        calculateButton.disabled = !state.selectAll && state.selected.size === 0;
        writeSelection(state);
    }

    for (const checkbox of checkboxes) {
        checkbox.addEventListener("change", () => {
            const id = checkboxValue(checkbox);
            if (state.selectAll) {
                checkbox.checked ? state.excluded.delete(id) : state.excluded.add(id);
            } else {
                checkbox.checked ? state.selected.add(id) : state.selected.delete(id);
            }
            syncCheckboxes();
        });
    }

    selectPageButton.addEventListener("click", () => {
        for (const checkbox of checkboxes) {
            const id = checkboxValue(checkbox);
            if (state.selectAll) state.excluded.delete(id);
            else state.selected.add(id);
        }
        syncCheckboxes();
    });

    selectAllButton.addEventListener("click", () => {
        state.selectAll = true;
        state.selected.clear();
        state.excluded.clear();
        syncCheckboxes();
    });

    clearButton.addEventListener("click", () => {
        state.selectAll = false;
        state.selected.clear();
        state.excluded.clear();
        syncCheckboxes();
    });

    calculateButton.addEventListener("click", async () => {
        calculateButton.disabled = true;
        resultError.hidden = true;
        try {
            const response = await requestJson("/api/calculations", {
                method: "POST",
                body: JSON.stringify({
                    select_all: state.selectAll,
                    file_ids: state.selectAll ? [] : [...state.selected],
                    excluded_file_ids: state.selectAll ? [...state.excluded] : [],
                }),
            });
            renderStatistics(response);
        } catch (error) {
            results.hidden = false;
            resultError.textContent = errorMessage(error);
            resultError.hidden = false;
        } finally {
            calculateButton.disabled = !state.selectAll && state.selected.size === 0;
        }
    });

    function renderStatistics(data) {
        totalGrid.replaceChildren(
            ...DIGITS.map((digit) => {
                const item = document.createElement("div");
                item.className = "digit-stat";
                const label = document.createElement("span");
                label.textContent = `Цифра ${digit}`;
                const value = document.createElement("strong");
                value.textContent = data.total[digit];
                item.append(label, value);
                return item;
            }),
        );

        perFileBody.replaceChildren(
            ...data.files.map((file) => {
                const row = document.createElement("tr");
                const name = document.createElement("td");
                name.className = "file-name";
                name.textContent = file.name;
                row.append(name);
                for (const digit of DIGITS) {
                    const cell = document.createElement("td");
                    cell.textContent = file.counts[digit];
                    row.append(cell);
                }
                return row;
            }),
        );
        results.hidden = false;
        results.scrollIntoView({ behavior: "smooth", block: "start" });
    }

    syncCheckboxes();
}

document.addEventListener("DOMContentLoaded", () => {
    initDownloadPage();
    initFilesPage();
});
