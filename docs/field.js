// These panels show fixed synthetic examples. The Python lab runs the actual checks.
const panels = document.querySelectorAll(".lab");
const selector = document.getElementById("selector");

function group(element, select, onClick = () => {}) {
  const buttons = element.querySelectorAll("button");
  function activate(button) {
    for (const other of buttons) {
      other.setAttribute("aria-pressed", String(button === other));
    }
    select(button);
  }
  for (const button of buttons) button.addEventListener("click", () => {
    activate(button);
    onClick(button);
  });
  activate(element.querySelector('[aria-pressed="true"]'));
  element.hidden = false;
  return activate;
}

const showCase = group(selector, button => {
  for (const panel of panels) panel.hidden = panel.id !== button.getAttribute("aria-controls");
}, button => {
  const hash = "#" + button.getAttribute("aria-controls");
  if (location.hash !== hash) history.pushState(null, "", hash);
});

// A direct case link should leave all four case buttons in reach.
function restoreCase() {
  const id = location.hash.slice(1);
  const button = Array.from(selector.querySelectorAll("button")).find(
    item => item.getAttribute("aria-controls") === id
  );
  if (button) {
    showCase(button);
    document.getElementById("demo").scrollIntoView();
  } else if (!id || id === "demo") {
    showCase(selector.querySelector("button"));
  }
}
window.addEventListener("hashchange", restoreCase);
window.addEventListener("pageshow", restoreCase);

for (const panel of panels) {
  group(panel.querySelector(".choices"), button => {
    for (const view of panel.querySelectorAll("[data-view]")) {
      view.hidden = button.dataset.state !== view.dataset.view;
    }
  });

  const terminal = panel.querySelector(".terminal");
  const command = terminal.querySelector("code");
  if (navigator.clipboard?.writeText) {
    const copy = document.createElement("button");
    copy.textContent = "Copy";
    copy.setAttribute("aria-live", "polite");
    copy.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(command.textContent);
        copy.textContent = "Copied";
      } catch {
        const range = document.createRange();
        range.selectNodeContents(command);
        window.getSelection().removeAllRanges();
        window.getSelection().addRange(range);
        copy.textContent = "Copy selection";
      }
      setTimeout(() => { copy.textContent = "Copy"; }, 2400);
    });
    terminal.append(copy);
  }
}

const filter = document.querySelector("#filter input");
const match = document.getElementById("match");
const links = document.querySelectorAll("#resources li");
function search() {
  const words = filter.value.toLowerCase().trim().split(/\s+/);
  let count = 0;
  for (const entry of links) {
    const text = (entry.textContent + " " + (entry.dataset.keywords || "")).toLowerCase();
    entry.hidden = !words.every(word => text.includes(word));
    if (!entry.hidden) count++;
  }
  match.textContent = count ? count + " of " + links.length + " resources" : "No matches. Try a shorter term or clear the search.";
  match.hidden = !filter.value.trim();
}
filter.addEventListener("input", search);
document.getElementById("filter").hidden = false;
search();
