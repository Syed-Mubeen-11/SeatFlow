/* ==========================================================================
   SeatFlow — Interactive UI Helpers (Password Toggles, Quantity, Countdowns,
   Async Availability Refresh, Double-Submit Lock & Confirmation Dialogs)
   ========================================================================== */

(function () {
    document.addEventListener('DOMContentLoaded', function () {
        if (window.lucide && typeof window.lucide.createIcons === 'function') {
            window.lucide.createIcons();
        }

        // Password visibility toggles (accessible)
        document.querySelectorAll('[data-password-toggle]').forEach((btn) => {
            btn.addEventListener('click', function () {
                const targetId = btn.getAttribute('data-password-toggle');
                const input = document.getElementById(targetId);
                if (!input) return;

                const isHidden = input.getAttribute('type') === 'password';
                input.setAttribute('type', isHidden ? 'text' : 'password');
                btn.setAttribute('aria-label', isHidden ? 'Hide password' : 'Show password');
                btn.setAttribute('aria-pressed', String(isHidden));

                const eyeIcon = btn.querySelector('[data-eye-show]');
                const eyeOffIcon = btn.querySelector('[data-eye-hide]');
                if (eyeIcon && eyeOffIcon) {
                    eyeIcon.classList.toggle('d-none', isHidden);
                    eyeOffIcon.classList.toggle('d-none', !isHidden);
                }
            });
        });

        // Seat quantity stepper on Event Details page
        document.querySelectorAll('[data-qty-control]').forEach((wrapper) => {
            const input = wrapper.querySelector('input[type="number"]');
            const decBtn = wrapper.querySelector('[data-qty-dec]');
            const incBtn = wrapper.querySelector('[data-qty-inc]');
            if (!input || !decBtn || !incBtn) return;

            decBtn.addEventListener('click', () => {
                const min = parseInt(input.getAttribute('min') || '1', 10);
                const current = parseInt(input.value || String(min), 10);
                input.value = Math.max(min, isNaN(current) ? min : current - 1);
            });

            incBtn.addEventListener('click', () => {
                const min = parseInt(input.getAttribute('min') || '1', 10);
                const max = parseInt(input.getAttribute('max') || '10', 10);
                const current = parseInt(input.value || String(min), 10);
                input.value = Math.min(max, isNaN(current) ? min : current + 1);
            });
        });

        // Ensure client idempotency key inputs always carry a UUID value
        document.querySelectorAll('[data-idempotency-input]').forEach((input) => {
            if (!input.value && window.crypto && typeof window.crypto.randomUUID === 'function') {
                input.value = window.crypto.randomUUID();
            }
        });

        // Async backend availability refresh helper (Event Details)
        const availabilityCard = document.getElementById('sfAvailabilityCard');
        const refreshBtn = document.querySelector('[data-refresh-availability]');

        async function refreshEventAvailability() {
            if (!availabilityCard) return;
            const url = availabilityCard.getAttribute('data-availability-url');
            if (!url) return;

            if (refreshBtn) {
                refreshBtn.disabled = true;
                refreshBtn.setAttribute('aria-busy', 'true');
                refreshBtn.innerHTML =
                    '<span class="spinner-border spinner-border-sm" role="status" aria-hidden="true"></span><span>Refreshing...</span>';
            }

            try {
                const response = await fetch(url, {
                    headers: { Accept: 'application/json' },
                    credentials: 'same-origin',
                });
                if (!response.ok) return;

                const data = await response.json();
                const map = {
                    total: data.total_capacity,
                    available: data.available_seats,
                    held: data.active_held_seats,
                    confirmed: data.confirmed_seats,
                    occupancy: data.occupancy_percent,
                };
                Object.keys(map).forEach((key) => {
                    const el = availabilityCard.querySelector('[data-metric="' + key + '"]');
                    if (el && map[key] !== undefined) {
                        el.textContent = map[key];
                    }
                });

                const progress = availabilityCard.querySelector('[data-availability-progress]');
                if (progress) {
                    progress.style.width = data.occupancy_percent + '%';
                    progress.classList.remove('is-limited', 'is-sold-out');
                    if (data.availability_state === 'limited') {
                        progress.classList.add('is-limited');
                    } else if (data.availability_state === 'sold_out') {
                        progress.classList.add('is-sold-out');
                    }
                }

                const inlineAvail = document.querySelector('[data-available-inline]');
                if (inlineAvail) {
                    inlineAvail.textContent = data.available_seats;
                }

                const seatInput = document.getElementById('sfSeatQty');
                const holdSubmit = document.querySelector('[data-hold-submit]');
                if (seatInput) {
                    seatInput.max = data.available_seats > 0 ? String(data.available_seats) : '1';
                    if (data.available_seats > 0 && parseInt(seatInput.value, 10) > data.available_seats) {
                        seatInput.value = String(data.available_seats);
                    }
                }
                if (holdSubmit) {
                    holdSubmit.disabled = data.available_seats <= 0;
                    const labelSpan = holdSubmit.querySelector('span');
                    if (labelSpan) {
                        labelSpan.textContent = data.available_seats <= 0 ? 'Sold Out' : 'Hold Seats';
                    }
                }
            } catch (err) {
                // Keep existing server-rendered numbers if transient network error occurs
            } finally {
                if (refreshBtn) {
                    refreshBtn.disabled = false;
                    refreshBtn.removeAttribute('aria-busy');
                    refreshBtn.innerHTML =
                        '<i data-lucide="refresh-cw" style="width: 14px; height: 14px;"></i><span>Refresh</span>';
                    if (window.lucide && typeof window.lucide.createIcons === 'function') {
                        window.lucide.createIcons();
                    }
                }
            }
        }

        if (refreshBtn) {
            refreshBtn.addEventListener('click', refreshEventAvailability);
        }

        // Live countdown for PostgreSQL SeatHold timestamps + automatic backend refresh on expiry
        const countdownElements = document.querySelectorAll('[data-expires-at]');
        if (countdownElements.length > 0) {
            let triggeredExpiryRefresh = false;

            const handleExpiredUi = (el) => {
                el.textContent = 'Expired';
                const holdBox = el.closest('[data-hold-box], .sf-booking-card, .sf-hold-banner');
                if (holdBox) {
                    holdBox.querySelectorAll('[data-hold-action]').forEach((btn) => {
                        btn.disabled = true;
                    });
                }
                if (!triggeredExpiryRefresh) {
                    triggeredExpiryRefresh = true;
                    refreshEventAvailability();
                }
            };

            const updateCountdowns = () => {
                const nowMs = Date.now();
                countdownElements.forEach((el) => {
                    const expiresIso = el.getAttribute('data-expires-at');
                    if (!expiresIso) return;
                    const diffMs = Date.parse(expiresIso) - nowMs;
                    if (isNaN(diffMs) || diffMs <= 0) {
                        handleExpiredUi(el);
                        return;
                    }
                    const totalSec = Math.floor(diffMs / 1000);
                    const mins = Math.floor(totalSec / 60);
                    const secs = totalSec % 60;
                    el.textContent =
                        String(mins).padStart(2, '0') + ':' + String(secs).padStart(2, '0');
                });
            };
            updateCountdowns();
            setInterval(updateCountdowns, 1000);
        }

        // Loading state + double-submit prevention on POST forms
        function lockFormSubmitting(form) {
            if (form.dataset.submitting === 'true') {
                return false;
            }
            form.dataset.submitting = 'true';
            const loadingText = form.getAttribute('data-loading-text') || 'Processing...';
            const submitBtn = form.querySelector('button[type="submit"]');
            if (submitBtn) {
                submitBtn.disabled = true;
                submitBtn.setAttribute('aria-busy', 'true');
                submitBtn.innerHTML =
                    '<span class="spinner-border spinner-border-sm" role="status" aria-hidden="true"></span><span>' +
                    loadingText +
                    '</span>';
            }
            return true;
        }

        const confirmModalEl = document.getElementById('sfConfirmModal');
        const confirmMsgEl = document.getElementById('sfConfirmModalMessage');
        const confirmProceedBtn = document.getElementById('sfConfirmModalProceed');
        let pendingConfirmForm = null;
        let bsConfirmModal = null;

        if (confirmModalEl && window.bootstrap && typeof window.bootstrap.Modal === 'function') {
            bsConfirmModal = new window.bootstrap.Modal(confirmModalEl);
            if (confirmProceedBtn) {
                confirmProceedBtn.addEventListener('click', function () {
                    if (!pendingConfirmForm) return;
                    const targetForm = pendingConfirmForm;
                    pendingConfirmForm = null;
                    bsConfirmModal.hide();
                    targetForm.dataset.confirmed = 'true';
                    lockFormSubmitting(targetForm);
                    targetForm.submit();
                });
            }
        }

        document.querySelectorAll('form[data-loading-form], form[data-confirm-message]').forEach((form) => {
            form.addEventListener('submit', function (event) {
                const confirmMsg = form.getAttribute('data-confirm-message');
                if (confirmMsg && form.dataset.confirmed !== 'true') {
                    if (bsConfirmModal && confirmMsgEl) {
                        event.preventDefault();
                        pendingConfirmForm = form;
                        confirmMsgEl.textContent = confirmMsg;
                        bsConfirmModal.show();
                        return;
                    }
                    if (!window.confirm(confirmMsg)) {
                        event.preventDefault();
                        return;
                    }
                    form.dataset.confirmed = 'true';
                }

                if (!lockFormSubmitting(form)) {
                    event.preventDefault();
                }
            });
        });

        // Auto-dismiss non-error toast notifications after 6 seconds
        document.querySelectorAll('[data-auto-toast]').forEach((toast) => {
            setTimeout(() => {
                toast.classList.add('opacity-0');
                setTimeout(() => toast.remove(), 300);
            }, 6000);
        });

        // Dynamic Organisation Name visibility on Register page
        const roleSelect = document.getElementById('id_role');
        const orgGroup = document.getElementById('sfOrgNameGroup');
        if (roleSelect && orgGroup) {
            const syncOrgVisibility = () => {
                orgGroup.classList.toggle('d-none', roleSelect.value !== 'ORGANISER');
            };
            syncOrgVisibility();
            roleSelect.addEventListener('change', syncOrgVisibility);
        }
    });
})();
