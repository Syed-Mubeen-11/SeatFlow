/* ==========================================================================
   SeatFlow — Responsive Sidebar & Mobile Navigation
   ========================================================================== */

(function () {
    document.addEventListener('DOMContentLoaded', function () {
        const sidebar = document.getElementById('sfSidebar');
        const backdrop = document.getElementById('sfSidebarBackdrop');
        const openBtn = document.getElementById('sfMobileMenuBtn');
        const closeBtn = document.getElementById('sfCloseSidebarBtn');

        if (!sidebar) {
            return;
        }

        function openSidebar() {
            sidebar.classList.add('is-open');
            if (backdrop) backdrop.classList.add('is-open');
            if (openBtn) openBtn.setAttribute('aria-expanded', 'true');
            document.body.style.overflow = 'hidden';
        }

        function closeSidebar() {
            sidebar.classList.remove('is-open');
            if (backdrop) backdrop.classList.remove('is-open');
            if (openBtn) openBtn.setAttribute('aria-expanded', 'false');
            document.body.style.overflow = '';
        }

        if (openBtn) {
            openBtn.addEventListener('click', openSidebar);
        }
        if (closeBtn) {
            closeBtn.addEventListener('click', closeSidebar);
        }
        if (backdrop) {
            backdrop.addEventListener('click', closeSidebar);
        }

        document.addEventListener('keydown', function (event) {
            if (event.key === 'Escape' && sidebar.classList.contains('is-open')) {
                closeSidebar();
            }
        });
    });
})();
