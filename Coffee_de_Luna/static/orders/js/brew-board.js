/* Queue updates are observed; only explicit staff form posts change orders. */
(() => {
    'use strict';
    const board = document.querySelector('[data-brew-board]');
    if (!board) return;
    const indicator = document.querySelector('[data-board-connection]');
    let checking = false;
    async function check() {
        if (document.hidden || checking) return;
        checking = true;
        try {
            const response = await fetch(board.dataset.statusUrl, {
                credentials: 'same-origin',
                cache: 'no-store'
            });
            if (!response.ok || !response.headers.get('content-type')
                ?.includes('application/json')) throw new Error();
            const data = await response.json();
            if (data.signature !== board.dataset.signature && !document.querySelector(
                    'form:focus-within')) {
                location.reload();
                return;
            }
            indicator.textContent = 'Connected · checks every 12 seconds';
            indicator.classList.remove('offline');
        } catch (_) {
            indicator.textContent = 'Updates interrupted · refresh to retry';
            indicator.classList.add('offline');
        } finally {
            checking = false;
        }
    }
    check();
    setInterval(check, 12000);
    document.addEventListener('visibilitychange', () => {
        if (!document.hidden) check();
    });
    window.addEventListener('pageshow', event => {
        if (event.persisted) location.reload();
    });
})();
