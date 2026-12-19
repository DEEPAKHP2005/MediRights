// MediRights - Frontend JavaScript

document.addEventListener('DOMContentLoaded', function() {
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
});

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

        if (!response.ok) {
            var errorData = await response.json();
            throw new Error(errorData.error || 'Extraction failed.');
        }

        var result = await response.json();
        renderExtractedBill(result, resultsContent);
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
    table.className = 'results-table';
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
        duplicateSection,
        tableWrap
    );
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