// Run in a poe.ninja PoE2 builds page (one page, read like a person would).
// Returns JSON for `poe2 meta save`: sample size plus the sidebar distributions.
(() => {
  const sections = {};
  const headings = [...document.querySelectorAll('h1,h2,h3,h4,h5,h6')];
  for (const h of headings) {
    const title = h.textContent.trim();
    if (!/^(Main Skills|Spirit Skills|All Skills|Main Skill Traits|Passives|Anointed Passives|Weapon Configuration)$/i.test(title)) continue;
    let box = h.parentElement;
    for (let i = 0; i < 3 && box && box.innerText.length < 80; i++) box = box.parentElement;
    const lines = box.innerText.split('\n').map(s => s.trim()).filter(Boolean);
    const rows = [];
    for (let i = 0; i < lines.length - 1; i++) {
      const m = lines[i + 1].match(/^([\d.]+)%$/);
      if (m && !/%$/.test(lines[i])) rows.push({ name: lines[i], pct: parseFloat(m[1]) });
    }
    sections[title.toLowerCase().replace(/\s+/g, '_')] = rows;
  }
  const found = (document.querySelector('main')?.innerText.match(/Found ([\d,]+) characters/) || [])[1];
  return JSON.stringify({ title: document.title, sample_size: found ? parseInt(found.replace(/,/g, '')) : null, sections });
})()
