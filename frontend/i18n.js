(function () {
    'use strict';
    var supported = ['en', 'kn', 'hi'];
    var storageKey = 'medirights-language';
    var catalogs = { en: { strings: {} }, kn: null, hi: null };
    var currentLanguage = 'en';
    var translatedText = new WeakMap();
    var translatedAttributes = new WeakMap();
    var observer = null;

    function storedLanguage() {
        try {
            var saved = localStorage.getItem(storageKey);
            return supported.indexOf(saved) !== -1 ? saved : 'en';
        } catch (error) { return 'en'; }
    }
    function translationFor(source) {
        if (currentLanguage === 'en') return source;
        var catalog = catalogs[currentLanguage];
        return catalog && catalog.strings && catalog.strings[source]
            ? catalog.strings[source] : source;
    }
    function t(source, values) {
        var output = translationFor(String(source));
        return output.replace(/\{([A-Za-z0-9_]+)\}/g, function (match, key) {
            return values && Object.prototype.hasOwnProperty.call(values, key)
                ? String(values[key]) : match;
        });
    }
    function ignored(element) {
        return !element || element.nodeType !== 1 ||
            element.hasAttribute('data-no-translate') || element.isContentEditable ||
            /^(SCRIPT|STYLE|TEXTAREA|INPUT|SELECT|OPTION|CODE|PRE)$/.test(element.tagName);
    }
    function translateTextNode(node) {
        if (!node || !node.parentElement || ignored(node.parentElement)) return;
        var value = node.nodeValue || '';
        var sourceText = value.trim();
        if (!sourceText) return;
        var previous = translatedText.get(node);
        var source = previous && sourceText === previous.rendered
            ? previous.source : sourceText;
        var output = translationFor(source);
        translatedText.set(node, { source: source, rendered: output });
        if (output !== sourceText) {
            node.nodeValue = value.match(/^\s*/)[0] + output + value.match(/\s*$/)[0];
        }
    }
    function translateAttributes(element) {
        if (ignored(element)) return;
        var names = ['placeholder', 'title', 'aria-label', 'aria-placeholder', 'aria-description', 'alt'];
        var state = translatedAttributes.get(element) || {};
        names.forEach(function (name) {
            if (!element.hasAttribute(name)) return;
            var value = element.getAttribute(name);
            var previous = state[name];
            var source = previous && value === previous.rendered ? previous.source : value;
            var output = translationFor(source);
            state[name] = { source: source, rendered: output };
            if (output !== value) element.setAttribute(name, output);
        });
        translatedAttributes.set(element, state);
    }
    function localize(rootNode) {
        if (!rootNode) return;
        if (rootNode.nodeType === 3) { translateTextNode(rootNode); return; }
        if (rootNode.nodeType === 1) {
            translateAttributes(rootNode);
            if (ignored(rootNode)) return;
        }
        var walker = document.createTreeWalker(rootNode, NodeFilter.SHOW_TEXT);
        var node;
        while ((node = walker.nextNode())) translateTextNode(node);
        if (rootNode.querySelectorAll) rootNode.querySelectorAll('*').forEach(translateAttributes);
    }
    function createControl() {
        var wrapper = document.createElement('div');
        wrapper.className = 'language-switcher';
        wrapper.setAttribute('data-language-control', '');
        var icon = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
        icon.setAttribute('viewBox', '0 0 24 24');
        icon.setAttribute('aria-hidden', 'true');
        icon.innerHTML = '<circle cx="12" cy="12" r="9"></circle><path d="M3 12h18M12 3a15 15 0 0 1 0 18M12 3a15 15 0 0 0 0 18"></path>';
        var select = document.createElement('select');
        select.setAttribute('data-language-picker', '');
        select.setAttribute('aria-label', 'Language');
        [['en', 'English'], ['kn', 'ಕನ್ನಡ'], ['hi', 'हिन्दी']].forEach(function (entry) {
            var option = document.createElement('option');
            option.value = entry[0];
            option.textContent = entry[1];
            select.appendChild(option);
        });
        select.addEventListener('change', function () { setLanguage(select.value); });
        wrapper.appendChild(icon);
        wrapper.appendChild(select);
        return wrapper;
    }
    function ensureControl() {
        var nav = document.querySelector('.topbar nav, nav.navbar, nav.nav');
        if (!nav) {
            nav = document.createElement('nav');
            nav.className = 'navbar language-only-navbar';
            nav.setAttribute('aria-label', 'Main navigation');
            var container = document.createElement('div');
            container.className = 'nav-container';
            var brand = document.createElement('a');
            brand.className = 'nav-logo';
            brand.href = '/';
            brand.textContent = 'MediRights';
            var actions = document.createElement('div');
            actions.className = 'nav-actions';
            container.appendChild(brand);
            container.appendChild(actions);
            nav.appendChild(container);
            document.body.insertBefore(nav, document.body.firstChild);
        }
        var host = nav.querySelector('.nav-container') || nav.querySelector('.nav') || nav;
        if (!host.querySelector('[data-language-control]')) host.appendChild(createControl());
    }
    function loadCatalog(language) {
        if (catalogs[language]) return Promise.resolve(catalogs[language]);
        return fetch('/translations/' + language + '.json', {
            headers: { 'Accept': 'application/json' }
        }).then(function (response) {
            if (!response.ok) throw new Error('Translation catalog unavailable');
            return response.json();
        }).then(function (catalog) {
            catalogs[language] = catalog;
            return catalog;
        });
    }
    async function setLanguage(language) {
        currentLanguage = supported.indexOf(language) !== -1 ? language : 'en';
        try { localStorage.setItem(storageKey, currentLanguage); } catch (error) {}
        document.documentElement.lang = currentLanguage;
        document.querySelectorAll('[data-language-picker]').forEach(function (select) {
            select.value = currentLanguage;
        });
        try { await loadCatalog(currentLanguage); }
        catch (error) {
            currentLanguage = 'en';
            document.documentElement.lang = 'en';
        }
        localize(document.documentElement);
        window.dispatchEvent(new CustomEvent('medirights:languagechange', {
            detail: { language: currentLanguage }
        }));
    }
    function init() {
        ensureControl();
        currentLanguage = storedLanguage();
        document.querySelectorAll('[data-language-picker]').forEach(function (select) {
            select.value = currentLanguage;
            select.addEventListener('change', function () { setLanguage(select.value); });
        });
        if (!observer && window.MutationObserver) {
            observer = new MutationObserver(function (records) {
                records.forEach(function (record) {
                    if (record.type === 'characterData') translateTextNode(record.target);
                    else record.addedNodes.forEach(localize);
                });
            });
            observer.observe(document.documentElement, {
                childList: true, characterData: true, subtree: true
            });
        }
        Promise.all([
            loadCatalog('en').catch(function () { return null; }),
            loadCatalog('kn').catch(function () { return null; }),
            loadCatalog('hi').catch(function () { return null; })
        ]).then(function () { setLanguage(currentLanguage); });
    }
    window.MediRightsI18n = {
        t: t,
        setLanguage: setLanguage,
        getLanguage: function () { return currentLanguage; },
        localize: localize
    };
    ensureControl();
    document.addEventListener('DOMContentLoaded', init);
}());