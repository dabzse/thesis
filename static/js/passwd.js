// Jelszó megjelenítése / elrejtése
(function () {
    try {
        const modalInput = document.getElementById('modal_password');
        const toggle_btn = document.getElementById('modal_password_toggle');
        if (toggle_btn && modalInput) {
            toggle_btn.addEventListener('click', function (e) {
                e.preventDefault();
                const icon = toggle_btn.querySelector('i');
                if (modalInput.type === 'password') {
                    modalInput.type = 'text';
                    if (icon) { icon.classList.replace('bi-eye', 'bi-eye-slash'); }
                    toggle_btn.setAttribute('aria-label', 'Jelszó elrejtése');
                } else {
                    modalInput.type = 'password';
                    if (icon) { icon.classList.replace('bi-eye-slash', 'bi-eye'); }
                    toggle_btn.setAttribute('aria-label', 'Jelszó megjelenítése');
                }
                modalInput.focus();
            });
        }
    } catch (e) {
        console.error('password toggle init error', e);
    }
})();

// Brute-force védelem : AJAX bejelentkezés + kliens oldali zárolás
(function () {
    const STORAGE_KEY   = 'edu_login_lockout_until'; // Unix timestamp (ms)
    const form          = document.getElementById('modal_login_form');
    const errorDiv      = document.getElementById('login_error');
    const submitBtn     = document.getElementById('modal_login_submit');
    const countdownEl   = document.getElementById('login_countdown');

    if (!form) return;

    let countdownTimer = null;

    // Segédfüggvények

    function showError(msg) {
        if (errorDiv) { errorDiv.textContent = msg; }
    }

    function clearError() {
        if (errorDiv) { errorDiv.textContent = ''; }
    }

    function setFormLocked(locked) {
        if (submitBtn) { submitBtn.disabled = locked; }
        const inputs = form.querySelectorAll('input');
        inputs.forEach(function (inp) { inp.disabled = locked; });
    }

    function startCountdown(retryAfterSeconds) {
        const unlockAt = Date.now() + retryAfterSeconds * 1000;
        localStorage.setItem(STORAGE_KEY, unlockAt.toString());
        runCountdown(unlockAt);
    }

    function runCountdown(unlockAt) {
        setFormLocked(true);
        if (countdownTimer) { clearInterval(countdownTimer); }

        countdownTimer = setInterval(function () {
            const remaining = Math.ceil((unlockAt - Date.now()) / 1000);
            if (remaining <= 0) {
                clearInterval(countdownTimer);
                countdownTimer = null;
                localStorage.removeItem(STORAGE_KEY);
                setFormLocked(false);
                clearError();
                if (countdownEl) { countdownEl.textContent = ''; }
                return;
            }
            const m = Math.floor(remaining / 60);
            const s = remaining % 60;
            const timeStr = m > 0 ? m + ':' + String(s).padStart(2, '0') + ' perc' : s + ' mp';
            showError('Túl sok sikertelen kísérlet – újra próbálhatja: ' + timeStr + ' múlva.');
            if (countdownEl) { countdownEl.textContent = timeStr; }
        }, 1000);
    }

    // Oldalbetöltéskor: visszaállítja az aktív zárolást
    (function restoreLockout() {
        const stored = localStorage.getItem(STORAGE_KEY);
        if (!stored) return;
        const unlockAt = Number.parseInt(stored, 10);
        if (Number.isNaN(unlockAt) || Date.now() >= unlockAt) {
            localStorage.removeItem(STORAGE_KEY);
            return;
        }
        runCountdown(unlockAt);
    })();

    // Form AJAX submit
    form.addEventListener('submit', function (e) {
        e.preventDefault();

        // Kliens oldali zárolás ellenőrzése
        const stored = localStorage.getItem(STORAGE_KEY);
        if (stored) {
            const unlockAt = Number.parseInt(stored, 10);
            if (!Number.isNaN(unlockAt) && Date.now() < unlockAt) {
                return; // tilt – a visszaszámláló már fut
            }
            localStorage.removeItem(STORAGE_KEY);
        }

        const body = new FormData(form);

        setFormLocked(true);
        clearError();

        fetch(form.action, {
            method:  'POST',
            headers: { 'X-Requested-With': 'XMLHttpRequest' },
            body:    body,
            credentials: 'same-origin',
        })
        .then(function (resp) {
            return resp.json().then(function (data) {
                return { status: resp.status, data: data };
            });
        })
        .then(function (result) {
            const data = result.data;
            if (data.success) {
                // Defensive: check for backdrop and hide modal if bootstrap exists
                const modalEl = document.getElementById('LoginModal');
                if (modalEl && typeof bootstrap !== 'undefined') {
                    const bsModal = bootstrap.Modal.getInstance(modalEl);
                    if (bsModal) { bsModal.hide(); }
                }
                globalThis.location.href = data.redirect;
                return;
            }
            showError(data.error || 'Hiba történt.');
            if (data.locked && data.retry_after) {
                startCountdown(data.retry_after);
            } else {
                setFormLocked(false);
            }
        })
        .catch(function (error) {
            console.error('Login error:', error);
            showError('Hálózati hiba - kérjük próbálja újra.');
            setFormLocked(false);
        });
    });
})();
