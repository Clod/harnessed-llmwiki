// The ingestion of a web page: "Read page" brings the dialog that edits its text.
(() => {
  const place = document.getElementById("web-page");
  if (!place) return;
  place.addEventListener("htmx:afterSwap", e => {
    if (e.detail.target !== place) return;
    const dialog = place.querySelector("dialog");
    if (!dialog) return;                              // a message: the page could not be read
    const editor = dialog.querySelector("[name=text]");
    // The editor keeps the line the warning names, also after the user adds or deletes lines above it.
    const lines = editor.value.split("\n");
    dialog.querySelectorAll("[data-line]").forEach(button => button.addEventListener("click", () => {
      const line = lines[button.dataset.line - 1], start = editor.value.indexOf(line);
      if (start < 0) { button.disabled = true; return; }   // the user deleted or changed it
      editor.focus();
      editor.setSelectionRange(start, start + line.length);
      // A textarea does not scroll to its selection: the height of the text before it does.
      editor.scrollTop = heightOf(editor, editor.value.slice(0, start)) - editor.clientHeight / 3;
    }));
    dialog.addEventListener("close", () => dialog.remove());
    dialog.showModal();
    editor.setSelectionRange(0, 0);
  });
  // The ingestion started: the dialog closes and the console shows the progress.
  document.body.addEventListener("web-page-started", () => {
    place.querySelector("dialog")?.close();
    document.getElementById("web-page-address").value = "";
  });
  function heightOf(editor, text) {
    const copy = editor.cloneNode();
    copy.removeAttribute("name");
    copy.style.cssText = `position:absolute;visibility:hidden;height:0;min-height:0;width:${editor.clientWidth}px`;
    copy.value = text;
    editor.parentElement.append(copy);
    const height = copy.scrollHeight;
    copy.remove();
    return height;
  }
})();
