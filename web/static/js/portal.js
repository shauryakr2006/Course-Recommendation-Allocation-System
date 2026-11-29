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
window.addEventListener('pageshow', () => {
  for (const form of document.querySelectorAll('form[aria-busy]')) {
    form.removeAttribute('aria-busy');
    for (const button of form.querySelectorAll('[data-original-text]')) {
      button.textContent = button.dataset.originalText;
      delete button.dataset.originalText;
    }
  }
});
