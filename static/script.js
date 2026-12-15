let clubMetadata = { domains: [], events: [], members: [] };
let searchDebounceTimer = null;

function escapeHtml(value) {
    if (value === null || value === undefined) return '';
    return String(value)
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#39;');
}

function getInitials(name) {
    return (name || '?')
        .split(' ')
        .filter(Boolean)
        .slice(0, 2)
        .map(part => part[0].toUpperCase())
        .join('');
}

async function initDashboard() {
    await loadMetadata();
    await fetchDuties();
}

async function loadMetadata() {
    try {
        const res = await fetch('/api/metadata');
        if (!res.ok) return;
        clubMetadata = await res.json();

        populateSelect('filter-domain', clubMetadata.domains, 'domain_id', 'domain_name', 'All Domains');
        populateSelect('filter-event', clubMetadata.events, 'event_id', 'event_name', 'All Events');

        if (document.getElementById('new-duty-event')) {
            populateSelect('new-duty-event', clubMetadata.events, 'event_id', 'event_name');
            let assignableDomains = clubMetadata.domains;
            if (userRole === 'Domain Head' && userDomainId) {
                assignableDomains = clubMetadata.domains.filter(d => d.domain_id === userDomainId);
            }
            populateSelect('new-duty-domain', assignableDomains, 'domain_id', 'domain_name');
            populateSelect('new-duty-assignee', clubMetadata.members, 'user_id', 'name');
        }
    } catch (err) {
        console.error('Failed to load metadata:', err);
    }
}

function populateSelect(elementId, items, valueKey, labelKey, defaultLabel = null) {
    const select = document.getElementById(elementId);
    if (!select) return;
    const prevValue = select.value;
    select.innerHTML = '';

    if (defaultLabel !== null) {
        const opt = document.createElement('option');
        opt.value = '';
        opt.textContent = defaultLabel;
        select.appendChild(opt);
    }

    items.forEach(item => {
        const opt = document.createElement('option');
        opt.value = item[valueKey];
        opt.textContent = item[labelKey];
        select.appendChild(opt);
    });

    if (prevValue) select.value = prevValue;
}

function buildDutyFilterParams() {
    const params = new URLSearchParams();
    const q = document.getElementById('filter-search')?.value.trim();
    const status = document.getElementById('filter-status')?.value;
    const domainId = document.getElementById('filter-domain')?.value;
    const eventId = document.getElementById('filter-event')?.value;
    const mine = document.getElementById('filter-mine')?.checked;
    const overdue = document.getElementById('filter-overdue')?.checked;

    if (q) params.set('q', q);
    if (status) params.set('status', status);
    if (domainId) params.set('domain_id', domainId);
    if (eventId) params.set('event_id', eventId);
    if (mine) params.set('mine', 'true');
    if (overdue) params.set('overdue', 'true');
    return params;
}

function debouncedFetchDuties() {
    clearTimeout(searchDebounceTimer);
    searchDebounceTimer = setTimeout(fetchDuties, 250);
}

async function fetchDuties() {
    try {
        const params = buildDutyFilterParams();
        const query = params.toString();
        const response = await fetch(`/get_duties${query ? '?' + query : ''}`);
        const duties = await response.json();

        if (response.ok) {
            renderDuties(duties);
            updateStats(duties);
        } else {
            showAlert(duties.error || 'Failed to fetch duties', 'danger');
        }
    } catch (error) {
        console.error('Error:', error);
        showAlert('An unexpected error occurred while loading duties.', 'danger');
    }
}

function updateStats(duties) {
    document.getElementById('total-duties-count').textContent = duties.length;
    document.getElementById('in-progress-count').textContent = duties.filter(d => d.status === 'In Progress').length;
    document.getElementById('completed-count').textContent = duties.filter(d => d.status === 'Completed').length;
    document.getElementById('attention-count').textContent = duties.filter(d => d.status === 'Blocked' || d.is_overdue).length;
}

function getStatusBadge(status) {
    switch (status) {
        case 'Completed':
            return { cls: 'bg-success', icon: 'fa-check-circle' };
        case 'In Progress':
            return { cls: 'bg-warning', icon: 'fa-spinner fa-spin' };
        case 'Blocked':
            return { cls: 'bg-danger', icon: 'fa-ban' };
        default:
            return { cls: 'bg-info', icon: 'fa-pause-circle' };
    }
}

function getPriorityBadgeClass(priority) {
    switch (priority) {
        case 'Critical':
            return 'bg-danger';
        case 'High':
            return 'bg-warning';
        case 'Medium':
            return 'bg-info';
        default:
            return 'bg-secondary';
    }
}

function canEditDuty(duty) {
    if (userRole === 'President' || userRole === 'Vice President') return true;
    if (userRole === 'Domain Head' && (!userDomainId || duty.domain_id === userDomainId)) return true;
    return duty.user_id === currentUserId;
}

function canDeleteDuty(duty) {
    if (userRole === 'President' || userRole === 'Vice President') return true;
    return userRole === 'Domain Head' && (!userDomainId || duty.domain_id === userDomainId);
}

function renderDuties(duties) {
    const tableBody = document.getElementById('duty-table-body');
    tableBody.innerHTML = '';

    if (duties.length === 0) {
        tableBody.innerHTML = '<tr><td colspan="6" class="text-center py-5 text-muted">No matching duties found.</td></tr>';
        return;
    }

    duties.forEach(duty => {
        const row = document.createElement('tr');
        const statusBadge = getStatusBadge(duty.status);
        const priorityClass = getPriorityBadgeClass(duty.priority);
        const editable = canEditDuty(duty);
        const deletable = canDeleteDuty(duty);

        const dueText = duty.due_date
            ? `<span class="small fw-semibold ${duty.is_overdue ? 'text-danger' : 'text-muted'}">${escapeHtml(duty.due_date)}</span>
               ${duty.is_overdue ? '<span class="badge bg-danger ms-1">Overdue</span>' : ''}`
            : '<span class="small text-muted">No deadline</span>';

        const notesHtml = duty.notes
            ? `<div class="small text-muted mt-1"><i class="far fa-comment-alt me-1"></i>${escapeHtml(duty.notes)}</div>`
            : '';

        let actionHtml = '<span class="small text-muted">View only</span>';
        if (editable || deletable) {
            const selectHtml = editable ? `
                <select class="form-select form-select-sm status-select d-inline-block w-auto" onchange="updateStatus(${Number(duty.assignment_id)}, this.value)">
                    <option value="Pending" ${duty.status === 'Pending' ? 'selected' : ''}>Pending</option>
                    <option value="In Progress" ${duty.status === 'In Progress' ? 'selected' : ''}>In Progress</option>
                    <option value="Completed" ${duty.status === 'Completed' ? 'selected' : ''}>Completed</option>
                    <option value="Blocked" ${duty.status === 'Blocked' ? 'selected' : ''}>Blocked</option>
                </select>
                <button class="btn btn-sm btn-outline-secondary rounded-pill" title="Update status &amp; notes" onclick="openEditNotesModal(${Number(duty.assignment_id)}, '${escapeHtml(duty.duty_title).replace(/'/g, "\\'")}', '${escapeHtml(duty.status)}', '${escapeHtml(duty.notes || '').replace(/'/g, "\\'")}')">
                    <i class="fas fa-pen"></i>
                </button>
            ` : '';

            const deleteHtml = deletable ? `
                <button class="btn btn-sm btn-outline-danger rounded-pill" title="Delete duty" onclick="deleteDuty(${Number(duty.assignment_id)})">
                    <i class="fas fa-trash"></i>
                </button>
            ` : '';

            actionHtml = `<div class="d-flex justify-content-end align-items-center gap-1">${selectHtml}${deleteHtml}</div>`;
        }

        row.innerHTML = `
            <td>
                <div class="d-flex align-items-center">
                    <div class="avatar-circle me-2">${escapeHtml(getInitials(duty.user_name))}</div>
                    <div>
                        <div class="fw-bold">${escapeHtml(duty.user_name)}</div>
                    </div>
                </div>
            </td>
            <td>
                <div class="d-flex align-items-center gap-2 flex-wrap">
                    <span class="fw-semibold">${escapeHtml(duty.duty_title)}</span>
                    <span class="badge ${priorityClass}">${escapeHtml(duty.priority)}</span>
                </div>
                ${notesHtml}
            </td>
            <td>
                <div class="small text-muted"><i class="fas fa-layer-group me-1"></i> ${escapeHtml(duty.domain_name)}</div>
                <div class="small text-primary fw-medium"><i class="fas fa-calendar-day me-1"></i> ${escapeHtml(duty.event_name)}</div>
            </td>
            <td>${dueText}</td>
            <td>
                <span class="badge ${statusBadge.cls}">
                    <i class="fas ${statusBadge.icon} me-1"></i> ${escapeHtml(duty.status)}
                </span>
            </td>
            <td class="text-end">${actionHtml}</td>
        `;
        tableBody.appendChild(row);
    });
}

async function updateStatus(assignmentId, newStatus, notes = undefined) {
    try {
        const payload = { assignment_id: assignmentId, status: newStatus };
        if (notes !== undefined) payload.notes = notes;

        const response = await fetch('/update_status', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload),
        });

        const result = await response.json();
        if (response.ok) {
            showAlert('Duty status updated!', 'success');
            await fetchDuties();
        } else {
            showAlert(result.error || 'Update failed', 'danger');
            await fetchDuties();
        }
    } catch (error) {
        console.error('Error:', error);
        showAlert('An unexpected error occurred.', 'danger');
    }
}

function openEditNotesModal(assignmentId, title, status, notes) {
    document.getElementById('edit-assignment-id').value = assignmentId;
    document.getElementById('edit-duty-label').textContent = title;
    document.getElementById('edit-duty-status').value = status;
    document.getElementById('edit-duty-notes').value = notes;
    const modal = new bootstrap.Modal(document.getElementById('editNotesModal'));
    modal.show();
}

async function submitNotesUpdate(e) {
    e.preventDefault();
    const assignmentId = Number(document.getElementById('edit-assignment-id').value);
    const status = document.getElementById('edit-duty-status').value;
    const notes = document.getElementById('edit-duty-notes').value;

    await updateStatus(assignmentId, status, notes);
    bootstrap.Modal.getInstance(document.getElementById('editNotesModal'))?.hide();
}

async function submitNewDuty(e) {
    e.preventDefault();
    const payload = {
        duty_title: document.getElementById('new-duty-title').value,
        event_id: Number(document.getElementById('new-duty-event').value),
        domain_id: Number(document.getElementById('new-duty-domain').value),
        assignee_id: Number(document.getElementById('new-duty-assignee').value),
        priority: document.getElementById('new-duty-priority').value,
        due_date: document.getElementById('new-duty-due').value || null,
        notes: document.getElementById('new-duty-notes').value,
    };

    try {
        const res = await fetch('/api/duties', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload),
        });
        const result = await res.json();
        if (res.ok) {
            showAlert('New duty assigned successfully!', 'success');
            document.getElementById('assign-duty-form').reset();
            bootstrap.Modal.getInstance(document.getElementById('assignDutyModal'))?.hide();
            await fetchDuties();
        } else {
            showAlert(result.error || 'Could not assign duty.', 'danger');
        }
    } catch (err) {
        console.error(err);
        showAlert('Failed to create duty.', 'danger');
    }
}

async function deleteDuty(assignmentId) {
    if (!confirm('Remove this duty assignment?')) return;
    try {
        const res = await fetch(`/api/duties/${assignmentId}`, { method: 'DELETE' });
        const result = await res.json();
        if (res.ok) {
            showAlert('Duty assignment deleted.', 'success');
            await fetchDuties();
        } else {
            showAlert(result.error || 'Delete failed.', 'danger');
        }
    } catch (err) {
        console.error(err);
        showAlert('Failed to delete duty.', 'danger');
    }
}

async function fetchEvents() {
    try {
        const [eventsRes, metaRes] = await Promise.all([fetch('/api/events'), fetch('/api/metadata')]);
        const events = await eventsRes.json();
        const meta = await metaRes.json();
        clubMetadata = meta;

        const eventsContainer = document.getElementById('events-list');
        eventsContainer.innerHTML = '';
        if (events.length === 0) {
            eventsContainer.innerHTML = '<p class="text-muted">No events scheduled yet.</p>';
        } else {
            events.forEach(ev => {
                const total = Number(ev.duty_count || 0);
                const done = Number(ev.completed_count || 0);
                const pct = total > 0 ? Math.round((done / total) * 100) : 0;
                const badgeCls = ev.status === 'Completed' ? 'bg-success' : ev.status === 'Ongoing' ? 'bg-warning' : 'bg-info';

                eventsContainer.innerHTML += `
                    <div class="col-md-6">
                        <div class="p-3 border rounded-4 bg-white h-100">
                            <div class="d-flex justify-content-between align-items-start mb-2">
                                <h6 class="fw-bold mb-0">${escapeHtml(ev.event_name)}</h6>
                                <span class="badge ${badgeCls}">${escapeHtml(ev.status)}</span>
                            </div>
                            <div class="small text-muted mb-1"><i class="far fa-calendar me-1"></i> ${escapeHtml(ev.event_date)}</div>
                            <div class="small text-muted mb-3"><i class="fas fa-map-marker-alt me-1"></i> ${escapeHtml(ev.venue || 'TBA')}</div>
                            <div class="d-flex justify-content-between small mb-1">
                                <span>Duties: ${done}/${total}</span>
                                <span class="fw-bold">${pct}%</span>
                            </div>
                            <div class="progress" style="height: 6px;">
                                <div class="progress-bar bg-primary" style="width: ${pct}%"></div>
                            </div>
                        </div>
                    </div>
                `;
            });
        }

        const domainsContainer = document.getElementById('domains-list');
        domainsContainer.innerHTML = '';
        meta.domains.forEach(dom => {
            domainsContainer.innerHTML += `
                <div class="p-3 border rounded-4 bg-white">
                    <div class="fw-bold text-dark">${escapeHtml(dom.domain_name)}</div>
                    <div class="small text-muted">${escapeHtml(dom.description || 'No description')}</div>
                </div>
            `;
        });
    } catch (err) {
        console.error(err);
        showAlert('Failed to load events and domains.', 'danger');
    }
}

async function submitNewEvent(e) {
    e.preventDefault();
    const payload = {
        event_name: document.getElementById('new-event-name').value,
        event_date: document.getElementById('new-event-date').value,
        status: document.getElementById('new-event-status').value,
        venue: document.getElementById('new-event-venue').value,
    };

    const res = await fetch('/api/events', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
    });
    const result = await res.json();
    if (res.ok) {
        showAlert('Event created successfully!', 'success');
        bootstrap.Modal.getInstance(document.getElementById('createEventModal'))?.hide();
        e.target.reset();
        await loadMetadata();
        await fetchEvents();
    } else {
        showAlert(result.error || 'Could not create event.', 'danger');
    }
}

async function submitNewDomain(e) {
    e.preventDefault();
    const payload = {
        domain_name: document.getElementById('new-domain-name').value,
        description: document.getElementById('new-domain-desc').value,
    };

    const res = await fetch('/api/domains', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
    });
    const result = await res.json();
    if (res.ok) {
        showAlert('Domain added successfully!', 'success');
        bootstrap.Modal.getInstance(document.getElementById('createDomainModal'))?.hide();
        e.target.reset();
        await loadMetadata();
        await fetchEvents();
    } else {
        showAlert(result.error || 'Could not add domain.', 'danger');
    }
}

async function fetchAnalytics() {
    try {
        const res = await fetch('/api/analytics');
        const data = await res.json();

        const domContainer = document.getElementById('domain-progress-container');
        domContainer.innerHTML = '';
        data.domain_progress.forEach(dom => {
            const rate = Number(dom.completion_rate || 0);
            domContainer.innerHTML += `
                <div class="mb-3">
                    <div class="d-flex justify-content-between align-items-center mb-1">
                        <span class="fw-semibold">${escapeHtml(dom.domain_name)}</span>
                        <span class="small text-muted">${Number(dom.completed_count)}/${Number(dom.total_duties)} completed (${rate}%)</span>
                    </div>
                    <div class="progress" style="height: 10px;">
                        <div class="progress-bar bg-success" style="width: ${rate}%"></div>
                    </div>
                    <div class="small text-muted mt-1">
                        Pending: ${Number(dom.pending_count)} &middot; In Progress: ${Number(dom.in_progress_count)} &middot; Blocked: ${Number(dom.blocked_count)}
                    </div>
                </div>
            `;
        });

        const workloadBody = document.getElementById('member-workload-body');
        workloadBody.innerHTML = '';
        data.member_workload.forEach(m => {
            workloadBody.innerHTML += `
                <tr>
                    <td>
                        <div class="fw-semibold">${escapeHtml(m.user_name)}</div>
                        <div class="small text-muted">${escapeHtml(m.domain_name || 'All Domains')}</div>
                    </td>
                    <td><span class="badge bg-info">${escapeHtml(m.role)}</span></td>
                    <td class="text-center fw-bold">${Number(m.active_duties || 0)}</td>
                    <td class="text-center fw-bold text-success">${Number(m.completed_duties || 0)}</td>
                </tr>
            `;
        });
    } catch (err) {
        console.error(err);
        showAlert('Failed to load analytics.', 'danger');
    }
}

async function fetchAuditLogs() {
    try {
        const res = await fetch('/api/audit_logs');
        const logs = await res.json();
        const body = document.getElementById('audit-log-body');
        body.innerHTML = '';

        if (logs.length === 0) {
            body.innerHTML = '<tr><td colspan="5" class="text-center py-4 text-muted">No status changes recorded yet.</td></tr>';
            return;
        }

        logs.forEach(log => {
            const oldBadge = log.old_status
                ? `<span class="badge bg-secondary">${escapeHtml(log.old_status)}</span>`
                : '<span class="badge bg-light text-dark border">Assigned</span>';
            const newBadge = `<span class="badge ${getStatusBadge(log.new_status).cls}">${escapeHtml(log.new_status)}</span>`;

            body.innerHTML += `
                <tr>
                    <td class="small text-muted">${escapeHtml(log.changed_at)}</td>
                    <td>
                        <div class="fw-semibold">${escapeHtml(log.duty_title)}</div>
                        <div class="small text-primary">${escapeHtml(log.event_name)}</div>
                    </td>
                    <td>${escapeHtml(log.assignee_name)}</td>
                    <td>${oldBadge} <i class="fas fa-arrow-right mx-1 text-muted small"></i> ${newBadge}</td>
                    <td class="small">${escapeHtml(log.changed_by_name || 'System')}</td>
                </tr>
            `;
        });
    } catch (err) {
        console.error(err);
        showAlert('Failed to load audit trail.', 'danger');
    }
}

function exportCsv() {
    const params = buildDutyFilterParams();
    const query = params.toString();
    window.location.href = `/api/duties/export${query ? '?' + query : ''}`;
}

function showAlert(message, type) {
    const container = document.getElementById('alert-container');
    const icon = type === 'success' ? 'fa-check-circle' : 'fa-exclamation-triangle';

    container.innerHTML = `
        <div class="alert alert-${escapeHtml(type)} alert-dismissible fade show shadow-sm border-0 mb-3" role="alert">
            <i class="fas ${icon} me-2"></i>
            ${escapeHtml(message)}
            <button type="button" class="btn-close" data-bs-dismiss="alert" aria-label="Close"></button>
        </div>
    `;

    setTimeout(() => {
        const alert = container.querySelector('.alert');
        if (alert) {
            const bsAlert = new bootstrap.Alert(alert);
            bsAlert.close();
        }
    }, 4000);
}
