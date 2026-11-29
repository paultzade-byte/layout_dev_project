// Діагностика: які події шле клавіатура (Bluetooth на iPhone, Corne, екранна). Лише textContent.
const $ = (id) => document.getElementById(id);
const MAX_ROWS = 60;

function mods(e) {
  const m = [];
  if (e.shiftKey) m.push("Shift");
  if (e.ctrlKey) m.push("Ctrl");
  if (e.altKey) m.push("Alt");
  if (e.metaKey) m.push("Meta");
  if (e.getModifierState?.("AltGraph")) m.push("AltGr");
  if (e.getModifierState?.("CapsLock")) m.push("Caps");
  return m.join("+");
}

function show(s) {
  return s === undefined || s === null ? "" : JSON.stringify(String(s)).slice(1, -1);
}

function log(type, e, extra = "") {
  const row = document.createElement("tr");
  const cells = [type, e.code ?? "", show(e.key ?? e.data), e.getModifierState ? mods(e) : "", extra];
  for (const c of cells) {
    const td = document.createElement("td");
    td.textContent = c;
    row.appendChild(td);
  }
  const body = $("log").tBodies[0];
  body.prepend(row);
  while (body.rows.length > MAX_ROWS) body.deleteRow(-1);
}

function focusState() {
  $("focus").textContent = document.activeElement === $("field") ? "поле у фокусі" : "поле НЕ у фокусі (події з документа теж пишемо)";
}

for (const type of ["keydown", "keyup"]) {
  document.addEventListener(type, (e) => log(type, e,
    [e.repeat ? "repeat" : "", e.isComposing ? "composing" : "", e.keyCode ? `keyCode ${e.keyCode}` : "",
      document.activeElement === $("field") ? "" : "без фокусу"].filter(Boolean).join(" ")));
}
$("field").addEventListener("beforeinput", (e) => log("beforeinput", e, `${e.inputType}${e.isComposing ? " composing" : ""}`));
$("field").addEventListener("compositionstart", (e) => log("compose▸", e));
$("field").addEventListener("compositionend", (e) => log("compose◂", e));
$("field").addEventListener("focus", focusState);
$("field").addEventListener("blur", focusState);
$("clear").addEventListener("click", () => { $("log").tBodies[0].replaceChildren(); $("field").value = ""; $("field").focus(); });
focusState();
