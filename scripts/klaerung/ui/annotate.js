// Added to every page of a UI draft by server.py. While the RE annotates, a click names the component
// instead of using it. A component is the closest element with data-ui="<name>"; without one, the
// clicked element counts with its own label.
(() => {
  let on = false;
  let marked = null;
  let handled = false;  // the pointer has named the component; the click that follows must not reach it
  const componentAt = target => target.closest?.('[data-ui]') ?? target;
  const mark = element => {
    if (marked) marked.style.outline = marked.dataset.outlineBefore ?? '';
    if (marked) delete marked.dataset.outlineBefore;
    marked = element;
    if (!marked) return;
    marked.dataset.outlineBefore = marked.style.outline;
    marked.style.outline = '3px solid #0c5b6b';
  };
  addEventListener('message', event => {
    if (event.source !== parent) return;
    on = event.data?.annotate === true;
    document.documentElement.style.cursor = on ? 'crosshair' : '';
    if (!on) mark(null);
  });
  addEventListener('pointerover', event => on && mark(componentAt(event.target)), true);
  // Keep the draft itself from reacting: not even a disabled or focused control may change.
  for (const type of ['pointerdown', 'mousedown', 'mouseup', 'submit']) {
    addEventListener(type, event => {
      if (!on) return;
      event.preventDefault();
      event.stopImmediatePropagation();
    }, true);
  }
  const pick = event => {
    event.preventDefault();
    event.stopImmediatePropagation();
    const element = componentAt(event.target);
    const label = element.getAttribute('aria-label');
    parent.postMessage({ component: {
      name: element.dataset.ui || label || element.tagName.toLowerCase(),
      text: element.innerText || label || element.placeholder || '',
    } }, '*');
  };
  // A disabled button gets no click, but it gets this.
  addEventListener('pointerup', event => {
    if (!on) return;
    handled = true;
    setTimeout(() => { handled = false; }, 400);
    pick(event);
  }, true);
  addEventListener('click', event => {
    if (handled) {
      handled = false;
      event.preventDefault();
      event.stopImmediatePropagation();
    } else if (on) pick(event);  // from the keyboard
  }, true);
})();
