/* A one-drink recipe builder. Django validates every portion and owns pricing. */
(() => {
    'use strict';
    const form = document.querySelector('[data-pick-editor]');
    if (!form) return;
    const products = new Map(JSON.parse(document.getElementById('pick-products-data')
            .textContent)
        .map(p => [p.id, p]));
    const addons = [...products.values()].filter(p => p.is_add_on);
    const $ = id => document.getElementById(id),
        select = $('id_product'),
        hidden = $('id_extras'),
        host = $('pick-extras');
    const money = cents => new Intl.NumberFormat('en-PH', {
            style: 'currency',
            currency: 'PHP'
        })
        .format(cents / 100);
    const cents = p => Math.round(Number(p.price) * 100);
    let extras = new Map(),
        uploadedImage = null;
    const originalImage = $('pick-preview-image')
        .getAttribute('src');
    try {
        extras = new Map((JSON.parse(hidden.value || '[]') || [])
            .map(row => [row.id, row.quantity]));
    } catch (_) {
        /* Keep form errors visible. */
    }

    function node(tag, cls, text) {
        const e = document.createElement(tag);
        if (cls) e.className = cls;
        if (text !== undefined) e.textContent = text;
        return e;
    }

    function change(id, quantity) {
        if (quantity > 0) extras.set(id, quantity);
        else extras.delete(id);
        renderExtras();
    }

    function portionRow(extra) {
        const row = node('div', 'pick-portion-row'),
            copy = node('div');
        copy.append(node('strong', '', extra.extra_label), node('small', '',
            `${money(cents(extra))} per extra portion`));
        const controls = node('div', 'pick-portion-controls');
        const count = extras.get(extra.id) || 0,
            max = ['milk', 'whip', 'sea_salt'].includes(extra.customization_type) ? 1 : Math
            .min(3, extra.max_per_drink);
        const minus = node('button', '', '−');
        minus.type = 'button';
        minus.disabled = count === 0;
        minus.dataset.control = `minus-${extra.id}`;
        minus.setAttribute('aria-label', `Remove one ${extra.extra_label}`);
        minus.addEventListener('click', () => change(extra.id, count - 1));
        const plus = node('button', '', '+');
        plus.type = 'button';
        plus.disabled = count >= max;
        plus.dataset.control = `plus-${extra.id}`;
        plus.setAttribute('aria-label', `Add one ${extra.extra_label}`);
        plus.addEventListener('click', () => change(extra.id, count + 1));
        const value = node('output', '', String(count));
        value.setAttribute('aria-label', `${extra.extra_label} portions per drink`);
        controls.append(minus, value, plus);
        row.append(copy, controls);
        return row;
    }

    function choiceGroup(kind, title, empty) {
        const choices = addons.filter(p => p.customization_type === kind);
        if (!choices.length) return;
        const field = node('div', 'field pick-choice'),
            label = node('label', '', title),
            control = node('select');
        control.id = `pick-choice-${kind}`;
        control.dataset.control = control.id;
        label.htmlFor = control.id;
        control.append(new Option(empty, ''));
        const selected = choices.find(p => extras.has(p.id));
        for (const option of choices) control.append(new Option(
            `${option.extra_label} · + ${money(cents(option))}`, String(option.id)));
        control.value = selected ? String(selected.id) : '';
        control.addEventListener('change', () => {
            choices.forEach(p => extras.delete(p.id));
            if (control.value) extras.set(Number(control.value), 1);
            renderExtras();
        });
        field.append(label, control);
        if (kind === 'milk' && selected) {
            const mode = products.get(Number(select.value))
                ?.milk_options[String(selected.id)]?.mode;
            field.append(node('p', 'help-text', mode === 'replace' ?
                'Replaces the house milk. Other ingredients in the drink stay included.' :
                'An extra milk portion is added to this drink.'));
        }
        host.append(field);
        if (selected && ['espresso', 'syrup'].includes(kind)) host.append(portionRow(selected));
    }

    function renderExtras() {
        const focused = document.activeElement?.dataset.control;
        host.replaceChildren();
        if (!products.get(Number(select.value))) {
            host.append(node('p', 'muted', 'Choose a drink to see its milk and extras.'));
            update();
            return;
        }
        choiceGroup('milk', 'Milk choice', 'House milk · included');
        const espresso = addons.filter(p => p.customization_type === 'espresso');
        if (espresso.length === 1) host.append(portionRow(espresso[0]));
        else choiceGroup('espresso', 'Extra espresso', 'No extra espresso');
        choiceGroup('syrup', 'Extra syrup flavour', 'No extra syrup');
        for (const extra of addons.filter(p => ['whip', 'sea_salt', 'extra'].includes(p
                .customization_type))) host.append(portionRow(extra));
        const missing = [...extras.keys()].filter(id => !products.has(id));
        if (missing.length) {
            const notice = node('div', 'form-errors',
                'An extra from this saved recipe is no longer on the menu.');
            const remove = node('button', 'btn btn-outline btn-sm',
                'Remove unavailable choices');
            remove.type = 'button';
            remove.addEventListener('click', () => {
                missing.forEach(id => extras.delete(id));
                renderExtras();
            });
            notice.append(remove);
            host.prepend(notice);
        }
        update();
        if (focused)[...host.querySelectorAll('[data-control]')].find(e => e.dataset.control ===
                focused)
            ?.focus({
                preventScroll: true
            });
    }

    function update() {
        hidden.value = JSON.stringify([...extras].sort((a, b) => a[0] - b[0])
            .map(([id, quantity]) => ({
                id,
                quantity
            })));
        const product = products.get(Number(select.value));
        $('pick-preview-title')
            .textContent = $('id_title')
            .value.trim() || 'A little inspiration is brewing.';
        $('pick-preview-note')
            .textContent = $('id_note')
            .value.trim();
        $('pick-preview-byline')
            .textContent = $('id_byline')
            .value.trim() || 'The Luna baristas';
        const image = $('pick-preview-image');
        const savedPhoto = originalImage.includes('/media/') && !$('image-clear_id')
            ?.checked ? originalImage : '';
        image.src = uploadedImage || savedPhoto || product?.image ||
            `/static/core/img/${product?.artwork||'latte'}.svg`;
        image.classList.toggle('barista-photo', !!uploadedImage || image.src.includes(
            '/media/'));
        const breakdown = $('pick-price-breakdown');
        breakdown.replaceChildren();
        if (!product) {
            $('pick-preview-base')
                .textContent = 'Choose your house drink.';
            $('pick-preview-total')
                .textContent = money(0);
            return;
        }
        $('pick-preview-base')
            .textContent = `${product.menu_name} · ${product.variant_label||'House serving'}`;
        let total = cents(product),
            capacity = product.default_capacity,
            invalid = false;

        function priceRow(label, price) {
            const r = node('div');
            r.append(node('span', '', label), node('strong', '', money(price)));
            breakdown.append(r);
        }
        priceRow('Base drink', total);
        for (const [id, quantity] of extras) {
            const extra = products.get(id);
            if (!extra) {
                invalid = true;
                continue;
            }
            total += cents(extra) * quantity;
            priceRow(`${extra.extra_label}${quantity>1?' × '+quantity:''}`, cents(extra) *
                quantity);
            if (extra.customization_type === 'milk') capacity = product.milk_options[String(id)]
                ?.capacity || 0;
        }
        for (const [id, quantity] of extras) {
            const extra = products.get(id);
            if (extra && extra.customization_type !== 'milk') capacity = Math.min(capacity, Math
                .floor(extra.capacity / quantity));
        }
        $('pick-preview-total')
            .textContent = invalid ? 'Review recipe' : money(total);
        $('pick-preview-stock')
            .textContent = invalid ? 'Remove unavailable extras before publishing.' : capacity >
            0 ? 'Ready for a little spotlight. Stock is confirmed when a guest orders.' :
            'This recipe is low on stock. Guests will see it as unavailable until stock is added.';
    }
    select.addEventListener('change', renderExtras);
    ['id_title', 'id_byline', 'id_note'].forEach(id => $(id)
        .addEventListener('input', update));
    $('id_image')
        .addEventListener('change', () => {
            if (uploadedImage) URL.revokeObjectURL(uploadedImage);
            uploadedImage = $('id_image')
                .files?.[0] ? URL.createObjectURL($('id_image')
                    .files[0]) : null;
            update();
        });
    $('image-clear_id')
        ?.addEventListener('change', update);
    form.addEventListener('submit', update);
    renderExtras();
})();
