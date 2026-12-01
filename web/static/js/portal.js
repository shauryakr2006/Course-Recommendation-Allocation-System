'use strict';

for (const form of document.querySelectorAll('[data-ranking]')) {
  const rows = Array.from(form.querySelectorAll('.rank-list li'));
  const selects = rows.map(row => row.querySelector('select'));
  const confirmation = form.querySelector('[name="confirmation"]');
  const status = form.querySelector('[data-rank-status]');
  let order = selects.map(select => select.value);

  function swap(from, to) {
    [order[from], order[to]] = [order[to], order[from]];
    selects[from].value = order[from];
    selects[to].value = order[to];
    confirmation.checked = false;
    status.textContent = `${selects[to].selectedOptions[0].text} moved to rank ${to + 1}.`;
  }

  rows.forEach((row, index) => {
    row.querySelector('.moves').hidden = false;
    selects[index].addEventListener('change', () => {
      const other = order.indexOf(selects[index].value);
      if (other !== -1) swap(other, index);
    });
    row.querySelectorAll('[data-step]').forEach(button => {
      const step = Number(button.dataset.step);
      const next = index + step;
      button.disabled = next < 0 || next >= rows.length;
      button.addEventListener('click', () => {
        swap(index, next);
        const target = rows[next].querySelector(`[data-step="${step}"]`);
        (target.disabled ? selects[next] : target).focus();
      });
    });
  });
}

for (const form of document.querySelectorAll('form[action="/teacher/student"]')) {
  const { usn, sr } = form.elements;
  function checkIdentifiers() {
    usn.setCustomValidity(usn.value.trim() || sr.value.trim() ? '' : 'Enter a USN or an SR number.');
  }
  usn.addEventListener('input', checkIdentifiers);
  sr.addEventListener('input', checkIdentifiers);
  checkIdentifiers();
}

for (const form of document.querySelectorAll('form[method="post"]')) {
  form.addEventListener('submit', event => {
    if (form.getAttribute('aria-busy') === 'true') {
      event.preventDefault();
      return;
    }
    form.setAttribute('aria-busy', 'true');
    if (event.submitter) {
      event.submitter.dataset.originalText = event.submitter.textContent;
      event.submitter.textContent = 'Working…';
    }
  });
}

for (const recordSet of document.querySelectorAll('[data-record-set]')) {
  const search = recordSet.querySelector('[data-record-search]');
  const table = recordSet.querySelector('[data-record-table]');
  const status = recordSet.querySelector('[data-record-status]');
  const previous = recordSet.querySelector('[data-record-prev]');
  const next = recordSet.querySelector('[data-record-next]');
  const emptyMessage = table.querySelector('[data-record-empty]');
  const rows = Array.from(table.querySelectorAll('[data-record-row]'));
  const pageSize = Number(table.dataset.pageSize) || 10;
  const label = table.dataset.recordLabel || 'records';
  let page = 0;

  function renderRecords() {
    const query = search.value.trim().toLocaleLowerCase();
    const matchingRows = rows.filter(row => row.dataset.search.includes(query));
    const pageCount = Math.max(1, Math.ceil(matchingRows.length / pageSize));
    page = Math.min(page, pageCount - 1);
    const start = page * pageSize;
    const visibleRows = new Set(matchingRows.slice(start, start + pageSize));

    for (const row of rows) row.hidden = !visibleRows.has(row);
    emptyMessage.hidden = rows.length === 0 || matchingRows.length > 0;
    status.textContent = matchingRows.length
      ? `${start + 1}–${Math.min(start + pageSize, matchingRows.length)} of ${matchingRows.length} ${label}`
      : `No matching ${label}.`;
    previous.disabled = page === 0;
    next.disabled = page >= pageCount - 1;
  }

  search.addEventListener('input', () => {
    page = 0;
    renderRecords();
  });
  previous.addEventListener('click', () => {
    page -= 1;
    renderRecords();
  });
  next.addEventListener('click', () => {
    page += 1;
    renderRecords();
  });
  renderRecords();
}

window.addEventListener('pageshow', () => {
  for (const form of document.querySelectorAll('form[aria-busy]')) {
    form.removeAttribute('aria-busy');
    for (const button of form.querySelectorAll('[data-original-text]')) {
      button.textContent = button.dataset.originalText;
      delete button.dataset.originalText;
    }
  }
});
