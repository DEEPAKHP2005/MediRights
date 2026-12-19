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
        throw new Error(
            data.error || data.message || "Server error"
        );
    }

    return data;
}
document.addEventListener('DOMContentLoaded', function() {
    updateAuthNavigation();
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
            alert('Please select a PDF, JPG, JPEG or PNG hospital bill.');
            clearSelection();
            return;
        }
        if (file.size > maxFileSize) {
            alert('The hospital bill must be 20 MB or smaller.');
            clearSelection();
            return;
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
            feedback.textContent = 'Demo Mode: status is now ' + data.status + '.';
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
        alert('Please select a hospital bill before running the audit.');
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
    confirmedTotal.textContent =
        'Confirmed NPPA overcharge (verified matches only): ' +
        formatNppaMoney(result.medicine_price_confirmed_overcharge_total) +
        '. Unverified differences are excluded.';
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