
function filterCourses() {
  const input = document.getElementById('courseSearch');
  if (!input) return;
  const filter = input.value.toLowerCase();
  const cards = document.querySelectorAll('.lw-course-card');
  cards.forEach(card => {
    const txt = (card.getAttribute('data-search') || '').toLowerCase();
    card.style.display = txt.includes(filter) ? '' : 'none';
  });
}
