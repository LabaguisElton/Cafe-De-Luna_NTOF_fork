/* Ingredient choices reuse the original Django fields and server validation. */
(() => {
    'use strict';
    const picker = document.getElementById('ingredient-picker-dialog');
    if (!picker || typeof picker.showModal !== 'function') return;
    const $ = id => document.getElementById(id);
    const search = $('ingredient-picker-search'),
        results = $('ingredient-picker-results');
    const status = $('ingredient-picker-status'),
        empty = $('ingredient-picker-empty');
    const error = $('ingredient-picker-error'),
        use = $('ingredient-picker-use');
    const create = $('ingredient-create-dialog'),
        createContent = $('ingredient-create-content');
    const choices = new Map(),
        controls = new WeakMap();
    let source = null,
        selected = '',
        storage = 'all',
        requestNumber = 0;
    let createSource = null,
        createOpener = null,
        saving = false,
        creating = false;
    const format = value => new Intl.NumberFormat('en-PH', {
            maximumFractionDigits: 3
        })
        .format(Number(value));
    const permitted = (select, row) => select.dataset.activeOnly !== 'true' || row.active;
    const tell = message => window.cafeToast?.(message);

    function syncOptions(select) {
        const ids = new Set([...select.options].map(o => o.value));
        choices.forEach(row => {
            if (permitted(select, row) && !ids.has(String(row.id))) select.add(
                new Option(row.label, String(row.id)));
        });
    }

    function updateTrigger(select) {
        const control = controls.get(select);
        if (!control) return;
        const row = choices.get(select.value),
            option = select.selectedOptions[0];
        control.title.textContent = row?.name || (select.value ? option?.textContent : '') ||
            'Choose an ingredient';
        control.detail.textContent = row ?
            `${row.sku} · ${row.unit_label} · ${row.storage_label}` : 'Search by name or SKU';
    }

    function apply(select, value) {
        if (!select?.isConnected) return;
        syncOptions(select);
        select.value = value;
        select.dispatchEvent(new Event('change', {
            bubbles: true
        }));
    }

    function render() {
        if (!source) return;
        const query = search.value.trim()
            .toLocaleLowerCase();
        const matches = [...choices.values()].filter(row => permitted(source, row) &&
            (storage === 'all' || row.storage === storage) &&
            (!query || `${row.name} ${row.sku}`.toLocaleLowerCase()
                .includes(query)));
        const visible = matches.slice(0, 60);
        results.replaceChildren();
        status.textContent = matches.length > 60 ?
            `Showing 60 of ${matches.length} ingredients. Search to narrow the list.` :
            `${matches.length} ingredient${matches.length === 1 ? '' : 's'} found`;
        empty.hidden = matches.length !== 0;
        for (const row of visible) {
            const button = document.createElement('button');
            button.type = 'button';
            button.className = 'ingredient-choice';
            button.dataset.choiceId = String(row.id);
            button.setAttribute('aria-pressed', String(String(row.id) === selected));
            const title = document.createElement('strong');
            title.textContent = row.name;
            const sku = document.createElement('span');
            sku.className = 'ingredient-choice-sku';
            sku.textContent = row.sku;
            const meta = document.createElement('span');
            meta.className = 'ingredient-choice-meta';
            meta.textContent = `${row.unit_label} · ${row.storage_label}`;
            const stock = document.createElement('span');
            stock.className = 'ingredient-choice-stock';
            stock.textContent = row.active ?
                `${format(row.quantity)} ${row.unit} in stock${row.low_stock ? ' · Running low' : ''}` :
                'Archived ingredient';
            if (row.low_stock || !row.active) stock.classList.add('needs-attention');
            const check = document.createElement('span');
            check.className = 'ingredient-choice-check';
            check.textContent = String(row.id) === selected ? '✓' : '';
            check.setAttribute('aria-hidden', 'true');
            button.append(title, sku, meta, stock, check);
            button.addEventListener('click', () => {
                selected = String(row.id);
                render();
                [...results.children].find(card => card.dataset.choiceId === selected)
                    ?.focus({
                        preventScroll: true
                    });
            });
            results.append(button);
        }
        const chosen = choices.get(selected);
        const valid = chosen && permitted(source, chosen);
        use.disabled = !valid;
        $('ingredient-picker-selection')
            .textContent = valid ? `${chosen.name} · measure in ${chosen.unit}` :
            'Choose an ingredient above.';
    }
    async function loadChoices() {
        const current = ++requestNumber;
        status.textContent = 'Loading ingredients…';
        error.hidden = true;
        empty.hidden = true;
        results.replaceChildren();
        use.disabled = true;
        try {
            const response = await fetch(picker.dataset.choicesUrl, {
                credentials: 'same-origin',
                headers: {
                    'Accept': 'application/json'
                },
                cache: 'no-store'
            });
            if (!response.ok || !response.headers.get('Content-Type')
                ?.includes('application/json')) throw new Error(
                'Your session may have expired. Reload this page and sign in again if needed.'
            );
            const data = await response.json();
            if (current !== requestNumber || !picker.open) return;
            choices.clear();
            data.ingredients.forEach(row => choices.set(String(row.id), row));
            document.querySelectorAll('select[data-ingredient-picker]')
                .forEach(select => {
                    syncOptions(select);
                    updateTrigger(select);
                });
            render();
        } catch (problem) {
            if (current !== requestNumber || !picker.open) return;
            status.textContent = '';
            error.hidden = false;
            error.querySelector('p')
                .textContent = problem.message ||
                'We couldn’t load the ingredients. Please try again.';
        }
    }

    function openPicker(select) {
        if (picker.open || create?.open) return;
        source = select;
        selected = select.value;
        storage = 'all';
        search.value = '';
        picker.querySelectorAll('[data-ingredient-storage]')
            .forEach(button => button.setAttribute('aria-pressed', String(button.dataset
                .ingredientStorage === storage)));
        $('ingredient-picker-clear')
            .hidden = select.required;
        controls.get(select)
            ?.button.setAttribute('aria-expanded', 'true');
        picker.showModal();
        document.body.classList.add('ingredient-modal-open');
        search.focus();
        loadChoices();
    }

    function enhance(select) {
        if (controls.has(select) || select.disabled) return;
        syncOptions(select);
        const wrapper = document.createElement('div');
        wrapper.className = 'ingredient-select-control';
        select.before(wrapper);
        wrapper.append(select);
        const button = document.createElement('button');
        button.type = 'button';
        button.className = 'ingredient-choice-trigger';
        button.id = `${select.id}-picker`;
        button.setAttribute('aria-haspopup', 'dialog');
        button.setAttribute('aria-controls', picker.id);
        button.setAttribute('aria-expanded', 'false');
        const label = [...select.labels].map(item => item.textContent.trim())
            .join(' ');
        if (label) button.setAttribute('aria-label',
            `Choose ${label.toLowerCase().replace(/\*/g, '').trim()}`);
        const copy = document.createElement('span');
        copy.className = 'ingredient-trigger-copy';
        const title = document.createElement('strong'),
            detail = document.createElement('small');
        title.id = `${select.id}-selected-name`;
        detail.id = `${select.id}-selected-detail`;
        button.setAttribute('aria-describedby', `${title.id} ${detail.id}`);
        copy.append(title, detail);
        const arrow = document.createElement('span');
        arrow.className = 'ingredient-trigger-arrow';
        arrow.textContent = '⌄';
        arrow.setAttribute('aria-hidden', 'true');
        button.append(copy, arrow);
        wrapper.append(button);
        if (create) {
            const link = document.createElement('a');
            link.className = 'ingredient-field-create';
            link.href = new URL(create.dataset.createUrl, location.href)
                .pathname;
            link.textContent = 'New ingredient';
            link.dataset.createIngredient = '';
            link.dataset.ingredientField = select.id;
            wrapper.append(link);
        }
        controls.set(select, {
            button,
            title,
            detail
        });
        updateTrigger(select);
        [...select.labels].forEach(item => {
            item.htmlFor = button.id;
        });
        select.classList.add('ingredient-native-select');
        select.tabIndex = -1;
        select.setAttribute('aria-hidden', 'true');
        button.addEventListener('click', () => openPicker(select));
        select.addEventListener('change', () => updateTrigger(select));
        select.addEventListener('invalid', event => {
            event.preventDefault();
            openPicker(select);
        });
    }

    function enhanceWithin(node) {
        if (!(node instanceof Element)) return;
        if (node.matches('select[data-ingredient-picker]')) enhance(node);
        node.querySelectorAll('select[data-ingredient-picker]')
            .forEach(enhance);
    }
    enhanceWithin(document.body);
    new MutationObserver(records => records.forEach(record => record.addedNodes.forEach(
            enhanceWithin)))
        .observe(document.body, {
            childList: true,
            subtree: true
        });
    search.addEventListener('input', render);
    picker.querySelectorAll('[data-ingredient-storage]')
        .forEach(button => button.addEventListener('click', () => {
            storage = button.dataset.ingredientStorage;
            picker.querySelectorAll('[data-ingredient-storage]')
                .forEach(b => b.setAttribute('aria-pressed', String(b === button)));
            render();
        }));
    $('ingredient-picker-retry')
        .addEventListener('click', loadChoices);
    picker.querySelector('[data-close-ingredient-picker]')
        .addEventListener('click', () => picker.close());
    picker.addEventListener('click', event => {
        if (event.target === picker) picker.close();
    });
    picker.addEventListener('close', () => {
        requestNumber++;
        controls.get(source)
            ?.button.setAttribute('aria-expanded', 'false');
        if (!create?.open) document.body.classList.remove('ingredient-modal-open');
        controls.get(source)
            ?.button.focus({
                preventScroll: true
            });
    });
    use.addEventListener('click', () => {
        const row = choices.get(selected);
        if (!source || !row || !permitted(source, row)) return;
        apply(source, selected);
        picker.close();
    });
    $('ingredient-picker-clear')
        .addEventListener('click', () => {
            if (source && !source.required) {
                apply(source, '');
                picker.close();
            }
        });

    if (!create) return;
    async function openCreate(opener) {
        if (creating || create.open) return;
        creating = true;
        createOpener = opener;
        createSource = opener.closest('#ingredient-picker-dialog') ? source : document
            .getElementById(opener.dataset.ingredientField || '');
        createContent.textContent = 'Loading the ingredient form…';
        create.showModal();
        document.body.classList.add('ingredient-modal-open');
        try {
            const response = await fetch(create.dataset.createUrl, {
                credentials: 'same-origin',
                headers: {
                    'X-Requested-With': 'XMLHttpRequest'
                }
            });
            if (!response.ok || response.redirected) throw new Error(
                'Reload this page and sign in again to create an ingredient.');
            const html = await response.text();
            if (!create.open) return;
            createContent.innerHTML = html;
            const name = createContent.querySelector('[name="new_ingredient-name"]');
            if (picker.open && search.value.trim()) name.value = search.value.trim()
                .slice(0, 100);
            name.focus();
        } catch (problem) {
            createContent.replaceChildren();
            const message = document.createElement('p');
            message.className = 'ingredient-create-load-error';
            message.textContent = problem.message;
            createContent.append(message);
        } finally {
            creating = false;
        }
    }
    document.addEventListener('click', event => {
        const opener = event.target.closest('[data-create-ingredient]');
        if (opener) {
            event.preventDefault();
            openCreate(opener);
        }
        if (event.target.closest('[data-close-ingredient-create]') && !saving) create
            .close();
    });
    create.addEventListener('cancel', event => {
        if (saving) event.preventDefault();
    });
    create.addEventListener('click', event => {
        if (event.target === create && !saving) create.close();
    });
    create.addEventListener('close', () => {
        if (!picker.open) document.body.classList.remove('ingredient-modal-open');
        if (createOpener?.isConnected) createOpener.focus({
            preventScroll: true
        });
    });
    create.addEventListener('submit', async event => {
        const form = event.target.closest('[data-ingredient-create-form]');
        if (!form) return;
        event.preventDefault();
        if (saving) return;
        const payload = new FormData(form);
        saving = true;
        const submit = form.querySelector('[type=submit]');
        submit.disabled = true;
        submit.textContent = 'Creating ingredient…';
        create.querySelectorAll('[data-close-ingredient-create]')
            .forEach(b => {
                b.disabled = true;
            });
        try {
            const response = await fetch(form.action, {
                method: 'POST',
                credentials: 'same-origin',
                headers: {
                    'Accept': 'application/json',
                    'X-CSRFToken': payload.get('csrfmiddlewaretoken')
                },
                body: payload
            });
            if (!response.headers.get('Content-Type')
                ?.includes('application/json')) throw new Error(
                'Your session may have expired. Reload and sign in again.');
            const data = await response.json();
            if (!response.ok || !data.ok) {
                if (data.html) {
                    createContent.innerHTML = data.html;
                    createContent.querySelector(
                            '.has-error input,.has-error select,.form-errors')
                        ?.focus();
                    createContent.scrollTop = 0;
                    return;
                }
                throw new Error(
                    'The ingredient could not be created. Check the form and try again.'
                );
            }
            const row = data.ingredient;
            choices.set(String(row.id), row);
            document.querySelectorAll('select[data-ingredient-picker]')
                .forEach(select => {
                    syncOptions(select);
                    updateTrigger(select);
                });
            if (createSource && permitted(createSource, row)) {
                apply(createSource, String(row.id));
                selected = String(row.id);
                create.close();
                if (picker.open) picker.close();
                tell(`${row.name} created and selected.`);
            } else {
                create.close();
                if (picker.open) render();
                tell(row.active ?
                    `${row.name} created. Choose it from an ingredient field.` :
                    `${row.name} created as archived. Activate it before adding stock.`
                );
            }
        } catch (problem) {
            let message = form.querySelector('[data-create-error]');
            if (!message) {
                message = document.createElement('p');
                message.dataset.createError = '';
                message.className = 'form-errors';
                message.setAttribute('role', 'alert');
                form.prepend(message);
            }
            message.textContent = problem.message ||
                'Connection interrupted. Check the ingredient list before retrying.';
        } finally {
            saving = false;
            submit.disabled = false;
            submit.textContent = 'Create ingredient';
            create.querySelectorAll('[data-close-ingredient-create]')
                .forEach(b => {
                    b.disabled = false;
                });
        }
    });
})();
