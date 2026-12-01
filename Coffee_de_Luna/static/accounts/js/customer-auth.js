(() => {
    const form = document.querySelector('[data-customer-auth]');
    if (!form) return;
    const toggle = form.querySelector('[data-show-passwords]');
    const passwords = [...form.querySelectorAll('input[type="password"]')];
    if (!toggle || !passwords.length) return;
    toggle.hidden = false;
    toggle.addEventListener('click', () => {
        const visible = toggle.getAttribute('aria-pressed') !== 'true';
        passwords.forEach(field => {
            field.type = visible ? 'text' : 'password';
        });
        toggle.setAttribute('aria-pressed', String(visible));
        toggle.textContent =
            `${visible ? 'Hide' : 'Show'} password${passwords.length > 1 ? 's' : ''}`;
    });
})();
