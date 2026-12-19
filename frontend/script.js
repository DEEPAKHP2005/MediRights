// MediRights - Frontend JavaScript
async function readJsonResponse(response) {
    const type = response.headers.get("content-type") || "";

    if (!type.includes("application/json")) {
        throw new Error(
            `Expected JSON but received ${type}. HTTP ${response.status}`
        );
    }

    const data = await response.json();

    if (!response.ok) {
        var responseError = new Error(
            data.error || data.message || "Server error"
        );
        responseError.code = data.error_code || '';
        throw responseError;
    }

    return data;
}
document.addEventListener('DOMContentLoaded', function() {
    updateAuthNavigation();
    window.addEventListener('medirights:languagechange', function(event) {
        if (typeof window.patientVerificationLanguageUpdater === 'function') {
            window.patientVerificationLanguageUpdater(event.detail.language);
        }
    });
    // Smooth scrolling for anchor links
    document.querySelectorAll('a[href^="#"]').forEach(function(anchor) {
        anchor.addEventListener('click', function(e) {
            e.preventDefault();
            var target = document.querySelector(this.getAttribute('href'));
            if (target) {
                target.scrollIntoView({ behavior: 'smooth' });
            }
        });

    });

    async function updateAuthNavigation() {
        var navActions = document.querySelector('.nav-actions');
        if (!navActions) {
            return;
        }
        try {
            var response = await fetch('/auth/status', {
                method: 'GET',
                headers: { 'Accept': 'application/json' }
            });
            if (!response.ok) {
                return;
            }
            var data = await response.json();
            window.authCsrfToken = data.csrf_token || '';
            var indexNavbar = Boolean(document.querySelector('.topbar'));
            var outlineClass = indexNavbar ? 'button button-outline' : 'nav-btn nav-btn-outline';
            var primaryClass = indexNavbar ? 'button button-primary' : 'nav-btn nav-btn-primary';

            if (data.logged_in) {
                navActions.innerHTML =
                    '<span class="auth-user-name">Hi, ' +
                    escapeHtml(data.full_name) +
                    '</span>' +
                    '<a class="' + outlineClass + '" href="/my-complaints">My Complaints</a>' +
                    '<form class="auth-logout-form" method="POST" action="/logout">' +
                    '<input type="hidden" name="csrf_token" value="' +
                    escapeHtml(data.csrf_token) +
                    '">' +
                    '<button type="submit" class="' + primaryClass + '">Logout</button>' +
                    '</form>';
            } else {
                navActions.innerHTML =
                    '<a class="' + outlineClass + '" href="/login.html">Login</a>' +
                    '<a class="' + primaryClass + '" href="/register.html">Register</a>';
            }
        } catch (error) {
            return;
        }
    }

    var billInput = document.getElementById('billFile');
    var uploadBox = document.getElementById('uploadBox');
    var selectedFile = document.getElementById('selectedFile');
    var selectedFileName = document.getElementById('selectedFileName');
    var selectedFileSize = document.getElementById('selectedFileSize');
    var removeFile = document.getElementById('removeFile');
    var runAuditBtn = document.getElementById('runAuditBtn');
    var maxFileSize = 20 * 1024 * 1024;
    var allowedTypes = ['application/pdf', 'image/jpeg', 'image/png'];

    function formatFileSize(bytes) {
        if (bytes < 1024 * 1024) {
            return (bytes / 1024).toFixed(1) + ' KB';
        }
        return (bytes / (1024 * 1024)).toFixed(2) + ' MB';
    }

    function clearSelection() {
        billInput.value = '';
        selectedFile.hidden = true;
        uploadBox.classList.remove('upload-box-selected');
        runAuditBtn.disabled = true;
    }

    function setSelectedFile(file) {
        var validType = allowedTypes.indexOf(file.type) !== -1;
        var validExtension = /\.(pdf|jpe?g|png)$/i.test(file.name);
        if (!validType && !validExtension) {
            alert(window.MediRightsI18n.t('Please select a PDF, JPG, JPEG or PNG hospital bill.'));
            clearSelection();
            return;
        }
        if (file.size > maxFileSize) {
            alert(window.MediRightsI18n.t('The hospital bill must be 20 MB or smaller.'));
            clearSelection();
            return;
        }

        var previousPatientQuestions = document.querySelector('.patient-verification-section');
        if (previousPatientQuestions) {
            previousPatientQuestions.remove();
            window.patientVerificationLanguageUpdater = null;
        }
        selectedFileName.textContent = file.name;
        selectedFileSize.textContent = formatFileSize(file.size);
        selectedFile.hidden = false;
        uploadBox.classList.add('upload-box-selected');
        runAuditBtn.disabled = false;
    }

    billInput.addEventListener('change', function() {
        if (this.files && this.files.length > 0) {
            setSelectedFile(this.files[0]);
        }
    });

    ['dragenter', 'dragover'].forEach(function(eventName) {
        uploadBox.addEventListener(eventName, function(e) {
            e.preventDefault();
            e.stopPropagation();
            uploadBox.classList.add('upload-box-dragging');
        });
    });

    ['dragleave', 'drop'].forEach(function(eventName) {
        uploadBox.addEventListener(eventName, function(e) {
            e.preventDefault();
            e.stopPropagation();
            uploadBox.classList.remove('upload-box-dragging');
        });
    });

    uploadBox.addEventListener('drop', function(e) {
        if (e.dataTransfer && e.dataTransfer.files.length > 0) {
            var file = e.dataTransfer.files[0];
            var dataTransfer = new DataTransfer();
            dataTransfer.items.add(file);
            billInput.files = dataTransfer.files;
            setSelectedFile(file);
        }
    });

    removeFile.addEventListener('click', clearSelection);
    document.querySelectorAll('.helpline-copy-button').forEach(function(button) {
        button.addEventListener('click', function() {
            copyGovernmentPhone(button);
        });
    });
    document.querySelectorAll('[data-simulate-demo-status]').forEach(function(button) {
        button.addEventListener('click', function() {
            advanceDemoComplaintStatus(button);
        });
    });
});

async function advanceDemoComplaintStatus(button) {
    var tracking = button.closest('[data-demo-tracking]');
    if (!tracking) {
        return;
    }
    var feedback = tracking.querySelector('[data-demo-feedback]');
    button.disabled = true;
    if (feedback) {
        feedback.textContent = 'Updating simulated status...';
        feedback.classList.remove('is-error');
    }
    try {
        var csrfToken = window.authCsrfToken || '';
        if (!csrfToken) {
            var tokenMeta = document.querySelector('meta[name="csrf-token"]');
            csrfToken = tokenMeta ? tokenMeta.content : '';
        }
        if (!csrfToken) {
            throw new Error('A security token is unavailable. Refresh the page and try again.');
        }
        var complaintId = tracking.getAttribute('data-complaint-id');
        var response = await fetch(
            '/complaints/' + encodeURIComponent(complaintId) + '/demo-status',
            {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ csrf_token: csrfToken })
            }
        );
        var data = await readJsonResponse(response);
        var statusSteps = ['Submitted', 'Under Review', 'Resolved'];
        var stepIndex = statusSteps.indexOf(data.status);
        tracking.querySelectorAll('[data-demo-stage]').forEach(function(step) {
            var index = Number(step.getAttribute('data-demo-stage'));
            step.classList.toggle('is-complete', index < stepIndex);
            step.classList.toggle('is-current', index === stepIndex);
            if (index === stepIndex) {
                step.setAttribute('aria-current', 'step');
            } else {
                step.removeAttribute('aria-current');
            }
        });
        var currentStatus = tracking.querySelector('[data-demo-current-status]');
        if (currentStatus) {
            currentStatus.textContent = data.status;
        }
        var recordStatus = tracking.closest('.complaint-record')
            .querySelector('[data-complaint-status]');
        if (recordStatus) {
            recordStatus.textContent = data.status;
        }
        if (stepIndex >= statusSteps.length - 1) {
            button.hidden = true;
            var completeMessage = tracking.querySelector('[data-demo-complete]');
            if (completeMessage) {
                completeMessage.hidden = false;
            }
        }
        if (feedback) {
            feedback.textContent = window.MediRightsI18n.t('Demo Mode: status is now {status}.', { status: data.status });
        }
    } catch (error) {
        if (feedback) {
            feedback.textContent = error.message || 'Could not update demo status.';
            feedback.classList.add('is-error');
        }
    } finally {
        if (!button.hidden) {
            button.disabled = false;
        }
    }
}

// Handle file upload and audit submission
async function handleAuditSubmit(e) {
    e.preventDefault();

    var billFile = document.getElementById('billFile').files[0];

    if (!billFile) {
        alert(window.MediRightsI18n.t('Please select a hospital bill before running the audit.'));
        return;
    }

    var formData = new FormData();
    formData.append('bill', billFile);

    var btn = document.getElementById('runAuditBtn');
    var originalText = btn.textContent;
    var resultsArea = document.getElementById('resultsArea');
    var resultsContent = document.getElementById('resultsContent');
    btn.textContent = 'Analyzing...';
    btn.disabled = true;
    resultsArea.style.display = 'block';
    updateGovernmentHelpRelevance(null);
    resultsContent.innerHTML =
        '<div class="loading-state" role="status" aria-live="polite">' +
        '<span class="loading-spinner" aria-hidden="true"></span>' +
        '<span>Extracting bill information...</span>' +
        '</div>';

    try {
        var response = await fetch('/audit', {
            method: 'POST',
            body: formData
        });

        var result = await readJsonResponse(response);
        window.latestAuditResult = result;
        renderExtractedBill(result, resultsContent);
        updateGovernmentHelpRelevance(result);
    } catch (error) {
        resultsContent.innerHTML =
            '<div class="error-state" role="alert">' +
            '<strong>Could not extract this bill.</strong>' +
            '<span>' + escapeHtml(error.message) + '</span>' +
            '</div>';
    } finally {
        btn.textContent = originalText;
        btn.disabled = false;
    }
}

function escapeHtml(value) {
    var div = document.createElement('div');
    div.textContent = value;
    return div.innerHTML;
}

async function copyGovernmentPhone(button) {
    var phone = button.getAttribute('data-copy-phone');
    var feedback = button.parentElement.querySelector('.helpline-copy-feedback');
    if (!phone || !feedback) {
        return;
    }

    var copied = false;
    try {
        if (!navigator.clipboard || !navigator.clipboard.writeText) {
            throw new Error('Clipboard API unavailable');
        }
        await navigator.clipboard.writeText(phone);
        copied = true;
    } catch (error) {
        var temporaryInput = document.createElement('textarea');
        temporaryInput.value = phone;
        temporaryInput.setAttribute('readonly', '');
        temporaryInput.style.position = 'fixed';
        temporaryInput.style.opacity = '0';
        document.body.appendChild(temporaryInput);
        temporaryInput.select();
        copied = document.execCommand('copy');
        temporaryInput.remove();
    }

    feedback.textContent = copied ? 'Copied' : 'Could not copy number';
}

function updateGovernmentHelpRelevance(result) {
    var medicineRows = result && Array.isArray(result.medicine_price_verification)
        ? result.medicine_price_verification
        : [];
    var medicineConcern = medicineRows.some(function(row) {
        var hasReferenceRate = row.nppa_rate !== null &&
            row.nppa_rate !== undefined && row.nppa_rate !== '';
        return row.status === 'Confirmed over ceiling' ||
            (row.status === 'Needs verification' && hasReferenceRate);
    });
    var duplicatesFound = Boolean(
        result && Array.isArray(result.duplicate_charges) &&
        result.duplicate_charges.length > 0
    );
    var billConcern = Boolean(
        duplicatesFound || medicineConcern ||
        (result && result.verification_status === 'discrepancy')
    );
    var cghsRows = result && Array.isArray(result.cghs_price_comparison)
        ? result.cghs_price_comparison
        : [];
    var cghsConcern = cghsRows.some(function(row) {
        return row.status === 'Needs verification' ||
            row.status === 'Benchmark only';
    });
    var relevance = {
        nppa: medicineConcern,
        consumer: billConcern,
        cghs: cghsConcern,
        whatsapp: billConcern
    };

    document.querySelectorAll('[data-help-department]').forEach(function(card) {
        var department = card.getAttribute('data-help-department');
        var relevant = Boolean(relevance[department]);
        card.classList.toggle('is-relevant', relevant);
        var badge = card.querySelector('.helpline-relevance');
        if (badge) {
            badge.hidden = !relevant;
        }
    });
}

function formatNppaMoney(value) {
    if (value === null || value === undefined || value === '') {
        return 'Price unavailable';
    }
    var number = Number(value);
    if (!Number.isFinite(number)) {
        return 'Price unavailable';
    }
    return 'Rs. ' + number.toLocaleString('en-IN', {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2
    });
}

function renderMedicinePriceVerification(result) {
    var section = document.createElement('section');
    section.className = 'medicine-price-section';

    var heading = document.createElement('h3');
    heading.textContent = 'Medicine Price Verification';
    section.appendChild(heading);

    var rawEntries = Array.isArray(result.medicine_price_verification)
        ? result.medicine_price_verification
        : (Array.isArray(result.medicinePriceVerification)
            ? result.medicinePriceVerification
            : []);
    var entries = rawEntries.map(function(entry) {
        return {
            medicine: entry.medicine || entry.medicine_name ||
                entry.item_description || entry.description || 'Medicine item',
            quantity: entry.quantity !== undefined ? entry.quantity : entry.qty,
            hospital_rate: entry.hospital_rate !== undefined
                ? entry.hospital_rate
                : (entry.hospitalRate !== undefined ? entry.hospitalRate : entry.unit_price),
            unit: entry.unit || entry.pricing_unit || null,
            nppa_rate: entry.nppa_rate !== undefined
                ? entry.nppa_rate
                : (entry.nppaRate !== undefined ? entry.nppaRate : null),
            price_difference: entry.price_difference !== undefined
                ? entry.price_difference
                : (entry.priceDifference !== undefined ? entry.priceDifference : null),
            difference_confirmed: Boolean(entry.difference_confirmed || entry.differenceConfirmed),
            status: entry.status || 'Needs verification',
            explanation: entry.explanation || '',
            source_reference: entry.source_reference || entry.sourceReference || null,
            source_url: entry.source_url || entry.sourceUrl || null
        };
    });
    var extractedItems = result.items || result.extracted_items || [];
    var represented = Object.create(null);
    entries.forEach(function(entry) {
        var name = String(entry.medicine || entry.item_description || entry.description || '');
        represented[name] = (represented[name] || 0) + 1;
    });
    extractedItems.forEach(function(item) {
        var category = String(item.category || item.Category || item.item_category || item.itemCategory || '')
            .trim().toLowerCase();
        if (category !== 'medicine') {
            return;
        }
        var name = String(item.item_description || item.description || 'Medicine item');
        if (represented[name]) {
            represented[name] -= 1;
            return;
        }
        entries.push({
            medicine: name,
            quantity: item.quantity,
            hospital_rate: item.unit_price,
            nppa_rate: null,
            price_difference: null,
            difference_confirmed: false,
            status: 'Needs verification',
            explanation: 'The API did not return a price result for this extracted medicine item.'
        });
    });
    if (entries.length === 0) {
        var emptyMessage = document.createElement('p');
        emptyMessage.className = 'medicine-price-note';
        emptyMessage.textContent = 'No medicine items were extracted from this bill.';
        section.appendChild(emptyMessage);
    } else {
        var tableWrap = document.createElement('div');
        tableWrap.className = 'results-table-wrap medicine-price-table-wrap';
        var table = document.createElement('table');
        table.className = 'results-table medicine-price-table';
        var thead = document.createElement('thead');
        var headerRow = document.createElement('tr');
        [
            'Medicine',
            'Quantity',
            'Hospital Rate',
            'NPPA Rate',
            'Price Difference',
            'Status'
        ].forEach(function(label) {
            var th = document.createElement('th');
            th.textContent = label;
            headerRow.appendChild(th);
        });
        thead.appendChild(headerRow);
        table.appendChild(thead);

        var tbody = document.createElement('tbody');
        entries.forEach(function(entry) {
            var row = document.createElement('tr');
            var unitSuffix = entry.unit ? ' / ' + entry.unit : '';
            var hospitalRate = formatNppaMoney(entry.hospital_rate);
            var nppaRate = entry.nppa_rate === null
                ? (entry.status === 'Price unavailable'
                    ? 'Price unavailable'
                    : 'Needs verification')
                : formatNppaMoney(entry.nppa_rate) + unitSuffix;
            var difference;
            if (entry.price_difference === null) {
                difference = entry.status === 'Price unavailable'
                    ? 'Price unavailable'
                    : (entry.status === 'Not applicable'
                        ? 'Not applicable'
                        : 'Needs verification');
            } else {
                difference = formatNppaMoney(entry.price_difference) +
                    unitSuffix +
                    (entry.difference_confirmed ? '' : ' (unconfirmed)');
            }

            [
                entry.medicine || entry.medicine_name || entry.item_description || 'Medicine item',
                entry.quantity,
                hospitalRate === 'Price unavailable'
                    ? hospitalRate
                    : hospitalRate + unitSuffix,
                nppaRate,
                difference
            ].forEach(function(value) {
                var td = document.createElement('td');
                td.textContent = value;
                row.appendChild(td);
            });

            var statusCell = document.createElement('td');
            var status = document.createElement('strong');
            status.className = 'medicine-price-status';
            if (entry.status === 'Needs verification') {
                status.classList.add('status-needs-verification');
            } else if (entry.status === 'Price unavailable') {
                status.classList.add('status-price-unavailable');
            } else if (entry.status === 'Confirmed over ceiling') {
                status.classList.add('status-confirmed-over');
            } else if (entry.status === 'Within NPPA ceiling') {
                status.classList.add('status-within-ceiling');
            }
            status.textContent = entry.status;
            statusCell.appendChild(status);
            if (entry.explanation || entry.source_url) {
                var medicineDetails = document.createElement('details');
                medicineDetails.className = 'price-view-details';
                var medicineSummary = document.createElement('summary');
                medicineSummary.textContent = 'View Details';
                medicineDetails.appendChild(medicineSummary);
                if (entry.explanation) {
                    var explanation = document.createElement('p');
                    explanation.textContent = entry.explanation;
                    medicineDetails.appendChild(explanation);
                }
                if (entry.source_url) {
                    var source = document.createElement('a');
                    source.href = entry.source_url;
                    source.target = '_blank';
                    source.rel = 'noopener noreferrer';
                    source.textContent = entry.source_reference || 'Government source';
                    medicineDetails.appendChild(source);
                }
                statusCell.appendChild(medicineDetails);
            }
            row.appendChild(statusCell);
            tbody.appendChild(row);
        });
        table.appendChild(tbody);
        tableWrap.appendChild(table);
        section.appendChild(tableWrap);
    }

    var reference = document.createElement('details');
    reference.className = 'price-view-details medicine-price-reference';
    var referenceSummary = document.createElement('summary');
    referenceSummary.textContent = 'View Details';
    reference.appendChild(referenceSummary);
    var referenceText = document.createElement('p');
    referenceText.appendChild(document.createTextNode(
        'Ceiling rates effective 1 April 2026; excludes applicable GST. '
    ));
    var referenceLink = document.createElement('a');
    referenceLink.href = result.nppa_notification_url ||
        'https://nppa.gov.in/storage/uploads/tender/0fd8be342c35d5a46a13b281cadc5e4f.pdf';
    referenceLink.target = '_blank';
    referenceLink.rel = 'noopener noreferrer';
    referenceLink.textContent = result.nppa_notification_reference ||
        'S.O. 1575(E), dated 25 March 2026';
    referenceText.appendChild(referenceLink);
    reference.appendChild(referenceText);
    section.appendChild(reference);

    var confirmedTotal = document.createElement('p');
    confirmedTotal.className = 'medicine-price-note';
    confirmedTotal.textContent = window.MediRightsI18n.t(
        'Confirmed NPPA overcharge (verified matches only): {amount}. Unverified differences are excluded.',
        { amount: formatNppaMoney(result.medicine_price_confirmed_overcharge_total) }
    );
    section.appendChild(confirmedTotal);

    return section;
}

function formatCGHSMoney(value) {
    if (value === null || value === undefined || value === '') {
        return 'Price unavailable';
    }
    var number = Number(value);
    if (!Number.isFinite(number)) {
        return 'Price unavailable';
    }
    return String.fromCharCode(0x20B9) + ' ' + number.toLocaleString('en-IN', {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2
    });
}

function renderCGHSPriceComparison(result) {
    var section = document.createElement('section');
    section.className = 'cghs-price-section';

    var heading = document.createElement('h3');
    heading.textContent = 'CGHS Price Comparison';
    section.appendChild(heading);

    var entries = Array.isArray(result.cghs_price_comparison)
        ? result.cghs_price_comparison
        : (Array.isArray(result.cghsPriceComparison)
            ? result.cghsPriceComparison
            : []);

    if (entries.length === 0) {
        var empty = document.createElement('p');
        empty.className = 'cghs-price-note';
        empty.textContent = 'No hospital tests were extracted for CGHS comparison.';
        section.appendChild(empty);
        return section;
    }

    var wrap = document.createElement('div');
    wrap.className = 'results-table-wrap cghs-price-table-wrap';
    var table = document.createElement('table');
    table.className = 'results-table cghs-price-table';
    var head = document.createElement('thead');
    var header = document.createElement('tr');
    [
        'Test name',
        'Hospital price',
        'CGHS reference rate or range',
        'Status',
        'Government source'
    ].forEach(function(label) {
        var cell = document.createElement('th');
        cell.textContent = label;
        header.appendChild(cell);
    });
    head.appendChild(header);
    table.appendChild(head);

    var body = document.createElement('tbody');
    entries.forEach(function(entry) {
        var row = document.createElement('tr');
        var low = entry.cghs_reference_min;
        var high = entry.cghs_reference_max;
        var referenceRate;
        if (entry.status === 'Price unavailable') {
            referenceRate = 'Price unavailable';
        } else if (low !== null && low !== undefined &&
                   high !== null && high !== undefined) {
            referenceRate = Number(low) === Number(high)
                ? formatCGHSMoney(low)
                : formatCGHSMoney(low) + ' - ' + formatCGHSMoney(high);
            if (entry.unit) {
                referenceRate += ' / ' + entry.unit;
            }
        } else {
            referenceRate = entry.cghs_reference_rate || 'Needs verification';
        }

        [
            entry.test_name || entry.test || 'Hospital test',
            formatCGHSMoney(entry.hospital_price) + (entry.unit ? ' / ' + entry.unit : ''),
            referenceRate
        ].forEach(function(value) {
            var cell = document.createElement('td');
            cell.textContent = value;
            row.appendChild(cell);
        });

        var statusCell = document.createElement('td');
        var badge = document.createElement('span');
        badge.className = 'cghs-price-status';
        if (entry.status === 'Price unavailable') {
            badge.classList.add('cghs-status-unavailable');
        } else if (entry.status === 'Needs verification') {
            badge.classList.add('cghs-status-review');
        } else {
            badge.classList.add('cghs-status-benchmark');
        }
        badge.textContent = entry.status || 'Needs verification';
        statusCell.appendChild(badge);
        if (entry.explanation) {
            var cghsDetails = document.createElement('details');
            cghsDetails.className = 'price-view-details';
            var cghsSummary = document.createElement('summary');
            cghsSummary.textContent = 'View Details';
            cghsDetails.appendChild(cghsSummary);
            var explanation = document.createElement('p');
            explanation.textContent = entry.explanation;
            cghsDetails.appendChild(explanation);
            statusCell.appendChild(cghsDetails);
        }
        row.appendChild(statusCell);

        var sourceCell = document.createElement('td');
        var sources = Array.isArray(entry.government_sources)
            ? entry.government_sources
            : [];
        if (sources.length === 0) {
            sourceCell.textContent = 'Source unavailable';
        } else {
            var sourceDetails = document.createElement('details');
            sourceDetails.className = 'price-view-details';
            var sourceSummary = document.createElement('summary');
            sourceSummary.textContent = 'View Details';
            sourceDetails.appendChild(sourceSummary);
            var sourceList = document.createElement('ul');
            sourceList.className = 'price-details-list';
            sources.forEach(function(source) {
                var sourceItem = document.createElement('li');
                if (source.url) {
                    var link = document.createElement('a');
                    link.href = source.url;
                    link.target = '_blank';
                    link.rel = 'noopener noreferrer';
                    link.textContent = source.name || 'Government source';
                    sourceItem.appendChild(link);
                } else {
                    sourceItem.textContent = source.name || 'Government source';
                }
                sourceList.appendChild(sourceItem);
            });
            sourceDetails.appendChild(sourceList);
            sourceCell.appendChild(sourceDetails);
        }
        row.appendChild(sourceCell);
        body.appendChild(row);
    });
    table.appendChild(body);
    wrap.appendChild(table);
    section.appendChild(wrap);

    var note = document.createElement('p');
    note.className = 'cghs-price-note';
    note.textContent =
        'CGHS rates are benchmarks. A price difference is not confirmed unless city tier and hospital accreditation applicability are established.';
    section.appendChild(note);
    return section;
}

function normalizePatientServiceName(value) {
    return String(value || '')
        .toLocaleLowerCase()
        .replace(/[\u2010-\u2015\-_/.,()]+/g, ' ')
        .replace(/\s+/g, ' ')
        .trim();
}

function patientVerificationUnit(item) {
    var rawUnit = item.unit || item.quantity_unit || item.quantityUnit ||
        item.unit_of_measure || item.unitOfMeasure || item.uom || '';
    var label = String(rawUnit).trim();
    if (!label) {
        return { key: 'unspecified', label: '' };
    }

    var normalized = label.toLocaleLowerCase().replace(/[.,]/g, '').replace(/\s+/g, ' ');
    var compatibleUnits = {
        d: 'day', day: 'day', days: 'day',
        hr: 'hour', hrs: 'hour', hour: 'hour', hours: 'hour',
        no: 'unit', nos: 'unit', each: 'unit', unit: 'unit', units: 'unit',
        test: 'test', tests: 'test',
        scan: 'scan', scans: 'scan',
        visit: 'visit', visits: 'visit',
        session: 'session', sessions: 'session'
    };
    return {
        key: compatibleUnits[normalized] || normalized,
        label: label
    };
}

function patientVerificationService(item) {
    var description = String(
        item.item_description || item.description || ''
    ).trim();
    var category = String(
        item.category || item.Category || item.item_category || ''
    ).trim().toLocaleLowerCase();
    var quantity = Number(item.quantity);

    if (!description || !Number.isFinite(quantity) || quantity <= 0) {
        return null;
    }

    var excludedCategory = /\b(?:medicine|medication|drug|pharmacy|pharmaceutical|consumable|supplies?)\b/i;
    var excludedDescription = /\b(?:medicine|medication|drug|pharmacy|pharmaceutical|tablet|tab(?:let)?|capsule|caplet|syrup|vial|ampou?le|injectable|injection|ointment|drops?|consumable|supplies?|gloves?|masks?|syringes?|catheters?|cannulas?|needles?|gauze|cotton|iv set|infusion set|disposable|specimen container)\b/i;
    if (excludedCategory.test(category) || excludedDescription.test(description)) {
        return null;
    }

    var specificService = /\b(?:x[\s-]?ray|radiograph(?:y|s)?|mri|magnetic resonance|ct(?:\s+scan)?|computed tomography|ecg|ekg|electrocardiogram|echocardiogram|echo|ultrasound|sonograph(?:y|ic)?|cbc|complete blood count|blood\s+(?:test|count|profile|culture)|urine\s+(?:test|analysis|culture)|\btest\b|\bscan\b|icu|intensive care|room|ward|bed|stay|consult(?:ation)?|doctor|physician|visit|appointment|dialysis|physio(?:therapy)?|therapy|surgery|operation|procedure|ambulance|oxygen|ventilator|nursing|monitoring|endoscopy|colonoscopy|biopsy|radiotherapy|chemotherapy|rehabilitation|vaccination|immunization|transfusion|an[ae]esthesia|delivery|cataract|angioplasty|appendectomy|cesarean)\b/i;
    var genericAggregate = /^(?:(?:hospital|medical|emergency|radiology|pathology|laboratory|lab|diagnostic|diagnostics|investigation|procedure|service|department|dept|ward|room|icu|other|misc|miscellaneous|general)\s+)*(?:department|dept|charge|charges|fee|fees|total|subtotal|bill|amount|package|service|services)$/i;
    var hasDepartmentLabel = /\b(?:department|dept)\b/i.test(description);
    if (
        genericAggregate.test(description) ||
        (hasDepartmentLabel && !specificService.test(description))
    ) {
        return null;
    }

    var words = description.split(/\s+/).filter(function(word) {
        return word.length > 1;
    });
    if (!specificService.test(description) && words.length < 2) {
        return null;
    }

    return {
        description: description,
        normalizedName: normalizePatientServiceName(description),
        quantity: quantity,
        unit: patientVerificationUnit(item),
        pageNum: item.page_num,
        lineNum: item.line_num
    };
}

function addPatientVerificationQuantity(left, right) {
    return Number((left + right).toPrecision(15));
}

function buildPatientVerificationQuestions(items) {
    var groupsByKey = new Map();
    (Array.isArray(items) ? items : []).forEach(function(item) {
        var service = patientVerificationService(item);
        if (!service || !service.normalizedName) {
            return;
        }

        var key = service.normalizedName + '\u001f' + service.unit.key;
        var group = groupsByKey.get(key);
        if (!group) {
            group = {
                description: service.description,
                quantity: 0,
                unitLabel: service.unit.label,
                citations: []
            };
            groupsByKey.set(key, group);
        }
        group.quantity = addPatientVerificationQuantity(
            group.quantity,
            service.quantity
        );
        group.citations.push({
            pageNum: service.pageNum,
            lineNum: service.lineNum
        });
    });
    return Array.from(groupsByKey.values());
}

var PATIENT_VERIFICATION_TEXT = {
    "en": {
        "heading": "Patient Verification",
        "intro": "For each identifiable service, enter how many you remember receiving or choose I'm not sure. These answers do not change confirmed overcharges or bill calculations.",
        "empty": "No identifiable non-medicine services with a positive billed quantity were found in this bill.",
        "billed": "Billed Qty:",
        "citation": "Bill citation:",
        "question": "How many do you remember receiving?",
        "unsure": "I'm not sure",
        "verify": "Verify My Answers",
        "verifying": "Verifying...",
        "results": "Patient Verification Results",
        "servicesVerified": "Services verified",
        "possibleDiscrepancies": "Possible discrepancies",
        "potentialExtraCharges": "Potential extra charges",
        "unverifiedServices": "Unverified services",
        "ratesExcluded": "Potential charges exclude {count} possible discrepancies whose rates are unclear.",
        "service": "Service",
        "billedQty": "Billed Qty",
        "patientQty": "Patient Qty",
        "unitPrice": "Unit Price",
        "potentialCharge": "Potential Extra Charge",
        "status": "Status",
        "matched": "Matched",
        "possibleDiscrepancy": "Possible discrepancy",
        "clarification": "Needs clarification",
        "unverified": "Unverified",
        "rateUnclear": "Rate unclear",
        "notCalculated": "Rate unclear — not calculated",
        "separationNote": "Patient-reported differences are separate from confirmed overcharges and existing duplicate-charge findings.",
        "errorNegative": "Patient quantity cannot be negative. Enter zero or a positive quantity.",
        "errorInvalidQuantity": "Enter a valid patient quantity.",
        "errorGeneric": "Could not verify these answers. Please try again.",
        "page": "Page",
        "line": "Line"
    }
};

function patientVerificationText(language, key) {
    return PATIENT_VERIFICATION_TEXT.en[key] || key;
}

function patientVerificationErrorText(language, code) {
    var key = {
        negative_quantity: 'errorNegative',
        invalid_quantity: 'errorInvalidQuantity'
    }[code] || 'errorGeneric';
    return patientVerificationText(language, key);
}

function formatPatientVerificationMoney(value, language) {
    var amount = Number(value);
    if (!Number.isFinite(amount)) {
        return patientVerificationText(language, 'rateUnclear');
    }
    return '\u20b9' + amount.toLocaleString('en-IN', {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2
    });
}

function renderPatientVerificationResults(container, data, language) {
    container.replaceChildren();
    var strings = PATIENT_VERIFICATION_TEXT[language] || PATIENT_VERIFICATION_TEXT.en;
    var summary = data.summary || {};

    var heading = document.createElement('h4');
    heading.className = 'patient-verification-results-heading';
    heading.textContent = strings.results;
    container.appendChild(heading);

    var summaryCards = document.createElement('div');
    summaryCards.className = 'patient-verification-summary';
    var summaryEntries = [
        ['servicesVerified', summary.services_verified || 0],
        ['possibleDiscrepancies', summary.possible_discrepancies || 0],
        ['potentialExtraCharges', formatPatientVerificationMoney(
            summary.potential_extra_charge_total || '0',
            language
        )],
        ['unverifiedServices', summary.unverified_services || 0]
    ];
    summaryEntries.forEach(function(entry, index) {
        var card = document.createElement('article');
        card.className = 'patient-verification-summary-card';
        if (index === 2) {
            card.classList.add('is-potential');
        }
        var label = document.createElement('span');
        label.textContent = strings[entry[0]];
        var value = document.createElement('strong');
        value.textContent = String(entry[1]);
        card.appendChild(label);
        card.appendChild(value);
        if (
            index === 2 &&
            Number(summary.unpriced_possible_discrepancies || 0) > 0
        ) {
            var rateNote = document.createElement('small');
            rateNote.textContent = strings.ratesExcluded.replace(
                '{count}',
                String(summary.unpriced_possible_discrepancies)
            );
            card.appendChild(rateNote);
        }
        summaryCards.appendChild(card);
    });
    container.appendChild(summaryCards);

    var tableWrap = document.createElement('div');
    tableWrap.className = 'patient-verification-results-table-wrap';
    var table = document.createElement('table');
    table.className = 'patient-verification-results-table';
    var head = document.createElement('thead');
    var headerRow = document.createElement('tr');
    [
        'service',
        'billedQty',
        'patientQty',
        'unitPrice',
        'potentialCharge',
        'status'
    ].forEach(function(key) {
        var cell = document.createElement('th');
        cell.textContent = strings[key];
        headerRow.appendChild(cell);
    });
    head.appendChild(headerRow);
    table.appendChild(head);

    var body = document.createElement('tbody');
    (Array.isArray(data.results) ? data.results : []).forEach(function(result) {
        var row = document.createElement('tr');
        var statusKey = 'unverified';
        var statusClass = 'patient-status-unverified';
        if (result.status === 'Matched') {
            statusKey = 'matched';
            statusClass = 'patient-status-matched';
        } else if (result.status === 'Possible discrepancy') {
            statusKey = 'possibleDiscrepancy';
            statusClass = 'patient-status-discrepancy';
        } else if (result.status === 'Needs clarification') {
            statusKey = 'clarification';
            statusClass = 'patient-status-clarification';
        }

        [
            result.service || '',
            result.billed_quantity || '0',
            result.patient_quantity === null || result.patient_quantity === undefined
                ? '\u2014'
                : String(result.patient_quantity),
            result.unit_price === null || result.unit_price === undefined
                ? strings.rateUnclear
                : formatPatientVerificationMoney(result.unit_price, language),
            result.potential_extra_charge === null ||
                result.potential_extra_charge === undefined
                ? (
                    result.status === 'Unverified'
                        ? '\u2014'
                        : strings.notCalculated
                )
                : formatPatientVerificationMoney(
                    result.potential_extra_charge,
                    language
                )
        ].forEach(function(value) {
            var cell = document.createElement('td');
            cell.textContent = value;
            row.appendChild(cell);
        });

        var statusCell = document.createElement('td');
        var badge = document.createElement('span');
        badge.className = 'patient-verification-status ' + statusClass;
        badge.textContent = strings[statusKey];
        statusCell.appendChild(badge);
        row.appendChild(statusCell);
        body.appendChild(row);
    });
    table.appendChild(body);
    tableWrap.appendChild(table);
    container.appendChild(tableWrap);

    var separationNote = document.createElement('p');
    separationNote.className = 'patient-verification-separation-note';
    separationNote.textContent = strings.separationNote;
    container.appendChild(separationNote);
}

function renderPatientVerification(items, auditReference) {
    var section = document.createElement('section');
    section.className = 'patient-verification-section';
    section.setAttribute('aria-labelledby', 'patient-verification-heading');

    var language = 'en';
    var state = { response: null, errorCode: '' };
    var strings = PATIENT_VERIFICATION_TEXT.en;
    var questions = buildPatientVerificationQuestions(items);
    var questionControls = [];

    var header = document.createElement('div');
    header.className = 'patient-verification-header';
    var heading = document.createElement('h3');
    heading.id = 'patient-verification-heading';
    heading.textContent = strings.heading;
    header.appendChild(heading);

    section.appendChild(header);

    var intro = document.createElement('p');
    intro.className = 'patient-verification-intro';
    section.appendChild(intro);

    var questionList = document.createElement('div');
    questionList.className = 'patient-verification-list';
    questions.forEach(function(question, index) {
        var card = document.createElement('article');
        card.className = 'patient-verification-question';

        var serviceName = document.createElement('h4');
        serviceName.textContent = question.description;
        card.appendChild(serviceName);

        var billedQuantity = document.createElement('p');
        billedQuantity.className = 'patient-verification-billed';
        card.appendChild(billedQuantity);

        var citationList = document.createElement('p');
        citationList.className = 'patient-verification-citations';
        card.appendChild(citationList);

        var answerId = 'patient-verification-answer-' + index;
        var answerLabel = document.createElement('label');
        answerLabel.className = 'patient-verification-answer-label';
        answerLabel.htmlFor = answerId;
        var answerPrompt = document.createElement('span');
        answerLabel.appendChild(answerPrompt);

        var answerInput = document.createElement('input');
        answerInput.type = 'number';
        answerInput.id = answerId;
        answerInput.name = 'remembered-service-quantity-' + index;
        answerInput.className = 'patient-verification-answer';
        answerInput.min = '0';
        answerInput.step = 'any';
        answerInput.inputMode = 'decimal';
        answerLabel.appendChild(answerInput);
        card.appendChild(answerLabel);

        var unsureLabel = document.createElement('label');
        unsureLabel.className = 'patient-verification-unsure';
        var unsureInput = document.createElement('input');
        unsureInput.type = 'checkbox';
        unsureInput.name = 'remembered-service-unsure-' + index;
        unsureInput.addEventListener('change', function() {
            answerInput.disabled = unsureInput.checked;
            if (unsureInput.checked) {
                answerInput.value = '';
            }
        });
        unsureLabel.appendChild(unsureInput);
        var unsureText = document.createElement('span');
        unsureLabel.appendChild(unsureText);
        card.appendChild(unsureLabel);
        questionList.appendChild(card);

        questionControls.push({
            question: question,
            billedQuantity: billedQuantity,
            citationList: citationList,
            answerPrompt: answerPrompt,
            answerInput: answerInput,
            unsureText: unsureText,
            unsureInput: unsureInput
        });
    });
    section.appendChild(questionList);

    var emptyMessage = document.createElement('p');
    emptyMessage.className = 'patient-verification-empty';
    emptyMessage.hidden = questions.length !== 0;
    section.appendChild(emptyMessage);

    var verifyButton = document.createElement('button');
    verifyButton.type = 'button';
    verifyButton.className = 'complaint-button patient-verification-verify';
    verifyButton.hidden = questions.length === 0;
    verifyButton.disabled = questions.length === 0 || !auditReference;
    section.appendChild(verifyButton);

    var errorMessage = document.createElement('p');
    errorMessage.className = 'patient-verification-error';
    errorMessage.setAttribute('role', 'alert');
    errorMessage.hidden = true;
    section.appendChild(errorMessage);

    var resultsContainer = document.createElement('div');
    resultsContainer.className = 'patient-verification-results';
    resultsContainer.hidden = true;
    section.appendChild(resultsContainer);

    function updateLanguage(nextLanguage) {
        language = ['en', 'kn', 'hi'].indexOf(nextLanguage) !== -1
            ? nextLanguage
            : 'en';
        strings = PATIENT_VERIFICATION_TEXT.en;
        heading.textContent = strings.heading;
        intro.textContent = strings.intro;
        emptyMessage.textContent = strings.empty;
        verifyButton.textContent = strings.verify;

        questionControls.forEach(function(control) {
            control.billedQuantity.textContent = strings.billed + ' ' +
                String(control.question.quantity) +
                (control.question.unitLabel ? ' ' + control.question.unitLabel : '');
            control.citationList.textContent = strings.citation + ' ' +
                control.question.citations.map(function(citation) {
                    if (citation.pageNum !== undefined && citation.lineNum !== undefined) {
                        return strings.page + ' ' + citation.pageNum + ', ' + strings.line + ' ' + citation.lineNum;
                    }
                    return 'Citation unavailable';
                }).join('; ');
            control.answerPrompt.textContent = strings.question;
            control.answerInput.setAttribute(
                'aria-label',
                strings.question + ' ' + control.question.description
            );
            control.unsureText.textContent = strings.unsure;
        });

        if (state.errorCode) {
            errorMessage.textContent = patientVerificationErrorText(
                language,
                state.errorCode
            );
            errorMessage.hidden = false;
        }
        if (state.response) {
            renderPatientVerificationResults(
                resultsContainer,
                state.response,
                language
            );
            resultsContainer.hidden = false;
        }
    }

    function showError(code) {
        state.errorCode = code || 'verification_failed';
        errorMessage.textContent = patientVerificationErrorText(language, state.errorCode);
        errorMessage.hidden = false;
    }

    verifyButton.addEventListener('click', async function() {
        errorMessage.hidden = true;
        state.errorCode = '';
        for (var index = 0; index < questionControls.length; index++) {
            var control = questionControls[index];
            var rawQuantity = control.answerInput.value.trim();
            if (
                rawQuantity !== '' &&
                (!Number.isFinite(control.answerInput.valueAsNumber) ||
                 control.answerInput.valueAsNumber < 0)
            ) {
                showError(
                    control.answerInput.valueAsNumber < 0
                        ? 'negative_quantity'
                        : 'invalid_quantity'
                );
                control.answerInput.focus();
                return;
            }
        }

        verifyButton.disabled = true;
        verifyButton.textContent = strings.verifying;
        try {
            var csrfToken = window.authCsrfToken || '';
            if (!csrfToken) {
                var authResponse = await fetch('/auth/status', {
                    method: 'GET',
                    headers: { 'Accept': 'application/json' }
                });
                var authData = await readJsonResponse(authResponse);
                csrfToken = authData.csrf_token || '';
                window.authCsrfToken = csrfToken;
            }
            if (!csrfToken) {
                showError('invalid_csrf');
                return;
            }

            var answers = questionControls.map(function(control) {
                var rawQuantity = control.answerInput.value.trim();
                return {
                    citations: control.question.citations.map(function(citation) {
                        return {
                            page_num: citation.pageNum,
                            line_num: citation.lineNum
                        };
                    }),
                    patient_quantity: (
                        control.unsureInput.checked || rawQuantity === ''
                            ? null
                            : rawQuantity
                    ),
                    unsure: control.unsureInput.checked
                };
            });
            var response = await fetch('/patient-verification/verify', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    csrf_token: csrfToken,
                    audit_reference: auditReference,
                    answers: answers
                })
            });
            state.response = await readJsonResponse(response);
            state.errorCode = '';
            renderPatientVerificationResults(
                resultsContainer,
                state.response,
                language
            );
            resultsContainer.hidden = false;
        } catch (error) {
            showError(error.code || 'verification_failed');
        } finally {
            verifyButton.disabled = !auditReference;
            verifyButton.textContent = strings.verify;
        }
    });

    window.patientVerificationLanguageUpdater = updateLanguage;
    updateLanguage(window.MediRightsI18n
        ? window.MediRightsI18n.getLanguage()
        : language);
    return section;
}

function renderExtractedBill(result, container) {
    var metadata = document.createElement('div');
    metadata.className = 'extraction-summary';

    var metadataItems = [
        ['Patient', result.patient_name || 'Not found'],
        ['Bill number', result.bill_no || 'Not found'],
        ['Bill date', result.bill_date || 'Not found'],
        ['Total billed', formatCurrency(result.total_billed_amount)],
        ['Items extracted', result.extracted_items_count]
    ];

    metadataItems.forEach(function(entry) {
        var metric = document.createElement('div');
        metric.className = 'extraction-metric';
        var label = document.createElement('span');
        label.textContent = entry[0];
        var value = document.createElement('strong');
        value.textContent = entry[1];
        metric.appendChild(label);
        metric.appendChild(value);
        metadata.appendChild(metric);
    });

    var verification = document.createElement('div');
    verification.className = 'total-verification';
    var verificationItems = [
        ['Hospital Bill Total', result.hospital_bill_total],
        ['Calculated Total', result.calculated_total],
        ['Unexplained Difference', result.unexplained_difference]
    ];
    verificationItems.forEach(function(entry, index) {
        var card = document.createElement('div');
        card.className = 'verification-card';
        if (result.verification_status === 'match') {
            card.classList.add('verification-match');
        } else if (
            result.verification_status === 'discrepancy' &&
            index === 2
        ) {
            card.classList.add('verification-discrepancy');
        } else {
            card.classList.add('verification-unavailable');
        }
        var label = document.createElement('span');
        label.textContent = entry[0];
        var value = document.createElement('strong');
        value.textContent = entry[1] === null || entry[1] === undefined
            ? 'Unable to verify'
            : formatCurrency(entry[1]);
        card.appendChild(label);
        card.appendChild(value);
        verification.appendChild(card);
    });

    var tableWrap = document.createElement('div');
    tableWrap.className = 'results-table-wrap';
    var table = document.createElement('table');
    table.className = 'results-table bill-items-table';
    var thead = document.createElement('thead');
    var headerRow = document.createElement('tr');
    [
        'Item description',
        'Category',
        'Qty',
        'Unit price',
        'Total price',
        'Citation'
    ].forEach(function(label) {
        var th = document.createElement('th');
        th.textContent = label;
        headerRow.appendChild(th);
    });
    thead.appendChild(headerRow);
    table.appendChild(thead);

    var tbody = document.createElement('tbody');
    (result.items || []).forEach(function(item) {
        var row = document.createElement('tr');
        if (item.possible_duplicate) {
            row.classList.add('duplicate-row');
        }
        [
            item.item_description,
            item.category,
            item.quantity,
            formatCurrency(item.unit_price),
            formatCurrency(item.total_price),
            'Page ' + item.page_num + ', Line ' + item.line_num
        ].forEach(function(value) {
            var td = document.createElement('td');
            td.textContent = value;
            row.appendChild(td);
        });
        tbody.appendChild(row);
    });
    table.appendChild(tbody);
    tableWrap.appendChild(table);

    var patientVerificationSection = renderPatientVerification(
        result.items || [],
        result.patient_verification_reference
    );
    var complaintSection = renderComplaintGenerator(result);

    var medicinePriceSection = renderMedicinePriceVerification(result);
    var cghsPriceSection = renderCGHSPriceComparison(result);
    var auditReportSection = renderAuditReportDownload(result);

    var duplicateSection = document.createElement('section');
    duplicateSection.className = 'duplicate-section';
    var duplicateHeading = document.createElement('h3');
    duplicateHeading.textContent = 'Duplicate Charges';
    duplicateSection.appendChild(duplicateHeading);

    var duplicates = result.duplicate_charges || [];
    if (duplicates.length === 0) {
        var emptyMessage = document.createElement('p');
        emptyMessage.className = 'duplicate-empty';
        emptyMessage.textContent = 'No duplicate charges detected';
        duplicateSection.appendChild(emptyMessage);
    } else {
        var duplicateTableWrap = document.createElement('div');
        duplicateTableWrap.className = 'results-table-wrap';
        var duplicateTable = document.createElement('table');
        duplicateTable.className = 'results-table duplicate-table';
        var duplicateHead = document.createElement('thead');
        var duplicateHeader = document.createElement('tr');
        ['Item', 'Repeated count', 'Amount', 'Page/line citations']
            .forEach(function(label) {
                var th = document.createElement('th');
                th.textContent = label;
                duplicateHeader.appendChild(th);
            });
        duplicateHead.appendChild(duplicateHeader);
        duplicateTable.appendChild(duplicateHead);

        var duplicateBody = document.createElement('tbody');
        duplicates.forEach(function(entry) {
            var row = document.createElement('tr');
            row.className = 'duplicate-row';
            var citations = entry.citations.map(function(citation) {
                return 'Page ' + citation.page_num +
                    ', Line ' + citation.line_num;
            }).join('; ');
            [
                entry.item_name,
                entry.repeated_count,
                formatCurrency(entry.amount),
                citations
            ].forEach(function(value) {
                var td = document.createElement('td');
                td.textContent = value;
                row.appendChild(td);
            });
            duplicateBody.appendChild(row);
        });
        duplicateTable.appendChild(duplicateBody);
        duplicateTableWrap.appendChild(duplicateTable);
        duplicateSection.appendChild(duplicateTableWrap);
    }

    container.replaceChildren(
        metadata,
        verification,
        medicinePriceSection,
        cghsPriceSection,
        duplicateSection,
        tableWrap,
        auditReportSection,
        patientVerificationSection,
        complaintSection
    );
}

function renderAuditReportDownload(result) {
    var section = document.createElement('section');
    section.className = 'audit-report-generator';
    var heading = document.createElement('h3');
    heading.textContent = 'Download Audit Report';
    section.appendChild(heading);

    var intro = document.createElement('p');
    intro.className = 'audit-report-intro';
    intro.textContent =
        'Download the complete MediRights audit report with all citations and government sources.';
    section.appendChild(intro);

    var label = document.createElement('label');
    label.className = 'audit-report-label';
    label.textContent = 'Hospital name';
    var hospitalInput = document.createElement('input');
    hospitalInput.type = 'text';
    hospitalInput.className = 'complaint-input';
    hospitalInput.value = result.hospital_name || '';
    hospitalInput.placeholder = 'Enter hospital name';
    label.appendChild(hospitalInput);
    section.appendChild(label);

    var button = document.createElement('button');
    button.type = 'button';
    button.className = 'complaint-button';
    button.textContent = 'Download Audit Report PDF';
    section.appendChild(button);

    button.addEventListener('click', async function() {
        button.disabled = true;
        try {
            var response = await fetch('/audit-report/pdf', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    details: {
                        patient_name: result.patient_name || '',
                        hospital_name: hospitalInput.value.trim(),
                        bill_no: result.bill_no || '',
                        bill_date: result.bill_date || ''
                    },
                    audit_result: window.latestAuditResult || result
                })
            });
            var contentType = response.headers.get('content-type') || '';
            if (!response.ok || !contentType.includes('application/pdf')) {
                var errorData = await readJsonResponse(response);
                throw new Error(errorData.error || 'Could not create audit report.');
            }
            var blob = await response.blob();
            var link = document.createElement('a');
            link.href = URL.createObjectURL(blob);
            link.download = 'MediRights_Audit_Report.pdf';
            document.body.appendChild(link);
            link.click();
            link.remove();
            URL.revokeObjectURL(link.href);
        } catch (error) {
            var errorMessage = document.createElement('p');
            errorMessage.className = 'audit-report-error';
            errorMessage.textContent = error.message;
            section.appendChild(errorMessage);
        } finally {
            button.disabled = false;
        }
    });

    return section;
}

function renderComplaintGenerator(result) {
    var section = document.createElement('section');
    section.className = 'complaint-generator';
    var heading = document.createElement('h3');
    heading.textContent = 'Generate Complaint Letter';
    section.appendChild(heading);

    var intro = document.createElement('p');
    intro.className = 'complaint-intro';
    intro.textContent =
        'Review and edit missing details, preview the letter, then download a PDF.';
    section.appendChild(intro);

    var fields = document.createElement('div');
    fields.className = 'complaint-fields';
    var fieldValues = [
        ['patient_name', 'Patient name', result.patient_name || ''],
        ['hospital_name', 'Hospital name', ''],
        ['bill_no', 'Bill number', result.bill_no || ''],
        ['bill_date', 'Bill date', result.bill_date || '']
    ];
    fieldValues.forEach(function(entry) {
        var label = document.createElement('label');
        label.textContent = entry[1];
        var input = document.createElement('input');
        input.type = 'text';
        input.name = entry[0];
        input.value = entry[2];
        input.className = 'complaint-input';
        label.appendChild(input);
        fields.appendChild(label);
    });
    section.appendChild(fields);

    var actions = document.createElement('div');
    actions.className = 'complaint-actions';
    var previewButton = document.createElement('button');
    previewButton.type = 'button';
    previewButton.className = 'complaint-button';
    previewButton.textContent = 'Generate Complaint Letter';
    var downloadButton = document.createElement('button');
    downloadButton.type = 'button';
    downloadButton.className = 'complaint-button complaint-button-secondary';
    downloadButton.textContent = 'Download Complaint PDF';
    downloadButton.disabled = true;
    var saveButton = document.createElement('button');
    saveButton.type = 'button';
    saveButton.className = 'complaint-button complaint-button-secondary';
    saveButton.textContent = 'Save to My Complaints';
    saveButton.disabled = true;
    actions.appendChild(previewButton);
    actions.appendChild(downloadButton);
    actions.appendChild(saveButton);
    section.appendChild(actions);

    var saveStatus = document.createElement('p');
    saveStatus.className = 'complaint-save-status';
    saveStatus.setAttribute('role', 'status');
    saveStatus.setAttribute('aria-live', 'polite');
    saveStatus.hidden = true;
    section.appendChild(saveStatus);

    var preview = document.createElement('textarea');
    preview.className = 'complaint-preview';
    preview.rows = 18;
    preview.readOnly = true;
    preview.placeholder = 'The complaint preview will appear here.';
    section.appendChild(preview);

    var demoPanel = document.createElement('section');
    demoPanel.className = 'complaint-demo-panel';
    demoPanel.hidden = true;
    var demoHeading = document.createElement('h4');
    demoHeading.textContent = 'Submit Complaint (Demo)';
    demoPanel.appendChild(demoHeading);
    var demoNotice = document.createElement('p');
    demoNotice.className = 'complaint-demo-notice';
    demoNotice.textContent =
        'Demo Mode only. This saves a local tracking record and does not contact the hospital, NPPA or any government service.';
    demoPanel.appendChild(demoNotice);

    var destinationFieldset = document.createElement('fieldset');
    destinationFieldset.className = 'complaint-demo-destinations';
    var destinationLegend = document.createElement('legend');
    destinationLegend.textContent = 'Choose a demo destination';
    destinationFieldset.appendChild(destinationLegend);
    var demoDestinations = [
        'Hospital Billing Department',
        'NPPA',
        'National Consumer Helpline'
    ];
    demoDestinations.forEach(function(destination, index) {
        var label = document.createElement('label');
        label.className = 'complaint-demo-destination';
        var input = document.createElement('input');
        input.type = 'radio';
        input.name = 'demo-complaint-destination';
        input.value = destination;
        input.checked = index === 0;
        label.appendChild(input);
        var destinationText = document.createElement('span');
        destinationText.textContent = destination;
        label.appendChild(destinationText);
        destinationFieldset.appendChild(label);
    });
    demoPanel.appendChild(destinationFieldset);

    var demoButton = document.createElement('button');
    demoButton.type = 'button';
    demoButton.className = 'complaint-button complaint-demo-submit';
    demoButton.textContent = 'Submit Complaint (Demo)';
    demoButton.disabled = true;
    demoPanel.appendChild(demoButton);
    var demoStatus = document.createElement('p');
    demoStatus.className = 'complaint-save-status';
    demoStatus.setAttribute('role', 'status');
    demoStatus.setAttribute('aria-live', 'polite');
    demoStatus.hidden = true;
    demoPanel.appendChild(demoStatus);
    section.appendChild(demoPanel);

    function complaintPayload() {
        var details = {};
        fields.querySelectorAll('input').forEach(function(input) {
            details[input.name] = input.value.trim();
        });
        return {
            details: details,
            audit_result: window.latestAuditResult || result
        };
    }

    previewButton.addEventListener('click', async function() {
        previewButton.disabled = true;
        saveStatus.hidden = true;
        saveStatus.replaceChildren();
        saveStatus.className = 'complaint-save-status';
        demoPanel.hidden = true;
        demoButton.disabled = true;
        demoButton.textContent = 'Submit Complaint (Demo)';
        demoStatus.hidden = true;
        demoStatus.replaceChildren();
        preview.value = 'Preparing complaint preview...';
        try {
            var response = await fetch('/complaint-preview', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(complaintPayload())
            });
            var data = await readJsonResponse(response);
            preview.value = data.letter_text;
            downloadButton.disabled = false;
            saveButton.disabled = false;
            demoPanel.hidden = false;
            demoButton.disabled = false;
        } catch (error) {
            preview.value = error.message;
            downloadButton.disabled = true;
            saveButton.disabled = true;
        } finally {
            previewButton.disabled = false;
        }
    });

    downloadButton.addEventListener('click', async function() {
        downloadButton.disabled = true;
        try {
            var response = await fetch('/complaint/pdf', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(complaintPayload())
            });

            var contentType = response.headers.get('content-type') || '';
            if (!response.ok || !contentType.includes('application/pdf')) {
                var errorData = await readJsonResponse(response);
                throw new Error(errorData.error || 'Could not create PDF.');
            }
            var blob = await response.blob();
            var link = document.createElement('a');
            link.href = URL.createObjectURL(blob);
            link.download = 'MediRights_Complaint_Letter.pdf';
            document.body.appendChild(link);
            link.click();
            link.remove();
            URL.revokeObjectURL(link.href);
        } catch (error) {
            preview.value = error.message;
        } finally {
            downloadButton.disabled = false;
        }
    });

    saveButton.addEventListener('click', async function() {
        saveButton.disabled = true;
        saveButton.textContent = 'Saving...';
        saveStatus.hidden = true;
        saveStatus.replaceChildren();
        saveStatus.className = 'complaint-save-status';

        try {
            var csrfToken = window.authCsrfToken || '';
            if (!csrfToken) {
                var authResponse = await fetch('/auth/status', {
                    method: 'GET',
                    headers: { 'Accept': 'application/json' }
                });
                var authData = await readJsonResponse(authResponse);
                if (!authData.logged_in) {
                    throw new Error('Please log in to save a complaint.');
                }
                csrfToken = authData.csrf_token || '';
                window.authCsrfToken = csrfToken;
            }
            if (!csrfToken) {
                throw new Error('A security token is unavailable. Refresh the page and try again.');
            }

            var details = complaintPayload().details;
            var response = await fetch('/complaints/save', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    csrf_token: csrfToken,
                    hospital_name: details.hospital_name,
                    bill_number: details.bill_no,
                    complaint_letter: preview.value
                })
            });
            await readJsonResponse(response);

            saveStatus.classList.add('is-success');
            saveStatus.appendChild(document.createTextNode('Complaint saved successfully. '));
            var viewLink = document.createElement('a');
            viewLink.href = '/my-complaints';
            viewLink.textContent = 'View My Complaints';
            saveStatus.appendChild(viewLink);
            saveStatus.hidden = false;
            saveButton.textContent = 'Saved';
        } catch (error) {
            saveStatus.classList.add('is-error');
            saveStatus.textContent = error.message || 'Could not save the complaint. Please try again.';
            saveStatus.hidden = false;
            saveButton.disabled = false;
            saveButton.textContent = 'Save to My Complaints';
        }
    });

    demoButton.addEventListener('click', async function() {
        var selectedDestination = demoPanel.querySelector(
            'input[name="demo-complaint-destination"]:checked'
        );
        if (!selectedDestination) {
            demoStatus.className = 'complaint-save-status is-error';
            demoStatus.textContent = 'Choose a destination for this demo complaint.';
            demoStatus.hidden = false;
            return;
        }

        demoButton.disabled = true;
        demoButton.textContent = 'Submitting Demo...';
        demoStatus.hidden = true;
        demoStatus.replaceChildren();
        demoStatus.className = 'complaint-save-status';
        try {
            var csrfToken = window.authCsrfToken || '';
            if (!csrfToken) {
                var authResponse = await fetch('/auth/status', {
                    method: 'GET',
                    headers: { 'Accept': 'application/json' }
                });
                var authData = await readJsonResponse(authResponse);
                if (!authData.logged_in) {
                    throw new Error('Please log in before submitting a demo complaint.');
                }
                csrfToken = authData.csrf_token || '';
                window.authCsrfToken = csrfToken;
            }
            if (!csrfToken) {
                throw new Error('A security token is unavailable. Refresh the page and try again.');
            }

            var details = complaintPayload().details;
            var response = await fetch('/complaints/submit-demo', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    csrf_token: csrfToken,
                    hospital_name: details.hospital_name,
                    bill_number: details.bill_no,
                    complaint_letter: preview.value,
                    destination: selectedDestination.value
                })
            });
            var data = await readJsonResponse(response);
            demoStatus.classList.add('is-success');
            demoStatus.appendChild(document.createTextNode(
                'Demo complaint submitted. ID: ' + data.complaint_id +
                '. Status: ' + data.status + '. No complaint was sent. '
            ));
            var viewLink = document.createElement('a');
            viewLink.href = '/my-complaints';
            viewLink.textContent = 'View My Complaints';
            demoStatus.appendChild(viewLink);
            demoStatus.hidden = false;
            demoButton.textContent = 'Submitted in Demo Mode';
        } catch (error) {
            demoStatus.classList.add('is-error');
            demoStatus.textContent =
                error.message || 'Could not submit the demo complaint. Please try again.';
            demoStatus.hidden = false;
            demoButton.disabled = false;
            demoButton.textContent = 'Submit Complaint (Demo)';
        }
    });

    return section;
}

function formatCurrency(value) {
    var number = Number(value);
    if (!Number.isFinite(number)) {
        return 'Not found';
    }
    return '₹' + number.toLocaleString('en-IN', {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2
    });
}

// Export for inline HTML usage
window.handleAuditSubmit = handleAuditSubmit;